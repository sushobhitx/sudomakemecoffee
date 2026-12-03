from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import get_auth_http_client
from app.config import settings
from app.main import app


def test_auth_me_requires_bearer_token() -> None:
    response = TestClient(app).get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Bearer token required"
    assert response.headers["www-authenticate"] == "Bearer"


def test_auth_me_verifies_bearer_token_with_supabase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "id": "12345678-1234-5678-1234-567812345678",
                "email": "employee@example.com",
                "app_metadata": {"department": "Finance"},
            },
        )

    async def override_auth_client() -> AsyncIterator[httpx.AsyncClient]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle_request)
        ) as client:
            yield client

    monkeypatch.setitem(
        app.dependency_overrides,
        get_auth_http_client,
        override_auth_client,
    )

    response = TestClient(app).get(
        "/auth/me",
        headers={"Authorization": "Bearer test-access-token"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": "12345678-1234-5678-1234-567812345678",
        "email": "employee@example.com",
        "department": "Finance",
    }
    assert len(requests) == 1
    assert str(requests[0].url) == "https://project.supabase.co/auth/v1/user"
    assert requests[0].headers["authorization"] == "Bearer test-access-token"
    assert requests[0].headers["apikey"] == "anon-key"


def test_auth_me_rejects_invalid_supabase_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")

    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Invalid token"})

    async def override_auth_client() -> AsyncIterator[httpx.AsyncClient]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle_request)
        ) as client:
            yield client

    monkeypatch.setitem(
        app.dependency_overrides,
        get_auth_http_client,
        override_auth_client,
    )

    response = TestClient(app).get(
        "/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired bearer token"
    assert response.headers["www-authenticate"] == "Bearer"
