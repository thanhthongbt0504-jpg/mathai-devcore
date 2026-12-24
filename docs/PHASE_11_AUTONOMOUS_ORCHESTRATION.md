# Phase 11 — Autonomous Orchestration Control Plane

## Objective
Turn the existing task-and-proposal flow into a durable, auditable orchestration lifecycle without granting the AI authority to run generated code or change production.

## Current baseline
Phase 10 provides a release candidate endpoint, read-only smoke check, release checklist, and rollback runbook. Phase 11 is based on the Phase 10 candidate branch and must not modify `main`.

## Target lifecycle
`QUEUED → PLANNING → PLAN_REVIEW → READY_FOR_PROPOSAL → PATCH_PROPOSED → PATCH_REVIEW → DRAFT_PR_CREATED`

Terminal or controlled states:
- `NEEDS_ADMIN`: approval or missing configuration is required.
- `REJECTED`: independent review rejected the plan or patch.
- `FAILED`: bounded operation failed; safe error code only.
- `CANCELLED`: Admin cancelled the run.
- `COMPLETED`: proposal lifecycle finished; this does not mean merged or deployed.

## Required controls
- Validate every transition against a server-side allowlist.
- Use a unique run identifier and idempotency key to prevent duplicate proposals.
- Apply per-run and per-day attempt limits, provider timeouts, and maximum input/output sizes.
- Retry only explicitly retryable transient failures, with a strict cap; never retry rejected or unauthorized actions.
- Require authenticated Admin action for cancellation, retry, and proposal creation.
- Keep provider credentials server-side; never include secrets, raw provider responses, or full prompts in audit logs.
- Keep GitHub writes restricted to a new proposal branch and Draft PR.
- Treat repository files, task text, webhook payloads, and model output as untrusted input.
- Deny code execution, shell access, merge, deployment, destructive SQL, restore, and secret-management operations.

## Proposed data model
- `DevelopmentRun`: id, task_id, state, idempotency_key_hash, attempt_count, created_at, updated_at, started_at, finished_at, safe_error_code.
- `RunEvent`: id, run_id, event_type, from_state, to_state, actor_type, created_at, redacted_summary.
- Add indexes for task_id, state, created_at, and unique idempotency key hash.
- Define schema migration and rollback before changing production data.

## API and UI direction
- Admin-only run detail endpoint with state and event timeline.
- Admin-only actions for cancel and explicitly authorized retry.
- Dashboard status badges and clear human-approval blockers.
- No public endpoint exposing prompts, provider details, secrets, or internal error traces.

## Verification plan
- Unit tests for every allowed and forbidden transition.
- Duplicate idempotency key and concurrent update tests.
- Retry cap, cancellation, timeout, and safe-error tests.
- Authorization and CSRF tests for all state-changing routes.
- Audit redaction tests proving secrets and prompt contents are absent.
- Regression tests for existing task, AI plan, PR proposal, health, and version routes.
- CI must pass on the exact PR head. No claim of runtime validation until tests actually run.

## Acceptance criteria
- Invalid transitions are rejected without changing persisted state.
- Duplicate requests do not create duplicate runs or PRs.
- Retries are bounded and require an authorized action.
- All state changes create redacted audit events.
- No generated code is executed; no PR is merged; no deployment or database restore occurs.
- Admin can inspect the complete run history and remains the final approver.
