"""Endpoints principais: criar, listar, suspender, reativar, deletar instâncias."""
import os
from fastapi import APIRouter, Depends, HTTPException, Request
from typing import Annotated

from app.auth import require_master_key
from app.models import (
    CreateInstanceRequest, UpdateInstanceRequest, InstanceResponse,
    ListInstancesResponse, UsageResponse, Plan, InstanceStatus,
)
from app.core.plans import get_plan
from app.core.omniroute import OmniRouteError
from app.deps import get_omni, get_docker, get_logger


router = APIRouter(prefix="/v1/instances", tags=["instances"])


def _instance_to_response(inst, status: str = "active", omniroute_key_id: str = "") -> InstanceResponse:
    # A URL base normalmente seria o domain_base mapeando subdomínio, mas pro SaaS
    # retornar a porta final para acesso de sandbox (ou acesso mapeado de prod) vai
    # facilitar a vida de quem testar/integrar pela API no momento.
    # A porta do dashboard foi exposta no docker_mgr como porta_API + 1000
    host = inst.api_url.replace("https://", "http://").split(".")[0] # ex: http://agent-tenant
    dashboard_url = f"http://localhost:{inst.host_port + 1000}" 
    
    return InstanceResponse(
        instance_id=inst.id,
        tenant_id=inst.tenant_id,
        container_name=inst.container_name,
        port=inst.host_port,
        api_url=inst.api_url,
        api_key=inst.api_key,
        plan=inst.plan,
        status=status,
        model=inst.model,
        created_at=inst.created_at,
        omniroute_key_id=omniroute_key_id,
        dashboard_url=dashboard_url,
        dashboard_user="admin",
        dashboard_password=inst.api_key,
    )


async def _get_omniroute_key_id(logger, instance_id: str) -> str:
    """Busca omniroute_key_id do storage (Supabase ou in-memory)."""
    saved = await logger.get_instance(instance_id)
    return saved.get("omniroute_key_id", "") if saved else ""


@router.post("", response_model=InstanceResponse, status_code=201)
async def create_instance(
    req: CreateInstanceRequest,
    request: Request,
    _=Depends(require_master_key),
):
    """Cria uma instância Hermes Agent pro tenant.
    
    1. Cria sub-key no OmniRoute com budget do plano
    2. Sobe container Docker com sandbox
    3. Salva no Supabase do Papi
    """
    omni = request.app.state.omni
    docker = request.app.state.docker
    logger = request.app.state.logger
    policy = get_plan(req.plan.value)

    # 1. sub-key no OmniRoute
    try:
        sub = await omni.create_subkey(req.tenant_id, req.plan.value)
    except OmniRouteError as e:
        raise HTTPException(502, f"falha ao criar sub-key no OmniRoute: {e}")

    # 2. provisiona container
    try:
        inst = docker.provision(
            tenant_id=req.tenant_id,
            plan=req.plan.value,
            omniroute_key=sub.raw_key,
            plan_policy=policy,
            allowed_origins=request.app.state.allowed_origins,
            model=req.model if getattr(req, "model", None) else os.environ.get("OMNIROUTE_DEFAULT_MODEL", "hermes-papi")
        )
    except Exception as e:
        # rollback: deleta sub-key se container falhou
        await omni.delete_key(sub.id)
        raise HTTPException(500, f"falha ao provisionar container: {e}")

    # 3. persiste no Supabase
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
    await logger.event("instance.created", {
        "instance_id": inst.id,
        "plan": inst.plan,
        "container": inst.container_name,
    }, tenant_id=inst.tenant_id)

    return _instance_to_response(inst, status="active", omniroute_key_id=sub.id)


@router.get("", response_model=ListInstancesResponse)
async def list_instances(
    request: Request,
    tenant_id: str | None = None,
    _=Depends(require_master_key),
):
    """Lista instâncias. Filtra por tenant_id se passado."""
    docker = request.app.state.docker
    logger = request.app.state.logger
    containers = docker.list_instances()
    if tenant_id:
        containers = [c for c in containers if c.get("tenant_id") == tenant_id]
    instances = []
    for c in containers:
        inst = docker.get(c["container_name"])
        if not inst:
            continue
        status = "active" if c["status"] == "running" else "suspended"
        omni_key = await _get_omniroute_key_id(logger, inst.id)
        instances.append(_instance_to_response(inst, status=status, omniroute_key_id=omni_key))
    return ListInstancesResponse(instances=instances)


@router.get("/{instance_id}", response_model=InstanceResponse)
async def get_instance(
    instance_id: str,
    request: Request,
    _=Depends(require_master_key),
):
    docker = request.app.state.docker
    logger = request.app.state.logger
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, f"instância '{instance_id}' não encontrada")
    container = next((c for c in docker.list_instances() if c["container_name"] == instance_id), None)
    status = "active" if container and container["status"] == "running" else "suspended"
    omni_key = await _get_omniroute_key_id(logger, instance_id)
    return _instance_to_response(inst, status=status, omniroute_key_id=omni_key)


@router.patch("/{instance_id}", response_model=InstanceResponse)
async def update_instance(
    instance_id: str,
    req: UpdateInstanceRequest,
    request: Request,
    _=Depends(require_master_key),
):
    """Atualiza plano, modelo ou display_name. Aplica imediatamente no OmniRoute + container."""
    omni = request.app.state.omni
    docker = request.app.state.docker
    logger = request.app.state.logger
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")
    
    saved = await logger.get_instance(instance_id)
    omni_key_id = saved.get("omniroute_key_id") if saved else None

    # upgrade/downgrade de plano
    if req.plan and req.plan.value != inst.plan:
        if omni_key_id:
            try:
                await omni.update_plan(omni_key_id, req.plan.value)
            except OmniRouteError as e:
                raise HTTPException(502, f"falha ao atualizar plano no OmniRoute: {e}")
        # opcional: restart container com novos limites de recurso
        # (pode ser feito aqui)

    # troca de modelo: mais simples é só reiniciar com config nova
    if req.model and req.model != inst.model:
        try:
            c = docker.client.containers.get(inst.container_name)
            # Lê o config YAML, faz replace maroto e reinicia (ou recria com shellsed)
            # Para simplificar na prova de conceito (sem parser YAML bash), vamos reescrever inteiro o `model` key usando sed
            c.exec_run(f"sh -c \"sed -i 's/^  model:.*/  model: \\\"{req.model}\\\"/g' /opt/data/config.yaml\"")
            c.restart(timeout=30)
            inst.model = req.model
        except Exception as e:
            raise HTTPException(500, f"falha ao trocar modelo: {e}")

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
        "omniroute_key_id": omni_key_id,
        "created_at": inst.created_at,
    })

    omni_key = await _get_omniroute_key_id(logger, instance_id)
    return _instance_to_response(inst, status="active", omniroute_key_id=omni_key)


@router.post("/{instance_id}/suspend", response_model=InstanceResponse)
async def suspend_instance(
    instance_id: str,
    request: Request,
    _=Depends(require_master_key),
):
    """Para o container (chamado quando cliente não paga)."""
    docker = request.app.state.docker
    logger = request.app.state.logger
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")
    ok = docker.suspend(inst.container_name)
    if not ok:
        raise HTTPException(500, "falha ao suspender")
    await logger.event("instance.suspended", {"instance_id": instance_id},
                       tenant_id=inst.tenant_id)
    omni_key = await _get_omniroute_key_id(logger, instance_id)
    return _instance_to_response(inst, status="suspended", omniroute_key_id=omni_key)


@router.post("/{instance_id}/resume", response_model=InstanceResponse)
async def resume_instance(
    instance_id: str,
    request: Request,
    _=Depends(require_master_key),
):
    """Reinicia container após pagamento."""
    docker = request.app.state.docker
    logger = request.app.state.logger
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")
    ok = docker.resume(inst.container_name)
    if not ok:
        raise HTTPException(500, "falha ao retomar — container pode estar unhealthy")
    await logger.event("instance.resumed", {"instance_id": instance_id},
                       tenant_id=inst.tenant_id)
    omni_key = await _get_omniroute_key_id(logger, instance_id)
    return _instance_to_response(inst, status="active", omniroute_key_id=omni_key)


@router.delete("/{instance_id}", status_code=204)
async def delete_instance(
    instance_id: str,
    request: Request,
    permanent: bool = False,
    _=Depends(require_master_key),
):
    """Suspende (soft) ou destrói definitivamente (permanent=true)."""
    omni = request.app.state.omni
    docker = request.app.state.docker
    logger = request.app.state.logger
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")

    saved = await logger.get_instance(instance_id)
    omni_key_id = saved.get("omniroute_key_id") if saved else None

    if permanent:
        docker.destroy(inst.container_name, inst.volume_name)
        if omni_key_id:
            try:
                await omni.delete_key(omni_key_id)
            except OmniRouteError as e:
                print(f"[delete] falha ao deletar key do OmniRoute: {e}")
        await logger.event("instance.deleted", {"instance_id": instance_id, "permanent": True},
                           tenant_id=inst.tenant_id)
    else:
        docker.suspend(inst.container_name)
        await logger.event("instance.suspended", {"instance_id": instance_id, "permanent": False},
                           tenant_id=inst.tenant_id)

    return None


@router.get("/{instance_id}/usage", response_model=UsageResponse)
async def get_instance_usage(
    instance_id: str,
    request: Request,
    _=Depends(require_master_key),
):
    """Lê usage atual da instância direto do OmniRoute."""
    omni = request.app.state.omni
    docker = request.app.state.docker
    logger = request.app.state.logger
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")
    saved = await logger.get_instance(instance_id)
    omni_key_id = saved.get("omniroute_key_id") if saved else None
    if not omni_key_id:
        raise HTTPException(404, "instância sem omniroute_key_id registrada")
    try:
        data = await omni.get_usage(omni_key_id)
    except OmniRouteError as e:
        raise HTTPException(502, f"falha ao ler usage do OmniRoute: {e}")

    return UsageResponse(
        instance_id=inst.id,
        plan=inst.plan,
        period_start=data.get("period_start", ""),
        period_end=data.get("period_end", ""),
        tokens_in=data.get("tokens_in", 0),
        tokens_out=data.get("tokens_out", 0),
        cost_usd=data.get("cost_usd", 0.0),
        request_count=data.get("request_count", 0),
    )
