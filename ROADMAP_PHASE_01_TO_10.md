# MATHAI DEVCORE — Roadmap Phase 01–10

## Delivery principles
- Each phase is developed on a separate branch based on the preceding phase.
- Every phase is reviewed through a Draft Pull Request and automated checks.
- The `main` branch remains unchanged until the Admin explicitly approves integration.
- AI-generated changes are proposals only: no generated code execution, automatic merge, or automatic deployment.
- Secrets are never displayed in diagnostics or committed to the repository.
- Paid AI integrations remain disabled unless the account owner/Admin explicitly enables them and accepts the billing implications.

## Phase plan
1. **Phase 01 — Foundation:** Flask application, Admin login, task records, initial deployment.
2. **Phase 02 — AI Engine:** bounded OpenAI planning, Gemini review, isolated Draft PR proposal pipeline.
3. **Phase 03 — Task Operations:** search, status filters, pagination, regression coverage.
4. **Phase 04 — Security & Observability:** response security headers, request-size limit, authenticated cache policy, safe failed-login audit.
5. **Phase 05 — Operations Diagnostics:** Admin-only readiness checks, database connectivity, safe configuration presence reporting, secret redaction.
6. **Phase 06 — Workflow Automation:** explicit task lifecycle transitions, retry controls with limits, cancellation, idempotency and duplicate-action protection. No unattended code execution.
7. **Phase 07 — Quality Assurance:** broader unit/integration tests, static checks, dependency checks, CI coverage and test reports.
8. **Phase 08 — Data Reliability:** PostgreSQL health, backup/restore runbook, migration discipline, retention policy and recovery verification. No destructive migration without approval.
9. **Phase 09 — Integrations:** controlled GitHub integration improvements, webhook signature verification, event audit and optional notification adapters. No secret exposure.
10. **Phase 10 — Release Readiness:** end-to-end validation, operational documentation, accessibility/UI polish, release checklist, rollback plan and final Admin-reviewed PR to `main`.

## Completion criteria
A phase is complete only after its code is reviewed, CI passes on its latest commit, its Draft PR has been inspected, and any deployment or merge is separately approved. A green CI result is not a substitute for manual review.
