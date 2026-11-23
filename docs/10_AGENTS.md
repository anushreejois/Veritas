# Operational Rules & Master Prompts for AI Coding Agents — Veritas

## 1. Non-Negotiable Rules for AI Coding Agents

When working on Veritas, every AI coding assistant (Cursor, Claude Code, Windsurf, Antigravity) must strictly follow these four operating rules:

### Rule 1 — Read `/docs` First
* Before writing, modifying, or refactoring any code, inspect the corresponding files in `/docs`:
  * `docs/01_PRD.md` for feature scope and acceptance criteria.
  * `docs/04_ARCHITECTURE.md` for stack rules and pipeline stages.
  * `docs/05_DATABASE.md` for exact table schemas, constraints, and types.
  * `docs/06_API.md` for REST route paths, status codes, and Pydantic schemas.
  * `docs/08_CODE_STYLE.md` for typing, naming conventions, and layer boundaries.

### Rule 2 — Plan Before Implementing
* Output a concise, bulleted implementation plan listing:
  1. The exact files to be created or modified.
  2. Any database migrations or schema adjustments.
  3. The automated test files that will verify the changes.
* Never proceed to execute destructive changes or large multi-file refactors without user confirmation.

### Rule 3 — Enforce Strict Traceability (No Mocks, No Hallucinations)
* Never introduce mock data generators in production routes or create ungrounded free-text LLM generation endpoints.
* Every synthesized insight, theme, and PRD requirement must be relationally wired to `theme_evidence` foreign keys in PostgreSQL.

### Rule 4 — Keep Documentation Synchronized
* If an approved feature changes a database column, modifies an API route signature, or introduces a new pipeline step, immediately update the corresponding document in `/docs` before closing the task.

---

## 2. Copy-Paste Master Prompts for Implementation Milestones

### Master Kickoff Prompt (Copy-Paste into AI Agent)
```text
You are building the AI Product Manager Copilot (Veritas).
Before writing any code, inspect all 10 specification files inside /docs:
- 01_PRD.md
- 02_DESIGN_SYSTEM.md
- 03_UX_FLOWS.md
- 04_ARCHITECTURE.md
- 05_DATABASE.md
- 06_API.md
- 07_SECURITY.md
- 08_CODE_STYLE.md
- 09_TESTING.md
- 10_AGENTS.md

Treat /docs as our absolute single source of truth:
1. Strict Zero-Framework Architecture: Use FastAPI, Next.js 14, PostgreSQL 16 + pgvector, and direct Google GenAI SDK (google-genai). NEVER install or import LangChain, LlamaIndex, CrewAI, or AutoGen.
2. Tenant Isolation: Every domain table and API route must be scoped under workspace_id.
3. Verification Gate: Enforce 100% cited_feedback_ids validation against theme_evidence on every PRD and chat response.
4. API Conventions: Version-first /api/v1 routes with kebab-case static segments, snake_case path parameters, and snake_case Pydantic v2 schemas.

Acknowledge these rules, then show me your step-by-step implementation plan for Milestone 1. Wait for my approval before writing code.
```

---

### Milestone 1 Prompt: Database, Ingestion & Hygiene Pipeline
```text
Implement Milestone 1 for Veritas following docs/04_ARCHITECTURE.md, docs/05_DATABASE.md, and docs/07_SECURITY.md:
1. Implement SQLAlchemy models and migrations for the 6 core tables: workspaces, feedback_items, analytics_metrics, themes, theme_evidence, and prds.
2. Create the FastAPI JWT authentication and workspace isolation dependency verify_workspace_access.
3. Build the Pre-LLM Hygiene pipeline: regex PII masking ([EMAIL], [PHONE], [REDACTED]), SHA-256 user_id_hash, content_hash deduplication, and <4-word noise filtering.
4. Implement POST /api/v1/workspaces/{workspace_id}/feedback-ingest and write unit tests in tests/unit/test_guardrails.py. Show your plan first.
```

---

### Milestone 2 Prompt: Unsupervised Clustering & Evidence Drawer
```text
Implement Milestone 2 for Veritas following docs/04_ARCHITECTURE.md, docs/05_DATABASE.md, and docs/06_API.md:
1. Build the vectorization service using Google GenAI gemini-embedding-001 (768 dims, L2 normalized) to populate feedback_items.embedding.
2. Implement unsupervised clustering using Scikit-Learn HDBSCAN (with a deterministic KMeans fallback for N < 15).
3. Calculate unique_user_count vs. total_mentions, and flag is_loud_user_skewed.
4. Extract cluster centroids and label themes via gemini-2.5-flash (Temperature = 0.0), populating themes and theme_evidence atomically.
5. Expose GET /api/v1/workspaces/{workspace_id}/themes and GET /api/v1/workspaces/{workspace_id}/themes/{theme_id}/evidence. Show your plan first.
```

---

### Milestone 3 Prompt: Deterministic Scoring, Say vs. Do & PRD Generation
```text
Implement Milestone 3 for Veritas following docs/01_PRD.md, docs/04_ARCHITECTURE.md, and docs/06_API.md:
1. Implement the deterministic priority formula Score = (W1 * UniqueUsers) + (W2 * Severity) - (W3 * Effort) with instant recalculations on PATCH /api/v1/workspaces/{workspace_id}/weights.
2. Implement the Say vs. Do conflict detector cross-referencing qualitative complaint clusters with analytics_metrics usage trends.
3. Build the PRD synthesis pipeline using gemini-2.5-pro with strict Pydantic v2 PRDRequirement schemas.
4. Implement the Citation Verification Gate that rejects any PRD containing cited_feedback_ids not present in theme_evidence.
5. Write unit tests in tests/unit/test_citations.py. Show your plan first.
```

---

### Milestone 4 Prompt: Copilot Chat, Golden Dataset Benchmark & Polish
```text
Implement Milestone 4 for Veritas following docs/06_API.md, docs/09_TESTING.md, and docs/02_DESIGN_SYSTEM.md:
1. Implement the closed-world Copilot Chat endpoint POST /api/v1/workspaces/{workspace_id}/chat with vector grounding and [ID: #] citations.
2. Create the Golden Dataset fixture in tests/fixtures/golden_dataset.json (100 labeled reviews across 7 themes, 5 noise rows, 8 duplicates, 1 Say vs. Do conflict).
3. Implement the automated evaluation suite verifying >= 80% clustering precision/recall and 100% citation integrity.
4. Build the Next.js frontend Evidence Drawer (420px slide-over) and Priority Sliders (<150ms). Show your plan first.
```
