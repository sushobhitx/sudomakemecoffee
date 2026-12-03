"""Parser and thread-aware chunker for Slack channels, users, and messages."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingest.chunking import (
    DEFAULT_MAX_TOKENS,
    ChunkRecord,
    get_embedding_encoding,
    validate_chunks,
)


@dataclass(slots=True)
class SlackChannelBundle:
    """All messages for one Slack channel with resolved user and ACL metadata."""

    channel_id: str
    channel_name: str
    is_private: bool
    topic: str
    department_acl: list[str]
    messages: list[dict[str, Any]]
    sha256: str


def parse_slack(
    data_dir: Path,
    source_ref_filter: str | None = None,
) -> list[SlackChannelBundle]:
    """Load Slack channels, users, and messages, grouped by channel."""
    slack_dir = data_dir / "slack"
    channels_raw = json.loads((slack_dir / "channels.json").read_text(encoding="utf-8"))
    users_raw = json.loads((slack_dir / "users.json").read_text(encoding="utf-8"))
    messages_raw = json.loads((slack_dir / "messages.json").read_text(encoding="utf-8"))

    users_by_id = {str(u["user_id"]): u for u in users_raw}

    msgs_by_channel: dict[str, list[dict[str, Any]]] = {}
    for msg in messages_raw:
        uid = str(msg.get("user_id") or "")
        user = users_by_id.get(uid, {})
        enriched = {
            **msg,
            "user_name": user.get("name", uid),
            "user_role": user.get("role", ""),
            "user_department": user.get("department", ""),
        }
        msgs_by_channel.setdefault(str(msg["channel_id"]), []).append(enriched)

    bundles: list[SlackChannelBundle] = []
    for ch in channels_raw:
        cid = str(ch["channel_id"])
        cname = str(ch.get("channel_name") or f"#{ch['name']}")
        if (
            source_ref_filter
            and cid != source_ref_filter
            and cname != source_ref_filter
        ):
            continue

        depts = sorted(
            {
                str(users_by_id[uid]["department"])
                for uid in ch.get("member_user_ids") or []
                if uid in users_by_id and users_by_id[uid].get("department")
            }
        )
        ch_msgs = sorted(
            msgs_by_channel.get(cid, []),
            key=lambda m: (
                str(m.get("thread_ts") or ""),
                str(m.get("timestamp_utc") or ""),
                str(m.get("message_id") or ""),
            ),
        )
        canonical = json.dumps({"channel": ch, "messages": ch_msgs}, sort_keys=True)
        sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        bundles.append(
            SlackChannelBundle(
                channel_id=cid,
                channel_name=cname,
                is_private=bool(ch.get("is_private", False)),
                topic=str(ch.get("topic") or ""),
                department_acl=depts,
                messages=ch_msgs,
                sha256=sha,
            )
        )

    return bundles


def _format_slack_message(msg: dict[str, Any]) -> str:
    reply_tag = " [reply]" if msg.get("is_thread_reply") else ""
    role = f" ({msg['user_role']})" if msg.get("user_role") else ""
    return (
        f"[{msg['message_id']}] {msg['timestamp_utc']} | "
        f"{msg['user_name']}{role}{reply_tag}: {msg['text']}"
    )


def chunk_slack_channel(
    bundle: SlackChannelBundle,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> list[ChunkRecord]:
    """Group messages by thread_ts without merging unrelated conversations."""
    encoding = get_embedding_encoding()
    threads: dict[str, list[dict[str, Any]]] = {}
    for msg in bundle.messages:
        thread_key = str(
            msg.get("thread_ts") or msg.get("timestamp_utc") or msg["message_id"]
        )
        threads.setdefault(thread_key, []).append(msg)

    records: list[ChunkRecord] = []
    chunk_idx = 0

    for thread_ts, thread_msgs in threads.items():
        header = (
            f"Slack Channel: {bundle.channel_name} ({bundle.channel_id}) | "
            f"Thread: {thread_ts}\n"
        )
        current_lines: list[str] = []
        current_ids: list[str] = []

        def flush_window(
            _header: str = header,
            _thread_ts: str = thread_ts,
            _thread_msgs: list[dict[str, Any]] = thread_msgs,
            _lines: list[str] = current_lines,
            _ids: list[str] = current_ids,
        ) -> None:
            nonlocal chunk_idx
            if not _lines:
                return
            text = f"{_header}" + "\n".join(_lines)
            tok_count = len(encoding.encode(text))
            primary_id = _ids[0]
            records.append(
                ChunkRecord(
                    chunk_index=chunk_idx,
                    source_ref=primary_id,
                    chunk_text=text,
                    token_count=tok_count,
                    metadata={
                        "chunk_index": chunk_idx,
                        "source_type": "SLACK",
                        "channel_id": bundle.channel_id,
                        "channel_name": bundle.channel_name,
                        "thread_ts": _thread_ts,
                        "message_ids": list(_ids),
                        "timestamps_utc": [
                            m["timestamp_utc"]
                            for m in _thread_msgs
                            if m["message_id"] in _ids
                        ],
                        "token_count": tok_count,
                    },
                )
            )
            chunk_idx += 1
            _lines.clear()
            _ids.clear()

        for msg in thread_msgs:
            line = _format_slack_message(msg)
            candidate = f"{header}" + "\n".join([*current_lines, line])
            if current_lines and len(encoding.encode(candidate)) > max_tokens:
                flush_window()
            current_lines.append(line)
            current_ids.append(str(msg["message_id"]))

        flush_window()

    validate_chunks(records, max_tokens=max_tokens)
    return records
