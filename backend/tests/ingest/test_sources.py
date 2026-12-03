from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.retrieval.sqlite_reader import ReadOnlySQLiteReader, SQLiteQueryError
from ingest.parsers.emails import chunk_email, parse_emails
from ingest.parsers.logs import chunk_log_file, discover_log_files
from ingest.parsers.slack import chunk_slack_channel, parse_slack


def test_parse_and_chunk_emails_with_acl(tmp_path: Path) -> None:
    slack_dir = tmp_path / "slack"
    slack_dir.mkdir()
    (slack_dir / "users.json").write_text(
        json.dumps(
            [
                {"user_id": "U-1", "email": "alice@mwi.in", "department": "Finance"},
                {"user_id": "U-2", "email": "bob@mwi.in", "department": "Engineering"},
            ]
        ),
        encoding="utf-8",
    )
    emails_dir = tmp_path / "emails"
    emails_dir.mkdir()
    (emails_dir / "emails.json").write_text(
        json.dumps(
            [
                {
                    "email_id": "EM-0001",
                    "thread_id": "THR-0001",
                    "timestamp_utc": "2026-07-02T09:00:00Z",
                    "sender": "alice@mwi.in",
                    "recipients": ["bob@mwi.in"],
                    "cc": [],
                    "subject": "Payout Audit",
                    "body": "Please verify creator payout PO-100 in INR.",
                    "attachments": [],
                }
            ]
        ),
        encoding="utf-8",
    )

    emails = parse_emails(tmp_path)
    assert len(emails) == 1
    assert emails[0].department_acl == ["Engineering", "Finance"]
    chunks = chunk_email(emails[0])
    assert len(chunks) == 1
    assert chunks[0].source_ref == "EM-0001"
    assert "Payout Audit" in chunks[0].chunk_text


def test_parse_and_chunk_slack_channels(tmp_path: Path) -> None:
    slack_dir = tmp_path / "slack"
    slack_dir.mkdir()
    (slack_dir / "users.json").write_text(
        json.dumps(
            [
                {
                    "user_id": "U-1",
                    "name": "Alice",
                    "role": "Lead",
                    "department": "Trust & Safety",
                }
            ]
        ),
        encoding="utf-8",
    )
    (slack_dir / "channels.json").write_text(
        json.dumps(
            [
                {
                    "channel_id": "CH-04",
                    "name": "trust-and-safety",
                    "channel_name": "#trust-and-safety",
                    "is_private": True,
                    "topic": "Moderation",
                    "member_user_ids": ["U-1"],
                }
            ]
        ),
        encoding="utf-8",
    )
    (slack_dir / "messages.json").write_text(
        json.dumps(
            [
                {
                    "message_id": "SL-0010",
                    "channel_id": "CH-04",
                    "thread_ts": "2026-08-01T10:00:00Z",
                    "is_thread_reply": False,
                    "user_id": "U-1",
                    "timestamp_utc": "2026-08-01T10:00:00Z",
                    "text": "Reviewing DMCA strike on CR-101.",
                }
            ]
        ),
        encoding="utf-8",
    )

    bundles = parse_slack(tmp_path)
    assert len(bundles) == 1
    assert bundles[0].department_acl == ["Trust & Safety"]
    chunks = chunk_slack_channel(bundles[0])
    assert len(chunks) == 1
    assert chunks[0].source_ref == "SL-0010"
    assert "Alice (Lead)" in chunks[0].chunk_text


def test_parse_and_chunk_logs(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    (logs_dir / "auth_access.log").write_text(
        "2026-07-01T00:54:57Z [AUTH] emp_id=EMP-027 status=SUCCESS\n"
        "2026-07-01T01:00:00Z [AUTH] emp_id=EMP-028 status=FAILED\n",
        encoding="utf-8",
    )
    (logs_dir / "payment_gateway.csv").write_text(
        "timestamp_utc,txn_id,status\n2026-07-01T02:00:00Z,TX-1,SUCCESS\n",
        encoding="utf-8",
    )

    items = discover_log_files(tmp_path)
    assert len(items) == 2
    log_chunks = chunk_log_file(items[0])
    assert log_chunks[0].source_ref == "auth_access.log:1-2"
    csv_chunks = chunk_log_file(items[1])
    assert csv_chunks[0].source_ref == "payment_gateway.csv:1"


def test_readonly_sqlite_reader_blocks_writes(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE employees (emp_id TEXT PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO employees VALUES ('EMP-001', 'Siddharth')")
    conn.commit()
    conn.close()

    reader = ReadOnlySQLiteReader(db_file)
    row = reader.lookup_by_pk("employees", "EMP-001")
    assert row is not None
    assert row.citation == "[SQL: employees:EMP-001]"
    assert row.data["name"] == "Siddharth"

    with pytest.raises(SQLiteQueryError, match="Only SELECT"):
        reader.execute_readonly_select("DELETE FROM employees")
    with pytest.raises(SQLiteQueryError, match="not in ALLOWED_TABLES"):
        reader.lookup_by_pk("secret_table", "1")
