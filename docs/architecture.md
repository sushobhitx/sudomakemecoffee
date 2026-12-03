# SudoMakeMeCoffee Architecture (MWI Intelligence Copilot)

## Purpose

**SudoMakeMeCoffee** (internally deployed as **MWI Intelligence Copilot**) is an internal AI-powered investigation assistant for authorized employees at **Media Wave Interactive Pvt. Ltd. (MWI)**. It enables cross-departmental teams—across Engineering, Infrastructure, Finance, Trust & Safety, Partnerships, Legal, Product, Communications, and HR—to investigate business and operational incidents using natural language.

The architecture optimizes for strict trust and auditability: every answer is grounded exclusively in MWI's enterprise dataset (covering July 1, 2026 – November 25, 2026), every factual claim carries an exact source-level citation, underlying evidence is surfaced for independent verification, and the system explicitly identifies missing or conflicting records rather than making assumptions.

This document describes the target architecture for the investigation chat experience, hybrid RAG + structured SQL orchestration, and the communication layer between the React SPA, Supabase, and FastAPI backend.

## High-Level Architecture

The service-level architecture separates two core paths: the live investigation path serving MWI employees, and the multi-format ingestion pipeline that indexes unstructured documents, logs, communications, and structured SQLite operational data.

```
flowchart LR
    user[MWI Employee] --> browser[Browser<br/>React Investigation App]

    subgraph railway[Railway]
        frontend[Frontend Service<br/>Vite SPA]
        backend[Backend Service<br/>FastAPI + PydanticAI]
    end

    subgraph supabase[Supabase]
        auth[Auth<br/>MWI RBAC Session]
        db[(Postgres<br/>threads, messages, citations<br/>pgvector + full-text)]
        sqlite[(Enterprise SQLite<br/>mwi_enterprise.db<br/>read-only operational store)]
    end

    gemini[Google Gemini<br/>gemini-3.5-flash-lite + gemini-embedding-2]
    corpus[MWI Enterprise Corpus<br/>PDF, DOCX, MD, Logs, Emails, Slack]
    ingestion[Ingestion Pipeline<br/>parse, redact/RBAC tag, chunk, embed]

    frontend -->|serves app| browser
    browser -->|sign in| auth
    auth -->|JWT + Dept Role| browser
    browser -->|investigation query + JWT| backend
    backend -->|verify user & role| auth
    backend -->|hybrid search & persist<br/>threads + citations| db
    backend -->|read-only structured queries| sqlite
    backend -->|generate grounded analysis| gemini
    backend -->|stream answer + evidence| browser

    corpus --> ingestion
    ingestion -->|create embeddings| gemini
    ingestion -->|store documents + chunks| db

```

## Architectural Goals

* **Keep the browser thin:** It renders investigation threads, displays interactive citations and raw evidence viewers, manages the employee's Supabase session, and streams assistant responses.

* **Keep the backend authoritative:** RBAC enforcement, hybrid retrieval, read-only SQLite querying, grounding validation, citation verification, and database writes happen strictly in FastAPI.

* **Support multi-format enterprise retrieval:** Combine Supabase `pgvector` (semantic search) and Postgres full-text search (lexical/identifier search) for unstructured documents, logs, emails, and Slack messages, alongside bounded read-only querying against `mwi_enterprise.db`.

* **Enforce strict evidence and formatting invariants:** All financial figures are calculated and displayed in **INR (₹)**, all timestamps are strictly interpreted in **UTC (ISO-8601)**, and every claim maps to a verifiable source identifier (`[DOC: ...]`, `[SQL: ...]`, `[LOG: ...]`, `[EMAIL: ...]`, `[SLACK: ...]`).

* **Make the LLM path typed and testable:** Use PydanticAI agents with explicit dependencies, structured outputs, and strict read-only tool boundaries.

* **Preserve a clean deployment model:** One Vite frontend service, one stateless FastAPI backend service on Railway, and hosted Supabase.

## Stack

### Frontend

* Vite + React SPA + TypeScript

* React Router for routing

* Tailwind CSS and shadcn/ui for UI (including evidence drawers and structured timeline views)

* `@supabase/supabase-js` for browser authentication

* Vercel AI SDK UI packages for chat state and streaming client behavior

### Backend

* Python 3.12+

* FastAPI + Uvicorn

* Pydantic v2 + `pydantic-settings`

* PydanticAI for typed LLM orchestration

* Google Gen AI SDK (`google-genai`) for `gemini-3.5-flash-lite` generation and `gemini-embedding-2` (1536d) embeddings

* Supabase Python client for server-side database access

* SQLAlchemy models + Alembic migrations for Supabase Postgres schema management

* Read-only SQLite connection layer (`sqlite3` / `aiosqlite` in URI `?mode=ro`) for `mwi_enterprise.db`

* Supabase `pgvector` for semantic search & Postgres full-text search for lexical/ID retrieval

* `httpx` for outbound HTTP

* `structlog` for structured audit logs

### Persistence

* **Supabase Auth:** Employee authentication and department/role metadata.

* **Supabase Postgres:** Users, investigation threads, messages, source documents, indexed chunks (docs, logs, emails, Slack), embeddings, full-text search vectors, and normalized citation records.

* **Enterprise SQLite (`mwi_enterprise.db`):** Read-only operational database containing employee records, creator profiles (Partner, Affiliate, Standard), transactions, MWI Gems/Super-Crown gifts, and creator payouts.

## System Boundaries

* **Frontend:** Responsible for user interaction, local UI state, rendering cited evidence snippets, and sending authenticated requests to FastAPI. It never holds service-role credentials, accesses `mwi_enterprise.db` directly, runs retrieval logic, or calls Gemini.

* **Backend:** Responsible for request authorization, department-level Role-Based Access Control (RBAC), hybrid retrieval, read-only SQLite execution, prompt construction, LLM execution, citation/fact validation, streaming responses, and durable persistence. It is the sole owner of privileged credentials and read-only database mounts.

* **Supabase:** Responsible for identity and durable product state. Browser access uses the anon key and user JWT. Server access enforces department-level access policies and attaches all investigation records to the authenticated employee.

## Request Flow

 1. An authorized MWI employee signs in with Supabase Auth in the React SPA.

 2. The frontend stores the Supabase session through `@supabase/supabase-js`.

 3. When opening an investigation, the frontend loads the thread and prior messages through FastAPI, which reads user-scoped records from Supabase.

 4. The chat UI uses Vercel AI SDK React primitives to submit a plain-English investigation question to FastAPI.

 5. The frontend sends the Supabase access token as `Authorization: Bearer <token>`.

 6. FastAPI verifies the token with Supabase Auth and resolves the employee's `user_id` and `department` (e.g., Finance, Engineering, Trust & Safety).

 7. FastAPI constructs a request-scoped context containing the authenticated employee, RBAC scope, thread ID, hybrid retriever, read-only SQLite query toolset, grounding validator, and LLM settings.

 8. A PydanticAI agent executes bounded retrieval tools across unstructured sources (logs, Slack, emails, SOPs/postmortems) and structured SQLite tables (`mwi_enterprise.db`), correlates identifiers (creator IDs, transaction IDs, payout IDs, incident IDs), and produces a typed `InvestigationAnswer`.

 9. FastAPI validates every citation against retrieved records and streams message deltas, structured citations, and raw evidence excerpts back to the browser.

10. FastAPI persists the final user query, assistant analysis, cited evidence, and audit metadata to Supabase.

## Frontend Investigation Layer

The frontend remains a plain Vite SPA. It does not use Next.js route handlers or server components.

Key frontend modules:

* `src/lib/env.ts` validates `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`.

* `src/lib/supabase.ts` initializes the browser Supabase client.

* `src/lib/http.ts` wraps `fetch`, applies the backend base URL, injects the Supabase bearer token, handles timeouts, and converts failures into typed API errors.

* `src/lib/api.ts` exposes product calls for loading investigation threads, creating threads, and fetching message history.

* `src/pages/investigate/*` renders investigation routes and delegates streaming to the chat workspace.

* `src/components/investigate/*` renders messages, inline citation badges (`[DOC]`, `[SQL]`, `[LOG]`, `[EMAIL]`, `[SLACK]`), an expandable **Underlying Evidence Inspector** (showing exact SQL rows, log lines, email headers/bodies, and Slack messages), and clear indicators for documented facts vs. missing evidence.

Conceptual streaming transport:

```
const { messages, sendMessage, status, error } = useChat({
  id: threadId,
  messages: initialMessages,
  transport: new DefaultChatTransport({
    api: `${apiBaseUrl}/chat/stream`,
    headers: async () => ({
      Authorization: `Bearer ${await getAccessToken()}`,
    }),
  }),
});

```

## Backend LLM & Investigation Layer

PydanticAI serves as the backend's typed orchestration layer for cross-source investigation.

Recommended backend modules:

```
backend/app/
├── api/
│   └── chat.py                 # FastAPI routes for investigation threads and streaming
├── auth/
│   ├── dependencies.py         # Supabase JWT verification and employee role resolution
│   └── rbac.py                 # Department-level access filters (Finance, HR, T&S, etc.)
├── chat/
│   ├── orchestrator.py         # Coordinates one investigation turn end-to-end
│   ├── messages.py             # Converts AI SDK messages to/from internal models
│   └── streaming.py            # Emits AI SDK-compatible streaming events
├── assistant/
│   ├── agent.py                # PydanticAI investigation agent definition
│   ├── deps.py                 # Runtime dependency dataclass for the agent
│   ├── outputs.py              # InvestigationAnswer, Citation, EvidenceItem, FindingCategory
│   └── instructions.md         # System instructions, INR/UTC rules, and trust contract
├── retrieval/
│   ├── queries.py              # pgvector and full-text SQL queries over indexed sources
│   ├── fusion.py               # Reciprocal Rank Fusion (RRF) for hybrid search
│   ├── sqlite_reader.py        # Bounded, read-only query interface for mwi_enterprise.db
│   └── retriever.py            # Unified cross-source evidence retrieval & ID correlation
├── grounding/
│   └── validator.py            # Enforces citation syntax, source existence, and grounding
└── database/
    ├── supabase.py             # Supabase client construction
    ├── models.py               # SQLAlchemy table models used by Alembic autogenerate
    ├── chats.py                # Thread, message, and citation persistence
    └── documents.py            # Indexed documents, logs, emails, Slack chunks, and vectors

```

### Typed Dependencies and Outputs

The agent receives explicit dependencies scoped to the authenticated employee:

```
@dataclass
class InvestigationAgentDeps:
    user_id: str
    department: str
    thread_id: str
    retriever: HybridRetriever
    sqlite_reader: ReadOnlySQLiteReader
    grounding_validator: GroundingValidator


class Citation(BaseModel):
    citation_id: str          # e.g., "[SQL: payouts:PO-9821]" or "[LOG: gateway.log:412]"
    source_type: Literal["DOC", "SQL", "LOG", "EMAIL", "SLACK"]
    source_ref: str           # filename#p<page>, table:pk, filename:line, email_id, message_id
    excerpt: str              # Exact verbatim record, log line, or passage


class InvestigationAnswer(BaseModel):
    documented_facts: str     # Grounded findings with inline citations
    cross_source_synthesis: str # How records connect across systems
    caveats_and_missing_data: str # Explicit gaps, conflicts, or unanswerable aspects
    citations: list[Citation]

```

### Agent Instructions Contract

The agent's instructions (`assistant/instructions.md`) strictly enforce MWI's operational requirements:

* **Ground exclusively in MWI's dataset:** Never use external knowledge, web facts, or assumptions.

* **Never invent facts:** If records are missing from the July 1, 2026 – November 25, 2026 dataset, state clearly what cannot be determined.

* **Enforce exact citation formats:**

  * Documents: `[DOC: filename#p<page>]` (or section)

  * SQLite: `[SQL: table:primary_key]`

  * Logs: `[LOG: filename:line_number]`

  * Emails: `[EMAIL: email_id]`

  * Slack: `[SLACK: message_id]`

* **Currency & Timezone invariants:** Express all monetary values in **Indian Rupees (INR / ₹)** and interpret/display all timestamps in **strict UTC (ISO-8601)**.

* **Distinguish certainty levels:** Clearly separate directly documented facts from multi-source conclusions, cautious interpretations, and missing information.

## Retrieval & Data Correlation Strategy

SudoMakeMeCoffee uses a **Hybrid Unstructured + Bounded Structured Retrieval** strategy tailored to MWI's heterogeneous data:

1. **Hybrid Unstructured Search (Supabase Postgres):**

   * **Semantic Search (`pgvector`):** Embeds the employee's query via Gemini embeddings (`gemini-embedding-2`, 1536d) to find conceptually related SOPs, postmortems, town hall notes, emails, and Slack discussions.

   * **Lexical Search (`tsvector`):** Executes Postgres full-text search to match exact error codes, creator handles, agency names, and log event types.

   * **Reciprocal Rank Fusion (RRF):** Combines semantic and lexical rankings in Python, applying RBAC metadata filters based on the employee's department.

2. **Bounded Structured Querying (`mwi_enterprise.db`):**

   * Connects to `mwi_enterprise.db` strictly in **read-only mode** (`file:mwi_enterprise.db?mode=ro`).

   * Exposes safe, parameterized inspection tools to the PydanticAI agent (`lookup_creator`, `query_transactions`, `query_payouts`, `lookup_employee`, `execute_readonly_select`) with strict row limits and AST validation preventing any DDL/DML mutations (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `PRAGMA`).

3. **Cross-Source Identifier Correlation:**

   * The agent iteratively links records across tools using shared keys (`creator_id`, `employee_id`, `transaction_id`, `payout_id`, `incident_id`, and UTC timestamps) to reconstruct end-to-end timelines (e.g., linking a viewer Gem purchase $\rightarrow$ Super-Crown gift $\rightarrow$ payment gateway error log $\rightarrow$ Finance Slack thread $\rightarrow$ payout hold email).

## Role-Based Access Control (RBAC) & Security

Because MWI's dataset spans sensitive HR, Legal, Finance, Trust & Safety, and Infrastructure ACL records:

* **Authentication:** FastAPI verifies `Authorization: Bearer <token>` with Supabase Auth on every request.

* **Department Scoping:** Each indexed document/chunk and SQLite tool carries access-control metadata mapped to MWI's nine departments (Infrastructure, Engineering, Partnerships, Trust & Safety, Finance, Legal, Product, Communications, HR).

* **Read-Only Guarantee:** The assistant has zero write access to `mwi_enterprise.db`, cloud ACLs, email servers, Slack workspaces, or payout systems.

## Data Model (Supabase Postgres)

* `users`: One row per MWI employee, keyed by Supabase `auth.users.id`, storing `employee_id`, `email`, and `department`.

* `chat_threads`: Investigation thread metadata, owner `user_id`, title, and UTC timestamps.

* `chat_messages`: Ordered user queries and assistant responses with structured sections and AI SDK message JSON.

* `message_citations`: Normalized citation records linked to assistant messages (`citation_id`, `source_type`, `source_ref`, `verbatim_excerpt`).

* `source_documents`: Catalog of ingested enterprise files (PDF, DOCX, Markdown, TXT, JSON, CSV, log files, email archives, Slack exports) with department ACL tags and checksums.

* `document_chunks`: Retrieval-ready units storing:

  * `chunk_id` and `document_id`

  * `source_type` (`DOC`, `LOG`, `EMAIL`, `SLACK`)

  * `source_ref` (exact citation locator: page/section, log line range, `email_id`, or `message_id`)

  * `chunk_text` (verbatim passage/entry for exact display)

  * `embedding` (`vector(1536)`)

  * `search_vector` (generated `tsvector` for exact ID and keyword matching)

  * `metadata` (JSONB storing UTC timestamps, `creator_id`, `incident_id`, `department_acl`, etc.)

## Schema Management

Supabase Postgres schema changes are managed via SQLAlchemy models (`app/database/models/`) and Alembic migrations (`backend/alembic/versions/`):

1. Update the corresponding SQLAlchemy model in `app/database/models/`.

2. Generate migration: `uv run alembic revision --autogenerate -m "<change>"`.

3. Add explicit Postgres/Supabase operations in the migration (`create extension if not exists vector`, `vector(1536)` columns, generated `tsvector` columns, HNSW vector indexes, GIN full-text/JSONB indexes, and Row-Level Security policies).

4. Apply via Supabase's direct session connection string: `uv run alembic upgrade head`.

## Grounding and Citation Policy

Grounding is enforced programmatically in `backend/app/grounding/validator.py` before any response is finalized:

* Every factual assertion must include a citation matching `[DOC: ...]`, `[SQL: ...]`, `[LOG: ...]`, `[EMAIL: ...]`, or `[SLACK: ...]`.

* Every `source_ref` in the output must map directly to a chunk or SQLite row actually retrieved during the current investigation turn.

* Verbatim excerpts from the retrieved records are attached to the response payload so the UI can display the raw evidence alongside the synthesis.

* If a citation references a non-existent record or unretrieved source, `GroundingValidator` triggers a correction pass or returns a controlled insufficiency notice rather than surfacing an unverified claim.

## Error Handling

* `401 Unauthorized`: Missing, expired, or invalid Supabase JWT.

* `403 Forbidden`: Employee attempts to access another user's investigation thread or restricted department records.

* `404 Not Found`: Investigation thread or referenced source artifact does not exist.

* `422 Unprocessable Entity`: Invalid request payload or malformed query parameters.

* `502 Bad Gateway`: Upstream Gemini or Supabase service failure.

## Current Chat API

The chat prototype exposes these authenticated endpoints:

* `GET /chat/threads` lists the signed-in user's threads.
* `POST /chat/threads` creates a thread.
* `GET /chat/threads/{thread_id}/messages` loads ordered message history.
* `GET /chat/search?query=...` searches the signed-in user's saved chat messages.
* `POST /chat/stream` accepts AI SDK UI messages and streams an assistant reply using the UI message SSE protocol. Regenerating the latest answer replaces that assistant message without duplicating its user prompt.

Thread reads and writes are scoped to the verified Supabase user. Requests for an existing thread owned by another user return `403`; missing threads return `404`. The current streamed answer is an explicitly labeled demo stub, not a grounded investigation result. Retrieval and citation validation must be connected before the assistant is used for operational decisions.

When a signed-in user has no `public.users` profile, thread creation provisions one using the verified Supabase identity. If the identity has no department claim, the profile is marked `unassigned`; this does not grant department-scoped document access.

The workspace UI includes chat history search, grouped conversations, prompt discovery, and account/help panels. File, image, code, and document search remain unavailable until the relevant sources are indexed.

* `500 Internal Server Error`: Unexpected backend failure.

## Configuration

Each service uses a single validated configuration module:

### Frontend (`src/lib/env.ts`)

* `VITE_API_BASE_URL`

* `VITE_SUPABASE_URL`

* `VITE_SUPABASE_ANON_KEY`

### Backend (`app/config.py`)

* `SUPABASE_URL`

* `SUPABASE_ANON_KEY`

* `SUPABASE_SERVICE_ROLE_KEY`

* `DATABASE_URL` (direct Postgres URL for Alembic and server queries)

* `MWI_SQLITE_PATH` (path to read-only `mwi_enterprise.db`)

* `GEMINI_API_KEY`

* `GEMINI_GENERATION_MODEL` (default `gemini-3.5-flash-lite`)

* `GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-2`)

* `GEMINI_EMBEDDING_DIMENSIONS` (default `1536`)

* `ALLOWED_ORIGINS`

## Deployment Shape

Railway hosts two stateless services backed by hosted Supabase:

* **Frontend Service:** Static Vite SPA build.

* **Backend Service:** FastAPI + Uvicorn container with read-only mount/access to `mwi_enterprise.db`.

* **Supabase:** Hosts Auth, `pgvector` embeddings, full-text indexed logs/communications/docs, and investigation history.

## Explicit Non-Goals (Out of Scope)

Consistent with MWI's governance constraints, **SudoMakeMeCoffee** will strictly **not**:

* Initiate or approve creator payouts or financial adjustments.

* Ban, suspend, or restrict creator accounts.

* Modify `mwi_enterprise.db` or any enterprise source records.

* Alter cloud ACLs or execute infrastructure changes.

* Send Slack messages or emails on behalf of employees.

* Query external websites, live news, or non-MWI data sources.

* Replace MWI's underlying operational systems.