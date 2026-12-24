# Release and Rollback Procedure

## Before deployment
1. Confirm the release commit and all required CI checks.
2. Review the full pull request diff and release checklist.
3. Confirm the database recovery point and test-data separation.
4. Confirm environment variables are configured in the hosting dashboard; never place secrets in the repository.
5. Obtain explicit Admin approval before merging or deploying.

## Deployment
1. Merge only the approved release pull request.
2. Confirm the hosting service is configured to deploy the intended branch/commit.
3. Monitor the provider deployment logs.
4. Check `/health` and `/api/version`.
5. Sign in as Admin and verify dashboard, task details, task CSV export and diagnostics.

## Rollback
1. If the application release is unhealthy, stop further rollout.
2. Use the hosting provider dashboard to redeploy the previous known-good application commit/deployment, if still available.
3. Re-check `/health`, `/api/version` and Admin access.
4. Do not automatically roll back or overwrite PostgreSQL data. Application rollback and database rollback are separate operations.
5. If a schema change was involved, follow the reviewed database recovery procedure; never guess at destructive SQL.
6. Record the incident and the exact release commit that was rolled back.

## Important
- This document is a checklist, not an automated rollback system.
- Provider UI, retained deployments, backup availability and restoration options depend on the current hosting plan.
- Production rollback requires explicit Admin action.
