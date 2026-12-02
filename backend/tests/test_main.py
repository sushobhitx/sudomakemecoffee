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
