# Database migrations

MATHAI DEVCORE uses Flask-Migrate/Alembic. Schema changes must be committed as migration revisions; production startup does not call `db.create_all()`.

## Existing Render database

The live Render PostgreSQL instance was inspected read-only. It currently contains these application tables:

- `task`
- `audit_log`
- `code_proposal`
- `ai_review_run`

The inspected columns, nullability, primary keys, foreign keys, and unique task constraints match the baseline models in revision `0001_initial_schema`. The `webhook_event` table is absent; it is intentionally introduced by revision `0002_add_webhook_event`.

**Do not stamp or upgrade the production database until a recoverable backup has been created and its restore path confirmed.** Once an operator has confirmed the backup and rechecked that the live schema still matches the baseline, the safe sequence is:

```bash
flask --app app db stamp 0001_initial_schema
flask --app app db current
flask --app app db upgrade
flask --app app db current
```

Stamping records migration history; it does not create or validate tables. The first command must only be used when the existing four-table schema has been verified. The subsequent upgrade applies only revision `0002_add_webhook_event`. If the schema differs, stop and reconcile it with a reviewed migration instead of stamping.

## Fresh database

For an empty database, apply all revisions:

```bash
flask --app app db upgrade
```

Then start the web service. The service startup command must run migrations only after the database is provisioned and the operator has confirmed the correct target database.

## Future schema changes

1. Update SQLAlchemy models.
2. Generate a revision with `flask --app app db migrate -m "describe schema change"`.
3. Review the generated revision carefully, especially renames, data changes, indexes, and constraints.
4. Test fresh upgrade and existing-database upgrade paths against disposable PostgreSQL databases.
5. Commit the migration with the application change.
6. Back up production before applying the migration.

Never use destructive migrations to resolve drift automatically. Do not put database URLs or credentials in migration files or command output.
