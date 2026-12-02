# Backend

FastAPI service for SudoMakeMeCoffee. Requires Python 3.12+ and `uv`.

From this directory:

```bash
uv sync
uv run uvicorn app.main:app --reload
```

Set the required `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
`SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, and `OPENAI_API_KEY` values in
`.env` in this directory. Optional settings include `OPENAI_EMBEDDING_MODEL`,
`OPENAI_EMBEDDING_DIMENSIONS`, and comma-separated `ALLOWED_ORIGINS`.
Never commit `.env` or real credentials.

The root URL links to the API docs and health check. Verify health with
`curl http://localhost:8000/health`.

SQLAlchemy models are split into files in `app/database/models/`. Run model checks with
`uv run pytest tests/database`.

Alembic migrations are in `alembic/`. Review the target and migration before
applying any schema changes.

Manage dependencies with `uv add <package>`, `uv add --dev <package>`, and
`uv remove <package>`. Run lint with `uv run ruff check app`.
