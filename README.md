# sudomakemecoffee

An internal AI-powered investigation assistant (**MWI Intelligence Copilot**) that lets authorized employees query enterprise records across documents, logs, communications, and databases in plain English and get grounded, citable answers.

## The Client

**Media Wave Interactive Pvt. Ltd. (MWI)** — an Indian interactive live-streaming platform for gaming, IRL, and esports creators headquartered in Bengaluru with streaming operations in Mumbai. Operational and financial evidence at MWI is scattered across disconnected databases, logs, emails, Slack threads, and policy documents. **sudomakemecoffee** unifies cross-source investigation so teams can correlate incidents, verify payouts, and audit decisions without manual data hunting.

Full brief: [docs/client-brief.md](docs/client-brief.md)

## Stack

| Layer            | Choice                                                                  |
| ---------------- | ----------------------------------------------------------------------- |
| Backend          | Python + FastAPI + PydanticAI                                           |
| Frontend         | Vite + React SPA + TypeScript                                           |
| Database         | Supabase Postgres (users, threads, chunks) + Read-only SQLite (`mwi_enterprise.db`) |
| Migrations       | SQLAlchemy models + Alembic                                             |
| Retrieval        | Supabase `pgvector` + Postgres full-text search + Bounded SQLite Reader |
| Auth             | Supabase Auth (email + department RBAC)                                 |
| Hosting          | Railway                                                                 |
| LLM + Embeddings | Google Gemini (`gemini-3.5-flash-lite`, `gemini-embedding-2`)          |

## Repo Layout

```text
sudomakemecoffee/
├── AGENTS.md           # Agent instructions (read first)
├── README.md           # Project overview and setup guide
├── data/               # Enterprise investigation dataset & ingestion scripts (payloads gitignored)
├── docs/
│   ├── architecture.md # System architecture and grounding contract
│   ├── client-brief.md # MWI client brief and investigation requirements
│   └── guides/         # Setup guides for Supabase, backend, and frontend
├── backend/            # FastAPI service
└── frontend/           # React SPA (Vite)
```

## Prerequisites

Install these tools before setting up `backend/` or `frontend/`:

| Tool | Version | Used For | Install |
| ---- | ------- | -------- | ------- |
| [Python](https://www.python.org/downloads/) | 3.12+ | Backend runtime | OS package manager or python.org |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | latest | Backend dependencies & ingestion scripts | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Node.js](https://nodejs.org/) | 20+ (LTS) | Frontend toolchain | nodejs.org or `nvm install --lts` |
| [pnpm](https://pnpm.io/installation) | latest | Frontend package manager | `corepack enable && corepack prepare pnpm@latest --activate` |

You will also need accounts and API keys for external services once the application is wired up. Start with [docs/guides/supabase-setup.md](docs/guides/supabase-setup.md) (account + project), then create a [Google AI Studio API key](https://aistudio.google.com/apikey) for Gemini generation and embeddings.

## Running Locally

Detailed setup instructions are maintained in the setup guides:

* [Supabase](docs/guides/supabase-setup.md) — Account and hosted project setup (dashboard or CLI)
* [Backend](docs/guides/backend-setup.md) — Environment configuration, database migrations, and FastAPI server
* [Frontend](docs/guides/frontend-setup.md) — Environment configuration and Vite development server

## Enterprise Dataset (MWI)

The investigation corpus contains operational and financial records for **Media Wave Interactive Pvt. Ltd. ("MWI")**.

### Dataset Scope & Conventions

* **Time Window:** `2026-07-01T00:00:00Z` to `2026-11-25T23:59:59Z`
* **Timezone:** Strict UTC (`YYYY-MM-DDTHH:MM:SSZ` ISO-8601) across all sources
* **Currency:** Indian Rupees (`INR` / `₹`)

### Dataset Directory Contents

The corpus payload is not committed. Provision the pinned dataset using
[the dataset inventory instructions](backend/data/DATASET_INVENTORY.md).

```text
backend/data/mwi_dataset/
├── README.md
├── database/   # SQLite database (mwi_enterprise.db): org directory, creators, transactions, payouts, operations
├── logs/       # System, ingest, cloud ACL, moderation, payment gateway, and auth logs (.log, .csv, .json)
├── emails/     # Corporate email threads (emails.json) and external attachments/
├── slack/      # Channel metadata (channels.json), user directory (users.json), and messages (messages.json)
└── documents/  # Company policies, architecture specs, SOPs, postmortems, town halls, and runbooks (.pdf, .docx, .md, .txt)
```

### Citation Format

All investigation answers must back every factual claim with exact cross-source citations:

| Source    | Format                                   | Example                                           |
| --------- | ---------------------------------------- | ------------------------------------------------- |
| Documents | `[DOC: <filename>#p<page>]` (or section) | `[DOC: MWI_Creator_Monetization_Policy_v4.pdf#p2]` |
| SQLite    | `[SQL: <table>:<primary_key>]`           | `[SQL: employees:EMP-001]`                        |
| Logs      | `[LOG: <filename>:<line_number>]`        | `[LOG: cloud_acl_audit.json:1]`                   |
| Emails    | `[EMAIL: <email_id>]`                    | `[EMAIL: EM-0001]`                                |
| Slack     | `[SLACK: <message_id>]`                  | `[SLACK: SL-0001]`                                |