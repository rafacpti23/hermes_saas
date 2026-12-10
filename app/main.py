"""FastAPI app principal com lifespan gerenciando clients singleton."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os
from dotenv import load_dotenv

load_dotenv()  # carrega .env na raiz do projeto

from app.api import instances, channels, webhooks, health, bot_messages
from app.core.omniroute import OmniRouteClient
from app.core.docker_mgr import DockerManager
from app.core.supabase_log import SupabaseLogger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa e fecha clients no startup/shutdown."""
    # startup
    app.state.omni = OmniRouteClient(
        base_url=os.environ["OMNIROUTE_BASE_URL"],
        manage_key=os.environ["OMNIROUTE_MANAGE_KEY"],
    )
    app.state.docker = DockerManager(
        image=os.environ.get("HERMES_IMAGE", "nousresearch/hermes-agent:stable"),
        tenant_domain_base=os.environ.get("TENANT_DOMAIN_BASE", "papi.api.br"),
        tenant_domain_prefix=os.environ.get("TENANT_DOMAIN_PREFIX", "agent"),
    )
    # Supabase é opcional em dev local
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if supabase_url and supabase_key:
        app.state.logger = SupabaseLogger(url=supabase_url, service_key=supabase_key)
        print("[orchestrator] Supabase logger ativo")
    else:
        from app.core.supabase_log import NoopLogger
        app.state.logger = NoopLogger()
        print("[orchestrator] Supabase desabilitado (modo dev local)")
    app.state.allowed_origins = os.environ.get("ALLOWED_ORIGINS", "").split(",")
    print("[orchestrator] clients inicializados")

    yield

    # shutdown
    await app.state.omni.close()
    await app.state.logger.close()
    print("[orchestrator] clients fechados")


app = FastAPI(
    title="Papi Hermes Orchestrator",
    version="0.1.0",
    description="Provisiona e gerencia instâncias Hermes Agent por tenant do Papi SaaS",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# CORS — aceita qualquer origem em modo dev local, domínios específicos em produção
_raw_origins = os.environ.get("ALLOWED_ORIGINS", "")
_is_dev_mode = not os.environ.get("SUPABASE_URL", "").strip()

if _is_dev_mode:
    # Modo dev local: aceita qualquer origem
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,  # deve ser False quando allow_origins=["*"]
        allow_methods=["*"],
        allow_headers=["*"],
    )
    print("[orchestrator] CORS em modo dev: aceitando todas as origens")
else:
    # Modo produção: só domínios específicos
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in _raw_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    print(f"[orchestrator] CORS em modo produção: {_raw_origins}")


# ===== Dependency injection helpers =====

# ===== Routers =====
app.include_router(health.router)
app.include_router(instances.router)
app.include_router(channels.router)
app.include_router(webhooks.router)
app.include_router(bot_messages.router)
