# ARCHON AI — Security

> Status: **Design** (Phase 0) + implemented baseline: secrets excluded from repo (`.gitignore`, `.env.example`), least-privilege DB roles in `infra/docker/postgres/init`, compose binds DB/Redis to 127.0.0.1 and requires passwords.

## 1. Threat model highlights (STRIDE summary)
| Threat | Primary controls |
|---|---|
| Cross-tenant data access | RLS (FORCE) + composite FKs + org-scoped cache keys + tenant-isolation test suite |
| Account takeover | OIDC with MFA, short-lived access tokens, refresh rotation, session revocation |
| Privilege escalation via AI | Tools run as the invoking principal; allow-listed tools per intent; no raw SQL/file paths in tool args |
| Prompt injection from uploads | Documents treated as data; extraction outputs schema-validated; no tool execution from document content without user intent |
| Tampering with history | Append-only revision/audit tables (grants + triggers); content hashes on snapshots |
| Secrets leakage | AWS Secrets Manager; no secrets in env files committed, images, logs; secret scanning in CI (gitleaks) |
| Injection (SQL/XSS/SSRF) | SQLAlchemy parameterization; React escaping + CSP; outbound HTTP allow-list for integrations |
| DoS / cost abuse | Rate limits, body size limits, per-org AI budgets, job concurrency caps |
| Malicious files | Pre-signed uploads with type/size limits, AV scanning, isolated parsers in workers |
| Supply chain | Lockfiles (`uv.lock`, `pnpm-lock.yaml`), Dependabot/Renovate, pinned CI actions, SBOM |

## 2. Identity & access
* OIDC provider: **Clerk** for initial development behind a provider-agnostic OIDC/JWKS abstraction (`DECISION_LOG.md` D-010). Backend cryptographically verifies JWTs via JWKS (RS256/ES256/EdDSA); no passwords stored by ARCHON.
* RBAC roles per org: `owner, admin, architect, engineer, designer, contractor, viewer, billing_admin`; project-level grants (`project.project_members`) refine per-project mutation access. Permissions are explicit strings enforced server-side with deny-by-default (`require_org_permission`, `require_project_permission`). Only `owner` may assign/modify/remove `owner` roles; last active `owner` cannot be demoted or removed.
* Rate limiting: Redis-backed fixed-window limits (with local sliding-window fallback) applied to `/v1/me`, `POST /v1/orgs`, `POST /v1/orgs/{org_id}/invitations`, and `POST /v1/invitations/accept` returning `429 RATE_LIMIT_EXCEEDED` + `Retry-After`.
* Invitation tokens: 32-byte `secrets.token_urlsafe`, stored strictly as SHA-256 hash (`tenancy.invitations.token_hash`), email-matched and expiration-enforced on acceptance.
* API keys: org-scoped, permission-scoped, hashed (argon2id/sha256+pepper), prefix shown for identification, rotation & expiry.

## 3. Data protection
* TLS 1.2+ everywhere; HSTS. RDS, S3, Redis encrypted at rest (KMS). S3 buckets private; pre-signed URLs ≤ 15 min.
* PII minimisation; logs redact tokens, emails (hashed), prompts by default.
* Data residency options for enterprise (region-pinned deployments, LLM provider allow-lists).
* Retention & deletion: org deletion workflow with 30-day grace, then hard delete + backup expiry.

## 4. Application security
* Security headers: CSP (nonce-based), X-Content-Type-Options, Referrer-Policy, frame-ancestors none (studio embedding later via allow-list).
* CSRF: bearer tokens in Authorization header (no cookie auth for API) or SameSite=strict + double-submit if cookies are used by the web BFF.
* Input validation: Pydantic (backend), Zod (frontend) — backend is authoritative.
* Webhooks: signature verification + timestamp tolerance + idempotent processing.

## 5. Audit
`audit.events` for: auth events, membership/role changes, project/model create/delete, every committed revision (with AI run linkage), approvals, exports, billing changes, admin actions, API key lifecycle. Immutable, exportable for enterprise.

## 6. Product safety (non-negotiable)
* No feature may state or imply structural safety, legal compliance, or permit approval. Compliance and structural tools are **advisory**, show rule source/version, and require professional review.
* AI output filter enforces this (AI_AGENT_DESIGN.md §8); E5 safety evals must show 0 violations.

## 7. Security process
* CI: ruff security rules (bandit set `S`), dependency audit (`pip-audit`, `pnpm audit`), gitleaks, container scan (Trivy), IaC scan (tfsec/checkov).
* Pre-release (Phase 10): external penetration test, OWASP ASVS L2 checklist, incident response runbook, responsible disclosure policy.
