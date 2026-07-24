"""Gerencia containers Docker do Hermes Agent (1 por tenant)."""
import docker
import secrets
import time
import os
import textwrap
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class HermesInstance:
    id: str
    tenant_id: str
    container_name: str
    volume_name: str
    host_port: int
    api_key: str
    api_url: str
    omniroute_key: str
    plan: str
    model: str
    created_at: str = field(default_factory=lambda: str(int(time.time())))


class DockerManager:
    """Wrapper sobre docker SDK. Cria/gerencia containers Hermes."""

    def __init__(self, image: str, tenant_domain_base: str = "papi.api.br",
                 tenant_domain_prefix: str = "agent"):
        self.image = image
        self.domain_base = tenant_domain_base
        self.domain_prefix = tenant_domain_prefix
        self._client = None
        self._docker_available = None

    @property
    def client(self):
        """Lazy init — conecta ao Docker só quando precisa."""
        if self._client is None:
            try:
                self._client = docker.from_env()
                self._docker_available = True
            except docker.errors.DockerException:
                self._client = None
                self._docker_available = False
                print("[docker_mgr] Docker não disponível — usando modo degraded")
        return self._client

    def _scan_used_ports(self) -> set[int]:
        used = set()
        if not self.client:
            return used
        try:
            for c in self.client.containers.list(all=True):
                for p in (c.ports or {}).keys():
                    try:
                        port = int(p.split("/")[0])
                        used.add(port)
                    except (ValueError, AttributeError):
                        pass
        except Exception:
            pass
        return used

    def _next_port(self, start: int = 8642) -> int:
        used = self._scan_used_ports()
        port = start
        while port in used:
            port += 1
        return port

    def _build_api_url(self, tenant_id: str) -> str:
        short = tenant_id[:8].lower()
        return f"https://{self.domain_prefix}-{short}.{self.domain_base}"

    def list_instances(self) -> list[dict]:
        """Lista todos os containers gerenciados."""
        if not self.client:
            return []
        out = []
        try:
            for c in self.client.containers.list(all=True, filters={"label": "managed_by=papi-orchestrator"}):
                labels = c.labels or {}
                out.append({
                    "container_name": c.name,
                    "tenant_id": labels.get("tenant_id"),
                    "plan": labels.get("plan"),
                    "status": c.status,
                    "created_at": c.attrs.get("Created", ""),
                    "port": next(iter((c.ports or {}).keys()), "").split("/")[0] if c.ports else None,
                })
        except Exception:
            pass
        return out

    def get(self, container_name: str) -> Optional[HermesInstance]:
        if not self.client:
            return None
        try:
            c = self.client.containers.get(container_name)
        except docker.errors.NotFound:
            return None
        labels = c.labels or {}
        env = {e.split("=", 1)[0]: e.split("=", 1)[1] for e in (c.attrs.get("Config", {}).get("Env") or []) if "=" in e}
        ports = c.ports or {}
        port = int(next(iter(ports)).split("/")[0]) if ports else 0
        return HermesInstance(
            id=container_name,
            tenant_id=labels.get("tenant_id", ""),
            container_name=container_name,
            volume_name=f"hermes-data-{labels.get('tenant_id', '')}",
            host_port=port,
            api_key=env.get("API_SERVER_KEY", ""),
            api_url=self._build_api_url(labels.get("tenant_id", "")),
            omniroute_key=env.get("OPENROUTER_API_KEY", ""),
            plan=labels.get("plan", "free"),
            model=labels.get("model", "hermes-papi"),
        )

    def provision(
        self,
        tenant_id: str,
        plan: str,
        omniroute_key: str,
        plan_policy,
        model: str = "hermes-papi",
        allowed_origins: list[str] | None = None,
    ) -> HermesInstance:
        """Sobe um container Hermes para o tenant."""
        if not self.client:
            raise RuntimeError(
                "Docker não disponível em dev local. "
                "Para testar provisionamento, suba com Docker Desktop ativo."
            )
        instance_id = f"hermes-{tenant_id[:8]}-{secrets.token_hex(3)}"
        container_name = f"{instance_id}"
        volume_name = f"hermes-data-{tenant_id}"
        api_key = secrets.token_urlsafe(32)
        port = self._next_port()
        api_url = self._build_api_url(tenant_id)

        # garante que volume existe
        try:
            self.client.volumes.get(volume_name)
        except docker.errors.NotFound:
            self.client.volumes.create(name=volume_name, labels={"managed_by": "papi-orchestrator"})

        origins = ",".join(allowed_origins or ["https://papi.api.br"])
        omniroute_base = os.environ.get("OMNIROUTE_BASE_URL", "https://ai.ramelseg.com.br").rstrip("/") + "/v1"

        container = self.client.containers.run(
            image=self.image,
            name=container_name,
            detach=True,
            command=["gateway", "run"],
            restart_policy={"Name": "unless-stopped"},
            ports={
                f"{port}/tcp": port,          # API Port
                "9119/tcp": port + 1000       # Dashboard Port map (ex: 8642 + 1000 = 9642)
            },
            volumes={volume_name: {"bind": "/opt/data", "mode": "rw"}},
            environment={
                "API_SERVER_ENABLED": "true",
                "API_SERVER_KEY": api_key,
                "API_SERVER_HOST": "0.0.0.0",
                "API_SERVER_PORT": "8642",
                "API_SERVER_CORS_ORIGINS": origins,
                "HERMES_DASHBOARD": "1",
                "HERMES_MODEL": model,
                "OPENROUTER_API_KEY": omniroute_key,
                "HERMES_HOME": "/opt/data",
            },
            mem_limit=plan_policy.memory,
            nano_cpus=int(plan_policy.cpus * 1e9),
            cap_add=["CHOWN", "SETGID", "SETUID", "NET_BIND_SERVICE"],
            tmpfs={"/tmp": "size=512m,uid=1000"},
            security_opt=["no-new-privileges"],
            labels={
                "tenant_id": tenant_id,
                "plan": plan,
                "model": model,
                "managed_by": "papi-orchestrator",
            },
        )

        # espera o container estar rodando e healthy (Hermes gera o config.yaml default no boot)
        self._wait_healthy(container, timeout=60)

        # Configura o modelo custom via CLI NATIVA do Hermes (sem editar YAML na mão)
        # Aponta para o OmniRoute (endpoint openai-compatible) com o modelo hermes-papi
        # + configura basic_auth no dashboard (Hermes recusa bind 0.0.0.0 sem auth)
        self._apply_model_config(
            container, model, omniroute_base, omniroute_key,
            dashboard_user="admin",
            dashboard_password=api_key,
        )

        # reinicia pra o gateway subir já com o provider custom ativo
        try:
            container.restart(timeout=30)
            self._wait_healthy(container, timeout=60)
        except Exception as ex:
            print(f"[docker_mgr] falha ao reiniciar após config: {ex}")

        return HermesInstance(
            id=instance_id,
            tenant_id=tenant_id,
            container_name=container_name,
            volume_name=volume_name,
            host_port=port,
            api_key=api_key,
            api_url=api_url,
            omniroute_key=omniroute_key,
            plan=plan,
            model=model,
        )

    def _apply_model_config(
        self,
        container,
        model: str,
        base_url: str,
        api_key: str,
        dashboard_user: str = "admin",
        dashboard_password: Optional[str] = None,
    ) -> None:
        """Usa `hermes config set` (CLI nativa) pra:
        1) Apontar o modelo custom no OmniRoute (model.default é a chave ativa,
           não model.model — Hermes lê `default` quando provider=custom).
        2) Configurar basic_auth no dashboard (obrigatório pra Hermes bindar
           dashboard em 0.0.0.0, ele recusa expor sem auth).
        """
        cmds = [
            ["hermes", "config", "set", "model.provider", "custom"],
            ["hermes", "config", "set", "model.default", model],
            ["hermes", "config", "set", "model.base_url", base_url],
            ["hermes", "config", "set", "model.api_key", api_key],
        ]
        if dashboard_password:
            # Hermes basic_auth aceita password em texto (hash gerado pela CLI);
            # se disponível `hermes dashboard set-password`, seria melhor. Por
            # ora, gravamos direto — user acessa o dashboard com essas creds.
            cmds.extend([
                ["hermes", "config", "set", "dashboard.basic_auth.username", dashboard_user],
                ["hermes", "config", "set", "dashboard.basic_auth.password", dashboard_password],
            ])
        for cmd in cmds:
            try:
                res = container.exec_run(cmd)
                if res.exit_code != 0:
                    print(f"[docker_mgr] config set falhou ({' '.join(cmd[:4])}): {res.output[:200]}")
            except Exception as ex:
                print(f"[docker_mgr] erro no config set {cmd}: {ex}")

    def _wait_healthy(self, container, timeout: int = 60) -> bool:
        """Espera o container responder /health."""
        start = time.time()
        while time.time() - start < timeout:
            container.reload()
            if container.status != "running":
                time.sleep(1)
                continue
            try:
                result = container.exec_run(
                    "curl -s -o /dev/null -w '%{http_code}' http://localhost:8642/health"
                )
                if result.exit_code == 0 and b"200" in result.output:
                    return True
            except Exception:
                pass
            time.sleep(2)
        return False

    def suspend(self, container_name: str) -> bool:
        try:
            c = self.client.containers.get(container_name)
            c.stop(timeout=10)
            return True
        except docker.errors.NotFound:
            return False

    def resume(self, container_name: str) -> bool:
        try:
            c = self.client.containers.get(container_name)
            c.start()
            return self._wait_healthy(c, timeout=60)
        except docker.errors.NotFound:
            return False

    def destroy(self, container_name: str, volume_name: Optional[str] = None) -> bool:
        try:
            c = self.client.containers.get(container_name)
            c.remove(force=True)
        except docker.errors.NotFound:
            pass
        if volume_name:
            try:
                v = self.client.volumes.get(volume_name)
                v.remove(force=True)
            except docker.errors.NotFound:
                pass
        return True

    def health_check(self, container_name: str) -> bool:
        try:
            c = self.client.containers.get(container_name)
            if c.status != "running":
                return False
            result = c.exec_run("curl -s http://localhost:8642/health")
            return b'"status":"ok"' in result.output or b'{"status":"ok"}' in result.output
        except Exception:
            return False
