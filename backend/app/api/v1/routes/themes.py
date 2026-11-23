import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import verify_workspace_access
from app.core.database import get_db
from app.models.evidence import ThemeEvidence
from app.models.feedback import FeedbackItem
from app.models.theme import Theme
from app.models.workspace import Workspace
from app.schemas.theme import (
    ClusteringRunRequest,
    ClusteringRunResponse,
    ThemeEvidenceItem,
    ThemeEvidenceResponse,
    ThemeListResponse,
    ThemeResponse,
)
from app.services.analytics import evaluate_say_vs_do_conflicts
from app.services.clustering import run_clustering_pipeline

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["themes"])


@router.post(
    "/clustering-runs",
    response_model=ClusteringRunResponse,
    status_code=status.HTTP_200_OK,
)
async def trigger_clustering_run(
    workspace_id: uuid.UUID,
    payload: Optional[ClusteringRunRequest] = None,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ClusteringRunResponse:
    """Execute unsupervised clustering and evaluate telemetry conflicts."""
    min_size = payload.min_cluster_size if payload else 3
    min_samp = payload.min_samples if payload else 2

    result = await run_clustering_pipeline(
        session=db,
        workspace_id=workspace_id,
        min_cluster_size=min_size,
        min_samples=min_samp,
    )

    # Check for Say vs. Do conflicts against telemetry
    await evaluate_say_vs_do_conflicts(db, workspace_id)

    return ClusteringRunResponse(
        status="completed",
        workspace_id=workspace_id,
        clusters_identified=result["clusters_identified"],
        noise_items_count=result["noise_items_count"],
        themes_created=result["themes_created"],
    )


@router.get("/themes", response_model=ThemeListResponse)
async def list_themes(
    workspace_id: uuid.UUID,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ThemeListResponse:
    """List ranked themes for the workspace sorted by effective priority score."""
    # Subquery for evidence counts
    evidence_count_subq = (
        select(ThemeEvidence.theme_id, func.count(ThemeEvidence.feedback_item_id).label("cnt"))
        .group_by(ThemeEvidence.theme_id)
        .subquery()
    )

    query = (
        select(
            Theme,
            func.coalesce(evidence_count_subq.c.cnt, 0).label("evidence_count"),
        )
        .outerjoin(evidence_count_subq, Theme.id == evidence_count_subq.c.theme_id)
        .where(Theme.workspace_id == workspace_id)
    )

    results = await db.execute(query)
    theme_rows = results.all()

    items: list[ThemeResponse] = []
    for theme, ev_count in theme_rows:
        effective_score = theme.pm_impact_override if theme.pm_impact_override is not None else theme.ai_impact_score
        items.append(
            ThemeResponse(
                id=theme.id,
                workspace_id=theme.workspace_id,
                title=theme.title,
                summary=theme.summary,
                unique_user_count=theme.unique_user_count,
                total_mentions=theme.total_mentions,
                ai_impact_score=theme.ai_impact_score,
                pm_impact_override=theme.pm_impact_override,
                effective_score=round(effective_score, 2),
                effort_estimate=theme.effort_estimate,
                conflict_flag=theme.conflict_flag,
                conflict_reason=theme.conflict_reason,
                is_loud_user_skewed=theme.is_loud_user_skewed,
                evidence_count=ev_count,
                created_at=theme.created_at,
            )
        )

    # Sort descending by effective priority score
    items.sort(key=lambda t: t.effective_score, reverse=True)
    return ThemeListResponse(themes=items)


@router.get("/themes/{theme_id}/evidence", response_model=ThemeEvidenceResponse)
async def get_theme_evidence(
    workspace_id: uuid.UUID,
    theme_id: uuid.UUID,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> ThemeEvidenceResponse:
    """Retrieve verified verbatim evidence for a specific theme in the Evidence Drawer."""
    # Verify theme exists and belongs to target workspace
    theme_query = await db.execute(
        select(Theme).where(Theme.id == theme_id, Theme.workspace_id == workspace_id)
    )
    theme = theme_query.scalar_one_or_none()
    if not theme:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Theme '{theme_id}' not found in workspace '{workspace_id}'.",
        )

    # Query evidence links joined with feedback items
    query = (
        select(ThemeEvidence, FeedbackItem)
        .join(FeedbackItem, ThemeEvidence.feedback_item_id == FeedbackItem.id)
        .where(ThemeEvidence.theme_id == theme_id)
        .order_by(ThemeEvidence.similarity_score.desc())
    )

    results = await db.execute(query)
    evidence_rows = results.all()

    evidence_items = [
        ThemeEvidenceItem(
            feedback_item_id=fb.id,
            cleaned_text=fb.cleaned_text,
            sentiment_score=fb.sentiment_score,
            user_id_hash=fb.user_id_hash,
            similarity_score=ev.similarity_score,
            source_type=fb.source_type,
        )
        for ev, fb in evidence_rows
    ]

    return ThemeEvidenceResponse(theme_id=theme_id, evidence=evidence_items)
