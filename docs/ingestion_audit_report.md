# MWI Intelligence Copilot — Ingestion & Embedding Audit Report

> **Update (Gemini Migration):** The project has since been migrated from OpenAI to Google Gemini (`gemini-3.5-flash-lite` + `gemini-embedding-2` at 1536 dimensions) and verified against live Gemini API and live Supabase PostgreSQL. See [docs/gemini_migration_report.md](gemini_migration_report.md) for current live verification results.
>
> The remaining audit below is a historical snapshot from before that migration;
> its OpenAI-specific setup findings do not describe the current configuration.

## 1. Executive Summary

Document chunks and embeddings are not appearing in Supabase because **both runtime configuration and source dataset payloads are missing in this workspace**, and live database migrations have not been executed against a configured Supabase project:

1. **Missing Configuration (`Critical`):** `backend/.env` does not exist, and none of `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, or `OPENAI_API_KEY` are set in the environment. Because `backend/app/config.py` instantiates `Settings()` at import time, running `uv run python -m ingest.chunk_and_embed` immediately fails with a Pydantic `ValidationError` before discovery or database connection begins.
2. **Missing Source Dataset (`Critical`):** `data/` contains only `data/README.md`. The MWI enterprise corpus (`data/documents/`, `data/database/`, `data/logs/`, `data/emails/`, `data/slack/`) is gitignored and absent locally.
3. **Database Migration Status (`Unverified / Pending`):** Without `DATABASE_URL`, Alembic migration `97a840c08f78` (`source_documents`, `document_chunks`, `vector` extension, `TSVECTOR`, HNSW/GIN indexes, and RLS policies) cannot be verified or applied against Supabase.

There is **no** broken SQLAlchemy insertion logic, wrong column mapping, or silent transaction rollback in the ingestion pipeline itself.

---

## 2. Existing Implementation Audit

| Component | Existing Implementation | Status | Problems / Notes |
|---|---|---|---|
| Configuration | `backend/app/config.py` (`Settings`) | Working | Fails fast if `backend/.env` is missing (intended); `backend/.env.example` was missing (now added). |
| Document Discovery | `ingest/parsers/documents.py:discover_documents` | Working | Only `data/README.md` exists locally; `data/documents/` absent. |
| Docling Conversion | `ingest/parsers/documents.py:convert_document` | Working | Supports `.pdf`, `.docx`, `.html`, `.htm` via `DocumentConverter`; `.md`/`.txt` via `parse_markdown_or_text`. |
| Markdown Export | `ingest/parsers/documents.py:processed_markdown_path` | Working | Exports deterministic Markdown to `data/processed/<stem>__<ext>_<sha8>.md`. |
| Hybrid Chunking | `ingest/chunking.py:chunk_document` | Working | Uses `HybridChunker` (`max_tokens=700`, `repeat_table_header=True`, `merge_peers=True`). |
| Metadata Extraction | `ingest/chunking.py:_extract_provenance` | Working | Preserves `page_numbers`, `headings`, `docling_item_refs`, `token_count`. |
| Embedding Generation | `ingest/embeddings.py:EmbeddingClient` | Fixed & Working | Added `math.isfinite()` validation for `NaN`/`inf` and batch/failed-batch tracking. |
| Database Connection | `ingest/chunk_and_embed.py:create_db_engine` | Working | Normalizes URL to `postgresql+psycopg`; requires `DATABASE_URL`. |
| Database Models | `app/database/models/source_document.py`, `document_chunk.py` | Working | Matches Alembic migration `97a840c08f78`. |
| Database Migrations | `alembic/versions/97a840c08f78_create_core_database_schema.py` | Ready (Unapplied locally) | Cannot verify/apply without `DATABASE_URL`. |
| Database Insertion | `ingest/chunk_and_embed.py:_upsert_document_and_chunks` | Working (Unit-tested) | Inserts `SourceDocument` + `DocumentChunk` rows inside `Session` transaction + `session.commit()`. |
| Idempotency | `ingest/chunk_and_embed.py:_upsert_document_and_chunks` | Working (Unit-tested) | Keys on `(source_type, source_ref)`, checks SHA-256, deletes old chunks before re-insert. |
| Full-Text Search | `DocumentChunk.search_vector` (`Computed` `TSVECTOR` + GIN) | Ready (Schema) | Generated automatically by PostgreSQL on insert; not live-tested without DB. |
| Vector Storage | `DocumentChunk.embedding` (`Vector(1536)` + HNSW) | Ready (Schema) | 1536d matches `text-embedding-3-small`; not live-tested without DB. |
| CLI | `ingest/chunk_and_embed.py:main` | Working | Supports `--source-ref`, `--source-type`, `--max-chunks`, `--all`, `--dry-run`, `--skip-existing`, `--force`. |
| Tests | `backend/tests/ingest/*` | Passing | 27 unit tests pass (mocked OpenAI & DB session). |

---

## 3. Environment Audit

| Variable | Required By | Configured Locally? | Notes |
|---|---|---|---|
| `SUPABASE_URL` | `app/config.py` | NO | Missing `backend/.env` |
| `SUPABASE_ANON_KEY` | `app/config.py` | NO | Missing `backend/.env` |
| `SUPABASE_SERVICE_ROLE_KEY` | `app/config.py` | NO | Missing `backend/.env` |
| `DATABASE_URL` | `app/config.py`, `alembic/env.py`, `ingest/chunk_and_embed.py` | NO | Use Supabase Direct or Session Pooler (port `5432`, `sslmode=require`), not transaction pooler (`6543`). |
| `OPENAI_API_KEY` | `app/config.py`, `ingest/embeddings.py` | NO | Missing `backend/.env` |
| `OPENAI_EMBEDDING_MODEL` | `app/config.py` | Default (`text-embedding-3-small`) | Matches tokenizer & schema |
| `OPENAI_EMBEDDING_DIMENSIONS` | `app/config.py` | Default (`1536`) | Matches `Vector(1536)` |
| `ALLOWED_ORIGINS` | `app/config.py` | Default (`http://localhost:5173`) | Used by FastAPI CORS |

`backend/.env` and `.env.*` are properly excluded in `.gitignore` (with `!.env.example` allowed).

---

## 4. Embedding Architecture

- **Provider & Model:** OpenAI (`text-embedding-3-small`), `1536` dimensions (`backend/app/config.py`).
- **Tokenizer:** `tiktoken.encoding_for_model("text-embedding-3-small")` (`cl100k_base`) via `OpenAITokenizer` in `backend/ingest/chunking.py`.
- **Chunk Limits:** `max_tokens=700` with controlled `80`-token overlap only between consecutive large plain-text chunks.
- **Batching & Retries:** `EmbeddingClient.embed_texts()` batches up to `100` inputs per request, sorts responses by `item.index` to preserve `chunk_text[i] -> embedding[i]` alignment, retries transient errors (`RateLimitError`, `APIConnectionError`, `APITimeoutError`, `InternalServerError`) with exponential backoff, and fails fast on `AuthenticationError` / `BadRequestError`.
- **Validation:** Verifies exact length `1536`, non-boolean numeric types, and `math.isfinite()` (rejecting `NaN` / `inf`).
- **Database Representation:** Stored in `document_chunks.embedding` (`pgvector.sqlalchemy.Vector(1536)`).

---

## 5. Database Audit

Live Supabase inspection was **not possible** without `DATABASE_URL`. From `backend/app/database/models/` and `backend/alembic/versions/97a840c08f78_create_core_database_schema.py`:
- **Tables:** `source_documents` (`id`, `source_type`, `source_ref`, `display_name`, `sha256`, `department_acl`, `metadata`, `created_at`) and `document_chunks` (`id`, `document_id`, `chunk_index`, `source_ref`, `chunk_text`, `embedding`, `search_vector`, `metadata`, `created_at`).
- **Constraints & Indexes:** Unique `(source_type, source_ref)` on `source_documents`; FK `document_id -> source_documents.id ON DELETE CASCADE`; unique `(document_id, chunk_index)` on `document_chunks`; GIN on `department_acl` and `search_vector`; HNSW (`vector_cosine_ops`) on `embedding`.
- **RLS:** Enabled on all tables for `authenticated` role; `service_role` and direct Postgres connections (`DATABASE_URL`) have full access.

---

## 6. Ingestion Execution Trace

`python -m ingest.chunk_and_embed` &rarr; `parse_args()` &rarr; `run_ingestion()`:
1. `discover_documents()` (`ingest/parsers/documents.py`)
2. `convert_document()` &rarr; `parse_markdown_or_text()` or `DocumentConverter.convert()` &rarr; writes `data/processed/*.md`
3. `chunk_document()` &rarr; `HybridChunker` &rarr; `validate_chunks()` (`ingest/chunking.py`)
4. *(Skipped in `--dry-run`)* `EmbeddingClient.embed_texts()` (`ingest/embeddings.py`)
5. *(Skipped in `--dry-run`)* `Session(engine)` &rarr; `_upsert_document_and_chunks()` &rarr; `session.commit()` (`ingest/chunk_and_embed.py`)

---

## 7. Root Cause

| Priority | Problem | Evidence | Root Cause | Fix / Action |
|---|---|---|---|---|
| **Critical** | Pipeline fails immediately before DB/OpenAI | `uv run python -m ingest.diagnostics` output: `[FAIL] backend/.env file present (missing)` | `backend/.env` is absent; required Supabase & OpenAI env vars are unset | Added `backend/.env.example`; user must populate `backend/.env` |
| **Critical** | No MWI documents to ingest | `ls -la data/` shows only `README.md` | MWI dataset (`data/documents/`, etc.) is gitignored and not present locally | Place MWI corpus files in `data/documents/` |
| **Medium** | Embedding validator did not reject `NaN`/`inf` | Inspected `embeddings.py:_validate_response` | Checked length only, not `math.isfinite()` | Added `math.isfinite()` + numeric check in `embeddings.py` |
| **Low** | CLI report omitted batch/model/dimension stats | Inspected `chunk_and_embed.py:IngestionReport` | Counters not tracked | Added batch, model, dimension, and success/fail counters |

---

## 8. Changes Made

- `backend/ingest/embeddings.py`: Added `math.isfinite()` and numeric type validation for every embedding element; added `last_batch_count` and `last_failed_batches` tracking.
- `backend/ingest/chunk_and_embed.py`: Added `embedding_batches`, `successful_embeddings`, `failed_batches`, `embedding_model`, and `embedding_dimensions` to `IngestionReport` and `format_report()`.
- `backend/ingest/diagnostics.py`: Created read-only diagnostic CLI (`uv run python -m ingest.diagnostics`) checking `.env`, `Settings`, `DATABASE_URL`, connection mode, `pgvector`, tables, vector dimension, `TSVECTOR`, indexes, and Alembic version without exposing secrets.
- `backend/.env.example`: Created sanitized environment template.
- `backend/tests/ingest/test_embeddings.py` & `backend/tests/ingest/test_diagnostics.py`: Added regression tests for `NaN`/`inf` rejection and missing-`.env` diagnostics.

---

## 9. Verification Results

- **Diagnostics (`uv run python -m ingest.diagnostics` without `.env`):**
  - `[FAIL] backend/.env file present (missing)`
  - `[FAIL] Settings loaded (missing/invalid: supabase_url, supabase_anon_key, supabase_service_role_key, database_url, openai_api_key)`
- **Linter (`uv run ruff check app ingest tests`):** `All checks passed!` (0 errors).
- **Unit Tests (`uv run pytest -v` with dummy env vars):** `27 passed in 6.66s`.
- **Single-document Dry-Run (`README.md`):** `1` discovered, `1` converted, `0` failures, `5` chunks (`143.0` avg tokens, `209` max tokens, `715` estimated embedding tokens).
- **Live DB Connectivity / OpenAI Embedding / Single-Doc Ingestion / FTS / Vector Search:** **Blocked** (missing `backend/.env` credentials and MWI dataset files).

---

## 10. Remaining Blockers

1. `backend/.env` must be created with valid Supabase (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`) and OpenAI (`OPENAI_API_KEY`) credentials.
2. MWI source documents must be placed under `data/documents/` (or `data/original/`).
3. Alembic migrations (`uv run alembic upgrade head`) must be applied to the target Supabase database if not already applied.

---

## 11. Next Steps

Run from `backend/`:

```bash
# 1. Create and populate .env from template
cp .env.example .env

# 2. Verify Supabase + OpenAI configuration and schema
uv run python -m ingest.diagnostics

# 3. Apply migrations if diagnostics reports missing tables/indexes
uv run alembic upgrade head

# 4. Dry-run one MWI document
uv run python -m ingest.chunk_and_embed --source-ref <MWI_DOCUMENT_NAME> --dry-run

# 5. Ingest one MWI document and verify
uv run python -m ingest.chunk_and_embed --source-ref <MWI_DOCUMENT_NAME>
```
