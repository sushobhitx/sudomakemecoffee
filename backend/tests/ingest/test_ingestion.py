from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.database.models import DocumentChunk, SourceDocument
from ingest.chunk_and_embed import (
    _upsert_document_and_chunks,
    format_report,
    main,
    run_ingestion,
)
from ingest.chunking import ChunkRecord
from ingest.parsers.documents import ConvertedDocument, DocumentDiscoveryItem


def _make_converted(
    tmp_path: Path, name: str = "policy.md", sha: str = "abc123"
) -> ConvertedDocument:
    src = tmp_path / name
    src.write_text("# Policy\n\nAll payouts are in INR.\n", encoding="utf-8")
    md_out = tmp_path / "processed" / f"{name}.md"
    from docling_core.types.doc import DocItemLabel, DoclingDocument

    doc = DoclingDocument(name=name)
    doc.add_heading(text="Policy", level=1)
    doc.add_text(label=DocItemLabel.TEXT, text="All payouts are in INR.")
    return ConvertedDocument(
        item=DocumentDiscoveryItem(path=src, source_ref=name, display_name=name),
        sha256=sha,
        docling_document=doc,
        markdown_text="# Policy\n\nAll payouts are in INR.\n",
        markdown_path=md_out,
    )


def test_cli_rejects_conflicting_flags_and_missing_target(tmp_path: Path) -> None:
    assert (
        main(["--force", "--skip-existing", "--all", "--data-dir", str(tmp_path)]) == 2
    )
    assert main(["--data-dir", str(tmp_path)]) == 2


def test_dry_run_skips_embeddings_and_db_writes(tmp_path: Path) -> None:
    docs_dir = tmp_path / "documents"
    docs_dir.mkdir()
    (docs_dir / "incident.md").write_text(
        "# Incident Report\n\nRTMP ingest recovered at 14:20:00Z.\n",
        encoding="utf-8",
    )

    report = run_ingestion(
        data_dir=tmp_path,
        processed_dir=tmp_path / "processed",
        all_docs=True,
        dry_run=True,
    )

    assert report.dry_run is True
    assert report.discovered == 1
    assert report.converted == 1
    assert report.ingested == 0
    assert report.chunks_generated >= 1
    assert report.total_tokens > 0
    rendered = format_report(report)
    assert "DRY-RUN REPORT" in rendered
    assert "estimate only" in rendered


def test_upsert_idempotency_skip_and_replace(tmp_path: Path) -> None:
    converted = _make_converted(tmp_path, sha="sha-v1")
    chunks = [
        ChunkRecord(
            0,
            "policy.md#section-policy",
            "Policy\nAll payouts are in INR.",
            8,
            {"chunk_index": 0},
        ),
    ]
    vectors = [[0.1] * 1536]

    # 1. Insert new document
    session_new = MagicMock()
    session_new.execute.return_value.scalar_one_or_none.return_value = None
    written = _upsert_document_and_chunks(
        session_new,
        converted,
        chunks,
        vectors,
        skip_existing=False,
        force=False,
        max_chunks=None,
    )
    assert written is True
    added_objs = [call.args[0] for call in session_new.add.call_args_list]
    src_obj = next(o for o in added_objs if isinstance(o, SourceDocument))
    chunk_objs = [o for o in added_objs if isinstance(o, DocumentChunk)]
    assert src_obj.department_acl == []  # fail-closed default
    assert len(chunk_objs) == 1

    # 2. Skip unchanged when --skip-existing
    existing = SourceDocument(
        id=uuid4(),
        source_type="DOC",
        source_ref="policy.md",
        display_name="policy.md",
        sha256="sha-v1",
        department_acl=["Finance"],
        source_metadata={},
    )
    session_skip = MagicMock()
    session_skip.execute.return_value.scalar_one_or_none.return_value = existing
    written_skip = _upsert_document_and_chunks(
        session_skip,
        converted,
        chunks,
        vectors,
        skip_existing=True,
        force=False,
        max_chunks=None,
    )
    assert written_skip is False
    session_skip.add.assert_not_called()

    # 3. Replace chunks when the source has no updated ACL metadata
    converted_v2 = _make_converted(tmp_path, sha="sha-v2")
    session_update = MagicMock()
    session_update.execute.return_value.scalar_one_or_none.return_value = existing
    written_update = _upsert_document_and_chunks(
        session_update,
        converted_v2,
        chunks,
        vectors,
        skip_existing=True,
        force=False,
        max_chunks=None,
    )
    assert written_update is True
    assert existing.sha256 == "sha-v2"
    assert existing.department_acl == ["Finance"]
    assert session_update.execute.call_count == 2  # select + delete old chunks

    # 4. Replace the ACL when the source supplies updated membership
    converted_v3 = _make_converted(tmp_path, sha="sha-v3")
    session_acl_update = MagicMock()
    session_acl_update.execute.return_value.scalar_one_or_none.return_value = existing
    written_acl_update = _upsert_document_and_chunks(
        session_acl_update,
        converted_v3,
        chunks,
        vectors,
        skip_existing=False,
        force=False,
        max_chunks=None,
        department_acl=["Legal"],
    )
    assert written_acl_update is True
    assert existing.department_acl == ["Legal"]


def test_upsert_refuses_max_chunks_overwrite_on_existing_source(tmp_path: Path) -> None:
    converted = _make_converted(tmp_path, sha="sha-v1")
    existing = SourceDocument(
        id=uuid4(),
        source_type="DOC",
        source_ref="policy.md",
        display_name="policy.md",
        sha256="sha-v1",
        department_acl=[],
        source_metadata={},
    )
    session = MagicMock()
    session.execute.return_value.scalar_one_or_none.return_value = existing

    with pytest.raises(ValueError, match="Refusing to overwrite existing source"):
        _upsert_document_and_chunks(
            session,
            converted,
            [ChunkRecord(0, "policy.md", "text", 1, {})],
            [[0.1] * 1536],
            skip_existing=False,
            force=True,
            max_chunks=1,
        )
