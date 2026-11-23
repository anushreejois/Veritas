import uuid
from datetime import datetime
from typing import Optional, Union
from pydantic import BaseModel, ConfigDict, Field


class UserStory(BaseModel):
    as_a: str = Field(description="User persona, e.g. 'financial analyst'")
    i_want: str = Field(description="Desired action or capability")
    so_that: str = Field(description="Business outcome or value")
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Testable Given/When/Then criteria",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PRDRequirement(BaseModel):
    id: str = Field(description="Unique requirement key, e.g. 'REQ-1'")
    category: str = Field(
        default="functional",
        description="'functional' or 'non-functional'",
    )
    title: str = Field(description="Concise feature title")
    description: str = Field(description="Detailed requirement description")
    priority: str = Field(
        default="P0",
        description="Priority level: 'P0', 'P1', or 'P2'",
    )
    user_story: Optional[str] = Field(
        default=None,
        description="User story text, e.g. 'As a [user], I want [action] so that [outcome]'",
    )
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Testable Given/When/Then acceptance criteria",
    )
    cited_feedback_ids: list[uuid.UUID] = Field(
        description="MUST contain >= 1 valid UUID from theme_evidence",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class GeneratedPRDContent(BaseModel):
    problem_statement: str = Field(description="Executive problem statement grounded in user feedback")
    evidence_summary: str = Field(description="Synthesized summary of customer evidence and pain points")
    conflict_analysis: Optional[str] = Field(
        default=None,
        description="Populated if Say vs. Do conflict_flag is True",
    )
    requirements: list[PRDRequirement] = Field(
        description="List of functional and non-functional requirements backed by feedback citations",
    )
    success_metrics: list[str] = Field(
        default_factory=list,
        description="Key quantifiable metrics (KPIs) to measure feature success",
    )
    risks_and_mitigations: list[str] = Field(
        default_factory=list,
        description="Identified technical/business risks and their proposed mitigations",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PRDCreateRequest(BaseModel):
    focus_areas: Optional[list[str]] = Field(
        default=None,
        description="Optional list of specific focus areas or constraints",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PRDResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    theme_id: uuid.UUID
    title: str
    content_json: GeneratedPRDContent
    version: int = 1
    created_at: datetime
    verification_status: str = "verified"
    cited_evidence_count: int = 0

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PRDListResponse(BaseModel):
    prds: list[PRDResponse]
    total: int

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
