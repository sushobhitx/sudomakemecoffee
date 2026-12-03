"""Google Gemini embedding generation with batching, retries, and vector validation."""

from __future__ import annotations

import math
import re
import time
from collections.abc import Sequence

import httpx
import structlog
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.config import settings

logger = structlog.get_logger(__name__)

DEFAULT_BATCH_SIZE = 100
DEFAULT_MAX_RETRIES = 5
_RETRY_DELAY_RE = re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE)


class EmbeddingError(Exception):
    """Raised when Gemini embedding generation or validation fails."""


class EmbeddingClient:
    """Generates and validates fixed-dimension embeddings via Google Gemini API."""

    def __init__(
        self,
        client: genai.Client | None = None,
        model: str | None = None,
        dimensions: int | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_base_delay: float = 1.0,
    ) -> None:
        if client is not None:
            self._client = client
        else:
            api_key = settings.require_gemini_api_key()
            self._client = genai.Client(api_key=api_key)

        self.model = model or settings.gemini_embedding_model
        self.dimensions = dimensions or settings.gemini_embedding_dimensions
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.last_batch_count = 0
        self.last_failed_batches = 0

    def embed_text(self, text: str) -> list[float]:
        """Generate and validate an embedding for a single non-empty text."""
        return self.embed_texts([text])[0]

    def embed_texts(
        self,
        texts: Sequence[str],
        batch_size: int = DEFAULT_BATCH_SIZE,
    ) -> list[list[float]]:
        """Generate and validate embeddings for a sequence of texts in order."""
        if not texts:
            self.last_batch_count = 0
            self.last_failed_batches = 0
            return []
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")

        for idx, text in enumerate(texts):
            if not isinstance(text, str) or not text.strip():
                raise EmbeddingError(f"Empty or invalid text at index {idx}")

        all_embeddings: list[list[float]] = []
        self.last_batch_count = 0
        self.last_failed_batches = 0

        for start in range(0, len(texts), batch_size):
            batch = list(texts[start : start + batch_size])
            self.last_batch_count += 1
            try:
                batch_vectors = self._embed_batch_with_retry(batch)
            except EmbeddingError:
                self.last_failed_batches += 1
                raise
            all_embeddings.extend(batch_vectors)

        return all_embeddings

    def _embed_batch_with_retry(self, batch: list[str]) -> list[list[float]]:
        last_exc: Exception | None = None
        # Wrap each text as a separate Content so google-genai returns one
        # embedding per input rather than merging list[str] into one Content.
        contents = [
            genai_types.Content(parts=[genai_types.Part(text=text)]) for text in batch
        ]
        config = genai_types.EmbedContentConfig(output_dimensionality=self.dimensions)

        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.models.embed_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
                return self._validate_response(response, expected_count=len(batch))
            except genai_errors.ClientError as exc:
                status_code = getattr(exc, "code", None)
                if status_code == 429:
                    last_exc = exc
                else:
                    raise EmbeddingError(f"Permanent Gemini API error: {exc}") from exc
            except (
                genai_errors.ServerError,
                httpx.TransportError,
                OSError,
            ) as exc:
                last_exc = exc
            except EmbeddingError:
                raise
            except Exception as exc:
                raise EmbeddingError(
                    f"Unexpected Gemini embedding error: {exc}"
                ) from exc

            if attempt >= self.max_retries:
                break
            delay = self.retry_base_delay * (2**attempt)
            if (
                isinstance(last_exc, genai_errors.ClientError)
                and getattr(last_exc, "code", None) == 429
            ):
                match = _RETRY_DELAY_RE.search(str(last_exc))
                if match:
                    delay = max(delay, float(match.group(1)) + 2.0)
                else:
                    delay = max(delay, 20.0)
            logger.warning(
                "gemini_embedding_retry",
                attempt=attempt + 1,
                max_retries=self.max_retries,
                delay_seconds=delay,
                error=str(last_exc),
            )
            time.sleep(delay)

        raise EmbeddingError(
            f"Gemini embedding failed after {self.max_retries + 1} attempts: {last_exc}"
        ) from last_exc

    def _validate_response(
        self,
        response: object,
        expected_count: int,
    ) -> list[list[float]]:
        embeddings = getattr(response, "embeddings", None)
        if not embeddings or len(embeddings) != expected_count:
            actual = len(embeddings) if embeddings else 0
            raise EmbeddingError(
                f"Expected {expected_count} embeddings from Gemini API, got {actual}"
            )

        vectors: list[list[float]] = []
        for idx, item in enumerate(embeddings):
            raw_values = getattr(item, "values", None)
            if raw_values is None:
                raise EmbeddingError(f"Embedding at batch index {idx} has no values")
            vec = list(raw_values)
            if not vec:
                raise EmbeddingError(f"Embedding at batch index {idx} is empty")
            if len(vec) != self.dimensions:
                raise EmbeddingError(
                    f"Embedding at batch index {idx} has {len(vec)} dimensions; "
                    f"expected {self.dimensions}"
                )
            for dim_idx, val in enumerate(vec):
                if (
                    isinstance(val, bool)
                    or not isinstance(val, (int, float))
                    or not math.isfinite(val)
                ):
                    raise EmbeddingError(
                        f"Embedding at batch index {idx}, dim {dim_idx} has invalid "
                        "non-finite or non-numeric value"
                    )
            vectors.append([float(v) for v in vec])
        return vectors
