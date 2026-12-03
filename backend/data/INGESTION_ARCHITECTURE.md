# MWI Intelligence Copilot — Ingestion & Retrieval Architecture

## 1. Unified Ingestion Pipeline

```text
backend/data/mwi_dataset/
  ├── documents/       ──▶ Docling DocumentConverter (PDF/DOCX/HTML) & parse_markdown_or_text (MD/TXT)
  │                         └──▶ backend/data/processed/*.md (retained Markdown)
  │                         └──▶ HybridChunker (cl100k_base, max 700 tokens, 80-token controlled overlap)
  ├── emails/          ──▶ parse_emails() + discover_email_attachments()
  │                         └──▶ chunk_email() (per-email boundaries, header-preserving)
  ├── slack/           ──▶ parse_slack() (resolves users + channel ACLs)
  │                         └──▶ chunk_slack_channel() (thread_ts grouping, max 700 tokens)
  ├── logs/            ──▶ discover_log_files() (.log, .csv, .json/.jsonl)
  │                         └──▶ chunk_log_file() (18-record bounded windows, line/row provenance)
  └── database/        ──▶ ReadOnlySQLiteReader (file:mwi_enterprise.db?mode=ro, allowlisted tables)
                                      │
                                      ▼ (textual sources)
                         Gemini Embedding 2 (1536d, batched, finite-checked)
                                      │
                                      ▼
                    Supabase PostgreSQL (source_documents + document_chunks)
                      ├── pgvector HNSW (vector_cosine_ops)
                      └── Generated TSVECTOR + GIN index
```

## 2. Gemini & Embedding Configuration
- **Generation Model:** `gemini-3.5-flash-lite` (`app/assistant/provider.py:get_gemini_model`)
- **Embedding Model:** `gemini-embedding-2` (`GEMINI_EMBEDDING_DIMENSIONS=1536`)
- **Batching:** Up to `100` `Content` objects per `client.models.embed_content()` call, honoring `429 RESOURCE_EXHAUSTED` `retryDelay` with bounded exponential backoff.

## 3. ACL & Fail-Closed Policy
- **Slack (`SLACK`):** `department_acl` is derived from `channels.json` `member_user_ids` mapped to `users.json` `department`.
- **Emails & Attachments (`EMAIL`, `DOC` attachments):** `department_acl` is derived from `sender`, `recipients`, and `cc` mapped to `users.json` `department`.
- **Documents & Logs (`DOC`, `LOG`):** No explicit ACL manifest exists in the dataset; stored with `department_acl=[]` (fail-closed) rather than granting unrestricted access.

## 4. Hybrid Retrieval (`app/retrieval/`)
- **`HybridRetriever` (`app/retrieval/hybrid.py`):** Runs `pgvector` cosine similarity and PostgreSQL `websearch_to_tsquery` FTS in parallel SQL queries with optional `department_acl ? :department` filtering, fused via Reciprocal Rank Fusion (RRF).
- **`ReadOnlySQLiteReader` (`app/retrieval/sqlite_reader.py`):** Provides parameterized, read-only (`?mode=ro`) SQLite lookups across all 11 allowlisted tables with `[SQL: table:pk]` citations.

