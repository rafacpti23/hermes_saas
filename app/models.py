"""Schemas Pydantic compartilhados pela API."""
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum
from datetime import datetime


class Plan(str, Enum):
    free = "free"
    pro = "pro"
    business = "business"


class InstanceStatus(str, Enum):
    provisioning = "provisioning"
    active = "active"
    suspended = "suspended"
    deleted = "deleted"


class ChannelType(str, Enum):
    telegram = "telegram"
    whatsapp = "whatsapp"
    discord = "discord"
    slack = "slack"


# ====== Requests ======
class CreateInstanceRequest(BaseModel):
    tenant_id: str = Field(..., min_length=1, max_length=64)
    plan: Plan
    display_name: Optional[str] = None


class UpdateInstanceRequest(BaseModel):
    plan: Optional[Plan] = None
    display_name: Optional[str] = None
    model: Optional[str] = None


class ConnectChannelRequest(BaseModel):
    channel: ChannelType
    credentials: dict = Field(..., description="token pra telegram/discord, {phone, session} pra whatsapp")


# ====== Responses ======
class InstanceResponse(BaseModel):
    instance_id: str
    tenant_id: str
    container_name: str
    port: int
    api_url: str
    api_key: str
    plan: Plan
    status: InstanceStatus
    model: Optional[str] = None
    created_at: str
    omniroute_key_id: str
    dashboard_url: str
    dashboard_user: str
    dashboard_password: str


class ListInstancesResponse(BaseModel):
    instances: list[InstanceResponse]


class ChannelResponse(BaseModel):
    instance_id: str
    channel: ChannelType
    status: str
    connected_at: Optional[str] = None
    metadata: dict = Field(default_factory=dict)


class UsageResponse(BaseModel):
    instance_id: str
    plan: Plan
    period_start: str
    period_end: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    request_count: int


class HealthResponse(BaseModel):
    status: str
    orchestrator: str
    docker_ok: bool
    omniroute_ok: bool
    instances_count: int
