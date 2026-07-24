"""Definição de planos e políticas por tier."""
from dataclasses import dataclass, field


@dataclass
class PlanPolicy:
    rate_limit_rpm: int
    daily_budget_usd: float
    weekly_budget_usd: float
    monthly_budget_usd: float
    memory: str
    cpus: float
    allowed_models: list[str] = field(default_factory=list)
    max_concurrent_msgs: int = 2
    history_days: int = 30


PLANS = {
    "free": PlanPolicy(
        rate_limit_rpm=10,
        daily_budget_usd=1.0,
        weekly_budget_usd=5.0,
        monthly_budget_usd=15.0,
        memory="1g",
        cpus=1.0,
        allowed_models=["anthropic/claude-haiku-4", "openai/gpt-4o-mini", "hermes-papi"],
        max_concurrent_msgs=1,
        history_days=7,
    ),
    "pro": PlanPolicy(
        rate_limit_rpm=60,
        daily_budget_usd=10.0,
        weekly_budget_usd=50.0,
        monthly_budget_usd=200.0,
        memory="2g",
        cpus=1.5,
        allowed_models=[
            "anthropic/claude-sonnet-4",
            "openai/gpt-4o",
            "google/gemini-2.5-pro",
            "hermes-papi"
        ],
        max_concurrent_msgs=5,
        history_days=30,
    ),
    "business": PlanPolicy(
        rate_limit_rpm=300,
        daily_budget_usd=50.0,
        weekly_budget_usd=300.0,
        monthly_budget_usd=1000.0,
        memory="4g",
        cpus=2.5,
        allowed_models=["*"],
        max_concurrent_msgs=20,
        history_days=90,
    ),
}


def get_plan(name: str) -> PlanPolicy:
    if name not in PLANS:
        raise ValueError(f"plan '{name}' não existe; válidos: {list(PLANS)}")
    return PLANS[name]
