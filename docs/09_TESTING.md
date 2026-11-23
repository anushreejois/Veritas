# Testing & Quality Assurance Specification — Veritas AI PM Copilot

## 1. The Golden Evaluation Dataset (Ground Truth Benchmark)

To prove clustering precision, noise rejection, and guardrail enforcement objectively, Veritas relies on a standardized benchmark file:
* **Location**: `tests/fixtures/golden_dataset.json`
* **Dataset Composition**:
  * **100 Manually Labeled Customer Reviews**: Curated across 7 distinct ground-truth product themes.
  * **5 Injected Spam Rows**: Noise strings ($<4$ words, gibberish) to verify filtering.
  * **8 Same-User Duplicates**: Repeated tickets from the same user to test `is_loud_user_skewed` detection and duplicate elimination.
  * **1 Deliberate 'Say vs. Do' Conflict**: A high-volume complaint theme paired with telemetry showing a $-20\%$ usage decline.

### Benchmark Pass Criteria:
1. **Clustering Precision & Recall**: $\ge 80\%$ Precision and $\ge 80\%$ Recall against ground-truth theme labels.
2. **Noise Rejection**: $100\%$ of injected spam rows discarded.
3. **Loud User Detection**: Single-user spam accurately grouped under `unique_user_count = 1` with `is_loud_user_skewed = True`.
4. **Conflict Detection**: The telemetry conflict is successfully flagged with `conflict_flag = True`.

---

## 2. Mandatory Automated Test Suites

```
tests/
├── fixtures/
│   └── golden_dataset.json        # Ground-truth labeled benchmark dataset
├── unit/
│   ├── test_guardrails.py         # PII masking, SHA-256 dedup, noise filter, priority math
│   └── test_citations.py          # Citation verification gate & hallucinated UUID rejection
├── integration/
│   └── test_auth.py               # Multi-tenant workspace isolation & permission boundaries
└── e2e/
    └── test_pipeline.py           # Vertical slice: Ingest -> Cluster -> Score -> Draft PRD
```

### 2.1. Unit Suite: Hygiene & Guardrails (`tests/unit/test_guardrails.py`)
* Verifies regex PII redaction masks email addresses, phone numbers, and keys with `[EMAIL]`, `[PHONE]`, and `[REDACTED]`.
* Asserts exact deduplication drops matching SHA-256 `content_hash` entries.
* Confirms $<4$-word inputs are dropped as noise.
* Verifies the deterministic scoring formula computes exact expected values without calling external APIs.

### 2.2. Unit Suite: Citation Integrity Validator (`tests/unit/test_citations.py`)
* Feeds synthetic PRD JSON outputs into the validation gate.
* Asserts that any requirement with an empty `cited_feedback_ids` array raises a validation error.
* Asserts that any requirement citing a UUID not present in `theme_evidence` for that theme is rejected with a citation integrity exception.

### 2.3. Integration Suite: Tenant Isolation (`tests/integration/test_auth.py`)
* Creates Workspace A and Workspace B with separate tenant data.
* Asserts that requests authenticated for Workspace A return `403 Forbidden` or empty results when attempting to read feedback, themes, evidence, or PRDs belonging to Workspace B.

### 2.4. End-to-End Suite: Vertical Slice (`tests/e2e/test_pipeline.py`)
* Executes the complete deterministic pipeline end-to-end:
  1. Uploads a 20-row sample CSV via `POST /api/v1/workspaces/{workspace_id}/feedback-ingest`.
  2. Runs clustering via `POST /api/v1/workspaces/{workspace_id}/clustering-runs`.
  3. Verifies themes and evidence links in PostgreSQL.
  4. Triggers PRD generation via `POST /api/v1/workspaces/{workspace_id}/themes/{theme_id}/prds`.
  5. Asserts every citation in the generated PRD resolves to a verified row in `theme_evidence`.
