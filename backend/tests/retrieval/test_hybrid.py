from unittest.mock import MagicMock

from app.retrieval.hybrid import HybridRetriever


class StubEmbedder:
    def embed_text(self, text: str) -> list[float]:
        return [0.1, 0.2]


def _result(rows: list[dict[str, object]]) -> MagicMock:
    result = MagicMock()
    result.mappings.return_value.all.return_value = rows
    return result


def _row(chunk_id: str, source_ref: str) -> dict[str, object]:
    return {
        "chunk_id": chunk_id,
        "source_type": "DOC",
        "source_ref": source_ref,
        "chunk_text": source_ref,
        "department_acl": ["Finance"],
        "metadata": {},
        "score": 0.9,
    }


def test_search_without_department_fails_closed() -> None:
    engine = MagicMock()
    embedder = MagicMock()
    retriever = HybridRetriever(engine, embedding_client=embedder)

    assert retriever.search("payout records") == []

    embedder.embed_text.assert_not_called()
    engine.connect.assert_not_called()


def test_search_scopes_both_retrieval_queries_and_fuses_results() -> None:
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.side_effect = [
        _result([_row("a", "a.md"), _row("b", "b.md")]),
        _result([_row("b", "b.md"), _row("a", "a.md")]),
    ]
    retriever = HybridRetriever(engine, embedding_client=StubEmbedder())

    results = retriever.search("payout records", department=" Finance ")

    assert [result.source_ref for result in results] == ["a.md", "b.md"]
    assert results[0].rrf_score == results[1].rrf_score
    for call in connection.execute.call_args_list:
        statement, parameters = call.args
        assert "AND sd.department_acl ? :department" in str(statement)
        assert parameters["department"] == "Finance"
