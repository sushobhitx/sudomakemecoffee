# MWI Dataset Inventory

- **Repository:** `https://github.com/Application-Club-MNNIT/mwi_dataset.git`
- **Local Clone Path:** `backend/data/mwi_dataset/`
- **Pinned Commit Hash:** `3cfed5eebc228d1e5873160a139c9e3eee271046`
- **Total Files (excluding `.git/`):** `44`
- **Machine-Readable Manifest:** `backend/data/dataset_manifest.json`

## Provision the Dataset

The corpus payload is intentionally not committed to this repository. From the
repository root, clone the pinned dataset revision before running ingestion or
SQLite retrieval:

```sh
git clone https://github.com/Application-Club-MNNIT/mwi_dataset.git backend/data/mwi_dataset
git -C backend/data/mwi_dataset checkout --detach 3cfed5eebc228d1e5873160a139c9e3eee271046
```

When running the backend from `backend/`, the default SQLite path resolves to
`data/mwi_dataset/database/mwi_enterprise.db`. The `MWI_SQLITE_PATH` setting can
override it.

## Summary by Category

| Category | Files | Format(s) | Records / Units | Citation Format | ACL Source |
|---|---:|---|---|---|---|\n| `documents/` | 30 | PDF (20), DOCX (5), MD (3), TXT (2) | 30 documents (226 chunks) | `[DOC: filename#p<page>]` / `#section-...` | Fail-closed (`[]`) — no ACL manifest in dataset |
| `emails/` | 3 | JSON (`emails.json`), TXT (2 attachments) | 200 emails + 2 attachments | `[EMAIL: email_id]`, `[DOC: emails/attachments/...]` | Derived from sender/recipients/cc via `slack/users.json` |
| `slack/` | 3 | JSON (`channels.json`, `users.json`, `messages.json`) | 7 channels, 60 users, 650 messages | `[SLACK: message_id]` | Derived from `channels.json` `member_user_ids` + `users.json` |
| `logs/` | 6 | LOG (3), CSV (2), NDJSON (1) | 48,000 log lines/rows | `[LOG: filename:line_number]` | Fail-closed (`[]`) — no ACL manifest in dataset |
| `database/` | 1 | SQLite (`mwi_enterprise.db`) | 11 tables, 3,299 rows | `[SQL: table:primary_key]` | Read-only SQLite query layer (`ReadOnlySQLiteReader`) |
| Root | 1 | Markdown (`README.md`) | Dataset overview | N/A | Excluded from corpus ingestion |

## SQLite Operational Database (`mwi_enterprise.db`)

| Table | Primary Key | Row Count | Foreign Keys |
|---|---|---:|---|
| `agencies` | `agency_id` | 12 | — |
| `channel_status` | `creator_id` | 120 | `creator_id -> creators.creator_id`, `updated_by -> employees.emp_id` |
| `creators` | `creator_id` | 120 | `agency_id -> agencies.agency_id` |
| `dmca_strikes` | `strike_id` | 25 | `creator_id -> creators.creator_id` |
| `employees` | `emp_id` | 60 | — |
| `fraud_overrides` | `override_id` | 15 | `creator_id -> creators.creator_id`, `analyst_id -> employees.emp_id` |
| `incidents` | `incident_id` | 12 | `owner_id -> employees.emp_id` |
| `payouts` | `payout_id` | 300 | `creator_id -> creators.creator_id`, `approved_by -> employees.emp_id` |
| `projects` | `project_id` | 15 | `lead_emp_id -> employees.emp_id` |
| `role_permissions` | `perm_id` | 120 | `emp_id -> employees.emp_id` |
| `transactions` | `txn_id` | 2,500 | `creator_id -> creators.creator_id` |

## Log Files (`logs/`)

| File | Format | Lines / Rows | Bounded Chunks |
|---|---|---:|---:|
| `auth_access.log` | Line-oriented `.log` | 5,000 lines | 369 |
| `cloud_acl_audit.json` | NDJSON | 8,000 lines | 893 |
| `gifting_events.csv` | CSV | 10,000 data rows | 1,139 |
| `moderation_audit.log` | Line-oriented `.log` | 5,000 lines | 418 |
| `payment_gateway.csv` | CSV | 10,000 data rows | 834 |
| `rtmp_ingest.log` | Line-oriented `.log` | 10,000 lines | 787 |
