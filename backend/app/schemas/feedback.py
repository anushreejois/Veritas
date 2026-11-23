import uuid
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class FeedbackItemInput(BaseModel):
    source_type: str = Field(..., description="Channel source (e.g., zendesk, g2_review, sales_call)")
    user_identifier: str = Field(..., description="Customer email, username, or account ID")
    raw_text: str = Field(..., description="Unstructured customer feedback text")
    sentiment_severity: float = Field(default=1.0, ge=1.0, le=5.0, description="Severity rating 1.0 to 5.0")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class FeedbackBatchIngestRequest(BaseModel):
    items: list[FeedbackItemInput] = Field(..., min_length=1, description="Batch of feedback items to ingest")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class IngestionReceipt(BaseModel):
    workspace_id: uuid.UUID
    total_received: int
    inserted_count: int
    deduplicated_count: int
    pii_redacted_count: int
    noise_filtered_count: int
    processing_duration_ms: float
    status: str = "completed"

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
