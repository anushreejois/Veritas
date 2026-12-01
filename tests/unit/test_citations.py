from types import SimpleNamespace
import uuid
import pytest
from app.schemas.prd import GeneratedPRDContent, PRDRequirement, UserStory
from app.services.citation_gate import (
    CitationIntegrityError,
    validate_citations_against_whitelist,
    verify_and_persist_prd,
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


def test_validate_citations_rejects_empty_requirements():
    whitelist = {str(uuid.uuid4())}
    candidate = GeneratedPRDContent(
        problem_statement="Problem",
        evidence_summary="Summary",
        requirements=[],
    )
    invalid_ids, ungrounded_reqs = validate_citations_against_whitelist(
        candidate, whitelist
    )
    assert invalid_ids == []
    assert ungrounded_reqs == ["PRD-NO-REQUIREMENTS"]


class _FakeAsyncSession:
    """Minimal async session stub to verify citation gate DB commit guards."""

    def __init__(self, evidence_rows: list[SimpleNamespace]):
        self._evidence_rows = evidence_rows
        self._call_count = 0
        self.added: list[object] = []
        self.committed = False

    async def execute(self, stmt):
        self._call_count += 1
        rows = self._evidence_rows
        if self._call_count == 1:
            return SimpleNamespace(all=lambda: rows)
        return SimpleNamespace(scalar_one=lambda: 0)

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.committed = True

    async def refresh(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()


@pytest.mark.anyio
async def test_verify_and_persist_prd_hard_fails_when_hallucinations_persist(monkeypatch):
    valid_id = uuid.uuid4()
    hallucinated_id = uuid.uuid4()
    fake_db = _FakeAsyncSession(
        [
            SimpleNamespace(
                feedback_item_id=valid_id,
                cleaned_text="CSV export fails above 10k rows.",
                sentiment_score=4.5,
                user_id_hash="hash123",
            )
        ]
    )

    bad_candidate = GeneratedPRDContent(
        problem_statement="Problem",
        evidence_summary="Summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                title="Ungrounded requirement",
                description="Cites unknown feedback UUID",
                cited_feedback_ids=[hallucinated_id],
            )
        ],
    )

    repair_calls = 0

    async def _unsuccessful_repair(**kwargs):
        nonlocal repair_calls
        repair_calls += 1
        return bad_candidate

    monkeypatch.setattr("app.services.citation_gate.repair_prd_citations", _unsuccessful_repair)

    with pytest.raises(CitationIntegrityError) as exc_info:
        await verify_and_persist_prd(
            db=fake_db,  # type: ignore[arg-type]
            workspace_id=uuid.uuid4(),
            theme_id=uuid.uuid4(),
            candidate_prd=bad_candidate,
            theme_title="CSV Export Failures",
            max_repair_retries=2,
        )

    assert repair_calls == 2
    assert str(hallucinated_id) in exc_info.value.invalid_ids
    assert fake_db.added == []
    assert fake_db.committed is False


@pytest.mark.anyio
async def test_verify_and_persist_prd_succeeds_after_bounded_repair(monkeypatch):
    valid_id = uuid.uuid4()
    hallucinated_id = uuid.uuid4()
    fake_db = _FakeAsyncSession(
        [
            SimpleNamespace(
                feedback_item_id=valid_id,
                cleaned_text="CSV export fails above 10k rows.",
                sentiment_score=4.5,
                user_id_hash="hash123",
            )
        ]
    )

    bad_candidate = GeneratedPRDContent(
        problem_statement="Problem",
        evidence_summary="Summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                title="CSV Async Export",
                description="Use async job queue for large exports",
                cited_feedback_ids=[hallucinated_id],
            )
        ],
    )
    repaired_candidate = GeneratedPRDContent(
        problem_statement="Problem",
        evidence_summary="Summary",
        requirements=[
            PRDRequirement(
                id="REQ-1",
                title="CSV Async Export",
                description="Use async job queue for large exports",
                cited_feedback_ids=[valid_id],
            )
        ],
    )

    repair_calls = 0

    async def _successful_repair(**kwargs):
        nonlocal repair_calls
        repair_calls += 1
        assert kwargs["invalid_ids"] == [str(hallucinated_id)]
        assert [item["id"] for item in kwargs["valid_evidence_items"]] == [str(valid_id)]
        return repaired_candidate

    monkeypatch.setattr("app.services.citation_gate.repair_prd_citations", _successful_repair)

    persisted, verified = await verify_and_persist_prd(
        db=fake_db,  # type: ignore[arg-type]
        workspace_id=uuid.uuid4(),
        theme_id=uuid.uuid4(),
        candidate_prd=bad_candidate,
        theme_title="CSV Export Failures",
        max_repair_retries=2,
    )

    assert repair_calls == 1
    assert fake_db.committed is True
    assert len(fake_db.added) == 1
    assert persisted.version == 1
    assert verified.requirements[0].cited_feedback_ids == [valid_id]
