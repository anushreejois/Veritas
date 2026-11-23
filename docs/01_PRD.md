# Product Requirements Document (PRD) — AI Product Manager Copilot

## 1. Product Overview
* **Product Name**: AI Product Manager Copilot (Veritas)
* **One-Line Description**: An evidence-grounded AI copilot that ingests customer feedback and product analytics, surfaces validated themes, ranks opportunities transparently, and drafts traceable PRDs, user stories, and roadmaps.
* **Product Type**: B2B SaaS / Internal Product Intelligence & Documentation Platform
* **Primary Platform**: Web Application (Desktop-first responsive dashboard)

---

## 2. Problem Statement
* **What problem are we solving?**: Product Managers are overwhelmed by high-volume, unstructured feedback across app reviews, support tickets, feature requests, sales calls, and meeting transcripts, alongside disconnected product analytics.
* **Why does this problem matter?**: When input volume exceeds human reading capacity, loud vocal outliers drown out representative users, systemic bugs stay hidden in ticket backlogs, prioritization degrades into gut feeling, and PMs spend excessive hours manually drafting PRDs and user stories.
* **How are users solving this today?**: Manual spreadsheet tagging, ad-hoc keyword searches in support tools (Zendesk/Intercom), subjective scoring in Notion/Jira, and writing PRDs from scratch or ungrounded generic LLM chats that hallucinate user needs.

---

## 3. Goals
* **Primary Goal**: Make Product Managers measurably faster and better informed by automating feedback synthesis and PRD drafting while guaranteeing 100% traceability back to verified customer evidence.
* **Secondary Goals**:
  * **Eliminate AI Hallucinations**: Every theme, priority score, and PRD requirement must link directly to real database feedback IDs (`theme_evidence`).
  * **Expose 'Say vs. Do' Conflicts**: Cross-check qualitative customer requests against quantitative feature usage telemetry (`analytics_metrics`).
  * **Keep Humans in Control**: Allow PMs to override AI weights and scores in real time via deterministic mathematical formulas without LLM roundtrips.

---

## 4. Target Users
### User Type 1: Core Product Manager (Primary User)
* **Needs**: Rapidly cluster thousands of messy reviews/tickets, verify exact customer quotes, prioritize features objectively, and generate defensible PRDs and user stories.
* **Pain Points**: Drowning in noisy tickets; stakeholder pressure from vocal minorities; hours lost formatting acceptance criteria; deep distrust of black-box AI summaries.

### User Type 2: VP of Product / Executive Leadership (Secondary Consumer)
* **Needs**: High-level executive summaries, data-backed roadmaps, and confidence that proposed features solve real user problems.
* **Pain Points**: Receiving generic PRDs lacking customer evidence or quantitative justification; difficulty auditing feature rationale.

---

## 5. Core User Stories
* **Workspace Isolation**: As a PM, I want to create an isolated workspace per product so customer data and analytics never leak across teams.
* **Data Ingestion**: As a PM, I want to upload CSV/JSON dumps of customer reviews, tickets, and product usage metrics so all inputs live in one place.
* **Theme Discovery**: As a PM, I want messy feedback automatically grouped into deduplicated themes showing unique user breadth vs. total mention volume.
* **Evidence Verification**: As a PM, I want to click any theme or PRD bullet point to inspect the exact underlying customer quotes in an Evidence Drawer so I can defend decisions to leadership.
* **Say vs. Do Check**: As a PM, I want automatic warnings when users request a feature that product analytics show they rarely use.
* **Configurable Prioritization**: As a PM, I want to adjust scoring weights (Reach, Severity, Effort) via sliders and see rankings update instantaneously (<150ms).
* **Grounded PRD Generation**: As a PM, I want to generate a structured PRD with user stories and acceptance criteria where every requirement cites specific feedback IDs.
* **Conversational Q&A**: As a PM, I want to ask plain-language questions (e.g., *"What broke after the last release?"*) and receive strictly grounded answers.

---

## 6. Core Features & Acceptance Criteria (All 10 Modules)

### Feature 1: Workspace & Auth Management (Foundation)
* **Purpose**: Isolate product datasets, analytics, and PRDs per workspace.
* **Acceptance Criteria**: JWT authentication; every database table enforces `workspace_id` scoping; users can switch workspaces cleanly.

### Feature 2: Feedback & Analytics Ingestion + Hygiene Pipeline (Stage 1)
* **Purpose**: Ingest unstructured feedback (CSV/JSON) and structured analytics metrics while scrubbing noise and PII.
* **Acceptance Criteria**: Strips emails, phones, and identifiers before LLM calls; drops exact SHA-256 duplicates and $>0.96$ cosine duplicates; filters $<4$-word noise; hashes user IDs (`user_id_hash`).

### Feature 3: Theme Extraction & Feature Request Aggregation (Stage 1)
* **Purpose**: Cluster semantically similar feedback into themes and merge differently worded requests into unified counts.
* **Acceptance Criteria**: Tracks both `unique_user_count` and `total_mentions`; flags single-user spam (`is_loud_user_skewed` / "Loud User" badge); links every theme to source rows via `theme_evidence`.

### Feature 4: AI Prioritization & 'Say vs. Do' Impact Engine (Stage 2)
* **Purpose**: Rank opportunities using transparent formulas and surface contradictions between feedback and usage analytics.
* **Acceptance Criteria**: Deterministic formula $\text{Score} = (W_1 \times \text{UniqueUsers}) + (W_2 \times \text{Severity}) - (W_3 \times \text{Effort})$; triggers 'Say vs. Do Conflict' flag when high requests meet $\le 0\%$ usage trend; PM sliders recalculate without calling LLMs.

### Feature 5: Evidence-Grounded PRD, Roadmap, Dashboard & Chat (Stage 3)
* **Purpose**: Turn prioritized themes into defensible artifacts and interactive insights.
* **Acceptance Criteria**: 100% of PRD requirements include non-empty `cited_feedback_ids` validated against the database; interactive Now/Next/Later roadmap; executive summary card; closed-world chat ($\text{Temperature} = 0.0$) citing `[ID: #]`.

---

## 7. Non-Goals (Out of Scope for v1)
* **Heavy Agentic Frameworks**: No LangChain, LlamaIndex, CrewAI, or AutoGen wrappers.
* **Real-Time Enterprise Webhooks**: No live bi-directional Jira/Salesforce/Zendesk OAuth sync in v1 (batch CSV/JSON upload is primary).
* **Autonomous Execution**: The system never auto-publishes tickets to engineering backlogs without explicit PM review and approval.

---

## 8. MVP Scope & 8-Week Milestones

| Priority Tier | Included Capabilities | Target Milestone |
|:---|:---|:---|
| **Must Have (P0)** | Workspace auth, CSV ingestion + PII/dedup hygiene, HDBSCAN theme clustering, Click-to-Verify Evidence Drawer, deterministic priority sliders, cited PRD generator. | **Milestones 1–3** (Weeks 1–6) |
| **Should Have (P1)** | 'Say vs. Do' analytics conflict detector, Closed-World Conversational Assistant, Now/Next/Later Roadmap view, Executive Summary card. | **Milestones 3–4** (Weeks 5–8) |
| **Nice to Have (P2)** | Markdown/DOCX one-click PRD export, multi-file batch upload, custom framework templates (RICE vs. ICE). | **Milestone 4** (Week 8 Polish) |

---

## 9. Success Metrics & Definition of Done
* **Citation Integrity Rate**: $100\%$ of generated PRD statements and chat claims resolve to valid `feedback_item_id` rows in PostgreSQL.
* **Clustering Accuracy**: $\ge 80\%$ Precision and Recall against the 100-row hand-labeled Golden Dataset (`tests/fixtures/golden_dataset.json`).
* **Latency**: Priority slider recalculations complete in $< 150\text{ ms}$; cited PRD generation completes in $< 12\text{ seconds}$.
