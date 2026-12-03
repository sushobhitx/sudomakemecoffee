# MWI Dataset Ingestion Failures & Limitations

## 1. Gemini Free Tier Quota Exhaustion on `LOG` Sources
- **Affected Sources:** All 6 files under `backend/data/mwi_dataset/logs/` (`auth_access.log`, `cloud_acl_audit.json`, `gifting_events.csv`, `moderation_audit.log`, `payment_gateway.csv`, `rtmp_ingest.log` — 4,440 chunks total).
- **Root Cause:** The configured `GEMINI_API_KEY` is on the Gemini API **Free Tier**, which enforces:
  - `100` `embedContent` requests per minute (`EmbedContentRequestsPerMinutePerUserPerProjectPerModel-FreeTier`)
  - `1,000` `embedContent` requests per day (`EmbedContentRequestsPerDayPerUserPerProjectPerModel-FreeTier`)
- **Observed Error:** `429 RESOURCE_EXHAUSTED ... Quota exceeded for metric: generativelanguage.googleapis.com/embed_content_free_tier_requests, limit: 1000 ... Please retry in 1h45m56s.`
- **Impact:** `DOC` (32/32), `EMAIL` (200/200), and `SLACK` (7/7) completed and committed cleanly before the 1,000/day cap was reached. No partial or corrupted `LOG` records were written because transactions roll back on `EmbeddingError`.
- **Resolution:** Resume with `cd backend && uv run python -m ingest.chunk_and_embed --all --skip-existing --source-type LOG` after quota reset or on a paid-tier API key.

## 2. Fail-Closed ACLs on `DOC` and `LOG`
- Neither `documents/` nor `logs/` includes an explicit department ACL manifest in the dataset. Per fail-closed policy, their `department_acl` is set to `[]` in `source_documents` rather than granting unrestricted department access.

