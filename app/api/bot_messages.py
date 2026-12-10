"""Contrato HTTP de mensagens por bot (OpenMausBot Bot API).

Expõe:
- POST /hooks/api/bots/{bot_id}/messages
- GET  /hooks/api/bots/{bot_id}/messages?thread=<id>
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/hooks/api/bots", tags=["bot-api"])

MAX_BODY_BYTES = 256 * 1024  # 256 KB
MAX_MESSAGE_CHARS = 20_000
DEFAULT_WAIT_SECONDS = 50.0
MAX_WAIT_SECONDS = 300.0


@dataclass
class ThreadState:
    thread_id: str
    bot_id: str
    status: str = "idle"  # "idle" | "working"
    last_reply: str = ""
    messages: list[dict[str, str]] = field(default_factory=list)


@dataclass
class IdempotencyEntry:
    request_hash: str
    status: str = "in_flight"  # "in_flight" | "done"
    status_code: int = 200
    body: dict[str, Any] = field(default_factory=dict)


# Stores em memória isolados por (bot_id, ...)
_threads: dict[tuple[str, str], ThreadState] = {}
_idempotency: dict[tuple[str, str], IdempotencyEntry] = {}


def reset_bot_message_stores() -> None:
    """Limpa stores em memória (uso em testes)."""
    _threads.clear()
    _idempotency.clear()


def _extract_bearer(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing or malformed bearer token")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(401, "missing or malformed bearer token")
    return token


async def _authorize_bot(request: Request, bot_id: str, authorization: Optional[str]):
    """Valida Bearer token contra a api_key da instância e garante que o bot está ativo."""
    token = _extract_bearer(authorization)

    docker = request.app.state.docker
    logger = request.app.state.logger

    inst = docker.get(bot_id)
    if not inst:
        raise HTTPException(403, "bot not found or API disabled")

    if not inst.api_key:
        raise HTTPException(403, "bot API key not configured")

    if not hmac.compare_digest(token, inst.api_key):
        raise HTTPException(401, "invalid bot api key")

    containers = docker.list_instances()
    container = next((c for c in containers if c.get("container_name") == bot_id), None)
    if container and container.get("status") != "running":
        raise HTTPException(403, "bot is suspended or API disabled")

    saved = await logger.get_instance(bot_id)
    if saved and saved.get("status") in ("suspended", "deleted"):
        raise HTTPException(403, "bot is suspended or API disabled")

    return inst


def _upstream_base_url(inst: Any) -> str:
    host = os.environ.get("HERMES_UPSTREAM_HOST", "127.0.0.1").strip() or "127.0.0.1"
    if getattr(inst, "host_port", 0) and inst.host_port > 0:
        return f"http://{host}:{inst.host_port}"
    api_url = getattr(inst, "api_url", "") or ""
    if api_url:
        return api_url.rstrip("/")
    raise HTTPException(502, "bot upstream address not available")


async def _read_and_validate_body(request: Request) -> tuple[str, Optional[str], float]:
    content_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(415, "Content-Type must be application/json")

    raw_body = await request.body()
    if len(raw_body) > MAX_BODY_BYTES:
        raise HTTPException(413, "request body exceeds 256 KB limit")

    try:
        payload = json.loads(raw_body)
    except (ValueError, TypeError):
        raise HTTPException(400, "invalid JSON body")

    if not isinstance(payload, dict):
        raise HTTPException(400, "JSON body must be an object")

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise HTTPException(400, "field 'message' is required and must be a non-empty string")
    if len(message) > MAX_MESSAGE_CHARS:
        raise HTTPException(400, f"field 'message' exceeds {MAX_MESSAGE_CHARS} characters")

    thread = payload.get("thread")
    if thread is not None:
        if not isinstance(thread, str) or not thread.strip():
            raise HTTPException(400, "field 'thread' must be a non-empty string")
        thread = thread.strip()

    wait_raw = payload.get("wait", DEFAULT_WAIT_SECONDS)
    if isinstance(wait_raw, bool) or not isinstance(wait_raw, (int, float)):
        raise HTTPException(400, "field 'wait' must be a number")
    wait = float(wait_raw)
    if wait <= 0 or wait > MAX_WAIT_SECONDS:
        raise HTTPException(400, f"field 'wait' must be between 1 and {int(MAX_WAIT_SECONDS)} seconds")

    return message, thread, wait


def _compute_request_hash(bot_id: str, message: str, thread: Optional[str]) -> str:
    canonical = json.dumps(
        {"bot_id": bot_id, "message": message, "thread": thread},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _proxy_to_hermes(
    request: Request,
    inst: Any,
    messages: list[dict[str, str]],
    wait: float,
) -> str:
    base_url = _upstream_base_url(inst)
    headers = {
        "Authorization": f"Bearer {inst.api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": getattr(inst, "model", None) or "hermes-papi",
        "messages": messages,
    }

    custom_client: Optional[httpx.AsyncClient] = getattr(request.app.state, "bot_http_client", None)
    if custom_client is not None:
        res = await custom_client.post(f"{base_url}/v1/chat/completions", json=body, headers=headers, timeout=wait)
    else:
        async with httpx.AsyncClient(timeout=wait) as client:
            res = await client.post(f"{base_url}/v1/chat/completions", json=body, headers=headers)

    if res.status_code >= 400:
        raise HTTPException(502, f"bot upstream returned {res.status_code}")

    data = res.json()
    reply: Optional[str] = None
    choices = data.get("choices") if isinstance(data, dict) else None
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message") if isinstance(choices[0], dict) else None
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            reply = msg["content"]
    if reply is None and isinstance(data, dict) and isinstance(data.get("reply"), str):
        reply = data["reply"]

    if reply is None:
        raise HTTPException(502, "bot upstream returned invalid reply payload")
    return reply


@router.post("/{bot_id}/messages")
async def post_bot_message(
    bot_id: str,
    request: Request,
    authorization: Optional[str] = Header(None),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    """Envia mensagem para o bot do tenant com suporte a thread, idempotência e erros do contrato."""
    inst = await _authorize_bot(request, bot_id, authorization)
    message, req_thread_id, wait = await _read_and_validate_body(request)

    idem_key: Optional[str] = None
    if idempotency_key is not None:
        idem_key = idempotency_key.strip()
        if not idem_key:
            raise HTTPException(400, "Idempotency-Key header cannot be empty")

    req_hash = _compute_request_hash(bot_id, message, req_thread_id)
    idem_map_key = (bot_id, idem_key) if idem_key else None

    if idem_map_key is not None:
        existing = _idempotency.get(idem_map_key)
        if existing:
            if existing.status == "in_flight":
                raise HTTPException(409, "request with this Idempotency-Key is already in progress")
            if existing.request_hash != req_hash:
                raise HTTPException(409, "Idempotency-Key already used with a different payload")
            return JSONResponse(status_code=existing.status_code, content=existing.body)

    if req_thread_id is not None:
        thread_state = _threads.get((bot_id, req_thread_id))
        if not thread_state:
            raise HTTPException(404, "thread not found")
        if thread_state.status == "working":
            raise HTTPException(409, "thread is still working")
    else:
        new_thread_id = f"thr_{secrets.token_hex(8)}"
        thread_state = ThreadState(thread_id=new_thread_id, bot_id=bot_id)
        _threads[(bot_id, new_thread_id)] = thread_state

    if idem_map_key is not None:
        _idempotency[idem_map_key] = IdempotencyEntry(request_hash=req_hash, status="in_flight")

    thread_state.status = "working"
    outbound_messages = [*thread_state.messages, {"role": "user", "content": message}]

    try:
        reply = await _proxy_to_hermes(request, inst, outbound_messages, wait)
    except httpx.TimeoutException:
        body = {"thread": thread_state.thread_id, "status": "working"}
        if idem_map_key is not None:
            _idempotency[idem_map_key] = IdempotencyEntry(
                request_hash=req_hash,
                status="done",
                status_code=202,
                body=body,
            )
        return JSONResponse(status_code=202, content=body)
    except HTTPException:
        thread_state.status = "idle"
        if idem_map_key is not None:
            _idempotency.pop(idem_map_key, None)
        raise
    except httpx.HTTPError:
        thread_state.status = "idle"
        if idem_map_key is not None:
            _idempotency.pop(idem_map_key, None)
        raise HTTPException(502, "bot upstream could not answer")

    thread_state.messages.append({"role": "user", "content": message})
    thread_state.messages.append({"role": "assistant", "content": reply})
    thread_state.last_reply = reply
    thread_state.status = "idle"

    body = {"reply": reply, "thread": thread_state.thread_id}
    if idem_map_key is not None:
        _idempotency[idem_map_key] = IdempotencyEntry(
            request_hash=req_hash,
            status="done",
            status_code=200,
            body=body,
        )
    return JSONResponse(status_code=200, content=body)


@router.get("/{bot_id}/messages")
async def get_bot_messages(
    bot_id: str,
    request: Request,
    thread: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
):
    """Consulta o estado e a resposta de uma conversa (thread) do bot."""
    await _authorize_bot(request, bot_id, authorization)

    if not thread or not thread.strip():
        raise HTTPException(400, "query parameter 'thread' is required")

    thread_state = _threads.get((bot_id, thread.strip()))
    if not thread_state:
        raise HTTPException(404, "thread not found")

    if thread_state.status == "working":
        return JSONResponse(
            status_code=202,
            content={"thread": thread_state.thread_id, "status": "working"},
        )

    return JSONResponse(
        status_code=200,
        content={
            "reply": thread_state.last_reply,
            "thread": thread_state.thread_id,
            "messages": thread_state.messages,
        },
    )
