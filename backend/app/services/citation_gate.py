import logging
import uuid
from typing import Any, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evidence import ThemeEvidence
from app.models.feedback import FeedbackItem
from app.models.prd import PRD
from app.models.theme import Theme
from app.schemas.prd import GeneratedPRDContent
from app.services.prd import repair_prd_citations

logger = logging.getLogger(__name__)


class CitationIntegrityError(Exception):
    """Raised when PRD requirements violate citation traceability invariants."""

    def __init__(
        self,
        message: str,
        invalid_ids: Optional[list[str]] = None,
        ungrounded_req_ids: Optional[list[str]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.invalid_ids = invalid_ids or []
        self.ungrounded_req_ids = ungrounded_req_ids or []


def validate_citations_against_whitelist(
    candidate: GeneratedPRDContent,
    valid_id_strings: set[str],
) -> tuple[list[str], list[str]]:
    """
    Check every requirement in candidate PRD against the valid evidence ID set.
    Returns (invalid_ids, ungrounded_req_ids).
    """
    invalid_ids: list[str] = []
    ungrounded_req_ids: list[str] = []

    if not candidate.requirements:
        return [], ["PRD-NO-REQUIREMENTS"]

    for req in candidate.requirements:
        if not req.cited_feedback_ids:
            ungrounded_req_ids.append(req.id)
            continue

        for cid in req.cited_feedback_ids:
            cid_str = str(cid)
            if cid_str not in valid_id_strings:
                invalid_ids.append(cid_str)

    # De-duplicate while preserving order
    unique_invalid = list(dict.fromkeys(invalid_ids))
    unique_ungrounded = list(dict.fromkeys(ungrounded_req_ids))
    return unique_invalid, unique_ungrounded


async def verify_and_persist_prd(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    theme_id: uuid.UUID,
    candidate_prd: GeneratedPRDContent,
    theme_title: str,
    max_repair_retries: int = 2,
    use_mock: bool = False,
) -> tuple[PRD, GeneratedPRDContent]:
    """
    Zero-Tolerance Citation Verification Gate.
    Asserts 100% of cited_feedback_ids exist in theme_evidence for the given theme & workspace.
    Runs bounded repair retries (max 2) before hard-failing with CitationIntegrityError.
    Never silently invents or strips citations.
    """
    # 1. Fetch valid evidence rows from PostgreSQL
    stmt = (
        select(
            ThemeEvidence.feedback_item_id,
            FeedbackItem.cleaned_text,
            FeedbackItem.sentiment_score,
            FeedbackItem.user_id_hash,
        )
        .join(FeedbackItem, FeedbackItem.id == ThemeEvidence.feedback_item_id)
        .join(Theme, Theme.id == ThemeEvidence.theme_id)
        .where(
            ThemeEvidence.theme_id == theme_id,
            Theme.workspace_id == workspace_id,
            FeedbackItem.workspace_id == workspace_id,
        )
    )
    result = await db.execute(stmt)
    evidence_rows = result.all()

    if not evidence_rows:
        raise CitationIntegrityError(
            message=f"Theme '{theme_id}' has zero verified evidence links in workspace '{workspace_id}'. Cannot generate grounded PRD.",
            invalid_ids=[],
            ungrounded_req_ids=[r.id for r in candidate_prd.requirements],
        )

    valid_evidence_items: list[dict[str, Any]] = [
        {
            "id": str(r.feedback_item_id),
            "cleaned_text": r.cleaned_text,
            "sentiment_score": r.sentiment_score,
            "user_id_hash": r.user_id_hash,
        }
        for r in evidence_rows
    ]
    valid_id_strings: set[str] = {item["id"] for item in valid_evidence_items}

    # 2. Check candidate PRD citations
    current_candidate = candidate_prd
    invalid_ids, ungrounded_reqs = validate_citations_against_whitelist(
        current_candidate, valid_id_strings
    )

    # 3. Bounded repair retries (at most max_repair_retries)
    if invalid_ids or ungrounded_reqs:
        for retry_num in range(1, max_repair_retries + 1):
            logger.warning(
                "Citation violation detected for theme %s: invalid_ids=%s, ungrounded=%s. Executing repair retry %d/%d.",
                theme_id,
                invalid_ids,
                ungrounded_reqs,
                retry_num,
                max_repair_retries,
            )
            current_candidate = await repair_prd_citations(
                candidate_prd=current_candidate,
                invalid_ids=invalid_ids,
                valid_evidence_items=valid_evidence_items,
                theme_title=theme_title,
                use_mock=use_mock,
            )
            invalid_ids, ungrounded_reqs = validate_citations_against_whitelist(
                current_candidate, valid_id_strings
            )
            if not invalid_ids and not ungrounded_reqs:
                logger.info("Citation repair succeeded on retry %d/%d.", retry_num, max_repair_retries)
                break

    # 4. Strict hard rejection if violations remain
    if invalid_ids or ungrounded_reqs:
        error_details = []
        if invalid_ids:
            error_details.append(f"Invalid/hallucinated UUIDs: {invalid_ids}")
        if ungrounded_reqs:
            error_details.append(f"Ungrounded requirements with empty citations: {ungrounded_reqs}")

        raise CitationIntegrityError(
            message=f"Citation verification failed for theme '{theme_id}': {'; '.join(error_details)}.",
            invalid_ids=invalid_ids,
            ungrounded_req_ids=ungrounded_reqs,
        )

    # 5. Compute next PRD version for this theme and persist verified PRD
    version_result = await db.execute(
        select(func.coalesce(func.max(PRD.version), 0)).where(
            PRD.workspace_id == workspace_id,
            PRD.theme_id == theme_id,
        )
    )
    next_version = int(version_result.scalar_one()) + 1

    prd = PRD(
        workspace_id=workspace_id,
        theme_id=theme_id,
        title=f"PRD: {theme_title[:200]}",
        content_json=current_candidate.model_dump(mode="json"),
        version=next_version,
    )
    db.add(prd)
    await db.commit()
    await db.refresh(prd)

    return prd, current_candidate
