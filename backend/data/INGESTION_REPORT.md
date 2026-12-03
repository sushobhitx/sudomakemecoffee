# MWI Dataset Ingestion & Verification Report

- **Dataset Repository:** `https://github.com/Application-Club-MNNIT/mwi_dataset.git`
- **Commit Hash:** `3cfed5eebc228d1e5873160a139c9e3eee271046`
- **Embedding Model:** `gemini-embedding-2` (`1536` dimensions, Google Gemini API)
- **Generation Model:** `gemini-3.5-flash-lite`
- **Database:** Supabase PostgreSQL (`pgvector v0.8.2`, Alembic revision `97a840c08f78`)

## 1. Final Database Counts (Verified Live)

| Source Type | Expected Sources | Committed Sources | Expected Chunks (Dry-Run) | Committed Chunks | Null Embeddings | Bad Dims | Duplicates | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `DOC` (incl. 2 attachments) | 32 | 32 | 245 | 245 | 0 | 0 | 0 | **PASS** |
| `EMAIL` | 200 | 200 | 200 | 200 | 0 | 0 | 0 | **PASS** |
| `SLACK` | 7 | 7 | 219 | 219 | 0 | 0 | 0 | **PASS** |
| `LOG` | 6 | 0 | 4,440 | 0 | — | — | — | **FAIL (Blocked by Free Tier 1,000/day quota)** |
| **Total Textual** | **245** | **239** | **5,104** | **664** | **0** | **0** | **0** | **239/245 Committed** |

- **SQLite Operational Database (`mwi_enterprise.db`):** Read-only URI (`?mode=ro`) via `ReadOnlySQLiteReader` — **11 tables, 3,299 rows** verified.

## 2. Retrieval & Cross-Source Investigation Verification

1. **Vector Similarity Search (`pgvector` + live `gemini-embedding-2`):** **PASS** — Query `"creator monetization policy INR payout"` returned `MWI_Creator_Monetization_Policy_v4.pdf#p3` (`0.7949`), `#p1` (`0.7850`), `#p2` (`0.7560`), `Virtual_Currency_Economy_Design.pdf#p2` (`0.7515`).
2. **PostgreSQL Full-Text Search:** **PASS** — Verified `websearch_to_tsquery` hits across `DOC`, `EMAIL`, and `SLACK`.
3. **Hybrid RRF + ACL + SQLite + Gemini 3.5 Flash-Lite Investigations:** **PASS**
   - **Investigation 1 (Finance ACL):** *"HDFC fraud alert on November 17"* &rarr; Retrieved `[EMAIL: EM-0070]`, `[SLACK: SL-0470]`, `[DOC: emails/attachments/hdfc_fraud_alert_nov17.txt]`, `[EMAIL: EM-0071]`, `[EMAIL: EM-0072]`, `[SQL: fraud_overrides:OVR-101..103]`. Grounded answer generated.
   - **Investigation 2 (Unrestricted):** *"Partner ad revenue splits and payout calculations"* &rarr; Retrieved `[DOC: MWI_Creator_Monetization_Policy_v4.pdf#p2-p3]`, `[DOC: Partner_Contract_Guidelines.docx]`, `[SQL: payouts:PAY-8801..9102]`. Grounded answer generated (`ad_split_pct = 70`).
   - **Investigation 3 (Engineering ACL):** *"Incident 2026-008 CDN or Chat outage"* &rarr; Retrieved `[SLACK: SL-0073]`, `[SLACK: SL-0074]`, `[SLACK: SL-0148]`, `[SLACK: SL-0149]`, `[SLACK: SL-0417]`, `[SQL: incidents:INC-2026-008..010]`. Grounded answer generated (Mumbai POP 34% cache miss).
   - **Investigation 4 (Trust & Safety ACL):** *"DMCA strike involving Apex Audio or Vortex"* &rarr; Retrieved `[SLACK: SL-0094]`, `[SLACK: SL-0184]`, `[EMAIL: EM-0019]`, `[SLACK: SL-0242]`, `[EMAIL: EM-0020]`, `[SQL: dmca_strikes:STR-001..003]`. Grounded answer generated (VortexPlays `CR-512`).
4. **ACL Verification:** **PASS** for `EMAIL` (52 Finance, 43 Partnerships, 39 T&S, 67 Engineering sources), `SLACK` (per-channel member departments), and `DOC` (2 email attachments inherit parent ACL; 30 policy docs fail-closed `[]`). **NOT TESTED** in DB for `LOG` (0 `LOG` rows ingested yet).
5. **Idempotency (`--skip-existing`):** **PASS** — Re-running `SLACK` (7/7 skipped, 0 ingested) and `EMAIL` (200/200 skipped, 0 ingested) produced `0` duplicates.

## 3. Known Limitations & Remaining Issues
- **Missing `LOG` Embeddings in Supabase:** All 6 `LOG` files (`4,440` chunks) are parsed and validated (`--dry-run` verified) but not yet in Supabase because the Gemini Free Tier daily quota (`1,000` `embedContent` requests/day) was exhausted during initial ingestion.
- **Resume Command:**
  ```bash
  cd backend
  uv run python -m ingest.chunk_and_embed --all --skip-existing --source-type LOG
  ```
