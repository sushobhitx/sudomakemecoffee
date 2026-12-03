# Backend setup

This project uses a separate Python + FastAPI backend because the server is responsible for AI and document-processing work, not just basic web CRUD. Python gives us the strongest ecosystem for ingestion, chunking, embeddings, retrieval, evaluation, and LLM workflows. Keeping this logic behind a dedicated API also keeps the frontend focused on the user experience while the backend owns data access, orchestration, and grounding.

## Init (from empty `backend/`)

```bash
cd backend
uv sync
uv add fastapi uvicorn pydantic pydantic-settings httpx structlog google-genai docling docling-core tiktoken supabase pydantic-ai sqlalchemy alembic "psycopg[binary]" pgvector
uv add --dev pytest ruff
```

## Database migrations

Alembic owns database schema changes for this project. SQLAlchemy models describe the app tables, and Alembic migrations apply those changes to Supabase Postgres.

## SQLAlchemy models

Models live in `app/database/models/`, one file per model. The `User` model
maps to the app's `users` table and mirrors the ID from Supabase `auth.users`. Chat threads
reference `users`; messages and citations belong to threads, and document
chunks belong to source documents.

Alembic is initialized under `backend/alembic/`. Its environment imports
`Base.metadata` from `app.database` and reads the database URL from
`app.config.settings`. Use the direct/session Supabase connection, not the
transaction pooler URL.

Create a migration after changing SQLAlchemy models:

```bash
uv run alembic revision --autogenerate -m "add document tables"
```

Review every generated migration. Autogenerate does not reliably include all
Supabase/Postgres-specific operations, so review the extension, vector and
full-text indexes, and RLS policies explicitly.

Preview the SQL without connecting to or changing the database:

```bash
cd backend
uv run alembic upgrade head --sql
```

Review the generated SQL, then apply migrations to the database configured in
`backend/.env`:

```bash
cd backend
uv run alembic upgrade head
```

The `upgrade head` command changes the database. Verify the configured target
and review the migration before running it.

## Run

```bash
cd backend
cp .env.example .env
# Fill in the required Gemini, Supabase, and database settings in .env.
uv sync
uv run uvicorn app.main:app --reload
```

## Imports (`from app...`)

`backend/app` is installed as an editable package by `uv sync`, so `from app...` imports work from uvicorn, direct Python execution, tests, and Jupyter kernels that use the backend venv.

The `[build-system]` and `[tool.hatch.build.targets.wheel]` sections in `backend/pyproject.toml` tell uv how to install the local `app/` package. Without that package install, imports depend on the current working directory or a manually configured `PYTHONPATH`, which is fragile in notebooks and IDE run buttons.

Preferred API server command:

```bash
cd backend
uv run uvicorn app.main:app --reload
```

Direct file execution also works:

```bash
cd backend
uv run python app/main.py
```

For Jupyter, install and select the backend kernel:

```bash
cd backend
uv run python -m ipykernel install --user --name sudomakemecoffee-backend --display-name "sudomakemecoffee Backend"
```

Then notebooks can import backend modules:

```python
from app.config import settings
```

## Sample SEC data

From the repo root (stdlib-only script, no backend env needed):

```bash
uv run data/download.py
```
