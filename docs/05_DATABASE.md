# Database Schema & Vector Storage — Veritas AI PM Copilot

## 1. Database Engine & Conventions
* **Engine**: PostgreSQL 16 with the `vector` extension enabled (`CREATE EXTENSION IF NOT EXISTS vector;`).
* **Conventions**:
  * `snake_case` plural table names.
  * UUID primary keys generated via `gen_random_uuid()`.
  * `created_at` TIMESTAMPTZ on all tables.
  * Multi-tenant data isolation: all domain tables enforce `workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE`.

---

## 2. Core Tables & DDL Specification

```sql
-- Enable necessary extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";

-- ============================================================================
-- 1. WORKSPACES (Tenant Root)
-- ============================================================================
CREATE TABLE workspaces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    scoring_weights JSONB NOT NULL DEFAULT '{"reach": 0.4, "severity": 0.4, "effort": 0.2}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 2. FEEDBACK_ITEMS (Ingested & Scrubbed Feedback)
-- ============================================================================
CREATE TABLE feedback_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id_hash TEXT NOT NULL,                     -- Salted SHA-256 for privacy-preserving reach
    raw_text TEXT NOT NULL,                         -- Original raw text
    cleaned_text TEXT NOT NULL,                     -- Pre-LLM PII scrubbed text
    content_hash TEXT NOT NULL,                     -- SHA-256 of cleaned text for exact dedup
    embedding VECTOR(768),                          -- 768-dim vector (Google gemini-embedding-001)
    sentiment_score DOUBLE PRECISION NOT NULL DEFAULT 1.0, -- Severity scale 1.0 - 5.0
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_workspace_content_hash UNIQUE (workspace_id, content_hash)
);

-- ============================================================================
-- 3. ANALYTICS_METRICS (Quantitative Telemetry for Say vs. Do Check)
-- ============================================================================
CREATE TABLE analytics_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    feature_tag TEXT NOT NULL,                      -- e.g. 'csv_export', 'sso_login'
    active_users INTEGER NOT NULL DEFAULT 0,
    usage_trend_pct DOUBLE PRECISION NOT NULL DEFAULT 0.0, -- e.g. -18.2 for an 18.2% drop
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 4. THEMES (Aggregated Feedback Clusters)
-- ============================================================================
CREATE TABLE themes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    unique_user_count INTEGER NOT NULL DEFAULT 0,
    total_mentions INTEGER NOT NULL DEFAULT 0,
    ai_impact_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    pm_impact_override DOUBLE PRECISION NULL,       -- Manual PM override value
    effort_estimate INTEGER NOT NULL DEFAULT 2,     -- T-shirt sizing / Story points (1-5)
    conflict_flag BOOLEAN NOT NULL DEFAULT FALSE,   -- True if Say vs. Do divergence detected
    conflict_reason TEXT NULL,                      -- Diagnostic reason for conflict
    is_loud_user_skewed BOOLEAN NOT NULL DEFAULT FALSE, -- Flagged if single user submitted >= 3x
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 5. THEME_EVIDENCE (Relational Bridge Proving Citations)
-- ============================================================================
CREATE TABLE theme_evidence (
    theme_id UUID NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
    feedback_item_id UUID NOT NULL REFERENCES feedback_items(id) ON DELETE CASCADE,
    similarity_score DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    PRIMARY KEY (theme_id, feedback_item_id)
);

-- ============================================================================
-- 6. PRDS (Structured, Traceable Requirement Documents)
-- ============================================================================
CREATE TABLE prds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    theme_id UUID NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    content_json JSONB NOT NULL,                    -- Structured JSON enforcing cited_feedback_ids
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

---

## 3. Indexes & Data Integrity Rules

### 3.1. HNSW Vector Index
```sql
CREATE INDEX idx_feedback_items_embedding 
ON feedback_items 
USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);
```
Enables sub-50ms approximate nearest neighbor semantic searches across feedback embeddings within each workspace.

### 3.2. Multi-Tenant & Operational B-Tree Indexes
```sql
-- Multi-tenant isolation composite indexes
CREATE INDEX idx_feedback_items_tenant ON feedback_items(workspace_id, created_at);
CREATE INDEX idx_analytics_metrics_tenant ON analytics_metrics(workspace_id, feature_tag);
CREATE INDEX idx_themes_tenant ON themes(workspace_id, created_at);
CREATE INDEX idx_prds_tenant ON prds(workspace_id, created_at);

-- Evidence join performance
CREATE INDEX idx_theme_evidence_feedback ON theme_evidence(feedback_item_id);
```

### 3.3. Traceability Invariant
* **Non-Negotiable Rule**: Application code is strictly forbidden from persisting a `themes` record with zero associated entries in `theme_evidence`. Every theme must be backed by customer quotes.
* **Deterministic Priority Formula**:
  $$\text{Effective Score} = \text{COALESCE}(\text{pm\_impact\_override}, \text{ai\_impact\_score})$$
  Where $\text{ai\_impact\_score} = (w_{\text{reach}} \times \text{unique\_user\_count}) + (w_{\text{severity}} \times \text{sentiment\_score}) - (w_{\text{effort}} \times \text{effort\_estimate})$.
