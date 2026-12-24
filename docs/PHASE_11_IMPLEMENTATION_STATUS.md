# Phase 11 implementation — first slice

Status: **partial implementation; not a completed Phase 11 release**.

## Included
- Pure, deterministic lifecycle state-transition allowlist.
- Admin-only cancellation, recovery from NEEDS_ADMIN, and retry authorization.
- Strict retry counter cap (3).
- One-way SHA-256 idempotency-key hashing helper; raw keys are not returned.
- Safe error-code allowlist and enum-only audit summary helper.
- Focused unit tests for allowed/forbidden transitions and policy boundaries.

## Not yet implemented
- Durable DevelopmentRun and append-only RunEvent database models.
- Alembic migration and PostgreSQL concurrency/idempotency constraints.
- Admin-only HTTP endpoints, CSRF-protected cancel/retry controls, and run timeline UI.
- Provider/GitHub adapter capability enforcement at the orchestration boundary.
- Concurrent request tests and PostgreSQL-backed CI.

## Safety boundary
This slice has no provider, GitHub, subprocess, shell, SQL, deployment, or code-execution side effects. It does not enable AI calls, merge PRs, deploy, or mutate production data.

## Next implementation steps
1. Add durable run/event models and a reviewed Alembic revision.
2. Implement transactional state changes with unique idempotency keys and optimistic/concurrency protection.
3. Add Admin-only API/UI actions and redacted audit timeline.
4. Test against disposable PostgreSQL and require CI on the exact PR head.
