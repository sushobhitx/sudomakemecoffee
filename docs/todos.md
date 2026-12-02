# Project TODOs

## Current baseline

- Backend dependency manifest and `uv.lock` are present.
- Backend application code and frontend application scaffold are not present yet.
- Project docs describe MWI Intelligence Copilot, while `README.md` still describes a Driftwood Capital SEC research tool.

## Phase 0 — Align project scope

- [ ] Update `README.md` to match the MWI client brief, dataset, and intended product.
- [ ] Confirm the first release scope, supported source formats, and pilot departments.
- [ ] Define the required environment variables and ensure real `.env` files are excluded from version control.

## Phase 1 — Application scaffold

- [x] Create the backend `app` package and `app/config.py` using Pydantic Settings.
- [ ] Validate required backend settings at startup and keep environment reads centralized.
- [x] Create the FastAPI application entrypoint and a basic health endpoint.
- [ ] Scaffold the Vite + React + TypeScript frontend and install the declared frontend stack.
- [ ] Add centralized frontend environment validation in `src/lib/env.ts`.
- [ ] Document local backend and frontend startup and verify both run locally.

## Phase 2 — Supabase, schema, and authentication

- [ ] Create/configure the Supabase project for local development and deployment.
- [ ] Define SQLAlchemy models for profiles, chat threads, messages, source documents, chunks, and citations.
- [ ] Initialize Alembic and add reviewed migrations for tables, `pgvector`, full-text indexes, and RLS policies.
- [ ] Implement email-based Supabase authentication and backend JWT verification.
- [ ] Enforce department-based access controls for users and retrieved evidence.

## Phase 3 — Data ingestion

- [ ] Inventory the supplied corpus and record source IDs, departments, and access restrictions.
- [ ] Build ingestion for PDF, DOCX, Markdown, TXT, JSON, CSV, email, Slack, and log sources.
- [ ] Preserve source locations and identifiers needed for exact citations.
- [ ] Chunk and embed eligible content, then store it with searchable metadata.
- [ ] Make ingestion repeatable and verify that it does not create duplicate records.

## Phase 4 — Evidence retrieval

- [ ] Implement semantic and PostgreSQL full-text retrieval with department filters.
- [ ] Fuse ranked results and return source excerpts with citation metadata.
- [ ] Build bounded, parameterized, read-only queries for `mwi_enterprise.db`.
- [ ] Correlate records across sources using creator, employee, transaction, payout, and incident IDs.
- [ ] Validate retrieval against representative investigation questions and known source records.

## Phase 5 — Grounded assistant and API

- [ ] Define typed assistant dependencies, answer sections, evidence items, and citations.
- [ ] Implement the PydanticAI investigation flow using only retrieved evidence and approved tools.
- [ ] Validate citations against evidence retrieved for the current request.
- [ ] Return explicit gaps or conflicts instead of unsupported claims.
- [ ] Add authenticated chat, streaming, thread history, and citation/evidence API endpoints.

## Phase 6 — Frontend experience

- [ ] Add sign-in and protected application routes.
- [ ] Build the investigation chat flow and connect it to the authenticated backend API.
- [ ] Render answer sections, exact citations, and underlying source evidence.
- [ ] Show loading, empty, network-error, and permission-denied states.
- [ ] Manually verify the main investigation flow in the browser.

## Phase 7 — Verification and release

- [ ] Add backend tests for configuration, ingestion, retrieval, read-only query boundaries, and citation/grounding rules.
- [ ] Run backend linting and the fast test suite; run frontend type-checking and linting.
- [ ] Review secret handling, CORS, authentication, RLS, and SQLite read-only access.
- [ ] Configure and deploy the backend and frontend services on Railway.
- [ ] Run an end-to-end pilot with the five target departments and measure investigation-time reduction.