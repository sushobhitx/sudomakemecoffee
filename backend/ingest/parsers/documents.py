"""Document discovery, Docling conversion, and Markdown export."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import structlog
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter
from docling_core.types.doc import DoclingDocument

from ingest.parsers.markdown_text import parse_markdown_or_text

logger = structlog.get_logger(__name__)

DOCLING_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".docx", ".html", ".htm"})
MARKDOWN_TEXT_EXTENSIONS: frozenset[str] = frozenset({".md", ".markdown", ".txt"})
SUPPORTED_DOC_EXTENSIONS: frozenset[str] = DOCLING_EXTENSIONS | MARKDOWN_TEXT_EXTENSIONS

_DOCLING_ALLOWED_FORMATS = [
    InputFormat.PDF,
    InputFormat.DOCX,
    InputFormat.HTML,
]


class ConversionError(Exception):
    """Raised when a source document cannot be converted or exported."""


@dataclass(frozen=True, slots=True)
class DocumentDiscoveryItem:
    """Discovered source file and its canonical project source reference."""

    path: Path
    source_ref: str
    display_name: str
    source_type: str = "DOC"


@dataclass(slots=True)
class ConvertedDocument:
    """Result of converting a source document and exporting normalized Markdown."""

    item: DocumentDiscoveryItem
    sha256: str
    docling_document: DoclingDocument
    markdown_text: str
    markdown_path: Path


def compute_sha256(path: Path) -> str:
    """Compute hex SHA-256 checksum for a file without loading it all in memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_source_ref(path: Path, data_root: Path) -> str:
    """Derive a stable source_ref relative to the dataset directory."""
    resolved_path = path.resolve()
    resolved_root = data_root.resolve()
    try:
        rel = resolved_path.relative_to(resolved_root)
    except ValueError:
        return resolved_path.name

    parts = rel.parts
    # If files live under data/original/<...> or data/documents/<...>, strip top bucket
    if len(parts) > 1 and parts[0] in {"original", "documents"}:
        return Path(*parts[1:]).as_posix()
    return rel.as_posix()


def processed_markdown_path(
    item: DocumentDiscoveryItem,
    processed_dir: Path,
) -> Path:
    """Compute a deterministic, collision-free Markdown output path."""
    rel = Path(item.source_ref)
    ext_tag = item.path.suffix.lstrip(".").lower() or "bin"
    ref_hash = hashlib.sha256(item.source_ref.encode("utf-8")).hexdigest()[:8]
    filename = f"{rel.stem}__{ext_tag}_{ref_hash}.md"
    return processed_dir / rel.parent / filename


def discover_documents(
    data_dir: Path,
    source_ref_filter: str | None = None,
) -> list[DocumentDiscoveryItem]:
    """Discover supported DOC files under data_dir (skipping processed/ and non-doc dirs)."""
    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory does not exist: {data_dir}")

    # Prefer data/documents or data/original if present; otherwise scan data_dir
    search_roots: list[Path] = []
    for candidate in (data_dir / "documents", data_dir / "original"):
        if candidate.is_dir():
            search_roots.append(candidate)
    if not search_roots:
        search_roots.append(data_dir)

    items: list[DocumentDiscoveryItem] = []
    seen_refs: set[str] = set()

    for root in search_roots:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            # Never re-ingest generated processed/ artifacts or hidden files
            if any(part.startswith(".") or part == "processed" for part in path.parts):
                continue
            if path.suffix.lower() not in SUPPORTED_DOC_EXTENSIONS:
                continue

            source_ref = resolve_source_ref(path, data_dir)
            if (
                source_ref_filter
                and source_ref != source_ref_filter
                and path.name != source_ref_filter
            ):
                continue
            if source_ref in seen_refs:
                continue
            seen_refs.add(source_ref)
            items.append(
                DocumentDiscoveryItem(
                    path=path,
                    source_ref=source_ref,
                    display_name=path.name,
                    source_type="DOC",
                )
            )

    return items


def build_docling_converter() -> DocumentConverter:
    """Create a configured Docling DocumentConverter for PDF, DOCX, and HTML."""
    return DocumentConverter(allowed_formats=_DOCLING_ALLOWED_FORMATS)


def convert_document(
    item: DocumentDiscoveryItem,
    processed_dir: Path,
    converter: DocumentConverter | None = None,
) -> ConvertedDocument:
    """Convert a source document to DoclingDocument and save normalized Markdown."""
    if not item.path.exists():
        raise ConversionError(f"Missing source file: {item.path}")

    ext = item.path.suffix.lower()
    if ext not in SUPPORTED_DOC_EXTENSIONS:
        raise ConversionError(
            f"Unsupported file extension '{ext}' for {item.source_ref}"
        )

    sha256 = compute_sha256(item.path)

    try:
        if ext in MARKDOWN_TEXT_EXTENSIONS:
            docling_doc, markdown_text = parse_markdown_or_text(item.path)
        else:
            active_converter = converter or build_docling_converter()
            result = active_converter.convert(item.path)
            docling_doc = result.document
            markdown_text = docling_doc.export_to_markdown().strip()
            if not markdown_text:
                raise ConversionError(
                    f"Converted document produced empty Markdown: {item.source_ref}"
                )
            markdown_text = f"{markdown_text}\n"
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(f"Failed converting {item.source_ref}: {exc}") from exc

    out_path = processed_markdown_path(item, processed_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Prepend a lightweight provenance comment? Keep pure Markdown body and
    # rely on deterministic path + DB metadata so Markdown stays clean.
    out_path.write_text(markdown_text, encoding="utf-8")

    logger.info(
        "document_converted",
        source_ref=item.source_ref,
        markdown_path=str(out_path),
        sha256=sha256[:12],
    )

    return ConvertedDocument(
        item=item,
        sha256=sha256,
        docling_document=docling_doc,
        markdown_text=markdown_text,
        markdown_path=out_path,
    )
