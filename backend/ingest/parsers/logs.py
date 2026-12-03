"""Parsers and bounded-window chunkers for operational logs, CSVs, and NDJSON."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

from ingest.chunking import (
    DEFAULT_MAX_TOKENS,
    ChunkRecord,
    get_embedding_encoding,
    validate_chunks,
)
from ingest.parsers.documents import compute_sha256

SUPPORTED_LOG_EXTENSIONS = frozenset({".log", ".csv", ".json", ".jsonl"})
DEFAULT_LINES_PER_CHUNK = 18

_KV_RE = re.compile(r"(\w+)=([^\s]+)")


@dataclass(slots=True)
class LogFileItem:
    path: Path
    filename: str
    sha256: str


def discover_log_files(
    data_dir: Path,
    source_ref_filter: str | None = None,
) -> list[LogFileItem]:
    """Discover supported log files under data_dir/logs/."""
    logs_dir = data_dir / "logs"
    if not logs_dir.is_dir():
        return []

    items: list[LogFileItem] = []
    for path in sorted(logs_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_LOG_EXTENSIONS:
            continue
        if (
            source_ref_filter
            and path.name != source_ref_filter
            and f"logs/{path.name}" != source_ref_filter
        ):
            continue
        items.append(
            LogFileItem(
                path=path,
                filename=path.name,
                sha256=compute_sha256(path),
            )
        )
    return items


def _format_log_records(item: LogFileItem) -> list[tuple[int, str, str]]:
    """Return list of (line_or_row_number, formatted_text, timestamp_utc)."""
    suffix = item.path.suffix.lower()
    entries: list[tuple[int, str, str]] = []

    if suffix == ".csv":
        with item.path.open(
            "r", encoding="utf-8", errors="replace", newline=""
        ) as handle:
            reader = csv.DictReader(handle)
            for row_num, row in enumerate(reader, start=1):
                ts = str(row.get("timestamp_utc") or "")
                kv = " ".join(f"{k}={v}" for k, v in row.items() if v not in (None, ""))
                entries.append((row_num, f"[row {row_num}] {kv}", ts))
        return entries

    if suffix in {".json", ".jsonl"}:
        with item.path.open("r", encoding="utf-8", errors="replace") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                stripped = raw_line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                ts = str(obj.get("timestamp_utc") or "")
                kv = " ".join(f"{k}={v}" for k, v in obj.items() if v not in (None, ""))
                entries.append((line_no, f"[line {line_no}] {kv}", ts))
        return entries

    # Plain .log files (auth_access.log, moderation_audit.log, rtmp_ingest.log)
    with item.path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            ts = stripped.split(" ", 1)[0] if stripped[:4].isdigit() else ""
            entries.append((line_no, f"[line {line_no}] {stripped}", ts))
    return entries


def chunk_log_file(
    item: LogFileItem,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    lines_per_chunk: int = DEFAULT_LINES_PER_CHUNK,
) -> list[ChunkRecord]:
    """Group log entries into bounded windows while preserving exact line provenance."""
    encoding = get_embedding_encoding()
    entries = _format_log_records(item)
    if not entries:
        raise ValueError(f"Log file has no records: {item.filename}")

    records: list[ChunkRecord] = []
    chunk_idx = 0
    header = f"Log File: {item.filename}\n"

    buf_lines: list[str] = []
    buf_nums: list[int] = []
    buf_ts: list[str] = []

    def flush() -> None:
        nonlocal chunk_idx
        if not buf_lines:
            return
        text = header + "\n".join(buf_lines)
        tok_count = len(encoding.encode(text))
        start_no = buf_nums[0]
        end_no = buf_nums[-1]
        source_ref = (
            f"{item.filename}:{start_no}"
            if start_no == end_no
            else f"{item.filename}:{start_no}-{end_no}"
        )
        records.append(
            ChunkRecord(
                chunk_index=chunk_idx,
                source_ref=source_ref,
                chunk_text=text,
                token_count=tok_count,
                metadata={
                    "chunk_index": chunk_idx,
                    "source_type": "LOG",
                    "filename": item.filename,
                    "start_line": start_no,
                    "end_line": end_no,
                    "start_timestamp_utc": buf_ts[0] if buf_ts else "",
                    "end_timestamp_utc": buf_ts[-1] if buf_ts else "",
                    "token_count": tok_count,
                },
            )
        )
        chunk_idx += 1
        buf_lines.clear()
        buf_nums.clear()
        buf_ts.clear()

    for line_no, text_line, ts in entries:
        candidate = header + "\n".join([*buf_lines, text_line])
        if buf_lines and (
            len(buf_lines) >= lines_per_chunk
            or len(encoding.encode(candidate)) > max_tokens
        ):
            flush()
        buf_lines.append(text_line)
        buf_nums.append(line_no)
        if ts:
            buf_ts.append(ts)

    flush()
    validate_chunks(records, max_tokens=max_tokens)
    return records
