"""Emissão e validação de tokens JWT (HS256) com expiração."""
from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException

_EPHEMERAL_SECRET: str | None = None


def get_jwt_secret() -> str:
    """Retorna AUTH_JWT_SECRET do ambiente ou gera segredo efêmero em dev."""
    global _EPHEMERAL_SECRET
    env_secret = os.environ.get("AUTH_JWT_SECRET", "").strip()
    if env_secret:
        return env_secret
    if _EPHEMERAL_SECRET is None:
        _EPHEMERAL_SECRET = secrets.token_urlsafe(32)
        print("[p-maus] AVISO: AUTH_JWT_SECRET não definido; usando segredo efêmero em memória (apenas dev)")
    return _EPHEMERAL_SECRET


def get_token_ttl_seconds() -> int:
    return int(os.environ.get("AUTH_TOKEN_TTL_SECONDS", "3600"))


def create_access_token(user_id: str, email: str, name: str) -> str:
    """Cria JWT assinado com expiração (`exp`)."""
    now = datetime.now(timezone.utc)
    ttl = get_token_ttl_seconds()
    payload = {
        "sub": user_id,
        "email": email,
        "name": name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl)).timestamp()),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict:
    """Valida assinatura e expiração do JWT. Lança 401 se inválido."""
    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="Sessão expirada. Faça login novamente.") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Token de autenticação inválido.") from exc
