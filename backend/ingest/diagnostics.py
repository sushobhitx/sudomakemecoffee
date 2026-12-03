"""Read-only diagnostics for Gemini API, Settings, Supabase PostgreSQL, and pgvector."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from ingest.embeddings import EmbeddingClient, EmbeddingError


@dataclass(slots=True)
class CheckResult:
    passed: bool
    label: str
    detail: str = ""

    def format_line(self) -> str:
        tag = "[PASS]" if self.passed else "[FAIL]"
        return f"{tag} {self.label}" + (f" ({self.detail})" if self.detail else "")


def _mask_host(host: str | None) -> str:
    if not host:
        return "<none>"
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    return f"***{'.'.join(parts[-2:])}"


def run_diagnostics(*, verify_gemini_api: bool = True) -> list[CheckResult]:
    results: list[CheckResult] = []
    env_file = Path(".env")
    results.append(
        CheckResult(
            env_file.is_file(),
            "backend/.env file present",
            str(env_file.resolve()) if env_file.is_file() else "missing",
        )
    )

    try:
        from app.config import settings
    except ValidationError as exc:
        missing = ", ".join(
            str(err["loc"][0]) for err in exc.errors() if err.get("loc")
        )
        results.append(CheckResult(False, "Settings loaded", f"invalid: {missing}"))
        return results

    results.append(CheckResult(True, "Settings loaded"))

    try:
        settings.require_gemini_api_key()
        gemini_configured = True
        results.append(CheckResult(True, "Gemini API key configured"))
    except ValueError as exc:
        gemini_configured = False
        results.append(CheckResult(False, "Gemini API key configured", str(exc)))

    results.append(
        CheckResult(
            bool(settings.gemini_generation_model.strip()),
            "Generation model configured",
            settings.gemini_generation_model,
        )
    )
    results.append(
        CheckResult(
            bool(settings.gemini_embedding_model.strip()),
            "Embedding model configured",
            settings.gemini_embedding_model,
        )
    )
    results.append(
        CheckResult(
            settings.gemini_embedding_dimensions == 1536,
            f"Embedding dimensions = {settings.gemini_embedding_dimensions}",
        )
    )

    if verify_gemini_api and gemini_configured:
        try:
            vec = EmbeddingClient().embed_text("MWI diagnostic connectivity check")
            results.append(
                CheckResult(
                    len(vec) == settings.gemini_embedding_dimensions,
                    "Gemini embedding API reachable & dimension verified",
                    f"{settings.gemini_embedding_model} -> {len(vec)}d",
                )
            )
        except EmbeddingError as exc:
            results.append(
                CheckResult(
                    False,
                    "Gemini embedding API reachable & dimension verified",
                    str(exc),
                )
            )

    try:
        raw_db_url = settings.require_database_url()
        results.append(CheckResult(True, "Database URL configured"))
    except ValueError as exc:
        results.append(CheckResult(False, "Database URL configured", str(exc)))
        return results

    url = make_url(raw_db_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")

    is_tx_pooler = url.port == 6543
    if is_tx_pooler:
        results.append(
            CheckResult(
                False,
                "Supabase connection mode",
                "port 6543 (transaction pooler) detected; use direct/session port 5432",
            )
        )
    else:
        results.append(
            CheckResult(
                True,
                "Supabase connection mode",
                f"host={_mask_host(url.host)}, port={url.port or 5432}",
            )
        )

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT current_database(), current_schema(), current_user, version()"
                )
            ).one()
            results.append(
                CheckResult(
                    True,
                    "PostgreSQL connection established",
                    f"db={row[0]}, schema={row[1]}, user={row[2]}",
                )
            )

            pgvec = conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one_or_none()
            results.append(
                CheckResult(
                    pgvec is not None,
                    "pgvector available",
                    f"v{pgvec}" if pgvec else "not installed",
                )
            )

            for tbl in ("source_documents", "document_chunks"):
                exists = conn.execute(
                    text("SELECT to_regclass(:name)"),
                    {"name": f"public.{tbl}"},
                ).scalar_one_or_none()
                results.append(CheckResult(exists is not None, f"public.{tbl} exists"))

            dim_str = conn.execute(
                text(
                    """
                    SELECT format_type(a.atttypid, a.atttypmod)
                    FROM pg_attribute a
                    JOIN pg_class c ON c.oid = a.attrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relname = 'document_chunks'
                      AND a.attname = 'embedding'
                      AND NOT a.attisdropped
                    """
                )
            ).scalar_one_or_none()
            results.append(
                CheckResult(
                    dim_str == f"vector({settings.gemini_embedding_dimensions})",
                    f"document_chunks vector dimension = {settings.gemini_embedding_dimensions}",
                    f"actual={dim_str}" if dim_str else "column not found",
                )
            )

            tsvec_ok = conn.execute(
                text(
                    """
                    SELECT a.attgenerated
                    FROM pg_attribute a
                    JOIN pg_class c ON c.oid = a.attrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relname = 'document_chunks'
                      AND a.attname = 'search_vector'
                      AND NOT a.attisdropped
                    """
                )
            ).scalar_one_or_none()
            results.append(
                CheckResult(
                    bool(tsvec_ok),
                    "Generated TSVECTOR column search_vector present",
                    f"attgenerated={tsvec_ok!r}",
                )
            )

            indexes = (
                conn.execute(
                    text(
                        """
                    SELECT indexname FROM pg_indexes
                    WHERE schemaname = 'public'
                      AND tablename IN ('source_documents', 'document_chunks')
                    ORDER BY indexname
                    """
                    )
                )
                .scalars()
                .all()
            )
            expected_idx = {
                "ix_document_chunks_embedding_hnsw",
                "ix_document_chunks_search_vector",
                "ix_source_documents_department_acl",
            }
            missing_idx = sorted(expected_idx - set(indexes))
            results.append(
                CheckResult(
                    not missing_idx,
                    "Required GIN and HNSW indexes present",
                    "all present" if not missing_idx else f"missing={missing_idx}",
                )
            )

            alembic_ver = conn.execute(
                text("SELECT version_num FROM public.alembic_version LIMIT 1")
            ).scalar_one_or_none()
            results.append(
                CheckResult(
                    bool(alembic_ver),
                    "Alembic migration version recorded",
                    f"revision={alembic_ver}" if alembic_ver else "no revision",
                )
            )
    except SQLAlchemyError as exc:
        results.append(
            CheckResult(
                False,
                "PostgreSQL connection established",
                str(exc.__class__.__name__),
            )
        )
    finally:
        engine.dispose()

    return results


def main() -> int:
    results = run_diagnostics()
    for item in results:
        print(item.format_line())
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
