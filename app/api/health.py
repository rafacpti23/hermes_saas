"""Health check do orquestrador + estado agregado."""
from fastapi import APIRouter, Request, Depends
from app.models import HealthResponse
from app.auth import require_master_key

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(request: Request, _=Depends(require_master_key)):
    omni = request.app.state.omni
    docker = request.app.state.docker

    omni_ok = await omni.ping()
    instances = docker.list_instances()
    return HealthResponse(
        status="ok",
        orchestrator="papi-hermes-orchestrator",
        docker_ok=len(instances) >= 0,  # só conseguiu listar = ok
        omniroute_ok=omni_ok,
        instances_count=len(instances),
    )


@router.get("/")
async def root():
    return {
        "service": "papi-hermes-orchestrator",
        "version": "0.1.0",
        "docs": "/docs",
    }
