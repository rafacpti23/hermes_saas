"""Cliente HTTP para o OmniRoute (ai.ramelseg.com.br)."""
import httpx
import secrets
from dataclasses import dataclass
from typing import Optional
from app.core.plans import get_plan, PlanPolicy


@dataclass
class OmniRouteKey:
    id: str
    name: str
    raw_key: str  # "sk-or-..." retornado só na criação


class OmniRouteError(Exception):
    pass


class OmniRouteClient:
    def __init__(self, base_url: str, manage_key: str):
        self.base = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base,
            headers={
                "Authorization": f"Bearer {manage_key}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    async def close(self):
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            r = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as e:
            raise OmniRouteError(f"network: {e}") from e
        if r.status_code >= 400:
            raise OmniRouteError(
                f"{method} {path} → {r.status_code}: {r.text[:500]}"
            )
        return r.json() if r.text else {}

    async def ping(self) -> bool:
        """Verifica que o OmniRoute tá acessível e a manage key funciona."""
        try:
            r = await self._client.get("/api/keys")
            return r.status_code == 200
        except Exception:
            return False

    async def create_subkey(self, tenant_id: str, plan: str) -> OmniRouteKey:
        policy = get_plan(plan)
        name = f"papi-{tenant_id[:8]}-{plan}"
        body = {
            "name": name,
            "rateLimits": [{"windowSec": 60, "max": policy.rate_limit_rpm}],
            "dailyUsageLimitUsd": policy.daily_budget_usd,
            "weeklyUsageLimitUsd": policy.weekly_budget_usd,
            "quotaWarnAt": 0.8,
            "quotaLimit": policy.daily_budget_usd * 1.5,
            "quotaWindow": "day",
            "models": policy.allowed_models if policy.allowed_models != ["*"] else []
        }
        data = await self._request("POST", "/api/keys", json=body)
        return OmniRouteKey(
            id=data["id"],
            name=name,
            raw_key=data.get("key") or data.get("rawKey", ""),
        )

    async def update_plan(self, key_id: str, new_plan: str) -> dict:
        policy = get_plan(new_plan)
        return await self._request("PATCH", f"/api/keys/{key_id}", json={
            "rateLimits": [{"windowSec": 60, "max": policy.rate_limit_rpm}],
            "dailyUsageLimitUsd": policy.daily_budget_usd,
            "weeklyUsageLimitUsd": policy.weekly_budget_usd,
            "quotaLimit": policy.daily_budget_usd * 1.5,
        })

    async def get_usage(self, key_id: str) -> dict:
        """Lê uso atual da key (tokens, custo, requests)."""
        try:
            return await self._request("GET", "/api/usage/analytics", params={"keyId": key_id})
        except OmniRouteError:
            # fallback: quota status
            return await self._request("GET", "/api/usage/quota", params={"keyId": key_id})

    async def delete_key(self, key_id: str) -> None:
        await self._request("DELETE", f"/api/keys/{key_id}")

    async def reveal_key(self, key_id: str) -> str:
        """Revela a key crua (cuidado: use só em migrações)."""
        data = await self._request("POST", f"/api/keys/{key_id}/reveal")
        return data.get("key", "")
