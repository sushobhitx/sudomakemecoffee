from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.auth.dependencies import AuthenticatedUser, get_current_user
from app.config import settings


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    settings.require_gemini_api_key()
    settings.require_database_url()
    settings.require_supabase_auth()
    yield


app = FastAPI(title="SudoMakeMeCoffee API", lifespan=lifespan)
app.include_router(chat_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "message": "SudoMakeMeCoffee API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/auth/me")
async def auth_me(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> dict[str, str | None]:
    return {
        "id": str(user.id),
        "email": user.email,
        "department": user.department,
    }
