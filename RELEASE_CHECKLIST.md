# MATHAI DEVCORE 1.0.0 — Release Checklist

## Code and review
- [ ] All Phase 01–10 pull requests have been reviewed in dependency order.
- [ ] Latest CI run passes for the exact release candidate commit.
- [ ] No unresolved high-priority defects or security findings.
- [ ] Secrets, credentials and database URLs are absent from tracked files and logs.
- [ ] Admin confirms the final diff and release notes.

## Data and operations
- [ ] PostgreSQL backup/snapshot capability, retention and cost are verified for the active hosting plan.
- [ ] A task CSV export has been stored securely as a portability copy.
- [ ] A full database recovery point is available before any schema change.
- [ ] Restore procedure is tested away from production.
- [ ] Health endpoint and Admin diagnostics are checked after deployment.
- [ ] Rollback target and responsible Admin are identified.

## Runtime configuration
- [ ] `SECRET_KEY`, Admin credentials and database URL are configured in hosting environment settings.
- [ ] `COOKIE_SECURE=true` is used behind HTTPS.
- [ ] AI remains disabled unless the account owner/Admin explicitly approves API billing and enables it.
- [ ] GitHub webhook secret is configured only if webhook integration is intentionally enabled.
- [ ] No test credentials or secrets are used in production.

## Approval and release
- [ ] Draft PRs are marked ready only after review.
- [ ] Admin explicitly approves integration into `main`.
- [ ] Admin explicitly approves production deployment.
- [ ] Smoke checks pass against the deployed service.
- [ ] Release notes and rollback instructions are published.

**Release state:** `1.0.0-rc.1` is a candidate, not a final stable release. A green CI run alone does not authorize merge or deployment.
