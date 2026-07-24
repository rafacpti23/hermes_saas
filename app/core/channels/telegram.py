"""Telegram channel — escreve token no .env do container e reinicia."""
import docker
from app.core.docker_mgr import HermesInstance


async def connect_telegram(inst: HermesInstance, bot_token: str) -> dict:
    """Configura bot do Telegram no Hermes. Valida token antes via getMe."""
    import httpx
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"https://api.telegram.org/bot{bot_token}/getMe")
        if r.status_code != 200 or not r.json().get("ok"):
            return {"status": "error", "metadata": {"error": "token inválido"}}
        bot_info = r.json()["result"]

    _set_env(inst, "TELEGRAM_BOT_TOKEN", bot_token)
    return {
        "status": "connected",
        "metadata": {
            "bot_username": bot_info.get("username"),
            "bot_id": bot_info.get("id"),
        },
    }


async def disconnect_telegram(inst: HermesInstance) -> None:
    _unset_env(inst, "TELEGRAM_BOT_TOKEN")


def _set_env(inst: HermesInstance, key: str, value: str) -> None:
    cli = docker.from_env()
    c = cli.containers.get(inst.container_name)
    c.exec_run(f"sh -c 'grep -v \"^{key}=\" /opt/data/.env > /tmp/.env && mv /tmp/.env /opt/data/.env'")
    c.exec_run(f"sh -c 'echo \"{key}={value}\" >> /opt/data/.env'")
    c.exec_run("chmod 600 /opt/data/.env")
    c.restart(timeout=30)


def _unset_env(inst: HermesInstance, key: str) -> None:
    cli = docker.from_env()
    c = cli.containers.get(inst.container_name)
    c.exec_run(f"sh -c 'sed -i \"/^{key}=/d\" /opt/data/.env'")
    c.restart(timeout=30)
