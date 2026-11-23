# Security, Multi-Tenancy & Privacy — Veritas AI PM Copilot

## 1. Authentication & Workspace Isolation

### 1.1. JWT Bearer Token Authentication
* All API endpoints under `/api/v1/*` (with the exception of `/api/v1/health`) require an `Authorization: Bearer <token>` header containing a valid signed JWT.
* The JWT payload encodes the authenticated `user_id`, tenant memberships, and expiration (`exp`).

### 1.2. Row-Level Tenant Isolation
* **FastAPI Dependency**: Every workspace-scoped endpoint injects a security dependency:
  ```python
  async def verify_workspace_access(
      workspace_id: UUID, 
      current_user: User = Depends(get_current_user),
      db: AsyncSession = Depends(get_db)
  ) -> Workspace:
      workspace = await db.scalar(
          select(Workspace).where(Workspace.id == workspace_id)
      )
      if not workspace or not user_has_access(current_user, workspace_id):
          raise HTTPException(
              status_code=status.HTTP_403_FORBIDDEN, 
              detail="Access denied to target workspace."
          )
      return workspace
  ```
* **SQL Query Enforcement**: No database query or vector similarity search may execute without an explicit `WHERE workspace_id = :workspace_id` constraint. Cross-workspace reads or joins are strictly forbidden.

---

## 2. Pre-LLM PII Protection & Sanitization

To ensure GDPR and SOC2 compliance and protect enterprise customer data, no raw PII ever leaves the server or reaches third-party LLM providers.

### 2.1. Deterministic Regex PII Masking
Prior to vectorization or LLM prompt injection, feedback text is sanitized:
* **Email Addresses**: Replaced with `[EMAIL]` via regex `[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+`.
* **Phone Numbers**: Replaced with `[PHONE]` via international standard phone regex patterns.
* **Credit Cards & SSNs**: Replaced with `[REDACTED]`.
* **Account API Keys**: Common bearer tokens, UUIDs, or secrets (e.g. `sk-`, `ghp_`) are redacted.

### 2.2. Privacy-Preserving User Breadth (`user_id_hash`)
* To measure unique customer breadth without retaining raw customer identity in operational feedback tables, user identifiers are hashed:
  $$\text{user\_id\_hash} = \text{SHA256}(\text{raw\_user\_identifier} + \text{workspace\_salt})$$
* This enables `COUNT(DISTINCT user_id_hash)` queries for objective reach calculations while keeping user records completely pseudonymous.

---

## 3. Secret Management & Zero-Log Policy

### 3.1. Secret Management
* All credentials (`GEMINI_API_KEY`, `DATABASE_URL`, `JWT_SECRET_KEY`) must be loaded strictly from system environment variables via `backend/app/core/config.py` using `pydantic-settings`.
* Secrets must never be hardcoded, tracked in git, or written to `.env.example`.

### 3.2. Zero-Log Policy
Application loggers (Python `logging` and FastAPI middleware) are forbidden from logging:
1. Authorization headers, JWT tokens, or session keys.
2. Raw unmasked customer feedback text.
3. Database connection credentials or full connection strings.
4. Raw user emails or phone numbers.
