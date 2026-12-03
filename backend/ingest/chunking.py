"""Semantic and hierarchical chunking using Docling's HybridChunker."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import tiktoken
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.openai import OpenAITokenizer
from docling_core.types.doc import DocItemLabel, DoclingDocument

DEFAULT_MAX_TOKENS = 700
DEFAULT_OVERLAP_TOKENS = 80

_STRUCTURAL_LABELS = frozenset(
    {
        DocItemLabel.TABLE,
        DocItemLabel.LIST_ITEM,
        DocItemLabel.SECTION_HEADER,
        DocItemLabel.TITLE,
        DocItemLabel.CODE,
    }
)


class ChunkValidationError(ValueError):
    """Raised when generated chunks fail structural or metadata validation."""


@dataclass(slots=True)
class ChunkRecord:
    """Validated chunk ready for embedding and database insertion."""

    chunk_index: int
    source_ref: str
    chunk_text: str
    token_count: int
    metadata: dict[str, Any]
    is_structural_exception: bool = False


def get_embedding_encoding(encoding_name: str = "cl100k_base") -> tiktoken.Encoding:
    """Return a tiktoken Encoding for token-bounded semantic chunking."""
    return tiktoken.get_encoding(encoding_name)


def build_hybrid_chunker(
    max_tokens: int = DEFAULT_MAX_TOKENS,
    encoding_name: str = "cl100k_base",
) -> HybridChunker:
    """Construct a HybridChunker with bounded token sizing."""
    encoding = get_embedding_encoding(encoding_name)
    tokenizer = OpenAITokenizer(tokenizer=encoding, max_tokens=max_tokens)
    return HybridChunker(
        tokenizer=tokenizer,
        repeat_table_header=True,
        merge_peers=True,
    )


def _slugify_heading(heading: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
    return slug[:64] or "section"


def _build_chunk_source_ref(
    base_source_ref: str,
    page_numbers: list[int],
    headings: list[str],
) -> str:
    if page_numbers:
        if len(page_numbers) == 1:
            return f"{base_source_ref}#p{page_numbers[0]}"
        return f"{base_source_ref}#p{page_numbers[0]}-p{page_numbers[-1]}"
    if headings:
        return f"{base_source_ref}#section-{_slugify_heading(headings[-1])}"
    return base_source_ref


def _extract_provenance(
    chunk: Any,
) -> tuple[list[int], list[str], list[str], bool, bool]:
    """Extract real page numbers, headings, item refs, and structural flags."""
    meta = getattr(chunk, "meta", None)
    headings = list(getattr(meta, "headings", None) or [])
    doc_items = list(getattr(meta, "doc_items", None) or [])

    page_set: set[int] = set()
    item_refs: list[str] = []
    has_table = False
    has_structural = False

    for item in doc_items:
        ref = getattr(item, "self_ref", None)
        if isinstance(ref, str) and ref:
            item_refs.append(ref)

        label = getattr(item, "label", None)
        if label == DocItemLabel.TABLE:
            has_table = True
            has_structural = True
        elif label in _STRUCTURAL_LABELS:
            has_structural = True

        for prov in getattr(item, "prov", None) or []:
            page_no = getattr(prov, "page_no", None)
            if isinstance(page_no, int) and page_no > 0:
                page_set.add(page_no)

    return sorted(page_set), headings, item_refs, has_table, has_structural


def _apply_controlled_overlap(
    chunks_data: list[dict[str, Any]],
    encoding: tiktoken.Encoding,
    max_tokens: int,
    overlap_tokens: int,
) -> None:
    """Add bounded token overlap only between consecutive plain-text chunks."""
    if overlap_tokens <= 0 or len(chunks_data) < 2:
        return

    for idx in range(1, len(chunks_data)):
        prev = chunks_data[idx - 1]
        curr = chunks_data[idx]

        # Never overlap tables, lists, headings, or short semantic sections
        if prev["has_structural"] or curr["has_structural"]:
            continue
        if prev["token_count"] < max_tokens // 2:
            continue

        prev_tokens = encoding.encode(prev["raw_text"])
        if len(prev_tokens) <= overlap_tokens:
            continue

        tail_text = encoding.decode(prev_tokens[-overlap_tokens:]).strip()
        if not tail_text:
            continue

        candidate_text = f"{tail_text}\n{curr['text']}"
        candidate_tokens = len(encoding.encode(candidate_text))
        if candidate_tokens <= max_tokens:
            curr["text"] = candidate_text
            curr["token_count"] = candidate_tokens
            curr["has_overlap"] = True


def chunk_document(
    doc: DoclingDocument,
    source_ref: str,
    source_type: str = "DOC",
    max_tokens: int = DEFAULT_MAX_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
    encoding_name: str = "cl100k_base",
) -> list[ChunkRecord]:
    """Chunk a DoclingDocument semantically and attach validated provenance."""
    encoding = get_embedding_encoding(encoding_name)
    chunker = build_hybrid_chunker(max_tokens=max_tokens, encoding_name=encoding_name)

    raw_chunks = list(chunker.chunk(dl_doc=doc))
    if not raw_chunks:
        raise ChunkValidationError(f"Chunker produced zero chunks for {source_ref}")

    staged: list[dict[str, Any]] = []
    for chunk in raw_chunks:
        raw_text = (getattr(chunk, "text", "") or "").strip()
        contextualized = chunker.contextualize(chunk=chunk).strip()
        text = contextualized or raw_text
        if not text:
            continue

        token_count = len(encoding.encode(text))
        # Fall back to raw_text if heading prefix pushed a normal chunk over limit
        if token_count > max_tokens and raw_text:
            raw_tokens = len(encoding.encode(raw_text))
            if raw_tokens <= max_tokens:
                text = raw_text
                token_count = raw_tokens

        pages, headings, item_refs, has_table, has_structural = _extract_provenance(
            chunk
        )
        staged.append(
            {
                "text": text,
                "raw_text": raw_text or text,
                "token_count": token_count,
                "page_numbers": pages,
                "headings": headings,
                "docling_item_refs": item_refs,
                "has_table": has_table,
                "has_structural": has_structural,
                "has_overlap": False,
            }
        )

    _apply_controlled_overlap(
        staged,
        encoding=encoding,
        max_tokens=max_tokens,
        overlap_tokens=overlap_tokens,
    )

    records: list[ChunkRecord] = []
    for idx, entry in enumerate(staged):
        chunk_source_ref = _build_chunk_source_ref(
            source_ref, entry["page_numbers"], entry["headings"]
        )
        is_structural_exception = (
            entry["token_count"] > max_tokens and entry["has_table"]
        )
        metadata: dict[str, Any] = {
            "chunk_index": idx,
            "source_type": source_type,
            "page_numbers": entry["page_numbers"],
            "headings": entry["headings"],
            "token_count": entry["token_count"],
            "docling_item_refs": entry["docling_item_refs"],
            "has_overlap": entry["has_overlap"],
        }
        records.append(
            ChunkRecord(
                chunk_index=idx,
                source_ref=chunk_source_ref,
                chunk_text=entry["text"],
                token_count=entry["token_count"],
                metadata=metadata,
                is_structural_exception=is_structural_exception,
            )
        )

    validate_chunks(records, max_tokens=max_tokens)
    return records


def validate_chunks(
    chunks: list[ChunkRecord],
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> None:
    """Validate chunk integrity, ordering, metadata serializability, and token limits."""
    if not chunks:
        raise ChunkValidationError("Chunk list is empty")

    seen_texts: set[str] = set()
    for expected_idx, chunk in enumerate(chunks):
        if not chunk.chunk_text or not chunk.chunk_text.strip():
            raise ChunkValidationError(f"Chunk {expected_idx} has empty text")
        if chunk.chunk_index != expected_idx:
            raise ChunkValidationError(
                f"Expected chunk_index {expected_idx}, got {chunk.chunk_index}"
            )
        if not chunk.source_ref or not chunk.source_ref.strip():
            raise ChunkValidationError(f"Chunk {expected_idx} has empty source_ref")

        if chunk.token_count > max_tokens and not chunk.is_structural_exception:
            raise ChunkValidationError(
                f"Chunk {expected_idx} ({chunk.source_ref}) exceeds max_tokens "
                f"({chunk.token_count} > {max_tokens})"
            )

        if chunk.chunk_text in seen_texts:
            raise ChunkValidationError(
                f"Duplicate chunk text detected at index {expected_idx} ({chunk.source_ref})"
            )
        seen_texts.add(chunk.chunk_text)

        try:
            json.dumps(chunk.metadata)
        except TypeError as exc:
            raise ChunkValidationError(
                f"Chunk {expected_idx} metadata is not JSON-serializable: {exc}"
            ) from exc

