"""Testes unitários e de contrato para autenticação P-maus (/auth/login e /auth/me)."""
from __future__ import annotations

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.auth_store import AuthStore
from app.core.rate_limit import LoginRateLimiter
from app.main import app


@pytest.fixture()
def auth_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_auth.db"
    monkeypatch.setenv("AUTH_DB_PATH", str(db_file))
    monkeypatch.setenv("AUTH_JWT_SECRET", "test-secret-only-for-unit-tests-32bytes!")
    monkeypatch.setenv("AUTH_TOKEN_TTL_SECONDS", "3600")
    monkeypatch.setenv("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "60")

    with TestClient(app) as client:
        app.state.auth_store = AuthStore(db_path=str(db_file))
        app.state.rate_limiter = LoginRateLimiter(max_attempts=3, window_seconds=60)
        app.state.auth_store.create_user(
            email="rafa@papi.api.br",
            name="Rafa Martins",
            password="SenhaSegura!2026",
        )
        yield client, app.state.auth_store


def test_password_is_hashed_in_sqlite(auth_client):
    _, store = auth_client
    user = store.get_user_by_email("rafa@papi.api.br")
    assert user is not None
    assert user.password_hash != "SenhaSegura!2026"
    assert user.password_hash.startswith("$2")


def test_login_success_and_me(auth_client):
    client, _ = auth_client
    res = client.post(
        "/auth/login",
        json={"email": "  RAFA@Papi.api.br ", "password": "SenhaSegura!2026"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["email"] == "rafa@papi.api.br"
    assert body["user"]["name"] == "Rafa Martins"
    assert body["user"]["id"]
    token = body["token"]
    assert isinstance(token, str) and len(token) > 20

    claims = jwt.decode(token, "test-secret-only-for-unit-tests-32bytes!", algorithms=["HS256"])
    assert claims["sub"] == body["user"]["id"]
    assert claims["exp"] > claims["iat"]

    me_res = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json() == body["user"]


def test_login_invalid_credentials_returns_401(auth_client):
    client, _ = auth_client
    res = client.post(
        "/auth/login",
        json={"email": "rafa@papi.api.br", "password": "errada"},
    )
    assert res.status_code == 401
    assert "detail" in res.json()


def test_login_rate_limit_returns_429(auth_client):
    client, _ = auth_client
    for _ in range(3):
        r = client.post(
            "/auth/login",
            json={"email": "rafa@papi.api.br", "password": "errada"},
        )
        assert r.status_code == 401

    blocked = client.post(
        "/auth/login",
        json={"email": "rafa@papi.api.br", "password": "SenhaSegura!2026"},
    )
    assert blocked.status_code == 429
    assert "detail" in blocked.json()
    assert "Retry-After" in blocked.headers


def test_me_requires_valid_bearer_token(auth_client):
    client, _ = auth_client
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer invalido"}).status_code == 401


def test_cors_allows_vite_localhost(auth_client):
    client, _ = auth_client
    res = client.options(
        "/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert res.status_code in (200, 204)
    assert res.headers.get("access-control-allow-origin") in ("*", "http://localhost:5173")
