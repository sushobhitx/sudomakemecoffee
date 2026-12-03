"""Parser and chunker for corporate emails and their attachments."""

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
from ingest.parsers.documents import DocumentDiscoveryItem


@dataclass(slots=True)
class EmailRecord:
    """Normalized corporate email ready for chunking and DB persistence."""

    email_id: str
    thread_id: str
    timestamp_utc: str
    sender: str
    recipients: list[str]
    cc: list[str]
    subject: str
    body: str
    attachments: list[str]
    department_acl: list[str]
    sha256: str


def _load_email_to_department(data_dir: Path) -> dict[str, str]:
    users_path = data_dir / "slack" / "users.json"
    if not users_path.is_file():
        return {}
    users = json.loads(users_path.read_text(encoding="utf-8"))
    return {
        str(u["email"]).lower(): str(u["department"])
        for u in users
        if u.get("email") and u.get("department")
    }


def _derive_email_acl(
    email: dict[str, Any],
    email_to_dept: dict[str, str],
) -> list[str]:
    addresses = [email.get("sender", "")]
    addresses.extend(email.get("recipients") or [])
    addresses.extend(email.get("cc") or [])
    depts = {
        email_to_dept[addr.lower()]
        for addr in addresses
        if isinstance(addr, str) and addr.lower() in email_to_dept
    }
    return sorted(depts)


def parse_emails(
    data_dir: Path, source_ref_filter: str | None = None
) -> list[EmailRecord]:
    """Parse emails/emails.json into normalized EmailRecord items."""
    emails_path = data_dir / "emails" / "emails.json"
    if not emails_path.is_file():
        raise FileNotFoundError(f"Emails file not found: {emails_path}")

    email_to_dept = _load_email_to_department(data_dir)
    raw_emails = json.loads(emails_path.read_text(encoding="utf-8"))
    records: list[EmailRecord] = []

    for item in raw_emails:
        email_id = str(item["email_id"])
        if source_ref_filter and email_id != source_ref_filter:
            continue

        canonical = json.dumps(item, sort_keys=True, ensure_ascii=False)
        sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        records.append(
            EmailRecord(
                email_id=email_id,
                thread_id=str(item.get("thread_id") or ""),
                timestamp_utc=str(item.get("timestamp_utc") or ""),
                sender=str(item.get("sender") or ""),
                recipients=list(item.get("recipients") or []),
                cc=list(item.get("cc") or []),
                subject=str(item.get("subject") or ""),
                body=str(item.get("body") or ""),
                attachments=list(item.get("attachments") or []),
                department_acl=_derive_email_acl(item, email_to_dept),
                sha256=sha,
            )
        )

    return records


def discover_email_attachments(
    data_dir: Path,
    emails: list[EmailRecord],
) -> list[tuple[DocumentDiscoveryItem, list[str], list[str]]]:
    """Discover email attachments and inherit ACLs from parent emails."""
    att_dir = data_dir / "emails" / "attachments"
    if not att_dir.is_dir():
        return []

    att_to_emails: dict[str, list[EmailRecord]] = {}
    for em in emails:
        for att_name in em.attachments:
            att_to_emails.setdefault(att_name, []).append(em)

    results: list[tuple[DocumentDiscoveryItem, list[str], list[str]]] = []
    for path in sorted(att_dir.iterdir()):
        if not path.is_file():
            continue
        parents = att_to_emails.get(path.name, [])
        acl = sorted({dept for em in parents for dept in em.department_acl})
        parent_ids = [em.email_id for em in parents]
        item = DocumentDiscoveryItem(
            path=path,
            source_ref=f"emails/attachments/{path.name}",
            display_name=path.name,
            source_type="DOC",
        )
        results.append((item, acl, parent_ids))
    return results


def chunk_email(
    email: EmailRecord,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    overlap_tokens: int = 80,
) -> list[ChunkRecord]:
    """Chunk a single email while keeping header context and email-level boundaries."""
    encoding = get_embedding_encoding()
    header_lines = [
        f"Email ID: {email.email_id}",
        f"Thread ID: {email.thread_id}",
        f"Timestamp (UTC): {email.timestamp_utc}",
        f"From: {email.sender}",
        f"To: {', '.join(email.recipients)}",
    ]
    if email.cc:
        header_lines.append(f"CC: {', '.join(email.cc)}")
    header_lines.append(f"Subject: {email.subject}")
    if email.attachments:
        header_lines.append(f"Attachments: {', '.join(email.attachments)}")
    header = "\n".join(header_lines)

    full_text = f"{header}\n\n{email.body.strip()}".strip()
    full_tokens = encoding.encode(full_text)

    base_meta = {
        "source_type": "EMAIL",
        "email_id": email.email_id,
        "thread_id": email.thread_id,
        "timestamp_utc": email.timestamp_utc,
        "sender": email.sender,
        "recipients": email.recipients,
        "cc": email.cc,
        "subject": email.subject,
        "attachments": email.attachments,
    }

    if len(full_tokens) <= max_tokens:
        records = [
            ChunkRecord(
                chunk_index=0,
                source_ref=email.email_id,
                chunk_text=full_text,
                token_count=len(full_tokens),
                metadata={
                    **base_meta,
                    "chunk_index": 0,
                    "token_count": len(full_tokens),
                },
            )
        ]
        validate_chunks(records, max_tokens=max_tokens)
        return records

    # Split oversized email body while preserving header context in each chunk
    header_prefix = f"{header}\n\n"
    header_len = len(encoding.encode(header_prefix))
    body_budget = max(100, max_tokens - header_len)
    body_tokens = encoding.encode(email.body.strip())

    records = []
    step = max(1, body_budget - overlap_tokens)
    idx = 0
    for start in range(0, len(body_tokens), step):
        slice_tokens = body_tokens[start : start + body_budget]
        if not slice_tokens:
            continue
        text = f"{header_prefix}{encoding.decode(slice_tokens).strip()}"
        tok_count = len(encoding.encode(text))
        records.append(
            ChunkRecord(
                chunk_index=idx,
                source_ref=email.email_id,
                chunk_text=text,
                token_count=tok_count,
                metadata={**base_meta, "chunk_index": idx, "token_count": tok_count},
            )
        )
        idx += 1
        if start + body_budget >= len(body_tokens):
            break

    validate_chunks(records, max_tokens=max_tokens)
    return records
