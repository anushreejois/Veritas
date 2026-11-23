import uuid
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class AnalyticsMetricInput(BaseModel):
    feature_tag: str = Field(..., description="Unique tag for the feature (e.g., csv_export, sso_okta)")
    active_users: int = Field(default=0, ge=0, description="Monthly/weekly active user count")
    usage_trend_pct: float = Field(default=0.0, description="30-day percentage change in usage (e.g. -18.2)")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AnalyticsBatchIngestRequest(BaseModel):
    metrics: list[AnalyticsMetricInput] = Field(..., min_length=1, description="List of telemetry metrics")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AnalyticsIngestReceipt(BaseModel):
    workspace_id: uuid.UUID
    records_ingested: int
    status: str = "completed"

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
