import logging
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_workspace_access
from app.core.database import get_db
from app.models.analytics import AnalyticsMetric
from app.models.evidence import ThemeEvidence
from app.models.feedback import FeedbackItem
from app.models.prd import PRD
from app.models.theme import Theme
from app.models.workspace import Workspace
from app.schemas.prd import (
    GeneratedPRDContent,
    PRDCreateRequest,
    PRDListResponse,
    PRDResponse,
)
from app.services.citation_gate import CitationIntegrityError, verify_and_persist_prd
from app.services.prd import synthesize_prd_candidate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["prds"])


def _to_prd_response(prd: PRD) -> PRDResponse:
    """Format SQLAlchemy PRD model into Pydantic PRDResponse."""
    content = GeneratedPRDContent.model_validate(prd.content_json)
    unique_citations = {
        str(cid)
        for req in content.requirements
        for cid in req.cited_feedback_ids
    }
    return PRDResponse(
        id=prd.id,
        workspace_id=prd.workspace_id,
        theme_id=prd.theme_id,
        title=prd.title,
        content_json=content,
        version=prd.version,
        created_at=prd.created_at,
        verification_status="verified",
        cited_evidence_count=len(unique_citations),
    )


@router.post(
    "/themes/{theme_id}/prds",
    response_model=PRDResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_and_verify_prd(
    request: Request,
    workspace_id: uuid.UUID,
    theme_id: uuid.UUID,
    payload: Optional[PRDCreateRequest] = None,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
):
    """
    Synthesize an evidence-grounded PRD via Gemini 2.5 Pro and verify 100% of citations
    against PostgreSQL theme_evidence before persisting.
    """
    # 1. Fetch theme ensuring workspace isolation
    theme_query = await db.execute(
        select(Theme).where(
            Theme.id == theme_id,
            Theme.workspace_id == workspace_id,
        )
    )
    theme = theme_query.scalar_one_or_none()
    if not theme:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Theme '{theme_id}' not found in workspace '{workspace_id}'.",
        )

    # 2. Fetch linked evidence items
    evidence_query = await db.execute(
        select(
            ThemeEvidence.feedback_item_id,
            FeedbackItem.cleaned_text,
            FeedbackItem.sentiment_score,
            FeedbackItem.user_id_hash,
        )
        .join(FeedbackItem, FeedbackItem.id == ThemeEvidence.feedback_item_id)
        .where(
            ThemeEvidence.theme_id == theme_id,
            FeedbackItem.workspace_id == workspace_id,
        )
    )
    evidence_rows = evidence_query.all()
    if not evidence_rows:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Cannot generate PRD: theme '{theme_id}' has zero verified evidence citations.",
        )

    evidence_items = [
        {
            "id": str(r.feedback_item_id),
            "cleaned_text": r.cleaned_text,
            "sentiment_score": r.sentiment_score,
            "user_id_hash": r.user_id_hash,
        }
        for r in evidence_rows
    ]

    # 3. Fetch workspace telemetry for context
    metrics_query = await db.execute(
        select(AnalyticsMetric).where(AnalyticsMetric.workspace_id == workspace_id)
    )
    metrics = [
        {
            "feature_tag": m.feature_tag,
            "active_users": m.active_users,
            "usage_trend_pct": m.usage_trend_pct,
        }
        for m in metrics_query.scalars().all()
    ]

    # 4. Synthesize candidate PRD with Gemini 2.5 Pro
    candidate = await synthesize_prd_candidate(
        theme_title=theme.title,
        theme_summary=theme.summary,
        unique_user_count=theme.unique_user_count,
        total_mentions=theme.total_mentions,
        conflict_flag=theme.conflict_flag,
        conflict_reason=theme.conflict_reason,
        evidence_items=evidence_items,
        analytics_metrics=metrics,
        focus_areas=payload.focus_areas if payload else None,
    )

    # 5. Run Zero-Tolerance Citation Verification Gate
    try:
        persisted_prd, verified_content = await verify_and_persist_prd(
            db=db,
            workspace_id=workspace_id,
            theme_id=theme_id,
            candidate_prd=candidate,
            theme_title=theme.title,
        )
    except CitationIntegrityError as err:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "type": "https://api.veritas.dev/errors/citation-integrity-violation",
                "title": "Citation Integrity Violation",
                "status": 422,
                "detail": err.message,
                "instance": str(request.url),
            },
        )

    return _to_prd_response(persisted_prd)


@router.get(
    "/prds/{prd_id}",
    response_model=PRDResponse,
    status_code=status.HTTP_200_OK,
)
async def get_prd_by_id(
    workspace_id: uuid.UUID,
    prd_id: uuid.UUID,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PRDResponse:
    """Retrieve verified PRD document by ID with workspace isolation."""
    query = await db.execute(
        select(PRD).where(
            PRD.id == prd_id,
            PRD.workspace_id == workspace_id,
        )
    )
    prd = query.scalar_one_or_none()
    if not prd:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"PRD '{prd_id}' not found in workspace '{workspace_id}'.",
        )

    return _to_prd_response(prd)


@router.get(
    "/themes/{theme_id}/prds",
    response_model=PRDListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_theme_prds(
    workspace_id: uuid.UUID,
    theme_id: uuid.UUID,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PRDListResponse:
    """List all PRDs generated for a specific theme."""
    query = await db.execute(
        select(PRD)
        .where(
            PRD.theme_id == theme_id,
            PRD.workspace_id == workspace_id,
        )
        .order_by(PRD.created_at.desc())
    )
    prds = list(query.scalars().all())
    formatted = [_to_prd_response(p) for p in prds]
    return PRDListResponse(prds=formatted, total=len(formatted))


@router.get(
    "/prds",
    response_model=PRDListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_workspace_prds(
    workspace_id: uuid.UUID,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> PRDListResponse:
    """List all PRDs in the workspace."""
    query = await db.execute(
        select(PRD)
        .where(PRD.workspace_id == workspace_id)
        .order_by(PRD.created_at.desc())
    )
    prds = list(query.scalars().all())
    formatted = [_to_prd_response(p) for p in prds]
    return PRDListResponse(prds=formatted, total=len(formatted))
