from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors as genai_errors

from app.config import settings
from ingest.embeddings import EmbeddingClient, EmbeddingError


def _fake_gemini_response(vectors: list[list[float]]) -> SimpleNamespace:
    return SimpleNamespace(
        embeddings=[SimpleNamespace(values=vec) for vec in vectors]
    )


def test_embedding_client_defaults_to_gemini_settings() -> None:
    client = EmbeddingClient(client=MagicMock())
    assert client.model == "gemini-embedding-2"
    assert client.dimensions == 1536


def test_embedding_client_requires_gemini_api_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", None)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        EmbeddingClient()


def test_embed_texts_preserves_order_and_batches() -> None:
    mock_genai = MagicMock()
    v0 = [0.1] * 1536
    v1 = [0.2] * 1536
    v2 = [0.3] * 1536

    mock_genai.models.embed_content.side_effect = [
        _fake_gemini_response([v0, v1]),
        _fake_gemini_response([v2]),
    ]

    client = EmbeddingClient(client=mock_genai, dimensions=1536)
    result = client.embed_texts(["first", "second", "third"], batch_size=2)

    assert len(result) == 3
    assert result[0] == v0
    assert result[1] == v1
    assert result[2] == v2
    assert client.last_batch_count == 2
    assert client.last_failed_batches == 0
    assert mock_genai.models.embed_content.call_count == 2

    first_call = mock_genai.models.embed_content.call_args_list[0].kwargs
    assert first_call["model"] == "gemini-embedding-2"
    assert len(first_call["contents"]) == 2
    assert first_call["config"].output_dimensionality == 1536


def test_embed_texts_handles_empty_and_blank_inputs() -> None:
    client = EmbeddingClient(client=MagicMock(), dimensions=1536)
    assert client.embed_texts([]) == []

    with pytest.raises(EmbeddingError, match="Empty or invalid text"):
        client.embed_texts(["valid", "   "])


def test_embed_texts_rejects_wrong_dimension() -> None:
    mock_genai = MagicMock()
    mock_genai.models.embed_content.return_value = _fake_gemini_response([[0.5] * 768])

    client = EmbeddingClient(client=mock_genai, dimensions=1536)
    with pytest.raises(EmbeddingError, match="768 dimensions; expected 1536"):
        client.embed_text("hello")
    assert client.last_failed_batches == 1


def test_embed_texts_rejects_nan_and_inf() -> None:
    mock_genai = MagicMock()
    bad_vec = [0.1] * 1535 + [float("nan")]
    mock_genai.models.embed_content.return_value = _fake_gemini_response([bad_vec])

    client = EmbeddingClient(client=mock_genai, dimensions=1536)
    with pytest.raises(EmbeddingError, match="non-finite or non-numeric"):
        client.embed_text("nan check")

    inf_vec = [0.1] * 1535 + [float("inf")]
    mock_genai.models.embed_content.return_value = _fake_gemini_response([inf_vec])
    with pytest.raises(EmbeddingError, match="non-finite or non-numeric"):
        client.embed_text("inf check")


def test_embed_texts_retries_rate_limit_and_server_error_then_succeeds() -> None:
    mock_genai = MagicMock()
    rate_err = genai_errors.ClientError(429, {"error": {"message": "rate limit"}})
    server_err = genai_errors.ServerError(503, {"error": {"message": "unavailable"}})

    mock_genai.models.embed_content.side_effect = [
        rate_err,
        server_err,
        _fake_gemini_response([[0.9] * 1536]),
    ]

    client = EmbeddingClient(
        client=mock_genai,
        dimensions=1536,
        max_retries=2,
        retry_base_delay=0.0,
    )
    vec = client.embed_text("retry me")
    assert len(vec) == 1536
    assert mock_genai.models.embed_content.call_count == 3


def test_embed_texts_fails_fast_on_auth_error() -> None:
    mock_genai = MagicMock()
    auth_err = genai_errors.ClientError(401, {"error": {"message": "invalid api key"}})
    mock_genai.models.embed_content.side_effect = auth_err

    client = EmbeddingClient(client=mock_genai, dimensions=1536, max_retries=3)
    with pytest.raises(EmbeddingError, match="Permanent Gemini API error"):
        client.embed_text("fail fast")
    assert mock_genai.models.embed_content.call_count == 1
