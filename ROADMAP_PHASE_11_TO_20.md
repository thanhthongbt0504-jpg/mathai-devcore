# MATHAI DEVCORE — Roadmap Phase 11–20

## Governance invariants
- Every phase is isolated on its own branch and submitted as a Draft Pull Request.
- The Admin remains the final authority for secrets, spending, data changes, merge, and deployment.
- AI may plan, inspect permitted repository context, prepare patches, and request review; it may not execute generated application code.
- Never bypass authentication, CI, branch protections, review requirements, or approval gates.
- No background work is implied: automation runs only when an explicitly configured service or workflow is triggered.
- Each phase must document scope, threat model, tests, rollback, cost impact, and acceptance criteria.

## Extended platform roadmap
11. **Autonomous Orchestration Control Plane:** explicit state machine for plan → inspect → propose → independent review → Draft PR; durable run IDs, idempotency, bounded retries, cancellation, timeouts, and audit events. No unattended execution or merge.
12. **Repository Intelligence:** safe repository inventory, dependency graph, architecture map, ownership and change-impact summaries; read-only by default.
13. **Policy and Permission Engine:** least-privilege capabilities, per-action authorization, protected paths, policy versioning, and deny-by-default behavior.
14. **Test Intelligence:** map changes to tests, produce test plans, collect CI evidence, and identify missing coverage. CI remains the source of truth.
15. **AI Quality and Evaluation:** prompt/version registry, deterministic evaluation sets, model comparison, hallucination checks, regression tracking, and reviewer feedback.
16. **Data Governance:** retention controls, export/deletion workflows, schema versioning, backup verification, privacy boundaries, and recovery drills in isolated environments.
17. **Observability and Incident Response:** structured redacted logs, correlation IDs, metrics, alert routing, incident timeline, and human-approved remediation plans.
18. **Integration Marketplace:** typed adapters, webhook replay protection, scoped tokens, rate limits, connector health, and explicit enable/disable controls.
19. **UX and Accessibility:** responsive Admin console, task/run timeline, review diffs, keyboard accessibility, localization, and clear cost/approval status.
20. **Scale and Stable Release:** load/performance testing, resilience checks, operational SLOs, disaster-recovery rehearsal, release candidate validation, and Admin-approved stable release.

## Phase 11 delivery contract
Phase 11 implements only the orchestration foundation:
- Model a development run as a finite state machine.
- Persist run identity, phase, status, timestamps, attempt count, and safe error codes.
- Enforce allowed transitions and idempotent state updates.
- Support cancellation and bounded retry metadata.
- Record append-only audit events without prompts, secrets, or raw provider payloads.
- Keep AI planning/review and GitHub proposal adapters behind explicit capability checks.
- Default all execution, merge, deployment, migration, and restore capabilities to denied.

## Phase completion gate
A phase is not complete because a branch or PR exists. Completion requires:
1. implementation and focused tests;
2. CI passing on the exact head commit;
3. independent security and compatibility review;
4. documented operational and rollback implications;
5. Admin review of the full diff.
Merge and production deployment remain separate explicit decisions.
