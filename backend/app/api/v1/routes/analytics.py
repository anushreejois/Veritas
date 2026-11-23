import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_workspace_access
from app.core.database import get_db
from app.models.workspace import Workspace
from app.schemas.analytics import (
    AnalyticsBatchIngestRequest,
    AnalyticsIngestReceipt,
    AnalyticsMetricInput,
)
from app.services.analytics import ingest_analytics_metrics, parse_analytics_csv

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["analytics"])


@router.post(
    "/analytics-metrics",
    response_model=AnalyticsIngestReceipt,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_analytics(
    workspace_id: uuid.UUID,
    request: Request,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsIngestReceipt:
    """Ingest quantitative feature telemetry via JSON batch or CSV upload."""
    content_type = request.headers.get("content-type", "")
    metrics: list[AnalyticsMetricInput] = []

    if "application/json" in content_type:
        try:
            body = await request.json()
            payload = AnalyticsBatchIngestRequest.model_validate(body)
            metrics = payload.metrics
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
            metrics = parse_analytics_csv(content)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to parse analytics CSV: {exc}",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Content-Type must be 'application/json' or 'multipart/form-data'.",
        )

    count = await ingest_analytics_metrics(db, workspace_id, metrics)

    return AnalyticsIngestReceipt(
        workspace_id=workspace_id,
        records_ingested=count,
        status="completed",
    )
