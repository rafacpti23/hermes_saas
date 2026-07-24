"""Dependency injection helpers — evita circular import entre main.py e api/*.py"""
from fastapi import Request
from app.core.omniroute import OmniRouteClient
from app.core.docker_mgr import DockerManager
from app.core.supabase_log import SupabaseLogger


def get_omni(request: Request) -> OmniRouteClient:
    return request.app.state.omni


def get_docker(request: Request) -> DockerManager:
    return request.app.state.docker


def get_logger(request: Request) -> SupabaseLogger:
    return request.app.state.logger
