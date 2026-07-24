"""Testes de provisionamento. Requer Docker rodando e OmniRoute acessível."""
import os
import pytest
from app.core.docker_mgr import DockerManager
from app.core.omniroute import OmniRouteClient
from app.core.plans import get_plan


# Estes testes precisam de .env configurado + Docker + OmniRoute
# Pula automaticamente se faltar variáveis
pytestmark = pytest.mark.skipif(
    not os.environ.get("OMNIROUTE_BASE_URL"),
    reason="precisa de OMNIROUTE_BASE_URL no .env pra rodar",
)


@pytest.mark.asyncio
async def test_health():
    """Smoke test do health check."""
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        r = client.get("/health", headers={"Authorization": f"Bearer {os.environ['ORCHESTRATOR_MASTER_KEY']}"})
        assert r.status_code == 200
        data = r.json()
        assert data["orchestrator"] == "papi-hermes-orchestrator"


@pytest.mark.asyncio
async def test_omniroute_create_and_delete():
    """Cria uma key de teste no OmniRoute e deleta."""
    async with OmniRouteClient(
        base_url=os.environ["OMNIROUTE_BASE_URL"],
        manage_key=os.environ["OMNIROUTE_MANAGE_KEY"],
    ) as omni:
        key = await omni.create_subkey("test-tenant", "free")
        assert key.id
        assert key.raw_key.startswith("sk-")
        await omni.delete_key(key.id)


@pytest.mark.asyncio
async def test_plans():
    """Valida que todos os planos têm campos obrigatórios."""
    for plan_name in ("free", "pro", "business"):
        p = get_plan(plan_name)
        assert p.rate_limit_rpm > 0
        assert p.daily_budget_usd > 0
        assert p.memory
        assert p.cpus > 0


def test_docker_manager_init():
    """Só inicializa o manager e lista containers."""
    dm = DockerManager(image="alpine:latest")
    instances = dm.list_instances()
    assert isinstance(instances, list)
