import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class ClusteringRunRequest(BaseModel):
    min_cluster_size: int = Field(default=3, ge=2, description="Minimum items per cluster for HDBSCAN")
    min_samples: int = Field(default=2, ge=1, description="HDBSCAN min_samples parameter")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ClusteringRunResponse(BaseModel):
    status: str = "completed"
    workspace_id: uuid.UUID
    clusters_identified: int
    noise_items_count: int
    themes_created: int

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ThemeResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    summary: str
    unique_user_count: int
    total_mentions: int
    ai_impact_score: float
    pm_impact_override: Optional[float] = None
    effective_score: float
    effort_estimate: int
    conflict_flag: bool
    conflict_reason: Optional[str] = None
    is_loud_user_skewed: bool
    evidence_count: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ThemeListResponse(BaseModel):
    themes: list[ThemeResponse]

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ThemeEvidenceItem(BaseModel):
    feedback_item_id: uuid.UUID
    cleaned_text: str
    sentiment_score: float
    user_id_hash: str
    similarity_score: float
    source_type: str

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ThemeEvidenceResponse(BaseModel):
    theme_id: uuid.UUID
    evidence: list[ThemeEvidenceItem]

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
