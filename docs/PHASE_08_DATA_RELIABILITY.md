# Phase 08 — Data Reliability Runbook

## Current safeguards
- The application uses PostgreSQL when `DATABASE_URL` is configured.
- `/health` and the Admin-only diagnostics endpoint verify database connectivity.
- Admin can export task records from the dashboard using **Xuất dữ liệu CSV**.
- CSV export includes task ID, title, instruction, status and creation time.
- Exported text cells are prefixed when they begin with spreadsheet formula characters to reduce CSV formula-injection risk.
- Export responses use `Cache-Control: no-store`; export events are recorded in the audit log.

## Important limits
- The CSV export contains **Task records only**. It is not a complete PostgreSQL backup and does not include audit logs, AI review runs, code proposals, sessions or database schema.
- There is currently no CSV import or automated restore endpoint.
- Do not assume a hosting plan includes automated backups, point-in-time recovery or snapshots. Confirm current features, retention and costs in the hosting provider dashboard before relying on them.
- The configured free database tier may have a limited lifetime and is not a long-term backup strategy.

## Recommended Admin procedure
1. Before a release or schema change, export the task CSV from the Admin dashboard.
2. Store the export in an access-controlled location; it may contain private task instructions.
3. For a full recovery point, use a provider-supported PostgreSQL backup/snapshot feature only after confirming it is available on the current plan and understanding its retention and cost.
4. Before restoring or applying migrations, take a fresh recovery point and test the procedure on a separate test database where possible.
5. Verify task counts, representative records and application health after a restore.
6. Keep the previous known-good application release available for rollback. Do not overwrite production data during testing.

## Migration policy
- Schema changes must be reviewed in a separate pull request.
- Prefer additive, backward-compatible changes.
- Never drop or rewrite production data automatically.
- Any destructive migration, restore, or production database replacement requires explicit Admin approval.
- CI tests use an isolated in-memory SQLite database; they do not prove that a production PostgreSQL backup can be restored.

## Next improvements
- Add a provider-verified full database backup procedure.
- Add migration tooling and schema migration tests after a reviewed migration design.
- Add a scheduled backup only when the hosting provider and account plan support it and an Admin explicitly configures it.
