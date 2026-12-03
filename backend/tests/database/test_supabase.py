import pytest

from app.config import settings
from app.database.supabase import (
    create_user_scoped_client,
    get_service_role_client,
)


@pytest.fixture
def configured_supabase(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")
    monkeypatch.setattr(settings, "supabase_service_role_key", "service-role-key")


def test_user_client_uses_anon_key_and_user_token(
    configured_supabase: None,
) -> None:
    client = create_user_scoped_client("user-access-token")

    assert client.options.headers["apiKey"] == "anon-key"
    assert client.options.headers["Authorization"] == "Bearer user-access-token"

    with client.postgrest as postgrest:
        assert postgrest.headers["Authorization"] == "Bearer user-access-token"


def test_user_client_rejects_empty_access_token() -> None:
    with pytest.raises(ValueError, match="access_token is required"):
        create_user_scoped_client("")


def test_service_role_client_uses_service_role_key(
    configured_supabase: None,
) -> None:
    client = get_service_role_client()

    assert client.options.headers["apiKey"] == "service-role-key"
    assert client.options.headers["Authorization"] == "Bearer service-role-key"

    with client.postgrest as postgrest:
        assert postgrest.headers["Authorization"] == "Bearer service-role-key"
