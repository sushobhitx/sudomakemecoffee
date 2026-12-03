import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.chat import (
    STUB_REPLY,
    MessagePart,
    UIMessage,
    get_owned_thread,
    latest_user_text,
    stream_stub_reply,
)
from app.auth.dependencies import AuthenticatedUser, get_current_user
from app.database import ChatMessage, ChatThread
from app.database.session import get_db_session
from app.main import app


def test_latest_user_text_ignores_client_supplied_assistant_messages() -> None:
    messages = [
        UIMessage(
            id="assistant-message",
            role="assistant",
            parts=[MessagePart(type="text", text="untrusted content")],
        ),
        UIMessage(
            id="user-message",
            role="user",
            parts=[
                MessagePart(type="text", text="How many "),
                MessagePart(type="text", text="documents?"),
            ],
        ),
    ]

    assert latest_user_text(messages) == "How many documents?"


def test_latest_user_text_rejects_empty_user_message() -> None:
    messages = [
        UIMessage(
            id="user-message",
            role="user",
            parts=[MessagePart(type="text", text="  ")],
        )
    ]

    with pytest.raises(HTTPException) as error:
        latest_user_text(messages)

    assert error.value.status_code == 422


def test_get_owned_thread_returns_403_for_another_user() -> None:
    owner_id = uuid4()
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = ChatThread(
        id=uuid4(),
        user_id=uuid4(),
        title=None,
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(get_owned_thread(session, uuid4(), owner_id))

    assert error.value.status_code == 403


def test_get_owned_thread_returns_404_for_missing_thread() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = None

    with pytest.raises(HTTPException) as error:
        asyncio.run(get_owned_thread(session, uuid4(), uuid4()))

    assert error.value.status_code == 404


def test_message_history_route_returns_403_for_another_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    thread_id = uuid4()
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = ChatThread(
        id=thread_id,
        user_id=uuid4(),
        title=None,
    )

    async def override_current_user() -> AuthenticatedUser:
        return AuthenticatedUser(id=user_id, email="employee@example.com")

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setitem(
        app.dependency_overrides, get_current_user, override_current_user
    )
    monkeypatch.setitem(app.dependency_overrides, get_db_session, override_session)

    response = TestClient(app).get(f"/chat/threads/{thread_id}/messages")

    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have access to this chat thread"
    session.execute.assert_not_awaited()


def test_create_thread_provisions_unassigned_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    session = AsyncMock(spec=AsyncSession)
    session.execute.return_value = Mock()

    async def commit_thread() -> None:
        thread = session.add.call_args.args[0]
        thread.id = uuid4()
        thread.created_at = datetime.now(UTC)
        thread.updated_at = thread.created_at

    session.commit.side_effect = commit_thread

    async def override_current_user() -> AuthenticatedUser:
        return AuthenticatedUser(id=user_id, email="employee@example.com")

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setitem(
        app.dependency_overrides, get_current_user, override_current_user
    )
    monkeypatch.setitem(app.dependency_overrides, get_db_session, override_session)

    response = TestClient(app).post("/chat/threads", json={})
    profile_insert = session.execute.await_args.args[0]

    assert response.status_code == 201
    assert response.json()["title"] is None
    assert profile_insert.compile().params["department"] == "unassigned"
    session.commit.assert_awaited_once()


def test_message_history_route_returns_saved_messages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    thread_id = uuid4()
    message = ChatMessage(
        id=uuid4(),
        thread_id=thread_id,
        position=0,
        role="user",
        content="Summarize this report",
        message_data=None,
        created_at=datetime.now(UTC),
    )
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = ChatThread(
        id=thread_id,
        user_id=user_id,
        title="Summarize this report",
    )
    query_result = Mock()
    query_result.scalars.return_value.all.return_value = [message]
    session.execute.return_value = query_result

    async def override_current_user() -> AuthenticatedUser:
        return AuthenticatedUser(id=user_id, email="employee@example.com")

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setitem(
        app.dependency_overrides, get_current_user, override_current_user
    )
    monkeypatch.setitem(app.dependency_overrides, get_db_session, override_session)

    response = TestClient(app).get(f"/chat/threads/{thread_id}/messages")

    assert response.status_code == 200
    assert response.json()[0]["parts"] == [
        {"type": "text", "text": "Summarize this report"}
    ]


def test_chat_stream_route_returns_ai_sdk_sse_and_persists_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    thread_id = uuid4()
    thread = ChatThread(id=thread_id, user_id=user_id, title=None)
    session = AsyncMock(spec=AsyncSession)
    lock_result = Mock()
    lock_result.scalar_one_or_none.return_value = thread
    position_result = Mock()
    position_result.scalar_one.return_value = None
    session.execute.side_effect = [lock_result, position_result]

    async def override_current_user() -> AuthenticatedUser:
        return AuthenticatedUser(id=user_id, email="employee@example.com")

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setitem(
        app.dependency_overrides, get_current_user, override_current_user
    )
    monkeypatch.setitem(app.dependency_overrides, get_db_session, override_session)

    response = TestClient(app).post(
        "/chat/stream",
        json={
            "thread_id": str(thread_id),
            "messages": [
                {
                    "id": "request-message",
                    "role": "user",
                    "parts": [{"type": "text", "text": "Summarize this report"}],
                }
            ],
        },
    )
    events = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: {")
    ]

    assert response.status_code == 200
    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert events[0]["type"] == "start"
    assert any(event["type"] == "text-delta" for event in events)
    assert events[-1]["type"] == "finish"
    assert "data: [DONE]" in response.text
    assert [message.role for message in session.add_all.call_args.args[0]] == [
        "user",
        "assistant",
    ]
    session.commit.assert_awaited_once()


def test_stream_persists_both_messages_and_emits_ui_stream() -> None:
    thread = ChatThread(id=uuid4(), user_id=uuid4(), title=None)
    session = AsyncMock(spec=AsyncSession)

    async def collect_stream() -> list[str]:
        return [
            chunk
            async for chunk in stream_stub_reply(
                session,
                thread,
                "Summarize the report",
                0,
            )
        ]

    chunks = asyncio.run(collect_stream())
    persisted_messages = session.add_all.call_args.args[0]
    stream_events = [
        json.loads(chunk[6:]) for chunk in chunks if chunk.startswith("data: {")
    ]

    assert [message.role for message in persisted_messages] == ["user", "assistant"]
    assert [message.position for message in persisted_messages] == [0, 1]
    assert persisted_messages[0].content == "Summarize the report"
    assert persisted_messages[1].content == STUB_REPLY
    assert thread.title == "Summarize the report"
    assert stream_events[0] == {
        "type": "start",
        "messageId": str(persisted_messages[1].id),
    }
    assert stream_events[-1] == {"type": "finish"}
    assert chunks[-1] == "data: [DONE]\n\n"
    session.commit.assert_awaited_once()


def test_regenerated_reply_replaces_assistant_without_duplicate_user() -> None:
    assistant_id = uuid4()
    existing_assistant = ChatMessage(
        id=assistant_id,
        thread_id=uuid4(),
        position=1,
        role="assistant",
        content="previous answer",
        message_data=None,
    )
    thread = ChatThread(
        id=existing_assistant.thread_id,
        user_id=uuid4(),
        title="Existing question",
    )
    session = AsyncMock(spec=AsyncSession)

    async def collect_stream() -> list[str]:
        return [
            chunk
            async for chunk in stream_stub_reply(
                session,
                thread,
                "Existing question",
                0,
                existing_assistant,
            )
        ]

    chunks = asyncio.run(collect_stream())
    stream_start = json.loads(chunks[0][6:])

    assert stream_start == {"type": "start", "messageId": str(assistant_id)}
    assert existing_assistant.content == STUB_REPLY
    assert existing_assistant.position == 1
    session.add_all.assert_not_called()
    session.commit.assert_awaited_once()
