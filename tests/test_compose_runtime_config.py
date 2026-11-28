"""Deployment configuration regression checks for the portable runtime."""
from pathlib import Path


def test_worker_receives_same_ai_budget_and_failover_controls_as_api():
    compose = Path("compose.yaml").read_text(encoding="utf-8")
    api_section = compose.split("  api:\n", 1)[1].split("\n  worker:\n", 1)[0]
    worker_section = compose.split("  worker:\n", 1)[1].split("\n  scheduler:\n", 1)[0]

    for variable in (
        "AI_AUTO_FAILOVER_ENABLED",
        "AI_DAILY_REQUEST_LIMIT",
        "AI_DAILY_TOKEN_LIMIT",
    ):
        assert f"{variable}:" in api_section
        assert f"{variable}:" in worker_section

    assert "AI_DAILY_TOKEN_LIMIT: ${AI_DAILY_TOKEN_LIMIT:-0}" in worker_section
    assert "AI_AUTO_FAILOVER_ENABLED: ${AI_AUTO_FAILOVER_ENABLED:-false}" in worker_section



def test_api_worker_and_scheduler_receive_workforce_key_and_bounded_scheduler_settings():
    compose = Path("compose.yaml").read_text(encoding="utf-8")
    api = compose.split("  api:\n", 1)[1].split("\n  worker:\n", 1)[0]
    worker = compose.split("  worker:\n", 1)[1].split("\n  scheduler:\n", 1)[0]
    scheduler = compose.split("  scheduler:\n", 1)[1].split("\nvolumes:\n", 1)[0]
    for service in (api, worker, scheduler):
        assert "WORKFORCE_MESSAGE_ENCRYPTION_KEY:" in service
        assert "WORKFORCE_MESSAGE_PREVIOUS_ENCRYPTION_KEYS:" in service
    assert "MAINTENANCE_ROLE_ENTITLEMENT_LIMIT:" in scheduler
    assert "--role-entitlement-limit" in scheduler
