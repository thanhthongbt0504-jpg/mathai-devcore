# Database migrations

MATHAI DEVCORE uses Flask-Migrate/Alembic. Schema changes must be committed as migration revisions; do not rely on `db.create_all()` in production.

## Existing Render database

The current Render database may already contain tables created by the earlier `db.create_all()` startup behavior. **Do not run `flask db upgrade` against that database until its schema has been inspected and backed up.**

After confirming that all tables and columns in revision `0001_initial_schema` already exist and a recoverable backup is available, an operator can mark the existing schema as being at the baseline revision:

```bash
flask --app app db stamp 0001_initial_schema
flask --app app db current
```

Stamping records migration history; it does not create or validate tables. If the schema differs, stop and reconcile it with a reviewed migration instead of stamping.

## Fresh database

For an empty database, apply the baseline migration:

```bash
flask --app app db upgrade
```

Then start the web service. The service startup command must run migrations only after the database is provisioned and the operator has confirmed the correct target database.

## Future schema changes

1. Update SQLAlchemy models.
2. Generate a revision with `flask --app app db migrate -m "describe schema change"`.
3. Review the generated revision carefully, especially renames, data changes, indexes, and constraints.
4. Test upgrade and downgrade against disposable PostgreSQL databases.
5. Commit the migration with the application change.
6. Back up production before applying the migration.

Never use destructive migrations to resolve drift automatically. Do not put database URLs or credentials in migration files or command output.
