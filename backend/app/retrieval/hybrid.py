"""Hybrid retrieval (pgvector cosine + Postgres full-text search + RRF fusion)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ingest.embeddings import EmbeddingClient


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Ranked evidence chunk returned by hybrid retrieval."""

    chunk_id: str
    source_type: str
    source_ref: str
    chunk_text: str
    department_acl: list[str]
    metadata: dict[str, Any]
    rrf_score: float

    @property
    def citation(self) -> str:
        return f"[{self.source_type}: {self.source_ref}]"


class HybridRetriever:
    """Executes ACL-filtered pgvector + FTS search fused via Reciprocal Rank Fusion."""

    def __init__(
        self,
        engine: Engine,
        embedding_client: EmbeddingClient | None = None,
    ) -> None:
        self._engine = engine
        self._embedder = embedding_client or EmbeddingClient()

    def search(
        self,
        query: str,
        *,
        department: str | None = None,
        limit: int = 10,
        candidate_k: int = 30,
        rrf_k: int = 60,
    ) -> list[RetrievedChunk]:
        """Run semantic + full-text queries and fuse rankings with RRF."""
        if not query.strip():
            return []

        query_vec = self._embedder.embed_text(query)
        vec_literal = "[" + ",".join(f"{x:.8f}" for x in query_vec) + "]"

        acl_clause = (
            "AND sd.department_acl ? :department"
            if department is not None
            else ""
        )

        vector_sql = text(
            f"""
            SELECT
                dc.id::text AS chunk_id,
                sd.source_type,
                dc.source_ref,
                dc.chunk_text,
                sd.department_acl,
                dc.metadata,
                1 - (dc.embedding <=> CAST(:vec AS vector)) AS score
            FROM public.document_chunks dc
            JOIN public.source_documents sd ON sd.id = dc.document_id
            WHERE dc.embedding IS NOT NULL
              {acl_clause}
            ORDER BY dc.embedding <=> CAST(:vec AS vector)
            LIMIT :k
            """
        )

        fts_sql = text(
            f"""
            SELECT
                dc.id::text AS chunk_id,
                sd.source_type,
                dc.source_ref,
                dc.chunk_text,
                sd.department_acl,
                dc.metadata,
                ts_rank_cd(dc.search_vector, websearch_to_tsquery('english', :q)) AS score
            FROM public.document_chunks dc
            JOIN public.source_documents sd ON sd.id = dc.document_id
            WHERE dc.search_vector @@ websearch_to_tsquery('english', :q)
              {acl_clause}
            ORDER BY score DESC
            LIMIT :k
            """
        )

        params: dict[str, Any] = {"vec": vec_literal, "q": query, "k": candidate_k}
        if department is not None:
            params["department"] = department

        with self._engine.connect() as conn:
            vec_rows = conn.execute(vector_sql, params).mappings().all()
            fts_rows = conn.execute(fts_sql, params).mappings().all()

        scores: dict[str, float] = {}
        payloads: dict[str, dict[str, Any]] = {}

        for rank, row in enumerate(vec_rows, start=1):
            cid = str(row["chunk_id"])
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (rrf_k + rank)
            payloads[cid] = dict(row)

        for rank, row in enumerate(fts_rows, start=1):
            cid = str(row["chunk_id"])
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (rrf_k + rank)
            payloads[cid] = dict(row)

        ranked_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:limit]
        return [
            RetrievedChunk(
                chunk_id=cid,
                source_type=str(payloads[cid]["source_type"]),
                source_ref=str(payloads[cid]["source_ref"]),
                chunk_text=str(payloads[cid]["chunk_text"]),
                department_acl=list(payloads[cid]["department_acl"] or []),
                metadata=dict(payloads[cid]["metadata"] or {}),
                rrf_score=scores[cid],
            )
            for cid in ranked_ids
        ]

