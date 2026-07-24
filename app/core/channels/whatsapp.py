"""WhatsApp channel — usa a Papi API (já provê conexão WhatsApp).
    
Fluxo:
1. Cliente pede pra conectar WhatsApp
2. Orquestrador chama Papi API → cria sessão, recebe QR
3. Devolve QR pro dashboard mostrar
4. Cliente escaneia do celular
5. Webhook da Papi API notifica orquestrador (status: connected)
6. Hermes container é configurado pra usar essa sessão via adapter
"""
import os
import httpx
from app.core.docker_mgr import HermesInstance


PAPI_API_URL = os.environ.get("PAPI_API_URL", "https://papi.api.br")
PAPI_API_KEY = os.environ.get("PAPI_API_KEY", "")


async def connect_whatsapp(inst: HermesInstance, credentials: dict) -> dict:
    """Inicia conexão WhatsApp. Retorna session_id + QR.
    
    credentials esperado:
      - session_name (opcional, default: tenant-{tenant_id})
    """
    session_name = credentials.get("session_name", f"tenant-{inst.tenant_id[:8]}")
    
    async with httpx.AsyncClient(timeout=20) as c:
        # 1. cria sessão na Papi
        r = await c.post(
            f"{PAPI_API_URL}/api/v1/whatsapp/sessions",
            headers={"Authorization": f"Bearer {PAPI_API_KEY}"},
            json={"name": session_name, "webhook": f"https://{inst.api_url.replace('https://', '')}/webhooks/whatsapp"},
        )
        if r.status_code not in (200, 201):
            return {"status": "error", "metadata": {"error": f"Papi: {r.text}"}}
        session = r.json()

        # 2. pega QR
        r = await c.get(
            f"{PAPI_API_URL}/api/v1/whatsapp/sessions/{session['id']}/qr",
            headers={"Authorization": f"Bearer {PAPI_API_KEY}"},
        )
        if r.status_code != 200:
            return {"status": "error", "metadata": {"error": "falha ao obter QR"}}
        qr_data = r.json()

    # 3. configura Hermes pra usar Papi como provider WhatsApp
    _set_env(inst, "WHATSAPP_PROVIDER", "papi")
    _set_env(inst, "WHATSAPP_SESSION_NAME", session_name)
    _set_env(inst, "PAPI_API_URL", PAPI_API_URL)
    _set_env(inst, "PAPI_API_KEY", PAPI_API_KEY)

    return {
        "status": "awaiting_scan",
        "metadata": {
            "session_id": session["id"],
            "session_name": session_name,
            "qr": qr_data.get("qr"),
            "qr_image_url": qr_data.get("qr_image_url"),
        },
    }


async def get_whatsapp_qr(inst: HermesInstance) -> str:
    """Retorna QR atual pra user escanear."""
    async with httpx.AsyncClient(timeout=10) as c:
        # pega o session_id do metadata salvo
        # no MVP: lê do env do container
        cli = __import__("docker").from_env()
        cont = cli.containers.get(inst.container_name)
        result = cont.exec_run("sh -c 'grep WHATSAPP_SESSION_NAME /opt/data/.env'")
        if result.exit_code != 0:
            return ""
        session_name = result.output.decode().strip().split("=", 1)[1]

        r = await c.get(
            f"{PAPI_API_URL}/api/v1/whatsapp/sessions/{session_name}/qr",
            headers={"Authorization": f"Bearer {PAPI_API_KEY}"},
        )
        return r.json().get("qr", "") if r.status_code == 200 else ""


async def disconnect_whatsapp(inst: HermesInstance) -> None:
    async with httpx.AsyncClient(timeout=10) as c:
        cli = __import__("docker").from_env()
        cont = cli.containers.get(inst.container_name)
        result = cont.exec_run("sh -c 'grep WHATSAPP_SESSION_NAME /opt/data/.env'")
        if result.exit_code != 0:
            return
        session_name = result.output.decode().strip().split("=", 1)[1]
        await c.delete(
            f"{PAPI_API_URL}/api/v1/whatsapp/sessions/{session_name}",
            headers={"Authorization": f"Bearer {PAPI_API_KEY}"},
        )
    _unset_env(inst, "WHATSAPP_PROVIDER")
    _unset_env(inst, "WHATSAPP_SESSION_NAME")
    _unset_env(inst, "PAPI_API_URL")
    _unset_env(inst, "PAPI_API_KEY")


def _set_env(inst: HermesInstance, key: str, value: str) -> None:
    cli = __import__("docker").from_env()
    c = cli.containers.get(inst.container_name)
    c.exec_run(f"sh -c 'grep -v \"^{key}=\" /opt/data/.env > /tmp/.env && mv /tmp/.env /opt/data/.env'")
    c.exec_run(f"sh -c 'echo \"{key}={value}\" >> /opt/data/.env'")
    c.exec_run("chmod 600 /opt/data/.env")


def _unset_env(inst: HermesInstance, key: str) -> None:
    cli = __import__("docker").from_env()
    c = cli.containers.get(inst.container_name)
    c.exec_run(f"sh -c 'sed -i \"/^{key}=/d\" /opt/data/.env'")
    c.restart(timeout=30)
