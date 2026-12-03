"""PydanticAI model configuration backed by Google Gemini."""

from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.config import settings


def get_gemini_model(model_name: str | None = None) -> GoogleModel:
    """Construct the centralized PydanticAI GoogleModel using Settings."""
    api_key = settings.require_gemini_api_key()
    target_model = model_name or settings.gemini_generation_model
    provider = GoogleProvider(api_key=api_key)
    return GoogleModel(target_model, provider=provider)

