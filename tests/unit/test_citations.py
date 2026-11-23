import asyncio
import uuid
import pytest
from app.schemas.prd import GeneratedPRDContent, PRDRequirement, UserStory
from app.services.citation_gate import (
    CitationIntegrityError,
    validate_citations_against_whitelist,
)
from app.services.prd import repair_prd_citations


def test_validate_citations_all_valid():
    valid_id_1 = str(uuid.uuid4())
    valid_id_2 = str(uuid.uuid4())
    whitelist = {valid_id_1, valid_id_2}

    candidate = GeneratedPRDContent(
        problem_statement="Test problem statement",
        evidence_summary="Test evidence summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                category="functional",
                title="Feature A",
                description="Feature A description",
                priority="P0",
                cited_feedback_ids=[uuid.UUID(valid_id_1)],
            ),
            PRDRequirement(
                id="REQ-2",
                category="non-functional",
                title="Performance",
                description="Performance requirements",
                priority="P1",
                cited_feedback_ids=[uuid.UUID(valid_id_2)],
            ),
        ],
    )

    invalid_ids, ungrounded_reqs = validate_citations_against_whitelist(
        candidate, whitelist
    )

    assert invalid_ids == []
    assert ungrounded_reqs == []


def test_validate_citations_detects_hallucinated_uuid():
    valid_id = str(uuid.uuid4())
    hallucinated_id = str(uuid.uuid4())
    whitelist = {valid_id}

    candidate = GeneratedPRDContent(
        problem_statement="Test problem statement",
        evidence_summary="Test evidence summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                category="functional",
                title="Feature A",
                description="Feature A description",
                priority="P0",
                cited_feedback_ids=[uuid.UUID(valid_id)],
            ),
            PRDRequirement(
                id="REQ-2",
                category="functional",
                title="Feature B",
                description="Hallucinated requirement",
                priority="P1",
                cited_feedback_ids=[uuid.UUID(hallucinated_id)],
            ),
        ],
    )

    invalid_ids, ungrounded_reqs = validate_citations_against_whitelist(
        candidate, whitelist
    )

    assert invalid_ids == [hallucinated_id]
    assert ungrounded_reqs == []


def test_validate_citations_detects_empty_citations():
    valid_id = str(uuid.uuid4())
    whitelist = {valid_id}

    candidate = GeneratedPRDContent(
        problem_statement="Test problem statement",
        evidence_summary="Test evidence summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                category="functional",
                title="Ungrounded Feature",
                description="No citations provided",
                priority="P0",
                cited_feedback_ids=[],
            )
        ],
    )

    invalid_ids, ungrounded_reqs = validate_citations_against_whitelist(
        candidate, whitelist
    )

    assert invalid_ids == []
    assert ungrounded_reqs == ["REQ-1"]


@pytest.mark.anyio
async def test_repair_prd_citations_replaces_invalid_ids():
    valid_id = str(uuid.uuid4())
    hallucinated_id = str(uuid.uuid4())
    valid_evidence_items = [
        {"id": valid_id, "cleaned_text": "Export timeout error", "sentiment_score": 4.0}
    ]

    candidate = GeneratedPRDContent(
        problem_statement="Problem statement",
        evidence_summary="Summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                category="functional",
                title="Feature with hallucinated citation",
                description="Description",
                priority="P0",
                cited_feedback_ids=[uuid.UUID(hallucinated_id)],
            )
        ],
    )

    repaired = await repair_prd_citations(
        candidate_prd=candidate,
        invalid_ids=[hallucinated_id],
        valid_evidence_items=valid_evidence_items,
        theme_title="Export Timeouts",
        use_mock=True,
    )

    # Repaired requirements must now cite the valid ID
    assert len(repaired.requirements) == 1
    assert str(repaired.requirements[0].cited_feedback_ids[0]) == valid_id


def test_citation_integrity_error_structure():
    err = CitationIntegrityError(
        message="Violations found",
        invalid_ids=["id-1", "id-2"],
        ungrounded_req_ids=["REQ-3"],
    )
    assert "Violations found" in str(err)
    assert err.invalid_ids == ["id-1", "id-2"]
    assert err.ungrounded_req_ids == ["REQ-3"]
