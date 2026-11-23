import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Workspace name")
    scoring_weights: Optional[dict[str, float]] = Field(
        default_factory=lambda: {"reach": 0.4, "severity": 0.4, "effort": 0.2},
        description="Prioritization formula weights (reach, severity, effort)",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class WorkspaceUpdateWeights(BaseModel):
    scoring_weights: dict[str, float] = Field(
        ...,
        description="Updated scoring weights for reach, severity, and effort",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class WorkspaceResponse(BaseModel):
    id: uuid.UUID
    name: str
    scoring_weights: dict[str, float]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
