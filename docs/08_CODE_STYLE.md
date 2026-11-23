# Code Style & Engineering Standards — Veritas AI PM Copilot

## 1. Golden Engineering Rules

### Rule 1 — Strict Zero Agent Frameworks
* **Strictly Prohibited**: Do **NOT** install, import, or introduce `langchain`, `llama-index`, `crewai`, `autogen`, or any equivalent wrapper libraries.
* **Prescribed Pattern**: Use the official, direct Google GenAI SDK (`google-genai`). Construct prompts explicitly, invoke models with standard async functions, and parse structured responses via Pydantic v2 schemas.

### Rule 2 — Strict Static Typing Everywhere
* **Python**: All functions, method arguments, return types, and class attributes must use explicit Python 3.11+ type hints.
  * Use Pydantic v2 schemas (`BaseModel`) for all request/response serialization with:
    ```python
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    ```
* **Frontend (TypeScript)**: TypeScript strict mode enabled (`"strict": true` in `tsconfig.json`). The `any` type is strictly forbidden. Define explicit interfaces and types for all component props, API payloads, and state models.

### Rule 3 — Separation of Concerns (Three-Tier Layering)
1. **Routers (`backend/app/api/`)**: Handle HTTP routing, path/query parameter validation, status codes, and dependency injection only. Routers must never execute raw SQL or call external LLM APIs directly.
2. **Services (`backend/app/services/`)**: Encapsulate all business logic, PII hygiene, clustering orchestration, deterministic scoring formulas, and prompt construction.
3. **Repositories / Models (`backend/app/models/`, `backend/app/core/`)**: Manage SQLAlchemy models, database sessions, transactional commits, and raw SQL queries.

### Rule 4 — Linting & Formatting Standards
* **Backend**:
  * **Ruff**: For linting and auto-formatting (line length: 88 or 100 characters).
  * **MyPy**: For static type verification with `--strict`.
* **Frontend**:
  * **ESLint**: Standard Next.js rules (`next/core-web-vitals`).
  * **Prettier**: Consistent formatting across TypeScript, Tailwind CSS class sorting, and JSX.

---

## 2. Naming Conventions

| Context | Convention | Example |
|:---|:---|:---|
| **Python Variables & Functions** | `snake_case` | `calculate_priority_score()`, `user_id_hash` |
| **Python Classes & Models** | `PascalCase` | `HealthResponse`, `PRDRequirement` |
| **Python Constants** | `UPPER_SNAKE_CASE` | `MAX_CLUSTER_SAMPLES`, `API_V1_STR` |
| **API Endpoints (Static)** | `kebab-case` | `/feedback-ingest`, `/clustering-runs` |
| **API Endpoints (Params)** | `snake_case` | `{workspace_id}`, `{theme_id}` |
| **JSON Fields & Keys** | `snake_case` | `unique_user_count`, `conflict_flag` |
| **TypeScript Types & Interfaces** | `PascalCase` | `WorkspaceTheme`, `EvidenceItem` |
| **TypeScript Components** | `PascalCase` | `EvidenceDrawer.tsx`, `CitationPill.tsx` |
| **TypeScript Functions & Hooks** | `camelCase` | `useEvidenceDrawer()`, `fetchThemes()` |
