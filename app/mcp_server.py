"""MCP Server (FastMCP) — expõe tools pro Codex plugar via HTTP+SSE remoto.

Codex config (em ~/.codex/config.toml):

  [mcp_servers.papi-hermes]
  url = "https://mcp.papi.api.br/mcp"
  headers = { Authorization = "Bearer SEU_MCP_MASTER_TOKEN" }
"""
import os
import asyncio
from fastmcp import FastMCP
from app.core.omniroute import OmniRouteClient
from app.core.docker_mgr import DockerManager
from app.core.plans import get_plan
from app.core.supabase_log import SupabaseLogger


mcp = FastMCP(
    "Papi Hermes Orchestrator",
    instructions="""
    Gerencia instâncias Hermes Agent para tenants do Papi SaaS.
    Use estas tools para criar, listar, suspender, reativar e deletar
    instâncias, além de conectar canais (Telegram, WhatsApp, etc).

    SEMPRE confirme com o usuário antes de criar/suspender/deletar uma instância.
    """,
)


def _make_clients() -> tuple[OmniRouteClient, DockerManager, SupabaseLogger]:
    """Cria clients novos (reaproveita variáveis de ambiente)."""
    omni = OmniRouteClient(
        base_url=os.environ["OMNIROUTE_BASE_URL"],
        manage_key=os.environ["OMNIROUTE_MANAGE_KEY"],
    )
    docker = DockerManager(
        image=os.environ.get("HERMES_IMAGE", "nousresearch/hermes-agent:stable"),
        tenant_domain_base=os.environ.get("TENANT_DOMAIN_BASE", "papi.api.br"),
        tenant_domain_prefix=os.environ.get("TENANT_DOMAIN_PREFIX", "agent"),
    )
    logger = SupabaseLogger(
        url=os.environ["SUPABASE_URL"],
        service_key=os.environ["SUPABASE_SERVICE_ROLE_KEY"],
    )
    return omni, docker, logger


async def _with_clients(fn):
    """Wrapper que injeta clients e fecha ao final."""
    async def wrapper(*args, **kwargs):
        omni, docker, logger = _make_clients()
        try:
            return await fn(omni, docker, logger, *args, **kwargs)
        finally:
            await omni.close()
            await logger.close()
    return wrapper


@mcp.tool()
async def create_hermes_instance(tenant_id: str, plan: str) -> dict:
    """Cria instância Hermes Agent para um tenant.
    
    Args:
        tenant_id: ID do tenant no Papi (string)
        plan: 'free' | 'pro' | 'business'
    
    Returns:
        Dict com instance_id, api_url, api_key, plan, status
    """
    if plan not in ("free", "pro", "business"):
        return {"error": f"plan '{plan}' inválido; válidos: free, pro, business"}
    omni, docker, logger = _make_clients()
    try:
        sub = await omni.create_subkey(tenant_id, plan)
        policy = get_plan(plan)
        inst = docker.provision(
            tenant_id=tenant_id,
            plan=plan,
            omniroute_key=sub.raw_key,
            plan_policy=policy,
        )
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
        return {
            "instance_id": inst.id,
            "tenant_id": inst.tenant_id,
            "api_url": inst.api_url,
            "api_key": inst.api_key,
            "plan": plan,
            "status": "active",
            "container": inst.container_name,
        }
    except Exception as e:
        return {"error": str(e)}
    finally:
        await omni.close()
        await logger.close()


@mcp.tool()
async def list_hermes_instances(tenant_id: str = "") -> list[dict]:
    """Lista instâncias Hermes.
    
    Args:
        tenant_id: filtra por tenant (opcional, vazio = todas)
    """
    _, docker, _ = _make_clients()
    containers = docker.list_instances()
    if tenant_id:
        containers = [c for c in containers if c.get("tenant_id") == tenant_id]
    return containers


@mcp.tool()
async def suspend_hermes_instance(instance_id: str, reason: str = "manual") -> dict:
    """Suspende instância (container para). Use pra inadimplência ou manual.
    
    Args:
        instance_id: nome do container (ex: hermes-abc12345-x7y2)
        reason: motivo da suspensão (string)
    """
    _, docker, logger = _make_clients()
    ok = docker.suspend(instance_id)
    if ok:
        await logger.event("instance.suspended", {"instance_id": instance_id, "reason": reason})
        return {"status": "suspended", "instance_id": instance_id}
    return {"error": f"instância '{instance_id}' não encontrada"}


@mcp.tool()
async def resume_hermes_instance(instance_id: str) -> dict:
    """Reativa instância suspensa.
    
    Args:
        instance_id: nome do container
    """
    _, docker, logger = _make_clients()
    ok = docker.resume(instance_id)
    if ok:
        await logger.event("instance.resumed", {"instance_id": instance_id})
        return {"status": "active", "instance_id": instance_id}
    return {"error": f"não foi possível reativar '{instance_id}'"}


@mcp.tool()
async def delete_hermes_instance(instance_id: str, permanent: bool = False) -> dict:
    """Suspende (soft) ou destrói (permanent=true) uma instância.
    
    Args:
        instance_id: nome do container
        permanent: true = deleta container + volume + sub-key do OmniRoute
    """
    omni, docker, logger = _make_clients()
    inst = docker.get(instance_id)
    if not inst:
        await omni.close()
        await logger.close()
        return {"error": f"instância '{instance_id}' não encontrada"}
    saved = await logger.get_instance(instance_id)
    omni_key_id = saved.get("omniroute_key_id") if saved else None
    
    if permanent:
        docker.destroy(inst.container_name, inst.volume_name)
        if omni_key_id:
            try:
                await omni.delete_key(omni_key_id)
            except Exception as e:
                print(f"falha ao deletar omniroute key: {e}")
    else:
        docker.suspend(inst.container_name)
    
    await logger.event("instance.deleted" if permanent else "instance.suspended",
                       {"instance_id": instance_id, "permanent": permanent})
    await omni.close()
    await logger.close()
    return {"status": "deleted" if permanent else "suspended", "instance_id": instance_id}


@mcp.tool()
async def get_hermes_instance_usage(instance_id: str) -> dict:
    """Lê usage atual (tokens, custo) de uma instância.
    
    Args:
        instance_id: nome do container
    """
    omni, docker, logger = _make_clients()
    saved = await logger.get_instance(instance_id)
    if not saved or not saved.get("omniroute_key_id"):
        await omni.close()
        await logger.close()
        return {"error": "instância sem omniroute_key_id"}
    try:
        data = await omni.get_usage(saved["omniroute_key_id"])
        await omni.close()
        await logger.close()
        return data
    except Exception as e:
        await omni.close()
        await logger.close()
        return {"error": str(e)}


@mcp.tool()
async def health_check_orchestrator() -> dict:
    """Verifica saúde do orquestrador + OmniRoute + Docker."""
    omni, docker, _ = _make_clients()
    omni_ok = await omni.ping()
    instances = docker.list_instances()
    running = sum(1 for c in instances if c["status"] == "running")
    result = {
        "orchestrator": "ok",
        "docker_ok": True,
        "omniroute_ok": omni_ok,
        "total_instances": len(instances),
        "running_instances": running,
    }
    await omni.close()
    return result


if __name__ == "__main__":
    import os
    port = int(os.environ.get("MCP_PORT", "8765"))
    print(f"[mcp] iniciando na porta {port}...")
    mcp.run(transport="http", host="0.0.0.0", port=port)
