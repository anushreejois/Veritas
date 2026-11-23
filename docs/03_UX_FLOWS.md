# UX Flows & User Journeys — Veritas AI PM Copilot

## 1. Overview
This document maps the complete user journeys, interaction patterns, and view transitions across the four primary workflows of Veritas. All interfaces enforce immediate feedback, optimistic UI updates, and progressive disclosure of underlying evidence.

---

## 2. Flow 1 — Workspace Setup & Data Ingestion

```
+----------------------------------------------------------------------------------------------------+
| FLOW 1: WORKSPACE SETUP & INGESTION                                                                |
+----------------------------------------------------------------------------------------------------+
| [User Login] ---> [Select / Create Workspace] ---> [Navigate to 'Data Sources']                    |
|                                                              |                                     |
|                                                              v                                     |
| [Theme Extraction Triggered] <--- [Hygiene Summary Receipt] <--- [Upload feedback.csv & analytics] |
+----------------------------------------------------------------------------------------------------+
```

### Steps:
1. **Authentication**: User logs in via JWT authentication.
2. **Workspace Selection**: User selects an existing product workspace or creates a new one (assigning default Reach, Severity, and Effort weights).
3. **Data Source Navigation**: User navigates to the `Data Sources` tab.
4. **File Dropzone**: User drags and drops `feedback.csv` and `analytics.csv` into the ingestion dropzone.
5. **Hygiene Processing & Receipt**:
   * System performs async regex PII masking, SHA-256 deduplication, and $<4$-word noise filtering.
   * Renders an immediate Ingestion Receipt banner: *"500 rows ingested, 42 duplicates removed, 18 PII strings masked."*
6. **Trigger Extraction**: User clicks the primary button **"Run Theme Extraction"**.

### UI States:
* **Loading State**: Step-by-step progress indicator showing: `1. Ingesting & Scrubbing PII` $\rightarrow$ `2. Vectorizing Embeddings` $\rightarrow$ `3. Running HDBSCAN Clustering`.
* **Empty State**: Drag-and-drop box featuring sample downloadable CSV templates for feedback and analytics.
* **Error State**: Displays row-level schema validation errors (e.g., *"Row 42: Missing required column 'raw_text'"*).

---

## 3. Flow 2 — Theme Inspection & Click-to-Verify Evidence

```
+----------------------------------------------------------------------------------------------------+
| FLOW 2: THEME INSPECTION & VERIFICATION                                                            |
+----------------------------------------------------------------------------------------------------+
| [Insights Dashboard] ---> [Review Ranked Theme Cards] ---> [Click Theme or Citation Pill]          |
|                                                                      |                             |
|                                                                      v                             |
|                                                      [Evidence Drawer Slides Open (420px)]         |
|                                                      - User Breadth vs Total Mentions              |
|                                                      - Scrubbed Verbatim Customer Quotes           |
|                                                      - Anonymized user_id_hash & Sentiment         |
+----------------------------------------------------------------------------------------------------+
```

### Steps:
1. **Open Insights Dashboard**: User views ranked Theme Cards grouped by density clustering.
2. **Review Theme Metrics**: Each card presents:
   * Title & 2-sentence summary.
   * `Unique Users` badge vs. `Total Mentions` count.
   * Outlier warning if `is_loud_user_skewed` is true.
   * 'Say vs. Do' conflict alert banner if user complaints contradict product usage telemetry.
3. **Inspect Evidence**: User clicks anywhere on a theme card or clicks an inline citation pill (`[ID: #402]`).
4. **Slide-Over Drawer**: The 420px Evidence Drawer slides in from the right edge, displaying:
   * Unique user breadth ratio.
   * Scrollable list of verified customer quotes from `theme_evidence`.
   * Sentiment severity indicators and anonymized `user_id_hash` tags.

---

## 4. Flow 3 — Interactive Prioritization & Conflict Resolution

```
+----------------------------------------------------------------------------------------------------+
| FLOW 3: PRIORITIZATION & CONFLICT RESOLUTION                                                       |
+----------------------------------------------------------------------------------------------------+
| [Prioritization Matrix] ---> [Adjust Weight Sliders (Reach, Severity, Effort)]                     |
|                                              |                                                     |
|                                              v                                                     |
|                                [Instant Re-sort (<150ms)]                                          |
|                                              |                                                     |
|                                              v                                                     |
|                                [Review 'Say vs. Do' Warnings]                                      |
|                                              |                                                     |
|                                              v                                                     |
|                        [Optionally Enter 'pm_impact_override']                                     |
+----------------------------------------------------------------------------------------------------+
```

### Steps:
1. **Open Matrix View**: User switches to the Prioritization Matrix view.
2. **Adjust Strategy Sliders**: User adjusts strategic weights:
   * **Reach Weight** ($W_1$): Weight placed on unique user breadth.
   * **Severity Weight** ($W_2$): Weight placed on sentiment severity.
   * **Effort Weight** ($W_3$): Penalty weight placed on implementation effort.
3. **Instant Deterministic Re-sort**: Scores recalculate locally in $<150\text{ ms}$, immediately reordering the priority table.
4. **Evaluate Conflicts**: For themes marked with the amber conflict badge, the PM reviews the divergence:
   * Example: *"High request volume (48 mentions), but active telemetry declined by 18.2%."*
5. **Manual Override**: The PM can optionally input a `pm_impact_override` value to manually reposition the item based on business context.

---

## 5. Flow 4 — Cited PRD Generation & Grounded Chat

```
+----------------------------------------------------------------------------------------------------+
| FLOW 4: CITED PRD & COPILOT CHAT                                                                   |
+----------------------------------------------------------------------------------------------------+
| [Click 'Generate PRD' on Theme] ---> [Backend Validates JSON Citations vs theme_evidence]          |
|                                                       |                                            |
|                                                       v                                            |
|                                  [Structured PRD Canvas Renders]                           |
|                                  - Problem Statement & Persona                                     |
|                                  - User Stories with Clickable [ID: #] Pills                       |
|                                  - Acceptance Criteria & Success Metrics                           |
|                                                       |                                            |
|                                                       v                                            |
|                                  [Copilot Chat (Bottom-Right Panel)]                               |
|                                  - Grounded Q&A against workspace items                            |
|                                  - Citations linked directly to Evidence Drawer                    |
+----------------------------------------------------------------------------------------------------+
```

### Steps:
1. **Generate PRD**: On any prioritized theme, the PM clicks **"Generate PRD"**.
2. **Verification Gate**: The backend orchestrates direct LLM generation with structured JSON schema outputs and validates that 100% of requirement citations exist in `theme_evidence`.
3. **PRD Canvas View**: The structured PRD renders in the canvas:
   * Executive Problem Statement.
   * User Stories and Acceptance Criteria.
   * Clickable `[ID: #402]` citation pills on every functional requirement.
4. **Click-to-Verify**: Clicking any citation pill immediately opens the Evidence Drawer to that exact customer verbatim.
5. **Copilot Chat Exploration**: The PM opens the bottom-right Copilot Chat to ask follow-up questions (e.g., *"Did any enterprise customers report data loss during this export crash?"*). The assistant replies with strictly grounded answers citing specific feedback IDs.
