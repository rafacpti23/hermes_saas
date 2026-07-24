"""Logger de eventos no Supabase do Papi. Nunca bloqueia o flow principal."""
import httpx
from datetime import datetime, timezone
from typing import Optional

# Storage in-memory pra dev local (sem Supabase)
_instance_store: dict[str, dict] = {}


class NoopLogger:
    """Substituto quando Supabase não está configurado (dev local).
    
    Usa storage in-memory para instâncias, pra que o usage e outros
    endpoints que dependem de ler dados salvos funcionem em dev.
    """

    async def close(self): pass
    async def event(self, *a, **k): pass

    async def save_instance(self, instance: dict) -> None:
        iid = instance.get("instance_id")
        if iid:
            _instance_store[iid] = dict(instance)

    async def save_channel(self, instance_id: str, channel: str, status: str,
                           metadata: dict | None = None) -> None:
        pass

    async def get_instance(self, instance_id: str) -> Optional[dict]:
        return _instance_store.get(instance_id)


class SupabaseLogger:
    def __init__(self, url: str, service_key: str):
        self.url = url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=f"{self.url}/rest/v1",
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
            timeout=10.0,
        )

    async def close(self):
        await self._client.aclose()

    async def event(self, event_type: str, payload: dict, tenant_id: Optional[str] = None) -> None:
        """Insere em hermes_audit_log. Falha silenciosa."""
        try:
            await self._client.post(
                "/hermes_audit_log",
                json={
                    "event_type": event_type,
                    "tenant_id": tenant_id,
                    "payload": payload,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception as e:
            print(f"[supabase_log] event '{event_type}' falhou: {e}")

    async def save_instance(self, instance: dict) -> None:
        """Upsert em hermes_instances. Falha silenciosa."""
        try:
            await self._client.post(
                "/hermes_instances?on_conflict=instance_id",
                json=instance,
                headers={**self._client.headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            )
        except Exception as e:
            print(f"[supabase_log] save_instance falhou: {e}")

    async def save_channel(self, instance_id: str, channel: str, status: str,
                           metadata: dict | None = None) -> None:
        try:
            await self._client.post(
                "/hermes_channels?on_conflict=instance_id,channel",
                json={
                    "instance_id": instance_id,
                    "channel": channel,
                    "status": status,
                    "metadata": metadata or {},
                    "connected_at": datetime.now(timezone.utc).isoformat() if status == "connected" else None,
                },
                headers={**self._client.headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            )
        except Exception as e:
            print(f"[supabase_log] save_channel falhou: {e}")

    async def get_instance(self, instance_id: str) -> Optional[dict]:
        try:
            r = await self._client.get(
                "/hermes_instances",
                params={"instance_id": f"eq.{instance_id}", "limit": "1"},
            )
            data = r.json()
            return data[0] if data else None
        except Exception:
            return None
