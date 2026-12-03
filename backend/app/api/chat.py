import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import AuthenticatedUser, get_current_user
from app.database import ChatMessage, ChatThread, User
from app.database.session import get_db_session

router = APIRouter(prefix="/chat", tags=["chat"])

UNASSIGNED_DEPARTMENT = "unassigned"
STUB_REPLY = (
    "This is a demo response from the SudoMakeMeCoffee assistant. "
    "Once your document corpus is connected, answers will be grounded in "
    "your organization's source documents."
)


class ThreadCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ThreadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessagePart(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    text: str | None = None


class UIMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=128)
    role: Literal["system", "developer", "user", "assistant"]
    parts: list[MessagePart]


class ChatStreamRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    thread_id: UUID
    messages: list[UIMessage] = Field(min_length=1)
    trigger: Literal["submit-message", "regenerate-message"] = "submit-message"
    message_id: str | None = Field(default=None, alias="messageId")


class ChatMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    parts: list[MessagePart]
    position: int
    created_at: datetime


class ChatSearchResult(BaseModel):
    thread_id: UUID
    title: str | None
    message_id: UUID
    role: str
    excerpt: str
    created_at: datetime


def latest_user_text(messages: list[UIMessage]) -> str:
    for message in reversed(messages):
        if message.role != "user":
            continue
        text = "".join(
            part.text
            for part in message.parts
            if part.type == "text" and part.text is not None
        )
        if not text.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A user message with text is required",
            )
        return text

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="A user message is required",
    )


async def get_owned_thread(
    session: AsyncSession,
    thread_id: UUID,
    user_id: UUID,
    *,
    lock: bool = False,
) -> ChatThread:
    if lock:
        result = await session.execute(
            select(ChatThread)
            .where(ChatThread.id == thread_id)
            .with_for_update()
        )
        thread = result.scalar_one_or_none()
    else:
        thread = await session.get(ChatThread, thread_id)
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat thread not found",
        )
    if thread.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this chat thread",
        )
    return thread


async def latest_thread_message(
    session: AsyncSession,
    thread_id: UUID,
    user_id: UUID,
    role: Literal["user", "assistant"],
) -> ChatMessage | None:
    result = await session.execute(
        select(ChatMessage)
        .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
        .where(
            ChatThread.id == thread_id,
            ChatThread.user_id == user_id,
            ChatMessage.role == role,
        )
        .order_by(ChatMessage.position.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


@router.get("/threads", response_model=list[ThreadResponse])
async def list_threads(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ChatThread]:
    result = await session.execute(
        select(ChatThread)
        .where(ChatThread.user_id == user.id)
        .order_by(ChatThread.updated_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


@router.post(
    "/threads",
    response_model=ThreadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_thread(
    body: ThreadCreateRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ChatThread:
    email = user.email.strip() if user.email else ""
    if not email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A verified email address is required to create a chat",
        )

    department = user.department.strip() if user.department else ""
    profile_insert = (
        insert(User)
        .values(
            id=user.id,
            email=email,
            department=department or UNASSIGNED_DEPARTMENT,
        )
        .on_conflict_do_nothing(index_elements=[User.id])
    )
    thread = ChatThread(user_id=user.id, title=body.title)
    try:
        await session.execute(profile_insert)
        session.add(thread)
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Supabase account cannot be linked to a chat profile",
        ) from error

    await session.refresh(thread)
    return thread


@router.get(
    "/threads/{thread_id}/messages",
    response_model=list[ChatMessageResponse],
)
async def get_thread_messages(
    thread_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ChatMessageResponse]:
    await get_owned_thread(session, thread_id, user.id)
    result = await session.execute(
        select(ChatMessage)
        .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
        .where(
            ChatThread.id == thread_id,
            ChatThread.user_id == user.id,
        )
        .order_by(ChatMessage.position)
    )
    messages = result.scalars().all()
    return [
        ChatMessageResponse(
            id=str(message.id),
            role=message.role,
            parts=[MessagePart(type="text", text=message.content)],
            position=message.position,
            created_at=message.created_at,
        )
        for message in messages
    ]


@router.get("/search", response_model=list[ChatSearchResult])
async def search_chat_messages(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    query: Annotated[str, Query(min_length=2, max_length=100)],
) -> list[ChatSearchResult]:
    normalized_query = query.strip()
    if len(normalized_query) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Search query must contain at least two non-space characters",
        )

    result = await session.execute(
        select(ChatMessage, ChatThread.title)
        .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
        .where(
            ChatThread.user_id == user.id,
            ChatMessage.content.icontains(normalized_query, autoescape=True),
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(50)
    )
    return [
        ChatSearchResult(
            thread_id=message.thread_id,
            title=title,
            message_id=message.id,
            role=message.role,
            excerpt=message.content[:240],
            created_at=message.created_at,
        )
        for message, title in result.all()
    ]


def sse_event(data: dict[str, object] | str) -> str:
    if isinstance(data, str):
        payload = data
    else:
        payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return f"data: {payload}\n\n"


async def stream_stub_reply(
    session: AsyncSession,
    thread: ChatThread,
    user_text: str,
    next_position: int,
    existing_assistant: ChatMessage | None = None,
) -> AsyncIterator[str]:
    user_message_id = uuid4() if existing_assistant is None else None
    assistant_message_id = (
        existing_assistant.id if existing_assistant is not None else uuid4()
    )
    assistant_id = str(assistant_message_id)

    yield sse_event({"type": "start", "messageId": assistant_id})
    yield sse_event({"type": "text-start", "id": assistant_id})
    for start in range(0, len(STUB_REPLY), 18):
        await asyncio.sleep(0.03)
        yield sse_event(
            {
                "type": "text-delta",
                "id": assistant_id,
                "delta": STUB_REPLY[start : start + 18],
            }
        )

    assistant_data = {
        "id": assistant_id,
        "role": "assistant",
        "parts": [{"type": "text", "text": STUB_REPLY}],
    }
    if existing_assistant is None:
        session.add_all(
            [
                ChatMessage(
                    id=user_message_id,
                    thread_id=thread.id,
                    position=next_position,
                    role="user",
                    content=user_text,
                    message_data={
                        "id": str(user_message_id),
                        "role": "user",
                        "parts": [{"type": "text", "text": user_text}],
                    },
                ),
                ChatMessage(
                    id=assistant_message_id,
                    thread_id=thread.id,
                    position=next_position + 1,
                    role="assistant",
                    content=STUB_REPLY,
                    message_data=assistant_data,
                ),
            ]
        )
    else:
        existing_assistant.content = STUB_REPLY
        existing_assistant.message_data = assistant_data
    if existing_assistant is None and thread.title is None:
        thread.title = user_text.strip()[:80]
    thread.updated_at = datetime.now(UTC)
    await session.commit()

    yield sse_event({"type": "text-end", "id": assistant_id})
    yield sse_event({"type": "finish"})
    yield sse_event("[DONE]")


@router.post("/stream")
async def stream_chat(
    body: ChatStreamRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StreamingResponse:
    thread = await get_owned_thread(session, body.thread_id, user.id, lock=True)
    user_text = latest_user_text(body.messages)

    existing_assistant: ChatMessage | None = None
    if body.trigger == "regenerate-message":
        if body.message_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A message ID is required to regenerate a reply",
            )
        existing_assistant = await latest_thread_message(
            session,
            thread.id,
            user.id,
            "assistant",
        )
        latest_user = await latest_thread_message(
            session,
            thread.id,
            user.id,
            "user",
        )
        if (
            existing_assistant is None
            or str(existing_assistant.id) != body.message_id
            or latest_user is None
            or latest_user.content != user_text
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only the latest assistant reply can be regenerated",
            )
        next_position = existing_assistant.position - 1
    else:
        result = await session.execute(
            select(func.max(ChatMessage.position))
            .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
            .where(
                ChatThread.id == thread.id,
                ChatThread.user_id == user.id,
            )
        )
        max_position = result.scalar_one()
        next_position = (max_position if max_position is not None else -1) + 1

    return StreamingResponse(
        stream_stub_reply(
            session,
            thread,
            user_text,
            next_position,
            existing_assistant,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "x-vercel-ai-ui-message-stream": "v1",
        },
    )
