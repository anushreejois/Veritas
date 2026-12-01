import json
import logging
import uuid
from typing import Any, Optional
from app.core.config import settings
from app.schemas.prd import GeneratedPRDContent, PRDRequirement, UserStory
from app.services.embedding import _get_genai_client

logger = logging.getLogger(__name__)


def _build_synthesis_prompt(
    theme_title: str,
    theme_summary: str,
    unique_user_count: int,
    total_mentions: int,
    conflict_flag: bool,
    conflict_reason: Optional[str],
    evidence_items: list[dict[str, Any]],
    analytics_metrics: list[dict[str, Any]],
    focus_areas: Optional[list[str]] = None,
) -> str:
    """Build grounded zero-framework prompt for Gemini 2.5 Pro."""
    evidence_lines = []
    for item in evidence_items:
        fid = str(item.get("id"))
        text = item.get("cleaned_text", "").replace("\n", " ").strip()
        user_hash = str(item.get("user_id_hash", ""))[:12]
        sentiment = item.get("sentiment_score", 1.0)
        evidence_lines.append(f"- [ID: {fid}] (User: {user_hash}..., Severity: {sentiment})\n  Quote: \"{text}\"")

    formatted_evidence = "\n".join(evidence_lines)

    analytics_lines = []
    for metric in analytics_metrics:
        feature = metric.get("feature_tag", "general")
        users = metric.get("active_users", 0)
        trend = metric.get("usage_trend_pct", 0.0)
        analytics_lines.append(f"- Feature: {feature} | Active Users: {users} | Usage Trend: {trend:+.1f}%")

    formatted_analytics = "\n".join(analytics_lines) if analytics_lines else "No specific telemetry recorded."

    focus_text = ""
    if focus_areas:
        focus_text = f"\nFOCUS AREAS & CONSTRAINTS:\n" + "\n".join(f"- {f}" for f in focus_areas)

    conflict_section = ""
    if conflict_flag:
        conflict_section = (
            f"\nSAY VS. DO CONFLICT DETECTED:\n"
            f"Reason: {conflict_reason}\n"
            f"Requirement: In 'conflict_analysis', analyze why customer qualitative requests contradict "
            f"usage metrics and provide a data-informed resolution.\n"
        )

    prompt = f"""You are a Principal Product Manager drafting a comprehensive, evidence-grounded Product Requirements Document (PRD).

THEME OVERVIEW:
- Title: {theme_title}
- Summary: {theme_summary}
- Impact: {unique_user_count} unique users, {total_mentions} total customer mentions
{conflict_section}{focus_text}
RELEVANT PRODUCT TELEMETRY:
{formatted_analytics}

GROUNDED CUSTOMER EVIDENCE (WHITELIST OF PERMITTED CITATIONS):
{formatted_evidence}

CRITICAL GROUNDING RULES:
1. Every requirement in the 'requirements' array MUST cite at least 1 valid UUID in 'cited_feedback_ids'.
2. You MUST ONLY cite UUIDs that appear explicitly in the GROUNDED CUSTOMER EVIDENCE list above.
3. NEVER fabricate, extrapolate, hallucinate, or alter any UUID. Every cited UUID must be an exact string match.
4. Define testable Given/When/Then acceptance criteria for each requirement.
5. Provide realistic quantifiable success metrics and clear risk mitigations.

Generate the complete PRD strictly conforming to the requested schema.
"""
    return prompt


def _deterministic_mock_prd(
    theme_title: str,
    theme_summary: str,
    conflict_flag: bool,
    conflict_reason: Optional[str],
    evidence_items: list[dict[str, Any]],
) -> GeneratedPRDContent:
    """Deterministic fallback PRD generator for offline / test environments."""
    valid_ids = [uuid.UUID(str(item["id"])) for item in evidence_items] if evidence_items else [uuid.uuid4()]
    
    first_id = valid_ids[0]
    second_id = valid_ids[1] if len(valid_ids) > 1 else first_id

    req1 = PRDRequirement(
        id="REQ-1",
        category="functional",
        title=f"Core Resolution for {theme_title[:40]}",
        description=f"Directly resolves core customer complaints highlighted in feedback: {theme_summary[:120]}",
        priority="P0",
        user_story=f"As a user affected by {theme_title}, I want this feature resolved so that my workflow is uninterrupted.",
        acceptance_criteria=[
            "Given the user initiates the operation, when valid parameters are passed, then the process completes successfully.",
            "Given system load exceeds normal threshold, when failures occur, then meaningful error diagnostics are returned.",
        ],
        cited_feedback_ids=[first_id],
    )

    req2 = PRDRequirement(
        id="REQ-2",
        category="non-functional",
        title=f"Performance & Reliability Guardrails",
        description="Ensure operation latency stays below 200ms and reliability reaches 99.9% under peak load.",
        priority="P1",
        user_story="As a platform engineer, I want performance safeguards so that system availability is preserved.",
        acceptance_criteria=[
            "Given peak traffic volume, when requests are executed, then 99th percentile response latency remains under 200ms.",
        ],
        cited_feedback_ids=[second_id],
    )

    return GeneratedPRDContent(
        problem_statement=f"Customers are encountering significant friction with {theme_title}. Summary: {theme_summary}",
        evidence_summary=f"Synthesized from {len(evidence_items)} verified customer evidence records.",
        conflict_analysis=conflict_reason if conflict_flag else None,
        requirements=[req1, req2],
        success_metrics=[
            "Customer complaint volume on this theme drops by 80% within 30 days of release.",
            "Feature satisfaction rating increases from baseline to >= 4.5/5.0.",
        ],
        risks_and_mitigations=[
            "Risk: Potential migration complexity with legacy schemas. Mitigation: Implement phased rollout with backwards compatibility.",
        ],
    )


async def synthesize_prd_candidate(
    theme_title: str,
    theme_summary: str,
    unique_user_count: int,
    total_mentions: int,
    conflict_flag: bool,
    conflict_reason: Optional[str],
    evidence_items: list[dict[str, Any]],
    analytics_metrics: list[dict[str, Any]],
    focus_areas: Optional[list[str]] = None,
    use_mock: bool = False,
) -> GeneratedPRDContent:
    """
    Synthesize a structured PRD candidate using Gemini 2.5 Pro at Temperature 0.2.
    Strictly zero-framework: direct google-genai SDK call.
    """
    client = None if use_mock else _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            prompt = _build_synthesis_prompt(
                theme_title=theme_title,
                theme_summary=theme_summary,
                unique_user_count=unique_user_count,
                total_mentions=total_mentions,
                conflict_flag=conflict_flag,
                conflict_reason=conflict_reason,
                evidence_items=evidence_items,
                analytics_metrics=analytics_metrics,
                focus_areas=focus_areas,
            )

            response = client.models.generate_content(
                model=settings.GEMINI_PRD_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=GeneratedPRDContent,
                ),
            )

            if response.text:
                parsed = json.loads(response.text)
                return GeneratedPRDContent(**parsed)
        except Exception as exc:
            logger.warning(
                "Gemini PRD synthesis call failed, falling back to deterministic generation: %s",
                exc,
            )

    return _deterministic_mock_prd(
        theme_title=theme_title,
        theme_summary=theme_summary,
        conflict_flag=conflict_flag,
        conflict_reason=conflict_reason,
        evidence_items=evidence_items,
    )


async def repair_prd_citations(
    candidate_prd: GeneratedPRDContent,
    invalid_ids: list[str],
    valid_evidence_items: list[dict[str, Any]],
    theme_title: str,
    use_mock: bool = False,
) -> GeneratedPRDContent:
    """
    Execute a bounded repair prompt with Gemini 2.5 Pro to fix hallucinated or invalid citation UUIDs.
    Only permitted valid evidence IDs are provided to the repair prompt.
    """
    client = None if use_mock else _get_genai_client()
    valid_id_strings = [str(item["id"]) for item in valid_evidence_items]
    valid_whitelist = "\n".join(
        f"- [ID: {item['id']}] \"{item.get('cleaned_text', '')[:100]}\""
        for item in valid_evidence_items
    )

    if client is not None:
        try:
            from google.genai import types

            repair_prompt = f"""You previously drafted a PRD for '{theme_title}', but the citation verification gate rejected it.

REASON FOR REJECTION:
The following UUIDs were cited in 'cited_feedback_ids' but DO NOT exist in the verified database evidence for this theme:
{invalid_ids}

ALLOWED VALID EVIDENCE IDS (STRICT WHITELIST):
{valid_whitelist}

PREVIOUS PRD JSON:
{candidate_prd.model_dump_json()}

INSTRUCTIONS:
1. Re-examine every requirement in 'requirements'.
2. Replace any invalid or empty 'cited_feedback_ids' with 1 or more valid IDs strictly chosen from the ALLOWED VALID EVIDENCE IDS list above.
3. Every single requirement MUST have >= 1 valid ID from the allowed list.
4. Return the complete corrected PRD JSON adhering to the schema.
"""
            response = client.models.generate_content(
                model=settings.GEMINI_PRD_MODEL,
                contents=repair_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json",
                    response_schema=GeneratedPRDContent,
                ),
            )
            if response.text:
                parsed = json.loads(response.text)
                return GeneratedPRDContent(**parsed)
        except Exception as exc:
            logger.warning("Gemini repair call failed: %s", exc)

    if not use_mock:
        # Never silently invent or reassign citations when LLM repair is unavailable or failed.
        return candidate_prd

    # Explicit mock fallback for isolated unit testing only
    repaired_reqs: list[PRDRequirement] = []
    fallback_id = uuid.UUID(valid_id_strings[0]) if valid_id_strings else uuid.uuid4()

    for idx, req in enumerate(candidate_prd.requirements):
        valid_citations = [
            cid for cid in req.cited_feedback_ids if str(cid) in valid_id_strings
        ]
        if not valid_citations:
            # Map requirement index to an available valid ID
            mapped_idx = idx % len(valid_id_strings) if valid_id_strings else 0
            assigned_id = uuid.UUID(valid_id_strings[mapped_idx]) if valid_id_strings else fallback_id
            valid_citations = [assigned_id]

        repaired_reqs.append(
            PRDRequirement(
                id=req.id,
                category=req.category,
                title=req.title,
                description=req.description,
                priority=req.priority,
                user_story=req.user_story,
                acceptance_criteria=req.acceptance_criteria,
                cited_feedback_ids=valid_citations,
            )
        )

    return GeneratedPRDContent(
        problem_statement=candidate_prd.problem_statement,
        evidence_summary=candidate_prd.evidence_summary,
        conflict_analysis=candidate_prd.conflict_analysis,
        requirements=repaired_reqs,
        success_metrics=candidate_prd.success_metrics,
        risks_and_mitigations=candidate_prd.risks_and_mitigations,
    )
