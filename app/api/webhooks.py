"""Webhooks externos: Asaas (pagamento) + OmniRoute (budget)."""
import hmac
import hashlib
import os
from fastapi import APIRouter, HTTPException, Request, Header
from app.models import Plan
from app.core.omniroute import OmniRouteError


router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


@router.post("/asaas")
async def asaas_webhook(
    request: Request,
    asaas_access_token: str | None = Header(None, alias="asaas-access-token"),
):
    """Recebe eventos do Asaas (pagamento confirmado, vencido, etc).
    
    Asaas envia um header `asaas-access-token` com a mesma chave que você
    configurou no webhook. Valida HMAC SHA256 se ASAAS_WEBHOOK_SECRET estiver setado.
    """
    body = await request.body()
    secret = os.environ.get("ASAAS_WEBHOOK_SECRET")
    if secret and asaas_access_token:
        # Asaas manda o token no header; valida igualdade
        if not hmac.compare_digest(asaas_access_token, secret):
            raise HTTPException(401, "invalid asaas access token")

    payload = await request.json()
    event = payload.get("event")
    payment = payload.get("payment", {})
    customer_ref = payment.get("customer") or payload.get("customer", {}).get("id")
    
    # o external_reference é o tenant_id que você passou ao criar o customer no Asaas
    tenant_id = payment.get("externalReference")
    if not tenant_id:
        # tenta de outros campos
        tenant_id = payload.get("customer", {}).get("externalReference")

    if not tenant_id:
        return {"ok": True, "note": "sem tenant_id no payload, ignorando"}

    omni = request.app.state.omni
    docker = request.app.state.docker
    logger = request.app.state.logger

    # mapeia evento Asaas → ação
    if event in ("PAYMENT_RECEIVED", "PAYMENT_CONFIRMED", "PAYMENT_CREDITED"):
        # primeira compra: cria instância; renovações: resume
        containers = docker.list_instances()
        existing = next((c for c in containers if c.get("tenant_id") == tenant_id), None)
        if not existing:
            # cria instância — plano vem do metadata do payment
            plan_str = (payment.get("externalReference") or "free").split(":")[-1]
            if plan_str not in ("free", "pro", "business"):
                plan_str = "free"
            plan = Plan(plan_str)
            # delega pra API interna via httpx ou usa função direta
            from app.core.plans import get_plan as _gp
            policy = _gp(plan.value)
            try:
                sub = await omni.create_subkey(tenant_id, plan.value)
            except OmniRouteError as e:
                raise HTTPException(502, f"omniroute: {e}")
            try:
                inst = docker.provision(
                    tenant_id=tenant_id,
                    plan=plan.value,
                    omniroute_key=sub.raw_key,
                    plan_policy=policy,
                    allowed_origins=request.app.state.allowed_origins,
                )
            except Exception as e:
                await omni.delete_key(sub.id)
                raise HTTPException(500, f"docker: {e}")
            await logger.save_instance({
                "instance_id": inst.id,
                "tenant_id": inst.tenant_id,
                "container_name": inst.container_name,
                "volume_name": inst.volume_name,
                "port": inst.host_port,
                "api_url": inst.api_url,
                "plan": inst.plan,
                "model": inst.model,
                "status": "active",
                "omniroute_key_id": sub.id,
                "created_at": inst.created_at,
            })
            await logger.event("instance.created_via_asaas", {
                "instance_id": inst.id,
                "plan": plan.value,
                "asaas_event": event,
            }, tenant_id=tenant_id)
        else:
            inst = docker.get(existing["container_name"])
            if inst:
                docker.resume(inst.container_name)
                await logger.event("instance.resumed_via_asaas", {
                    "instance_id": inst.id,
                    "asaas_event": event,
                }, tenant_id=tenant_id)

    elif event in ("PAYMENT_OVERDUE", "PAYMENT_DELETED", "PAYMENT_REFUNDED", "PAYMENT_CHARGEBACK_REQUESTED"):
        containers = docker.list_instances()
        existing = next((c for c in containers if c.get("tenant_id") == tenant_id), None)
        if existing:
            inst = docker.get(existing["container_name"])
            if inst:
                docker.suspend(inst.container_name)
                await logger.event("instance.suspended_via_asaas", {
                    "instance_id": inst.id,
                    "asaas_event": event,
                }, tenant_id=tenant_id)

    return {"ok": True}


@router.post("/omniroute")
async def omniroute_webhook(request: Request):
    """Recebe alertas do OmniRoute quando key estoura budget.
    
    Configure no OmniRoute: webhook URL = https://orchestrator.papi.api.br/v1/webhooks/omniroute
    Eventos: quota.warning, quota.exceeded
    """
    payload = await request.json()
    event = payload.get("event") or payload.get("type")
    key_id = payload.get("keyId") or payload.get("apiKeyId")
    name = payload.get("name", "")
    
    docker = request.app.state.docker
    logger = request.app.state.logger

    # extrai tenant_id do nome (formato: papi-{short}-{plan})
    if name.startswith("papi-"):
        parts = name.split("-")
        tenant_short = parts[1] if len(parts) > 1 else None
    else:
        tenant_short = None

    # tenta achar instância pelo omni key_id
    containers = docker.list_instances()
    inst = None
    for c in containers:
        saved = await logger.get_instance(c["container_name"])
        if saved and saved.get("omniroute_key_id") == key_id:
            inst = docker.get(c["container_name"])
            break

    if not inst:
        return {"ok": True, "note": "instância não encontrada"}

    if event == "quota.exceeded":
        docker.suspend(inst.container_name)
        await logger.event("instance.suspended_budget_exceeded", {
            "instance_id": inst.id,
            "key_id": key_id,
        }, tenant_id=inst.tenant_id)
    elif event == "quota.warning":
        await logger.event("instance.budget_warning", {
            "instance_id": inst.id,
            "key_id": key_id,
            "payload": payload,
        }, tenant_id=inst.tenant_id)

    return {"ok": True}
