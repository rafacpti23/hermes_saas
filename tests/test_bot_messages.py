"""Testes unitários do contrato HTTP de mensagens por bot (/hooks/api/bots/{bot_id}/messages)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.bot_messages import MAX_BODY_BYTES, MAX_MESSAGE_CHARS, reset_bot_message_stores
from app.core.supabase_log import NoopLogger


@dataclass
class FakeInstance:
    id: str
    tenant_id: str
    container_name: str
    host_port: int
    api_key: str
    api_url: str
    model: str = "hermes-papi"


class FakeDockerManager:
    def __init__(self, instances: dict[str, tuple[FakeInstance, str]]):
        # mapping bot_id -> (FakeInstance, container_status)
        self._instances = instances

    def get(self, container_name: str) -> Optional[FakeInstance]:
        item = self._instances.get(container_name)
        return item[0] if item else None

    def list_instances(self) -> list[dict]:
        return [
            {
                "container_name": inst.container_name,
                "tenant_id": inst.tenant_id,
                "status": status,
            }
            for inst, status in self._instances.values()
        ]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("OMNIROUTE_BASE_URL", "https://omniroute.example.test")
    monkeypatch.setenv("OMNIROUTE_MANAGE_KEY", "test-manage-key-placeholder")
    monkeypatch.setenv("ORCHESTRATOR_MASTER_KEY", "test-master-key-placeholder")

    reset_bot_message_stores()

    from app.main import app

    call_count = {"n": 0}
    upstream_behavior = {"mode": "ok", "reply": "Olá do Hermes!"}

    async def handler(request: httpx.Request) -> httpx.Response:
        call_count["n"] += 1
        mode = upstream_behavior["mode"]
        if mode == "timeout":
            raise httpx.ReadTimeout("upstream timeout", request=request)
        if mode == "error":
            return httpx.Response(500, json={"error": "boom"})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": upstream_behavior["reply"]}}]},
        )

    transport = httpx.MockTransport(handler)
    mock_http = httpx.AsyncClient(transport=transport)

    active_inst = FakeInstance(
        id="hermes-tenant1-abc123",
        tenant_id="tenant-1",
        container_name="hermes-tenant1-abc123",
        host_port=18642,
        api_key="bot-key-active-placeholder",
        api_url="https://agent-tenant1.papi.api.br",
    )
    suspended_inst = FakeInstance(
        id="hermes-tenant2-def456",
        tenant_id="tenant-2",
        container_name="hermes-tenant2-def456",
        host_port=18643,
        api_key="bot-key-suspended-placeholder",
        api_url="https://agent-tenant2.papi.api.br",
    )

    with TestClient(app) as tc:
        app.state.docker = FakeDockerManager(
            {
                active_inst.id: (active_inst, "running"),
                suspended_inst.id: (suspended_inst, "exited"),
            }
        )
        app.state.logger = NoopLogger()
        app.state.bot_http_client = mock_http
        tc.call_count = call_count  # type: ignore[attr-defined]
        tc.upstream_behavior = upstream_behavior  # type: ignore[attr-defined]
        tc.active_bot = active_inst  # type: ignore[attr-defined]
        tc.suspended_bot = suspended_inst  # type: ignore[attr-defined]
        yield tc


def test_post_and_get_thread_roundtrip(client):
    bot = client.active_bot
    headers = {"Authorization": f"Bearer {bot.api_key}"}

    r1 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "Oi, tudo bem?"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["reply"] == "Olá do Hermes!"
    assert d1["thread"].startswith("thr_")

    # Continua na mesma thread
    client.upstream_behavior["reply"] = "Segunda resposta!"
    r2 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "Qual seu nome?", "thread": d1["thread"]},
    )
    assert r2.status_code == 200
    assert r2.json() == {"reply": "Segunda resposta!", "thread": d1["thread"]}

    # GET da conversa
    rg = client.get(
        f"/hooks/api/bots/{bot.id}/messages",
        params={"thread": d1["thread"]},
        headers=headers,
    )
    assert rg.status_code == 200
    dg = rg.json()
    assert dg["thread"] == d1["thread"]
    assert dg["reply"] == "Segunda resposta!"
    assert len(dg["messages"]) == 4


def test_idempotency_replay_and_conflict(client):
    bot = client.active_bot
    headers = {
        "Authorization": f"Bearer {bot.api_key}",
        "Idempotency-Key": "idem-001",
    }

    r1 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "Primeira chamada"},
    )
    assert r1.status_code == 200
    assert client.call_count["n"] == 1

    # Replay idêntico não chama upstream de novo
    r2 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "Primeira chamada"},
    )
    assert r2.status_code == 200
    assert r2.json() == r1.json()
    assert client.call_count["n"] == 1

    # Mesma Idempotency-Key com payload diferente -> 409
    r3 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "Payload diferente"},
    )
    assert r3.status_code == 409


def test_auth_and_bot_status_errors(client):
    bot = client.active_bot
    suspended = client.suspended_bot

    # 401 sem header
    r_no_auth = client.post(f"/hooks/api/bots/{bot.id}/messages", json={"message": "oi"})
    assert r_no_auth.status_code == 401

    # 401 chave errada
    r_bad_key = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers={"Authorization": "Bearer wrong-key"},
        json={"message": "oi"},
    )
    assert r_bad_key.status_code == 401

    # 403 bot inexistente
    r_missing_bot = client.post(
        "/hooks/api/bots/hermes-inexistente/messages",
        headers={"Authorization": f"Bearer {bot.api_key}"},
        json={"message": "oi"},
    )
    assert r_missing_bot.status_code == 403

    # 403 bot suspenso
    r_suspended = client.post(
        f"/hooks/api/bots/{suspended.id}/messages",
        headers={"Authorization": f"Bearer {suspended.api_key}"},
        json={"message": "oi"},
    )
    assert r_suspended.status_code == 403


def test_validation_400_404_409_413_415_202_502(client):
    bot = client.active_bot
    headers = {"Authorization": f"Bearer {bot.api_key}"}

    # 415 Content-Type não JSON
    r_415 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers={**headers, "Content-Type": "text/plain"},
        content="hello",
    )
    assert r_415.status_code == 415

    # 413 corpo > 256 KB
    oversized = '{"message": "' + ("a" * (MAX_BODY_BYTES + 100)) + '"}'
    r_413 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers={**headers, "Content-Type": "application/json"},
        content=oversized,
    )
    assert r_413.status_code == 413

    # 400 JSON inválido / mensagem vazia / mensagem > 20k chars
    assert client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers={**headers, "Content-Type": "application/json"},
        content="{bad json",
    ).status_code == 400
    assert client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "   "},
    ).status_code == 400
    assert client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "x" * (MAX_MESSAGE_CHARS + 1)},
    ).status_code == 400

    # 404 thread inexistente no POST e no GET
    assert client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "oi", "thread": "thr_nao_existe"},
    ).status_code == 404
    assert client.get(
        f"/hooks/api/bots/{bot.id}/messages",
        params={"thread": "thr_nao_existe"},
        headers=headers,
    ).status_code == 404
    assert client.get(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
    ).status_code == 400

    # 202 timeout -> thread fica working -> 409 em nova chamada na mesma thread
    client.upstream_behavior["mode"] = "timeout"
    r_202 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "demora"},
    )
    assert r_202.status_code == 202
    tid = r_202.json()["thread"]
    assert r_202.json()["status"] == "working"

    r_get_working = client.get(
        f"/hooks/api/bots/{bot.id}/messages",
        params={"thread": tid},
        headers=headers,
    )
    assert r_get_working.status_code == 202

    r_409 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "outra", "thread": tid},
    )
    assert r_409.status_code == 409

    # 502 erro no upstream
    client.upstream_behavior["mode"] = "error"
    r_502 = client.post(
        f"/hooks/api/bots/{bot.id}/messages",
        headers=headers,
        json={"message": "falha"},
    )
    assert r_502.status_code == 502
