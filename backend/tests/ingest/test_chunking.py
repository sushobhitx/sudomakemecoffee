from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import docx
import pytest
from docling_core.types.doc import DocItemLabel, DoclingDocument, TableCell, TableData
from docling_core.types.doc.document import BoundingBox, ProvenanceItem

from ingest.chunking import (
    ChunkRecord,
    ChunkValidationError,
    chunk_document,
    get_embedding_encoding,
    validate_chunks,
)
from ingest.parsers.documents import (
    ConversionError,
    DocumentDiscoveryItem,
    convert_document,
    discover_documents,
    processed_markdown_path,
)


def test_discover_and_convert_html_and_markdown(tmp_path: Path) -> None:
    docs_dir = tmp_path / "documents"
    docs_dir.mkdir()
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()

    html_file = docs_dir / "policy.html"
    html_file.write_text(
        "<html><body><h1>Payout Policy</h1><p>All payouts are in INR.</p></body></html>",
        encoding="utf-8",
    )
    md_file = docs_dir / "runbook.md"
    md_file.write_text(
        "# Streaming Runbook\n\nCheck RTMP ingest logs in UTC.\n",
        encoding="utf-8",
    )
    # Ignored file inside processed/
    (processed_dir / "stale.md").write_text("# Old", encoding="utf-8")

    items = discover_documents(tmp_path)
    refs = [item.source_ref for item in items]
    assert refs == ["policy.html", "runbook.md"]

    for item in items:
        converted = convert_document(item, processed_dir=processed_dir)
        assert converted.markdown_path.exists()
        assert "processed" in converted.markdown_path.parts
        assert item.path.exists()  # original preserved


def test_convert_docx_document(tmp_path: Path) -> None:
    docs_dir = tmp_path / "documents"
    docs_dir.mkdir()
    processed_dir = tmp_path / "processed"

    docx_path = docs_dir / "creator_sop.docx"
    word_doc = docx.Document()
    word_doc.add_heading("Creator Tier Rules", level=1)
    word_doc.add_paragraph("Partner creators receive tier-based ad revenue splits.")
    word_doc.save(str(docx_path))

    item = DocumentDiscoveryItem(
        path=docx_path,
        source_ref="creator_sop.docx",
        display_name="creator_sop.docx",
    )
    converted = convert_document(item, processed_dir=processed_dir)
    assert "Creator Tier Rules" in converted.markdown_text
    assert "Partner creators" in converted.markdown_text


def test_convert_pdf_via_docling_converter_mock(tmp_path: Path) -> None:
    pdf_path = tmp_path / "monetization.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 mock")
    processed_dir = tmp_path / "processed"

    doc = DoclingDocument(name="monetization.pdf")
    doc.add_heading(text="Monetization", level=1)
    doc.add_text(label=DocItemLabel.TEXT, text="Gems are prepaid in INR.")

    mock_converter = MagicMock()
    mock_converter.convert.return_value = MagicMock(document=doc)

    item = DocumentDiscoveryItem(
        path=pdf_path,
        source_ref="monetization.pdf",
        display_name="monetization.pdf",
    )
    converted = convert_document(
        item, processed_dir=processed_dir, converter=mock_converter
    )
    assert "Monetization" in converted.markdown_text
    assert "Gems are prepaid in INR." in converted.markdown_text
    mock_converter.convert.assert_called_once_with(pdf_path)


def test_convert_unsupported_and_missing_files(tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    missing = DocumentDiscoveryItem(
        path=tmp_path / "missing.pdf",
        source_ref="missing.pdf",
        display_name="missing.pdf",
    )
    with pytest.raises(ConversionError, match="Missing source file"):
        convert_document(missing, processed_dir=processed_dir)

    unsupported_path = tmp_path / "archive.zip"
    unsupported_path.write_bytes(b"PK\x03\x04")
    unsupported = DocumentDiscoveryItem(
        path=unsupported_path,
        source_ref="archive.zip",
        display_name="archive.zip",
    )
    with pytest.raises(ConversionError, match="Unsupported file extension"):
        convert_document(unsupported, processed_dir=processed_dir)


def test_deterministic_collision_free_markdown_paths(tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    pdf_item = DocumentDiscoveryItem(
        path=tmp_path / "policy.pdf",
        source_ref="policy.pdf",
        display_name="policy.pdf",
    )
    docx_item = DocumentDiscoveryItem(
        path=tmp_path / "policy.docx",
        source_ref="policy.docx",
        display_name="policy.docx",
    )
    p1 = processed_markdown_path(pdf_item, processed_dir)
    p2 = processed_markdown_path(docx_item, processed_dir)
    assert p1 != p2
    assert p1 == processed_markdown_path(pdf_item, processed_dir)


def test_chunk_document_preserves_headings_tables_and_provenance() -> None:
    doc = DoclingDocument(name="MWI_Policy.pdf")
    prov_p2 = ProvenanceItem(
        page_no=2,
        bbox=BoundingBox(l=0, t=0, r=100, b=20),
        charspan=(0, 10),
    )
    doc.add_heading(text="Creator Monetization", level=1, prov=prov_p2)
    doc.add_text(
        label=DocItemLabel.TEXT,
        text="Partner creators must complete KYC before INR payouts.",
        prov=prov_p2,
    )

    table_data = TableData(
        num_rows=2,
        num_cols=2,
        table_cells=[
            TableCell(
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                text="Tier",
                column_header=True,
            ),
            TableCell(
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=1,
                end_col_offset_idx=2,
                text="Share",
                column_header=True,
            ),
            TableCell(
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                text="Partner",
            ),
            TableCell(
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=1,
                end_col_offset_idx=2,
                text="70%",
            ),
        ],
    )
    doc.add_table(data=table_data, prov=prov_p2)

    chunks = chunk_document(doc, source_ref="MWI_Policy.pdf", max_tokens=700)
    assert len(chunks) >= 1
    first = chunks[0]
    assert first.chunk_index == 0
    assert first.source_ref == "MWI_Policy.pdf#p2"
    assert first.metadata["page_numbers"] == [2]
    assert "Creator Monetization" in first.metadata["headings"]
    assert first.metadata["source_type"] == "DOC"
    assert len(first.metadata["docling_item_refs"]) >= 1
    json.dumps(first.metadata)


def test_chunk_document_splits_large_text_with_controlled_overlap() -> None:
    doc = DoclingDocument(name="long.txt")
    encoding = get_embedding_encoding()
    # Build two substantial paragraphs exceeding 700 tokens total
    para1 = " ".join(f"alpha{i}" for i in range(420))
    para2 = " ".join(f"beta{i}" for i in range(420))
    doc.add_text(label=DocItemLabel.TEXT, text=para1)
    doc.add_text(label=DocItemLabel.TEXT, text=para2)

    chunks = chunk_document(
        doc,
        source_ref="long.txt",
        max_tokens=700,
        overlap_tokens=80,
    )
    assert len(chunks) >= 2
    for chunk in chunks:
        assert chunk.token_count <= 700
        assert len(encoding.encode(chunk.chunk_text)) == chunk.token_count


def test_validate_chunks_rejects_invalid_chunks() -> None:
    with pytest.raises(ChunkValidationError, match="empty"):
        validate_chunks([])

    dup = [
        ChunkRecord(0, "a.md", "same text", 2, {"chunk_index": 0}),
        ChunkRecord(1, "a.md", "same text", 2, {"chunk_index": 1}),
    ]
    with pytest.raises(ChunkValidationError, match="Duplicate"):
        validate_chunks(dup)

    oversized = [
        ChunkRecord(0, "a.md", "word " * 800, 800, {"chunk_index": 0}),
    ]
    with pytest.raises(ChunkValidationError, match="exceeds max_tokens"):
        validate_chunks(oversized, max_tokens=700)
