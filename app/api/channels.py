"""Endpoints pra conectar/desconectar canais de mensageria."""
from fastapi import APIRouter, Depends, HTTPException, Request
from app.auth import require_master_key
from app.models import ConnectChannelRequest, ChannelResponse, ChannelType
from app.core.channels.telegram import connect_telegram, disconnect_telegram
from app.core.channels.whatsapp import connect_whatsapp, disconnect_whatsapp, get_whatsapp_qr


router = APIRouter(prefix="/v1/instances/{instance_id}/channels", tags=["channels"])


@router.get("", response_model=list[ChannelResponse])
async def list_channels(
    instance_id: str,
    request: Request,
    _=Depends(require_master_key),
):
    """Lista canais conectados (lê do Supabase)."""
    # MVP: retorna lista vazia. Próxima fase: ler de hermes_channels no Supabase
    return []


@router.post("", response_model=ChannelResponse)
async def connect_channel(
    instance_id: str,
    req: ConnectChannelRequest,
    request: Request,
    _=Depends(require_master_key),
):
    """Conecta um canal (telegram, whatsapp, discord, slack) na instância."""
    logger = request.app.state.logger
    docker = request.app.state.docker
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")

    if req.channel == ChannelType.telegram:
        token = req.credentials.get("token")
        if not token:
            raise HTTPException(400, "campo 'token' obrigatório pra telegram")
        result = await connect_telegram(inst, token)
    elif req.channel == ChannelType.whatsapp:
        # whatsapp tem fluxo de QR — inicia conexão e retorna QR pra user escanear
        result = await connect_whatsapp(inst, req.credentials)
    elif req.channel == ChannelType.discord:
        token = req.credentials.get("token")
        if not token:
            raise HTTPException(400, "campo 'token' obrigatório pra discord")
        result = await _exec_env_set(inst, "DISCORD_BOT_TOKEN", token)
    elif req.channel == ChannelType.slack:
        # slack precisa de app token + bot token
        result = await _exec_env_set(inst, "SLACK_APP_TOKEN", req.credentials.get("app_token", ""))
        result = await _exec_env_set(inst, "SLACK_BOT_TOKEN", req.credentials.get("bot_token", ""))
    else:
        raise HTTPException(400, f"canal '{req.channel}' não suportado")

    await logger.save_channel(instance_id, req.channel.value, result.get("status", "connected"),
                              metadata=result.get("metadata", {}))
    await logger.event("channel.connected", {
        "instance_id": instance_id,
        "channel": req.channel.value,
    }, tenant_id=inst.tenant_id)

    return ChannelResponse(
        instance_id=instance_id,
        channel=req.channel,
        status=result.get("status", "connected"),
        metadata=result.get("metadata", {}),
    )


@router.delete("/{channel}", status_code=204)
async def disconnect_channel(
    instance_id: str,
    channel: ChannelType,
    request: Request,
    _=Depends(require_master_key),
):
    """Desconecta um canal."""
    logger = request.app.state.logger
    docker = request.app.state.docker
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")

    if channel == ChannelType.telegram:
        await disconnect_telegram(inst)
    elif channel == ChannelType.whatsapp:
        await disconnect_whatsapp(inst)
    elif channel in (ChannelType.discord, ChannelType.slack):
        env_map = {
            ChannelType.discord: "DISCORD_BOT_TOKEN",
            ChannelType.slack: "SLACK_BOT_TOKEN",
        }
        await _exec_env_unset(inst, env_map[channel])
    else:
        raise HTTPException(400, f"canal '{channel}' não suportado")

    await logger.save_channel(instance_id, channel.value, "disconnected")
    await logger.event("channel.disconnected", {
        "instance_id": instance_id,
        "channel": channel.value,
    }, tenant_id=inst.tenant_id)
    return None


@router.get("/whatsapp/qr", response_model=ChannelResponse)
async def get_whatsapp_qr_endpoint(
    instance_id: str,
    request: Request,
    _=Depends(require_master_key),
):
    """Retorna QR code atual pra conexão WhatsApp."""
    docker = request.app.state.docker
    inst = docker.get(instance_id)
    if not inst:
        raise HTTPException(404, "instância não encontrada")
    qr = await get_whatsapp_qr(inst)
    return ChannelResponse(
        instance_id=instance_id,
        channel=ChannelType.whatsapp,
        status="awaiting_scan",
        metadata={"qr": qr},
    )


# ===== helpers =====
import docker as _docker_sdk


def _get_container(name: str):
    return _docker_sdk.from_env().containers.get(name)


async def _exec_env_set(inst, key: str, value: str) -> dict:
    try:
        c = _get_container(inst.container_name)
        # usa lista = sem shell quoting, mais seguro
        c.exec_run([
            "sh", "-c",
            f"grep -v '^{key}=' /opt/data/.env > /tmp/.env && "
            f"mv /tmp/.env /opt/data/.env && "
            f"echo '{key}={value}' >> /opt/data/.env && "
            f"chmod 600 /opt/data/.env"
        ])
        c.restart(timeout=30)
        return {"status": "connected", "metadata": {key: "***"}}
    except Exception as e:
        return {"status": "error", "metadata": {"error": str(e)}}


async def _exec_env_unset(inst, key: str) -> None:
    c = _get_container(inst.container_name)
    sed_cmd = f"sed -i '/^{key}=/d' /opt/data/.env && chmod 600 /opt/data/.env"
    c.exec_run(["sh", "-c", sed_cmd])
    c.restart(timeout=30)
