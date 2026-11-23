import csv
import io
import time
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_workspace_access
from app.core.database import get_db
from app.models.feedback import FeedbackItem
from app.models.workspace import Workspace
from app.schemas.feedback import (
    FeedbackBatchIngestRequest,
    FeedbackItemInput,
    IngestionReceipt,
)
from app.services.hygiene import (
    compute_content_hash,
    hash_user_id,
    is_noise,
    scrub_pii,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["feedback"])


@router.post(
    "/feedback-ingest",
    response_model=IngestionReceipt,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_feedback(
    workspace_id: uuid.UUID,
    request: Request,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> IngestionReceipt:
    """
    Ingest customer feedback in batch JSON or multipart CSV format.
    Executes regex PII scrubbing, salted user hashing, noise filtering, and exact deduplication.
    """
    start_time = time.perf_counter()

    raw_items: list[FeedbackItemInput] = []
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        try:
            body = await request.json()
            payload = FeedbackBatchIngestRequest.model_validate(body)
            raw_items = payload.items
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON payload: {exc}",
            )
    elif "multipart/form-data" in content_type:
        try:
            form = await request.form()
            file_field = form.get("file")
            if not file_field:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Multipart upload missing 'file' field.",
                )
            content = await file_field.read()
            decoded = content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(decoded))
            for row in reader:
                raw_items.append(
                    FeedbackItemInput(
                        source_type=row.get("source_type", "csv_upload"),
                        user_identifier=row.get("user_identifier", "anonymous"),
                        raw_text=row.get("raw_text", ""),
                        sentiment_severity=float(row.get("sentiment_severity", 1.0)),
                    )
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to parse CSV upload: {exc}",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Content-Type must be either 'application/json' or 'multipart/form-data'.",
        )

    total_received = len(raw_items)
    pii_redacted_count = 0
    noise_filtered_count = 0
    deduplicated_count = 0
    items_to_insert: list[FeedbackItem] = []

    # Query existing content hashes for exact deduplication within this workspace
    existing_hashes_query = await db.execute(
        select(FeedbackItem.content_hash).where(FeedbackItem.workspace_id == workspace_id)
    )
    existing_hashes = set(existing_hashes_query.scalars().all())
    batch_hashes: set[str] = set()

    for item in raw_items:
        raw_text = item.raw_text.strip()
        if not raw_text:
            noise_filtered_count += 1
            continue

        # 1. Pre-LLM PII scrubbing
        cleaned_text, had_pii = scrub_pii(raw_text)
        if had_pii:
            pii_redacted_count += 1

        # 2. Noise filtering (<4 words)
        if is_noise(cleaned_text):
            noise_filtered_count += 1
            continue

        # 3. Exact deduplication
        content_hash = compute_content_hash(cleaned_text)
        if content_hash in existing_hashes or content_hash in batch_hashes:
            deduplicated_count += 1
            continue

        batch_hashes.add(content_hash)
        user_hash = hash_user_id(item.user_identifier)

        feedback_entry = FeedbackItem(
            workspace_id=workspace_id,
            source_type=item.source_type,
            user_id_hash=user_hash,
            raw_text=raw_text,
            cleaned_text=cleaned_text,
            content_hash=content_hash,
            sentiment_score=item.sentiment_severity,
            embedding=None,
        )
        items_to_insert.append(feedback_entry)

    # Bulk commit valid items
    if items_to_insert:
        db.add_all(items_to_insert)
        await db.commit()

    duration_ms = (time.perf_counter() - start_time) * 1000

    return IngestionReceipt(
        workspace_id=workspace_id,
        total_received=total_received,
        inserted_count=len(items_to_insert),
        deduplicated_count=deduplicated_count,
        pii_redacted_count=pii_redacted_count,
        noise_filtered_count=noise_filtered_count,
        processing_duration_ms=round(duration_ms, 2),
        status="completed",
    )
