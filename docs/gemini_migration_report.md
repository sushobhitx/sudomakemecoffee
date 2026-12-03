# MWI Intelligence Copilot — Google Gemini Migration Report

## 1. Previous OpenAI Architecture
- **Configuration (`backend/app/config.py`):** Required `openai_api_key`, `openai_embedding_model="text-embedding-3-small"`, and `openai_embedding_dimensions=1536`, and made all Supabase Auth and database variables mandatory at import time.
- **Embeddings (`backend/ingest/embeddings.py`):** Used `openai.OpenAI` (`client.embeddings.create(...)`).
- **Chunking (`backend/ingest/chunking.py`):** Selected `tiktoken.encoding_for_model(settings.openai_embedding_model)`.
- **Dependencies (`backend/pyproject.toml`):** Declared `openai==3.59.0` as a direct runtime dependency.

## 2. New Gemini Architecture
- **Generation (`app/assistant/provider.py`):** Centralized PydanticAI `GoogleModel` configured for `gemini-3.5-flash-lite` via `GoogleProvider(api_key=settings.require_gemini_api_key())`.
- **Embeddings (`backend/ingest/embeddings.py`):** Uses `google.genai.Client` (`client.models.embed_content(...)`) with `gemini-embedding-2` and `EmbedContentConfig(output_dimensionality=1536)`.
- **Batching:** Each text is wrapped as an explicit `google.genai.types.Content` item (`contents=[Content(parts=[Part(text=t)]) for t in batch]`) because `google-genai` merges a flat `list[str]` into a single `Content` returning only 1 embedding.
- **Database:** Preserves existing Supabase PostgreSQL + `pgvector` `Vector(1536)` schema, HNSW index, and `TSVECTOR` full-text search without schema changes.

## 3. Generation Model
- **Model ID:** `gemini-3.5-flash-lite` (`GEMINI_GENERATION_MODEL`).
- **Verified Live:** Returned `OK` via `client.models.generate_content(...)` on the Gemini Developer API.
- **PydanticAI Readiness:** Wired in `backend/app/assistant/provider.py:get_gemini_model()`.

## 4. Embedding Model
- **Model ID:** `gemini-embedding-2` (`GEMINI_EMBEDDING_MODEL`).
- **Verified Live:** Returned `1536`-dimensional vectors via `client.models.embed_content(..., config=EmbedContentConfig(output_dimensionality=1536))`.

## 5. SDK & Dependency Changes
- Added `google-genai==2.34.0` as a direct runtime dependency in `backend/pyproject.toml` (`uv add google-genai`).
- Removed `openai` from direct dependencies in `backend/pyproject.toml` (`uv remove openai`).
- Updated `backend/uv.lock`.

## 6. Environment Variable Changes
- Replaced `OPENAI_API_KEY`, `OPENAI_EMBEDDING_MODEL`, `OPENAI_EMBEDDING_DIMENSIONS` with:
  - `GEMINI_API_KEY`
  - `GEMINI_GENERATION_MODEL=gemini-3.5-flash-lite`
  - `GEMINI_EMBEDDING_MODEL=gemini-embedding-2`
  - `GEMINI_EMBEDDING_DIMENSIONS=1536`
- Scoped validation in `Settings`: `require_gemini_api_key()`, `require_database_url()`, and `require_supabase_auth()`, so dry-run and ingestion do not fail on unrelated auth keys.

## 7. Embedding Dimensions
- Preserved `1536` dimensions (`Vector(1536)` in `document_chunks.embedding`).
- Every returned vector is validated for non-empty, length `1536`, non-boolean numeric type, and `math.isfinite()` (rejecting `NaN` and `inf`).

## 8. Tokenization & Chunk-Size Compatibility
- Verified `gemini-embedding-2` `input_token_limit` is `8192` tokens via `client.models.get(model='gemini-embedding-2')`.
- `HybridChunker` uses `cl100k_base` with `max_tokens=700` (and 80-token controlled overlap for large plain-text chunks), keeping chunks well below the `8192`-token limit.

## 9. Database Compatibility
- Verified live against Supabase PostgreSQL (`pgvector v0.8.2`, Alembic revision `97a840c08f78`):
  - `public.source_documents` exists
  - `public.document_chunks` exists with `vector(1536)` and generated `search_vector` (`attgenerated='s'`)
  - GIN (`ix_document_chunks_search_vector`, `ix_source_documents_department_acl`) and HNSW (`ix_document_chunks_embedding_hnsw`) indexes exist.

## 10. Existing Vector Migration Status
- Queried live Supabase database: `source_documents=0`, `document_chunks=0`.
- **No legacy OpenAI vectors exist**, so no re-embedding migration is required.

## 11. Files Modified / Created
- **Modified:** `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/config.py`, `backend/ingest/embeddings.py`, `backend/ingest/chunking.py`, `backend/ingest/chunk_and_embed.py`, `backend/ingest/diagnostics.py`, `backend/.env.example`, `backend/README.md`, `docs/architecture.md`, `backend/tests/ingest/test_embeddings.py`, `backend/tests/ingest/test_diagnostics.py`.
- **Created:** `backend/app/assistant/__init__.py`, `backend/app/assistant/provider.py`, `backend/tests/assistant/test_provider.py`, `docs/gemini_migration_report.md`.

## 12. Tests Executed
- `uv run ruff check app ingest tests` &rarr; `All checks passed!` (0 errors).
- `uv run pytest -v` &rarr; **31 passed in 6.44s** (unit tests mock Gemini API and DB session).

## 13. Gemini API Smoke-Test Results
- `gemini-3.5-flash-lite`: `generate_content('Reply with OK')` &rarr; `OK`.
- `gemini-embedding-2`: `embed_content(..., output_dimensionality=1536)` &rarr; 1536d vectors for single and multi-`Content` batch inputs.
- `uv run python -m ingest.diagnostics`: `[PASS]` on all 17 checks.

## 14. Supabase Integration Results
- **Verified with Live Supabase:** Connection (`postgres` via port `5432`), `pgvector v0.8.2`, `source_documents`, `document_chunks` (`vector(1536)`, `search_vector`), HNSW/GIN indexes, Alembic revision `97a840c08f78`, and empty-table check (`0` rows).
- **Dry-Run (`data/README.md`):** `1` discovered, `1` converted, `5` chunks, `715` estimated tokens, `0` DB writes.
- **Real Single-Document MWI Ingestion:** **Not run** because MWI corpus files (`data/documents/`) are not present in this local workspace.

## 15. Remaining Blockers
- Place the MWI enterprise documents under `data/documents/` (or `data/original/`) to run single-document ingestion (`uv run python -m ingest.chunk_and_embed --source-ref <FILE>`) and subsequent FTS/vector search verification.
- Implement `LOG`, `EMAIL`, `SLACK`, and SQLite ingestion/retrieval modules in subsequent phases.

