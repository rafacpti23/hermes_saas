"""Rotas de autenticação do P-maus (POST /auth/login e GET /auth/me)."""
from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.auth_store import AuthStore, normalize_email
from app.core.jwt_auth import create_access_token, decode_access_token
from app.core.rate_limit import LoginRateLimiter

router = APIRouter(prefix="/auth", tags=["auth"])

AUTH_TIMEOUT_SECONDS = 14.0


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class AuthUserResponse(BaseModel):
    id: str
    email: str
    name: str


class LoginResponse(BaseModel):
    token: str
    user: AuthUserResponse


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _get_store(request: Request) -> AuthStore:
    return request.app.state.auth_store


def _get_limiter(request: Request) -> LoginRateLimiter:
    return request.app.state.rate_limiter


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, request: Request) -> LoginResponse:
    """Autentica usuário por e-mail/senha, aplica rate limit e emite JWT."""
    email = normalize_email(payload.email)
    ip = _client_ip(request)
    limiter = _get_limiter(request)
    store = _get_store(request)

    limiter.check(ip, email)

    try:
        user = await asyncio.wait_for(
            asyncio.to_thread(store.authenticate, email, payload.password),
            timeout=AUTH_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail="Serviço de autenticação demorou para responder. Tente novamente.",
        ) from exc

    if user is None:
        limiter.record_failure(ip, email)
        raise HTTPException(
            status_code=401,
            detail="E-mail ou senha incorretos. Confira os dados e tente de novo.",
        )

    limiter.reset(ip, email)
    token = create_access_token(user_id=user.id, email=user.email, name=user.name)
    return LoginResponse(
        token=token,
        user=AuthUserResponse(id=user.id, email=user.email, name=user.name),
    )


@router.get("/me", response_model=AuthUserResponse)
async def me(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> AuthUserResponse:
    """Valida Bearer JWT e retorna os dados do usuário autenticado."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token de autenticação ausente.")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Token de autenticação ausente.")

    claims = decode_access_token(token)
    user_id = claims.get("sub", "")
    store = _get_store(request)
    user = await asyncio.to_thread(store.get_user_by_id, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Usuário não encontrado para este token.")

    return AuthUserResponse(id=user.id, email=user.email, name=user.name)
