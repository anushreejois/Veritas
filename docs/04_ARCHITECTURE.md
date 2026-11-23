# System Architecture — Veritas AI PM Copilot

## 1. Architecture Pattern & Rationale
* **Pattern**: Modular Monolith — 4-Tier Deterministic Pipeline (Zero Agentic Frameworks).
* **Rationale**: Eliminates black-box agentic wrappers (**strictly NO LangChain, LlamaIndex, CrewAI, or AutoGen**). 
  Every prompt, vector query, scoring calculation, and citation check is explicit, auditable Python code. This ensures zero unexpected execution loops, deterministic debugging, and transparent latency profiles.

---

## 2. Technology Stack

| Layer | Technology Choice | Role in System |
|:---|:---|:---|
| **Frontend** | **Next.js 14+** (React + TypeScript) + **Tailwind CSS** + **Lucide Icons** | Dashboard UI, 420px slide-over Evidence Drawer, interactive priority sliders (<150ms), PRD viewer canvas, and Copilot Chat. |
| **Backend API** | **Python 3.11+** + **FastAPI** + **Pydantic v2** | Async REST endpoints (`/api/v1/...`), regex PII scrubber, clustering orchestration, and relational citation validator. |
| **Database & Vector** | **PostgreSQL 16** + **pgvector** + **SQLAlchemy** (async) | Relational storage (`workspaces`, `themes`, `prds`) + 768-dimensional HNSW cosine vector search. |
| **ML Clustering** | **Scikit-Learn** (HDBSCAN / KMeans) + **NumPy** | Deterministic clustering of feedback embeddings without LLM hallucination. |
| **AI Models** | **Direct Google GenAI SDK** (`google-genai`): `gemini-embedding-001` (768 dims, L2 normalized), `gemini-2.5-flash` (@ Temp 0.0), `gemini-2.5-pro` (PRD synthesis) | Direct API calls using Structured Outputs (Pydantic / JSON Schema). No intermediate agentic wrappers. |

---

## 3. End-to-End Deterministic Data Pipeline Flow

```
+----------------------------------------------------------------------------------------------------+
|                                DETERMINISTIC PIPELINE DATA FLOW                                    |
+----------------------------------------------------------------------------------------------------+
|  1. Upload CSV      --> FastAPI validates columns --> Scrubs PII (Regex) --> SHA-256 Dedup         |
|                                                                                                    |
|  2. Embed Text      --> Google GenAI gemini-embedding-001 --> Store vector(768) in PostgreSQL pgvector|
|                                                                                                    |
|  3. Cluster Vectors --> Scikit-Learn HDBSCAN groups vectors --> Inserts `themes` + `theme_evidence` |
|                                                                                                    |
|  4. Score & Check   --> Python formula computes Priority Score + cross-checks `analytics_metrics`   |
|                                                                                                    |
|  5. Draft PRD       --> Injects exact evidence texts into Gemini 2.5 Pro (JSON) with cited_ids     |
|                                                                                                    |
|  6. Verify Gate     --> Python checks every cited ID against `theme_evidence` before DB commit     |
+----------------------------------------------------------------------------------------------------+
```

1. **Ingest & Clean**: Uploaded CSV/JSON files are validated. High-speed regex strips emails (`[EMAIL]`), phone numbers (`[PHONE]`), and tokens (`[REDACTED]`). Exact duplicates are dropped via SHA-256 `content_hash`. User IDs are salted and hashed into `user_id_hash`.
2. **Vectorize**: Scrubbed feedback items are batched and embedded using Google `gemini-embedding-001` (768 dimensions with L2 normalization) and persisted with their embeddings in PostgreSQL.
3. **Cluster**: Unsupervised Scikit-Learn HDBSCAN identifies semantic clusters. Cluster centroids are extracted and labeled via `gemini-2.5-flash` (Temp 0.0). Relational evidence rows are committed to `theme_evidence`.
4. **Score & Check Conflicts**: Priority score is computed deterministically:
   $$\text{Score} = (W_{\text{reach}} \times \text{UniqueUsers}) + (W_{\text{severity}} \times \text{Severity}) - (W_{\text{effort}} \times \text{Effort})$$
   The engine cross-checks qualitative complaints against `analytics_metrics` usage trends to flag 'Say vs. Do' conflicts.
5. **Draft PRD**: The system calls `gemini-2.5-pro` with verified feedback evidence, enforcing a strict Pydantic v2 JSON schema requiring non-empty `cited_feedback_ids`.
6. **Verify & Render**: The citation verification gate asserts that every cited ID resolves to a valid record in `theme_evidence` for that theme. Only verified PRDs are committed and rendered with clickable citation pills.

---

## 4. Failure Scenarios & Resilience

* **LLM API Timeout / Rate Limit**:
  * Implement exponential backoff with jitter (up to 3 retries).
  * If the provider remains unreachable, return HTTP 503 with active workspace themes and database records preserved intact.
* **Hallucinated Citation ID in LLM Output**:
  * Pydantic v2 validator and database check intercept the response.
  * If any cited UUID does not exist in `theme_evidence` for the target theme, the gate rejects the requirement and triggers a targeted retry or marks the requirement as unverified. Zero hallucinated citations reach the database.
* **Too Few Feedback Rows for HDBSCAN ($N < 15$)**:
  * HDBSCAN requires density; if total feedback items $N < 15$, the clustering engine automatically falls back to KMeans with $k = \max(2, N // 4)$.
