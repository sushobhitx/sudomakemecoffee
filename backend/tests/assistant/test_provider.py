from __future__ import annotations

import pytest
from pydantic_ai.models.google import GoogleModel

from app.assistant import get_gemini_model
from app.config import settings


def test_get_gemini_model_uses_configured_flash_lite(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    model = get_gemini_model()
    assert isinstance(model, GoogleModel)
    assert model.model_name == "gemini-3.5-flash-lite"


def test_get_gemini_model_requires_api_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", None)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        get_gemini_model()

