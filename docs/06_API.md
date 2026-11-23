# API Specification & Contracts — Veritas AI PM Copilot

## 1. REST API Conventions & Architectural Rules
1. **Version-First Routing**: Every endpoint begins with `/api/v1`.
2. **Strict Multi-Tenant Scoping**: All resource endpoints are scoped under `/api/v1/workspaces/{workspace_id}/...` to guarantee explicit tenant boundary enforcement.
3. **Naming Standards**:
   * Collections use lowercase plural nouns (e.g., `workspaces`, `themes`, `prds`).
   * Multi-word static path segments use `kebab-case` (e.g., `feedback-ingest`, `clustering-runs`).
   * Path parameters use `snake_case` in curly braces (e.g., `{workspace_id}`, `{theme_id}`, `{prd_id}`).
   * No `camelCase` in URL paths; no trailing version numbers on feature names.
4. **Serialization (Pydantic v2)**:
   * Canonical `snake_case` across all JSON keys.
   * Models enforce: `model_config = ConfigDict(from_attributes=True, populate_by_name=True)`.

---

## 2. Core Endpoint Specifications

| Method & Endpoint | Auth | Purpose & Scope |
|:---|:---|:---|
| `GET /api/v1/health` | Public | System liveness probe and active database connection check. |
| `POST /api/v1/workspaces` | JWT | Creates a new tenant workspace with custom or default scoring weights. |
| `POST /api/v1/workspaces/{workspace_id}/feedback-ingest` | JWT | Ingests multipart CSV or JSON batch; runs PII scrub + dedup + embeddings. |
| `POST /api/v1/workspaces/{workspace_id}/clustering-runs` | JWT | Triggers Scikit-Learn HDBSCAN + LLM centroid labeling + Say vs. Do check. |
| `GET /api/v1/workspaces/{workspace_id}/themes` | JWT | Returns ranked themes with `unique_user_count`, `conflict_flag`, and `priority_score`. |
| `GET /api/v1/workspaces/{workspace_id}/themes/{theme_id}/evidence` | JWT | Returns linked `feedback_items` (cleaned text, sentiment, `user_id_hash`) for Evidence Drawer. |
| `PATCH /api/v1/workspaces/{workspace_id}/weights` | JWT | Updates scoring weights or `pm_impact_override`; recalculates rankings immediately (<150ms). |
| `POST /api/v1/workspaces/{workspace_id}/themes/{theme_id}/prds` | JWT | Generates structured PRD JSON, verifies citations against `theme_evidence`, and persists. |
| `GET /api/v1/workspaces/{workspace_id}/prds/{prd_id}` | JWT | Retrieves stored PRD with evidence mapping for interactive verification. |
| `POST /api/v1/workspaces/{workspace_id}/chat` | JWT | Closed-world RAG query returning grounded answer + `cited_feedback_ids`. |

---

## 3. Request & Response Payload Contracts

### 3.1. Health Check
#### `GET /api/v1/health`
* **Response (`200 OK`)**:
```json
{
  "status": "ok",
  "version": "1.0.0",
  "database_connected": true
}
```

### 3.2. Feedback Ingestion
#### `POST /api/v1/workspaces/{workspace_id}/feedback-ingest`
* **Request (`application/json` or `multipart/form-data`)**:
```json
{
  "items": [
    {
      "source_type": "zendesk",
      "user_identifier": "alice@corp.com",
      "raw_text": "Export to CSV crashes when exporting 20,000 transactions with 504 gateway timeout.",
      "sentiment_severity": 4.5
    }
  ]
}
```
* **Response (`202 Accepted`)** — Ingestion Receipt:
```json
{
  "workspace_id": "e2a1b3c4-d5e6-7f8a-9b0c-1d2e3f4a5b6c",
  "total_received": 1,
  "inserted_count": 1,
  "deduplicated_count": 0,
  "pii_redacted_count": 1,
  "processing_duration_ms": 86.4
}
```

### 3.3. Theme Inspection & Evidence Drawer
#### `GET /api/v1/workspaces/{workspace_id}/themes`
* **Response (`200 OK`)**:
```json
{
  "themes": [
    {
      "id": "8a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d",
      "workspace_id": "e2a1b3c4-d5e6-7f8a-9b0c-1d2e3f4a5b6c",
      "title": "Large Dataset CSV Export Failures",
      "summary": "Users report timeouts and 504 errors when exporting transactions exceeding 10,000 rows.",
      "unique_user_count": 36,
      "total_mentions": 48,
      "ai_impact_score": 69.8,
      "pm_impact_override": null,
      "effective_score": 69.8,
      "effort_estimate": 3,
      "conflict_flag": true,
      "conflict_reason": "High complaint volume (48 mentions) but telemetry indicates feature usage dropped by 18.2%.",
      "is_loud_user_skewed": false,
      "evidence_count": 48
    }
  ]
}
```

#### `GET /api/v1/workspaces/{workspace_id}/themes/{theme_id}/evidence`
* **Response (`200 OK`)**:
```json
{
  "theme_id": "8a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d",
  "evidence": [
    {
      "feedback_item_id": "4f2c9e12-3a81-49b0-91a2-5b9c1d2e3f4a",
      "cleaned_text": "Export to CSV crashes when exporting 20,000 transactions with 504 gateway timeout.",
      "sentiment_score": 4.5,
      "user_id_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      "similarity_score": 0.942,
      "source_type": "zendesk"
    }
  ]
}
```

### 3.4. Dynamic Priority Weights
#### `PATCH /api/v1/workspaces/{workspace_id}/weights`
* **Request (`application/json`)**:
```json
{
  "scoring_weights": {
    "reach": 0.5,
    "severity": 0.3,
    "effort": 0.2
  },
  "pm_impact_override": {
    "theme_id": "8a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d",
    "override_value": 85.0
  }
}
```
* **Response (`200 OK`)**:
```json
{
  "workspace_id": "e2a1b3c4-d5e6-7f8a-9b0c-1d2e3f4a5b6c",
  "updated_themes_count": 14,
  "recalculation_time_ms": 14.8
}
```

### 3.5. Enforced Structured Output Schema (Pydantic v2)
Every PRD generation request (`POST /api/v1/workspaces/{workspace_id}/themes/{theme_id}/prds`) enforces the following Pydantic schema:

```python
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional

class PRDRequirement(BaseModel):
    id: str = Field(description="Unique requirement key, e.g. 'REQ-1'")
    title: str = Field(description="Concise feature title")
    user_story: str = Field(description="'As a [user], I want [action] so that [outcome]'")
    acceptance_criteria: list[str] = Field(description="Testable Given/When/Then criteria")
    cited_feedback_ids: list[str] = Field(description="MUST contain >= 1 valid UUID from theme_evidence")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

class GeneratedPRD(BaseModel):
    problem_statement: str
    evidence_summary: str
    conflict_analysis: Optional[str] = Field(None, description="Populated if Say vs. Do conflict_flag is True")
    requirements: list[PRDRequirement]

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
```

---

## 4. Error Handling & Format
All error responses adhere to standard RFC 7807 problem details:

```json
{
  "type": "https://api.veritas.dev/errors/citation-integrity-violation",
  "title": "Citation Integrity Violation",
  "status": 422,
  "detail": "Requirement 'REQ-1' cited feedback ID '00000000-0000-0000-0000-000000000000' which does not exist in theme_evidence for theme '8a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d'.",
  "instance": "/api/v1/workspaces/e2a1b3c4-d5e6-7f8a-9b0c-1d2e3f4a5b6c/themes/8a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d/prds"
}
```
