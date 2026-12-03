import pytest
from fastapi.testclient import TestClient
from starlette.middleware.cors import CORSMiddleware

from app.config import settings
from app.main import app


def test_cors_middleware_uses_parsed_allowed_origins() -> None:
    middleware = next(
        middleware
        for middleware in app.user_middleware
        if middleware.cls is CORSMiddleware
    )

    assert middleware.kwargs["allow_origins"] == settings.cors_origins


@pytest.mark.parametrize(
    ("setting_name", "error_name"),
    [
        ("gemini_api_key", "GEMINI_API_KEY"),
        ("database_url", "DATABASE_URL"),
        ("supabase_url", "SUPABASE_URL"),
        ("supabase_anon_key", "SUPABASE_ANON_KEY"),
        ("supabase_service_role_key", "SUPABASE_SERVICE_ROLE_KEY"),
    ],
)
def test_startup_fails_fast_when_required_setting_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    setting_name: str,
    error_name: str,
) -> None:
    for name in (
        "gemini_api_key",
        "database_url",
        "supabase_url",
        "supabase_anon_key",
        "supabase_service_role_key",
    ):
        monkeypatch.setattr(settings, name, "configured-for-test")
    monkeypatch.setattr(settings, setting_name, None)

    with pytest.raises(ValueError, match=error_name), TestClient(app):
        pass


def test_health_endpoint_starts_with_required_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "gemini_api_key",
        "database_url",
        "supabase_url",
        "supabase_anon_key",
        "supabase_service_role_key",
    ):
        monkeypatch.setattr(settings, name, "configured-for-test")

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
