"""End-to-end multi-source ingestion pipeline and CLI for MWI Intelligence Copilot."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import DocumentChunk, SourceDocument
from ingest.chunking import ChunkRecord, ChunkValidationError, chunk_document
from ingest.embeddings import EmbeddingClient, EmbeddingError
from ingest.parsers.documents import (
    ConversionError,
    ConvertedDocument,
    DocumentDiscoveryItem,
    build_docling_converter,
    convert_document,
    discover_documents,
)
from ingest.parsers.emails import (
    chunk_email,
    discover_email_attachments,
    parse_emails,
)
from ingest.parsers.logs import chunk_log_file, discover_log_files
from ingest.parsers.slack import chunk_slack_channel, parse_slack

logger = structlog.get_logger(__name__)

SUPPORTED_SOURCE_TYPES = ("DOC", "EMAIL", "SLACK", "LOG")


@dataclass(slots=True)
class IngestionReport:
    """Summary of an ingestion or dry-run execution."""

    dry_run: bool
    discovered: int = 0
    converted: int = 0
    conversion_failures: int = 0
    skipped: int = 0
    ingested: int = 0
    chunks_generated: int = 0
    total_tokens: int = 0
    max_chunk_tokens: int = 0
    embedding_batches: int = 0
    successful_embeddings: int = 0
    failed_batches: int = 0
    by_source_type: dict[str, dict[str, int]] = field(default_factory=dict)
    generation_model: str = field(
        default_factory=lambda: settings.gemini_generation_model
    )
    embedding_provider: str = "Google Gemini"
    embedding_model: str = field(
        default_factory=lambda: settings.gemini_embedding_model
    )
    embedding_dimensions: int = field(
        default_factory=lambda: settings.gemini_embedding_dimensions
    )
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def avg_chunk_tokens(self) -> float:
        if self.chunks_generated == 0:
            return 0.0
        return self.total_tokens / self.chunks_generated

    def record_stat(self, source_type: str, key: str, delta: int = 1) -> None:
        bucket = self.by_source_type.setdefault(
            source_type, {"discovered": 0, "ingested": 0, "skipped": 0, "chunks": 0}
        )
        bucket[key] = bucket.get(key, 0) + delta


def build_database_url(raw_url: str | None = None) -> URL:
    """Normalize PostgreSQL URL to use psycopg v3 driver."""
    url = make_url(raw_url or settings.require_database_url())
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg")
    return url


def create_db_engine(raw_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine for ingestion writes."""
    return create_engine(build_database_url(raw_url), pool_pre_ping=True)


def _upsert_source_and_chunks(
    session: Session,
    *,
    source_type: str,
    source_ref: str,
    display_name: str,
    sha256: str,
    department_acl: list[str] | None,
    source_metadata: dict[str, Any],
    chunks: list[ChunkRecord],
    vectors: list[list[float]],
    skip_existing: bool,
    force: bool,
    max_chunks: int | None,
) -> bool:
    """Persist SourceDocument and DocumentChunk rows idempotently."""
    if len(chunks) != len(vectors):
        raise ValueError(
            f"Chunk count ({len(chunks)}) does not match embedding count ({len(vectors)})"
        )

    existing = session.execute(
        select(SourceDocument).where(
            SourceDocument.source_type == source_type,
            SourceDocument.source_ref == source_ref,
        )
    ).scalar_one_or_none()

    if existing is not None:
        if max_chunks is not None:
            raise ValueError(
                f"Refusing to overwrite existing source '{source_ref}' with "
                "--max-chunks set (would truncate existing database chunks)."
            )
        if skip_existing and not force and existing.sha256 == sha256:
            return False

        existing.display_name = display_name
        existing.sha256 = sha256
        if department_acl is not None:
            existing.department_acl = department_acl
        existing.source_metadata = {
            **(existing.source_metadata or {}),
            **source_metadata,
        }
        session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == existing.id)
        )
        source_doc = existing
    else:
        source_doc = SourceDocument(
            source_type=source_type,
            source_ref=source_ref,
            display_name=display_name,
            sha256=sha256,
            department_acl=department_acl if department_acl is not None else [],
            source_metadata=source_metadata,
        )
        session.add(source_doc)
        session.flush()

    for chunk, vector in zip(chunks, vectors, strict=True):
        session.add(
            DocumentChunk(
                document_id=source_doc.id,
                chunk_index=chunk.chunk_index,
                source_ref=chunk.source_ref,
                chunk_text=chunk.chunk_text,
                embedding=vector,
                chunk_metadata=chunk.metadata,
            )
        )

    return True


def _upsert_document_and_chunks(
    session: Session,
    converted: ConvertedDocument,
    chunks: list[ChunkRecord],
    vectors: list[list[float]],
    *,
    skip_existing: bool,
    force: bool,
    max_chunks: int | None,
    department_acl: list[str] | None = None,
) -> bool:
    """Backward-compatible wrapper for DOC source upserts."""
    item = converted.item
    return _upsert_source_and_chunks(
        session,
        source_type=item.source_type,
        source_ref=item.source_ref,
        display_name=item.display_name,
        sha256=converted.sha256,
        department_acl=department_acl,
        source_metadata={
            "markdown_path": str(converted.markdown_path),
            "original_path": str(item.path),
        },
        chunks=chunks,
        vectors=vectors,
        skip_existing=skip_existing,
        force=force,
        max_chunks=max_chunks,
    )


def _persist_unit(
    *,
    report: IngestionReport,
    source_type: str,
    source_ref: str,
    display_name: str,
    sha256: str,
    department_acl: list[str] | None,
    source_metadata: dict[str, Any],
    chunks: list[ChunkRecord],
    dry_run: bool,
    skip_existing: bool,
    force: bool,
    max_chunks: int | None,
    engine: Engine | None,
    embedder: EmbeddingClient | None,
) -> None:
    if max_chunks is not None and len(chunks) > max_chunks:
        chunks = chunks[:max_chunks]
        report.warnings.append(
            f"Truncated chunks to --max-chunks={max_chunks} for {source_ref}"
        )

    report.chunks_generated += len(chunks)
    report.record_stat(source_type, "chunks", len(chunks))
    chunk_tokens = [c.token_count for c in chunks]
    report.total_tokens += sum(chunk_tokens)
    report.max_chunk_tokens = max(report.max_chunk_tokens, max(chunk_tokens))

    if dry_run:
        return

    assert engine is not None
    assert embedder is not None

    try:
        with Session(engine) as session:
            if skip_existing and not force:
                existing_sha = session.execute(
                    select(SourceDocument.sha256).where(
                        SourceDocument.source_type == source_type,
                        SourceDocument.source_ref == source_ref,
                    )
                ).scalar_one_or_none()
                if existing_sha is not None and existing_sha == sha256:
                    report.skipped += 1
                    report.record_stat(source_type, "skipped", 1)
                    logger.info(
                        "source_skipped_unchanged",
                        source_type=source_type,
                        source_ref=source_ref,
                    )
                    return

            try:
                vectors = embedder.embed_texts([c.chunk_text for c in chunks])
            finally:
                report.embedding_batches += embedder.last_batch_count
                report.failed_batches += embedder.last_failed_batches
            report.successful_embeddings += len(vectors)

            written = _upsert_source_and_chunks(
                session,
                source_type=source_type,
                source_ref=source_ref,
                display_name=display_name,
                sha256=sha256,
                department_acl=department_acl,
                source_metadata=source_metadata,
                chunks=chunks,
                vectors=vectors,
                skip_existing=skip_existing,
                force=force,
                max_chunks=max_chunks,
            )
            session.commit()
            if written:
                report.ingested += 1
                report.record_stat(source_type, "ingested", 1)
                logger.info(
                    "source_ingested",
                    source_type=source_type,
                    source_ref=source_ref,
                    chunks=len(chunks),
                )
            else:
                report.skipped += 1
                report.record_stat(source_type, "skipped", 1)
    except (EmbeddingError, SQLAlchemyError, ValueError) as exc:
        report.errors.append(
            f"Database/embedding failed for {source_type}:{source_ref}: {exc}"
        )
        logger.error(
            "ingestion_failed",
            source_type=source_type,
            source_ref=source_ref,
            error=str(exc),
        )


def run_ingestion(
    *,
    data_dir: Path,
    processed_dir: Path,
    source_ref: str | None = None,
    source_type: str | None = None,
    all_docs: bool = False,
    dry_run: bool = False,
    skip_existing: bool = False,
    force: bool = False,
    max_chunks: int | None = None,
    engine: Engine | None = None,
    embedding_client: EmbeddingClient | None = None,
    converter_fn: Callable[[DocumentDiscoveryItem, Path], ConvertedDocument]
    | None = None,
) -> IngestionReport:
    """Execute the multi-source ingestion pipeline."""
    if force and skip_existing:
        raise ValueError("--force and --skip-existing cannot be used together")
    if not all_docs and not source_ref:
        raise ValueError("Specify either --all or --source-ref <ref>")
    if source_type is not None and source_type not in SUPPORTED_SOURCE_TYPES:
        raise ValueError(
            f"Unsupported source_type '{source_type}'. Supported: {SUPPORTED_SOURCE_TYPES}"
        )
    if max_chunks is not None and max_chunks <= 0:
        raise ValueError("--max-chunks must be a positive integer")

    target_types = (source_type,) if source_type else SUPPORTED_SOURCE_TYPES
    report = IngestionReport(dry_run=dry_run)

    active_engine = None if dry_run else (engine or create_db_engine())
    active_embedder = None if dry_run else (embedding_client or EmbeddingClient())

    # 1. Documents (+ email attachments when DOC is targeted)
    if "DOC" in target_types:
        doc_items = discover_documents(data_dir=data_dir, source_ref_filter=source_ref)
        att_pairs: list[tuple[DocumentDiscoveryItem, list[str], list[str]]] = []
        if (data_dir / "emails" / "emails.json").is_file():
            all_emails = parse_emails(data_dir)
            for item, acl, parents in discover_email_attachments(data_dir, all_emails):
                if (
                    source_ref
                    and item.source_ref != source_ref
                    and item.display_name != source_ref
                ):
                    continue
                att_pairs.append((item, acl, parents))

        all_doc_entries: list[
            tuple[DocumentDiscoveryItem, list[str], dict[str, Any]]
        ] = [(item, [], {}) for item in doc_items] + [
            (item, acl, {"parent_email_ids": parents})
            for item, acl, parents in att_pairs
        ]

        shared_converter = None if converter_fn else build_docling_converter()
        for item, acl, extra_meta in all_doc_entries:
            report.discovered += 1
            report.record_stat("DOC", "discovered", 1)
            try:
                converted = (
                    converter_fn(item, processed_dir)
                    if converter_fn is not None
                    else convert_document(
                        item, processed_dir=processed_dir, converter=shared_converter
                    )
                )
                report.converted += 1
            except ConversionError as exc:
                report.conversion_failures += 1
                report.errors.append(str(exc))
                logger.error(
                    "conversion_failed", source_ref=item.source_ref, error=str(exc)
                )
                continue

            try:
                chunks = chunk_document(
                    converted.docling_document,
                    source_ref=item.source_ref,
                    source_type="DOC",
                )
            except (ChunkValidationError, ValueError) as exc:
                report.errors.append(f"Chunking failed for {item.source_ref}: {exc}")
                continue

            _persist_unit(
                report=report,
                source_type="DOC",
                source_ref=item.source_ref,
                display_name=item.display_name,
                sha256=converted.sha256,
                department_acl=acl,
                source_metadata={
                    "markdown_path": str(converted.markdown_path),
                    "original_path": str(item.path),
                    **extra_meta,
                },
                chunks=chunks,
                dry_run=dry_run,
                skip_existing=skip_existing,
                force=force,
                max_chunks=max_chunks,
                engine=active_engine,
                embedder=active_embedder,
            )

    # 2. Emails
    if "EMAIL" in target_types and (data_dir / "emails" / "emails.json").is_file():
        emails = parse_emails(data_dir, source_ref_filter=source_ref)
        for em in emails:
            report.discovered += 1
            report.record_stat("EMAIL", "discovered", 1)
            try:
                chunks = chunk_email(em)
                report.converted += 1
            except (ChunkValidationError, ValueError) as exc:
                report.conversion_failures += 1
                report.errors.append(f"Email chunking failed for {em.email_id}: {exc}")
                continue

            _persist_unit(
                report=report,
                source_type="EMAIL",
                source_ref=em.email_id,
                display_name=em.subject or em.email_id,
                sha256=em.sha256,
                department_acl=em.department_acl,
                source_metadata={
                    "thread_id": em.thread_id,
                    "timestamp_utc": em.timestamp_utc,
                    "sender": em.sender,
                    "attachments": em.attachments,
                },
                chunks=chunks,
                dry_run=dry_run,
                skip_existing=skip_existing,
                force=force,
                max_chunks=max_chunks,
                engine=active_engine,
                embedder=active_embedder,
            )

    # 3. Slack
    if "SLACK" in target_types and (data_dir / "slack" / "messages.json").is_file():
        bundles = parse_slack(data_dir, source_ref_filter=source_ref)
        for bundle in bundles:
            report.discovered += 1
            report.record_stat("SLACK", "discovered", 1)
            try:
                chunks = chunk_slack_channel(bundle)
                report.converted += 1
            except (ChunkValidationError, ValueError) as exc:
                report.conversion_failures += 1
                report.errors.append(
                    f"Slack chunking failed for {bundle.channel_id}: {exc}"
                )
                continue

            _persist_unit(
                report=report,
                source_type="SLACK",
                source_ref=bundle.channel_id,
                display_name=bundle.channel_name,
                sha256=bundle.sha256,
                department_acl=bundle.department_acl,
                source_metadata={
                    "channel_name": bundle.channel_name,
                    "is_private": bundle.is_private,
                    "message_count": len(bundle.messages),
                },
                chunks=chunks,
                dry_run=dry_run,
                skip_existing=skip_existing,
                force=force,
                max_chunks=max_chunks,
                engine=active_engine,
                embedder=active_embedder,
            )

    # 4. Logs
    if "LOG" in target_types and (data_dir / "logs").is_dir():
        log_files = discover_log_files(data_dir, source_ref_filter=source_ref)
        for lf in log_files:
            report.discovered += 1
            report.record_stat("LOG", "discovered", 1)
            try:
                chunks = chunk_log_file(lf)
                report.converted += 1
            except (ChunkValidationError, ValueError) as exc:
                report.conversion_failures += 1
                report.errors.append(f"Log chunking failed for {lf.filename}: {exc}")
                continue

            _persist_unit(
                report=report,
                source_type="LOG",
                source_ref=lf.filename,
                display_name=lf.filename,
                sha256=lf.sha256,
                department_acl=[],
                source_metadata={"original_path": str(lf.path)},
                chunks=chunks,
                dry_run=dry_run,
                skip_existing=skip_existing,
                force=force,
                max_chunks=max_chunks,
                engine=active_engine,
                embedder=active_embedder,
            )

    if report.discovered == 0:
        msg = (
            f"No matching sources found for source_ref='{source_ref}'"
            if source_ref
            else f"No supported sources found in {data_dir}"
        )
        report.warnings.append(msg)

    return report


def format_report(report: IngestionReport) -> str:
    """Format an IngestionReport for CLI output."""
    mode = "DRY-RUN" if report.dry_run else "INGESTION"
    lines = [
        f"=== {mode} REPORT ===",
        f"Sources discovered:            {report.discovered}",
        f"Converted / parsed:            {report.converted}",
        f"Conversion failures:           {report.conversion_failures}",
        f"Sources skipped:               {report.skipped}",
        f"Sources ingested (DB):         {report.ingested}",
        f"Chunks generated:              {report.chunks_generated}",
        f"Average chunk tokens:          {report.avg_chunk_tokens:.1f}",
        f"Maximum chunk tokens:          {report.max_chunk_tokens}",
        f"Estimated chunk tokens:        {report.total_tokens} (estimate only; not actual API billing)",
        f"Generation model:              {report.generation_model}",
        f"Embedding provider:            {report.embedding_provider}",
        f"Embedding model:               {report.embedding_model} ({report.embedding_dimensions}d)",
        f"Embedding API batches:         {report.embedding_batches} (failed: {report.failed_batches})",
        f"Successful embeddings:         {report.successful_embeddings}",
        f"Database insertion status:     {'SKIPPED (dry-run)' if report.dry_run else ('COMMITTED' if report.ingested > 0 and not report.errors else 'FAILED / NO WRITES')}",
    ]
    if report.by_source_type:
        lines.append("By source type:")
        for st, stats in sorted(report.by_source_type.items()):
            lines.append(
                f"  - {st}: discovered={stats['discovered']}, ingested={stats['ingested']}, "
                f"skipped={stats['skipped']}, chunks={stats['chunks']}"
            )
    if report.warnings:
        lines.append("Warnings:")
        lines.extend(f"  - {w}" for w in report.warnings)
    if report.errors:
        lines.append("Errors:")
        lines.extend(f"  - {e}" for e in report.errors)
    return "\n".join(lines)


def _default_data_dir() -> Path:
    mwi_dir = Path(__file__).resolve().parents[1] / "data" / "mwi_dataset"
    if mwi_dir.is_dir():
        return mwi_dir
    repo_data = Path(__file__).resolve().parents[2] / "data"
    return repo_data if repo_data.exists() else Path("data")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m ingest.chunk_and_embed",
        description="Ingest MWI dataset sources into chunks, Gemini embeddings, and Postgres.",
    )
    parser.add_argument(
        "--source-ref",
        help="Process a single source by source_ref or filename.",
    )
    parser.add_argument(
        "--source-type",
        choices=SUPPORTED_SOURCE_TYPES,
        default=None,
        help="Restrict processing to one source type (DOC, EMAIL, SLACK, LOG).",
    )
    parser.add_argument(
        "--max-chunks",
        type=int,
        default=None,
        help="Limit chunks processed per source (testing / dry-run).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_docs",
        help="Process all eligible sources in the dataset directory.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run discovery, conversion, and chunking without Gemini API or DB writes.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip unchanged sources already present in source_documents.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force reprocessing even if SHA-256 has not changed.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Root dataset directory (default: backend/data/mwi_dataset).",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=None,
        help="Directory for normalized Markdown artifacts (default: backend/data/processed).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    default_proc = Path(__file__).resolve().parents[1] / "data" / "processed"
    processed_dir = args.processed_dir or default_proc

    try:
        report = run_ingestion(
            data_dir=args.data_dir,
            processed_dir=processed_dir,
            source_ref=args.source_ref,
            source_type=args.source_type,
            all_docs=args.all_docs,
            dry_run=args.dry_run,
            skip_existing=args.skip_existing,
            force=args.force,
            max_chunks=args.max_chunks,
        )
    except (ValueError, NotImplementedError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(format_report(report))
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
