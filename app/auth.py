"""Autenticação simples por master key (Bearer token)."""
import os
from fastapi import Header, HTTPException

MASTER_KEY = os.environ.get("ORCHESTRATOR_MASTER_KEY", "")


async def require_master_key(authorization: str = Header(...)) -> str:
    """Valida Bearer token. Lança 401 se inválido."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing or malformed bearer token")
    token = authorization[7:].strip()
    if not token or token != MASTER_KEY:
        raise HTTPException(401, "invalid master key")
    return token
