import logging
import uuid
from typing import Optional
import numpy as np
from pydantic import BaseModel, Field
from sklearn.cluster import HDBSCAN, KMeans
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.evidence import ThemeEvidence
from app.models.feedback import FeedbackItem
from app.models.theme import Theme
from app.models.workspace import Workspace
from app.services.embedding import _get_genai_client, embed_texts

logger = logging.getLogger(__name__)


class ThemeLabel(BaseModel):
    title: str = Field(description="Concise theme title under 6 words")
    summary: str = Field(description="2-sentence factual problem summary")


async def generate_theme_label(centroid_texts: list[str]) -> ThemeLabel:
    """Generate concise theme title and summary using Gemini 2.5 Flash at Temp 0.0."""
    client = _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            formatted_texts = "\n".join(f"- {t}" for t in centroid_texts[:3])
            prompt = (
                f"You are a strict Product Management AI. Given the following representative customer feedback quotes:\n"
                f"{formatted_texts}\n\n"
                f"Generate a concise theme title (maximum 6 words) and a factual 2-sentence summary describing the user problem."
            )
            response = client.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=ThemeLabel,
                ),
            )
            if response.text:
                import json
                parsed = json.loads(response.text)
                return ThemeLabel(**parsed)
        except Exception as exc:
            logger.warning("Gemini labeling call failed, falling back to deterministic labeling: %s", exc)

    # Deterministic fallback label generator
    primary = centroid_texts[0] if centroid_texts else "General Product Feedback"
    title_words = [w.strip(".,;:?!") for w in primary.split()[:5] if len(w) > 2]
    title = " ".join(title_words).title() if title_words else "Customer Feature Request"
    summary = f"Customer reports: {primary}"
    if len(centroid_texts) > 1:
        summary += f" Also noted: {centroid_texts[1]}"

    return ThemeLabel(title=title[:255], summary=summary)


async def run_clustering_pipeline(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    min_cluster_size: int = 3,
    min_samples: int = 2,
) -> dict:
    """
    Execute deterministic unsupervised clustering on workspace feedback items:
    1. Embed un-embedded items via Google GenAI.
    2. Cluster using HDBSCAN (or KMeans if N < 15).
    3. Calculate unique user breadth, total mentions, and loud-user skew.
    4. Label themes via Gemini 2.5 Flash at Temp 0.0.
    5. Persist themes and theme_evidence records atomically.
    """
    # 1. Fetch all items for this workspace
    items_query = await session.execute(
        select(FeedbackItem).where(FeedbackItem.workspace_id == workspace_id)
    )
    items = list(items_query.scalars().all())

    if not items:
        return {
            "workspace_id": workspace_id,
            "clusters_identified": 0,
            "noise_items_count": 0,
            "themes_created": 0,
        }

    # Ensure all items have embeddings
    unembedded = [item for item in items if item.embedding is None]
    if unembedded:
        texts_to_embed = [item.cleaned_text for item in unembedded]
        new_embeddings = await embed_texts(texts_to_embed)
        for item, emb in zip(unembedded, new_embeddings):
            item.embedding = emb
        await session.commit()

    # Prepare embedding matrix X
    embeddings_matrix = np.array([item.embedding for item in items], dtype=np.float32)
    n_samples = len(items)

    # 2. Choose clustering algorithm based on sample size
    if n_samples < 15:
        # Fallback for small sample size
        k = max(2, min(n_samples // 3, 5))
        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = kmeans.fit_predict(embeddings_matrix)
    else:
        # Standard HDBSCAN on L2-normalized vectors (Euclidean distance is monotonic to Cosine)
        effective_min_size = min(min_cluster_size, max(2, n_samples // 4))
        hdb = HDBSCAN(min_cluster_size=effective_min_size, min_samples=min_samples, metric="euclidean")
        labels = hdb.fit_predict(embeddings_matrix)

    unique_labels = [label for label in set(labels) if label != -1]
    noise_count = int(np.sum(labels == -1))
    themes_created = 0

    # Fetch workspace scoring weights
    ws_query = await session.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = ws_query.scalar_one()
    weights = workspace.scoring_weights or {"reach": 0.4, "severity": 0.4, "effort": 0.2}
    w_reach = float(weights.get("reach", 0.4))
    w_severity = float(weights.get("severity", 0.4))
    w_effort = float(weights.get("effort", 0.2))

    for label in unique_labels:
        cluster_indices = np.where(labels == label)[0]
        cluster_items = [items[i] for i in cluster_indices]

        if not cluster_items:
            continue

        # Compute centroid
        cluster_vectors = embeddings_matrix[cluster_indices]
        centroid = np.mean(cluster_vectors, axis=0)
        centroid_norm = np.linalg.norm(centroid)
        if centroid_norm > 0:
            centroid = centroid / centroid_norm

        # Rank items by cosine similarity to centroid
        similarities = np.dot(cluster_vectors, centroid)
        ranked_order = np.argsort(-similarities)
        top_indices = [cluster_indices[i] for i in ranked_order[:3]]
        centroid_quotes = [items[idx].cleaned_text for idx in top_indices]

        # Compute metrics
        total_mentions = len(cluster_items)
        unique_user_hashes = {item.user_id_hash for item in cluster_items}
        unique_user_count = len(unique_user_hashes)
        avg_sentiment = float(np.mean([item.sentiment_score for item in cluster_items]))
        effort_estimate = 2  # default story points baseline

        # Check loud user skew
        is_loud_user = (
            (total_mentions / max(1, unique_user_count) >= 3.0) and (unique_user_count < 3)
        )

        # Deterministic priority score
        ai_score = round(
            (w_reach * unique_user_count * 10.0) + (w_severity * avg_sentiment * 10.0) - (w_effort * effort_estimate * 5.0),
            2,
        )

        # Label theme via Gemini 2.5 Flash @ Temp 0.0
        label_result = await generate_theme_label(centroid_quotes)

        # Create Theme record
        theme = Theme(
            workspace_id=workspace_id,
            title=label_result.title,
            summary=label_result.summary,
            unique_user_count=unique_user_count,
            total_mentions=total_mentions,
            ai_impact_score=ai_score,
            effort_estimate=effort_estimate,
            is_loud_user_skewed=is_loud_user,
            conflict_flag=False,
            conflict_reason=None,
        )
        session.add(theme)
        await session.flush()  # obtain theme.id

        # Insert ThemeEvidence for EVERY item in cluster (Guarantees zero themes with 0 evidence)
        for idx in cluster_indices:
            item = items[idx]
            sim = float(np.dot(item.embedding, centroid))
            evidence = ThemeEvidence(
                theme_id=theme.id,
                feedback_item_id=item.id,
                similarity_score=round(max(0.0, min(1.0, sim)), 4),
            )
            session.add(evidence)

        themes_created += 1

    await session.commit()

    return {
        "workspace_id": workspace_id,
        "clusters_identified": len(unique_labels),
        "noise_items_count": noise_count,
        "themes_created": themes_created,
    }
