import hashlib
import logging
import uuid
from typing import Optional
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.feedback import FeedbackItem

logger = logging.getLogger(__name__)


def _get_genai_client():
    """Retrieve Google GenAI client if GEMINI_API_KEY is configured."""
    if not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY.startswith("your_"):
        return None
    try:
        from google import genai
        from google.genai import types
        return genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
    except Exception as exc:
        logger.warning("Failed to initialize Google GenAI client: %s", exc)
        return None


def _deterministic_mock_embedding(text: str, dim: int = 768) -> list[float]:
    """
    Deterministic pseudo-embedding for testing/offline environments.
    Projects semantic token hashes onto a 768-dimensional L2-normalized vector.
    """
    words = text.lower().split()
    vector = np.zeros(dim, dtype=np.float32)

    for word in words:
        word_hash = int(hashlib.sha256(word.encode("utf-8")).hexdigest(), 16)
        # Distribute word signal across 8 coordinates
        for i in range(8):
            idx = (word_hash + i * 97) % dim
            sign = 1.0 if ((word_hash >> i) & 1) else -1.0
            vector[idx] += sign

    # Add small baseline noise based on full text hash
    full_hash = int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16)
    rng = np.random.default_rng(full_hash % (2**32))
    vector += rng.normal(0, 0.05, dim).astype(np.float32)

    norm = np.linalg.norm(vector)
    if norm > 0:
        vector = vector / norm
    else:
        vector[0] = 1.0

    return vector.tolist()


def normalize_l2(vector: list[float]) -> list[float]:
    """Compute L2 unit normalization on a float vector."""
    arr = np.array(vector, dtype=np.float32)
    norm = np.linalg.norm(arr)
    if norm > 0:
        arr = arr / norm
    return arr.tolist()


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Generate 768-dimensional L2-normalized embeddings using Google GenAI SDK.
    Batches requests in chunks of 50 to respect API limits.
    Falls back to deterministic semantic projection if no live API key is configured.
    """
    if not texts:
        return []

    client = _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            all_embeddings = []
            batch_size = 50

            for i in range(0, len(texts), batch_size):
                chunk = texts[i : i + batch_size]
                response = client.models.embed_content(
                    model=settings.GEMINI_EMBEDDING_MODEL,
                    contents=chunk,
                    config=types.EmbedContentConfig(
                        output_dimensionality=settings.GEMINI_EMBEDDING_DIM,
                    ),
                )
                if hasattr(response, "embeddings") and response.embeddings:
                    for emb in response.embeddings:
                        values = getattr(emb, "values", [])
                        all_embeddings.append(normalize_l2(values))
            
            if len(all_embeddings) == len(texts):
                return all_embeddings
        except Exception as exc:
            logger.warning("Google GenAI embedding call failed, using deterministic fallback: %s", exc)

    # Deterministic fallback
    return [normalize_l2(_deterministic_mock_embedding(t, dim=settings.GEMINI_EMBEDDING_DIM)) for t in texts]


async def is_semantic_duplicate(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    embedding: list[float],
    threshold: float = 0.96,
) -> bool:
    """
    Check if a candidate embedding has cosine similarity > threshold (>0.96)
    against any existing feedback item in the workspace.
    pgvector cosine distance = 1 - cosine_similarity.
    """
    if not embedding:
        return False

    max_distance = 1.0 - threshold  # e.g., 0.04 for threshold 0.96

    query = (
        select(FeedbackItem.id)
        .where(
            FeedbackItem.workspace_id == workspace_id,
            FeedbackItem.embedding.isnot(None),
            FeedbackItem.embedding.cosine_distance(embedding) < max_distance,
        )
        .limit(1)
    )

    result = await session.execute(query)
    match = result.scalar_one_or_none()
    return match is not None
