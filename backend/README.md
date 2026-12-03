# Backend

FastAPI service for SudoMakeMeCoffee. Requires Python 3.12+ and `uv`.

From this directory:

```bash
uv sync
uv run uvicorn app.main:app --reload
```

Set the required `GEMINI_API_KEY` and `DATABASE_URL` values in `.env` in this directory (copy from `.env.example`), along with `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` for auth flows. Optional settings include `GEMINI_GENERATION_MODEL` (default `gemini-3.5-flash-lite`), `GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-2`), `GEMINI_EMBEDDING_DIMENSIONS` (default `1536`), and comma-separated `ALLOWED_ORIGINS`. Never commit `.env` or real credentials.

The root URL links to the API docs and health check. Verify health with
`curl http://localhost:8000/health`.

SQLAlchemy models are split into files in `app/database/models/`. Run model checks with
`uv run pytest tests/database`.

Alembic migrations are in `alembic/`. Review the target and migration before
applying any schema changes.

Manage dependencies with `uv add <package>`, `uv add --dev <package>`, and
`uv remove <package>`. Run lint with `uv run ruff check app`.
