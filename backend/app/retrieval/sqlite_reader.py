"""Bounded, read-only SQLite query layer for mwi_enterprise.db."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings

ALLOWED_TABLES: dict[str, str] = {
    "agencies": "agency_id",
    "channel_status": "creator_id",
    "creators": "creator_id",
    "dmca_strikes": "strike_id",
    "employees": "emp_id",
    "fraud_overrides": "override_id",
    "incidents": "incident_id",
    "payouts": "payout_id",
    "projects": "project_id",
    "role_permissions": "perm_id",
    "transactions": "txn_id",
}

_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


class SQLiteQueryError(ValueError):
    """Raised when a SQLite query violates read-only or allowlist constraints."""


@dataclass(frozen=True, slots=True)
class SQLiteRow:
    """Structured database row with exact [SQL: table:pk] citation."""

    table: str
    primary_key: str
    data: dict[str, Any]

    @property
    def citation(self) -> str:
        return f"[SQL: {self.table}:{self.primary_key}]"


class ReadOnlySQLiteReader:
    """Safe, read-only SQLite access layer for MWI enterprise records."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        raw_path = Path(db_path or settings.mwi_sqlite_path)
        self.db_path = raw_path.resolve()
        if not self.db_path.is_file():
            raise FileNotFoundError(f"SQLite database not found: {self.db_path}")

    def _connect(self) -> sqlite3.Connection:
        uri = f"file:{self.db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def get_table_counts(self) -> dict[str, int]:
        """Return exact row counts for all allowlisted tables."""
        counts: dict[str, int] = {}
        with self._connect() as conn:
            for table in sorted(ALLOWED_TABLES):
                row = conn.execute(f"SELECT count(*) AS cnt FROM {table}").fetchone()
                counts[table] = int(row["cnt"])
        return counts

    def lookup_by_pk(self, table: str, pk_value: str) -> SQLiteRow | None:
        """Fetch a single row from an allowlisted table by its primary key."""
        pk_col = ALLOWED_TABLES.get(table)
        if not pk_col:
            raise SQLiteQueryError(f"Table '{table}' is not in ALLOWED_TABLES")

        with self._connect() as conn:
            row = conn.execute(
                f"SELECT * FROM {table} WHERE {pk_col} = ?",
                (pk_value,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        return SQLiteRow(table=table, primary_key=str(data[pk_col]), data=data)

    def query_table(
        self,
        table: str,
        *,
        filters: dict[str, Any] | None = None,
        limit: int = 50,
    ) -> list[SQLiteRow]:
        """Run a parameterized equality query against an allowlisted table."""
        pk_col = ALLOWED_TABLES.get(table)
        if not pk_col:
            raise SQLiteQueryError(f"Table '{table}' is not in ALLOWED_TABLES")
        if limit <= 0 or limit > 200:
            raise SQLiteQueryError("limit must be between 1 and 200")

        with self._connect() as conn:
            valid_cols = {
                r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            clauses: list[str] = []
            params: list[Any] = []
            for col, val in (filters or {}).items():
                if col not in valid_cols:
                    raise SQLiteQueryError(
                        f"Invalid column '{col}' for table '{table}'"
                    )
                clauses.append(f"{col} = ?")
                params.append(val)

            where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            params.append(limit)
            rows = conn.execute(
                f"SELECT * FROM {table}{where_sql} LIMIT ?",
                params,
            ).fetchall()

        return [
            SQLiteRow(table=table, primary_key=str(dict(r)[pk_col]), data=dict(r))
            for r in rows
        ]

    def execute_readonly_select(
        self,
        sql: str,
        params: tuple[Any, ...] = (),
        *,
        max_rows: int = 100,
    ) -> list[dict[str, Any]]:
        """Execute a validated read-only SELECT query with strict row bounds."""
        stripped = sql.strip().rstrip(";")
        if not stripped.lower().startswith("select"):
            raise SQLiteQueryError("Only SELECT statements are permitted")
        if ";" in stripped:
            raise SQLiteQueryError("Multiple SQL statements are not permitted")
        if _FORBIDDEN_SQL_RE.search(stripped):
            raise SQLiteQueryError("Forbidden SQL keyword detected")

        bounded_sql = f"SELECT * FROM ({stripped}) LIMIT ?"
        with self._connect() as conn:
            rows = conn.execute(bounded_sql, (*params, max_rows)).fetchall()
        return [dict(r) for r in rows]
