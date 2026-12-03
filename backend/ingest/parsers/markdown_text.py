"""Lightweight parser for Markdown and plain-text documents.

Converts .md, .markdown, and .txt files into a structured DoclingDocument
without invoking Docling's heavy PDF/OCR pipeline, preserving heading hierarchy
for HybridChunker.
"""

from __future__ import annotations

import re
from pathlib import Path

from docling_core.types.doc import DocItemLabel, DoclingDocument

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def parse_markdown_or_text(path: Path) -> tuple[DoclingDocument, str]:
    """Parse a Markdown or TXT file into a DoclingDocument and normalized Markdown."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        raise ValueError(f"Document is empty: {path}")

    doc = DoclingDocument(name=path.name)
    is_markdown = path.suffix.lower() in {".md", ".markdown"}
    paragraph_lines: list[str] = []
    in_code_fence = False

    def flush_paragraph() -> None:
        if not paragraph_lines:
            return
        block = "\n".join(paragraph_lines).strip()
        paragraph_lines.clear()
        if block:
            doc.add_text(label=DocItemLabel.TEXT, text=block)

    for line in normalized.split("\n"):
        stripped = line.strip()
        if is_markdown and stripped.startswith("```"):
            in_code_fence = not in_code_fence
            paragraph_lines.append(line)
            continue

        if is_markdown and not in_code_fence:
            heading_match = _HEADING_RE.match(stripped)
            if heading_match:
                flush_paragraph()
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                doc.add_heading(text=title, level=level)
                continue

        if not stripped and not in_code_fence:
            flush_paragraph()
            continue

        paragraph_lines.append(line)

    flush_paragraph()

    exported = doc.export_to_markdown().strip()
    if not exported:
        exported = normalized

    return doc, exported + "\n"

