"""Tests for fresh installs and the existing Phase 02 schema upgrade path."""

import unittest

from sqlalchemy import inspect, text

import app as devcore


class MigrationTests(unittest.TestCase):
    def setUp(self):
        devcore.app.config.update(TESTING=True)
        with devcore.app.app_context():
            devcore.db.drop_all()
            devcore.db.session.execute(text("DROP TABLE IF EXISTS alembic_version"))
            devcore.db.session.commit()

    def current_revision(self):
        with devcore.app.app_context():
            return devcore.db.session.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

    def test_empty_database_upgrades_to_head(self):
        result = devcore.app.test_cli_runner().invoke(args=["db", "upgrade"])
        self.assertEqual(result.exit_code, 0, msg=result.output)

        with devcore.app.app_context():
            tables = set(inspect(devcore.db.engine).get_table_names())
            self.assertTrue(
                {"task", "audit_log", "code_proposal", "webhook_event",
                 "ai_review_run", "development_run", "run_event", "alembic_version"}.issubset(tables)
            )
        self.assertEqual(self.current_revision(), "0003_development_runs")

    def test_existing_phase02_schema_stamps_then_upgrades_without_losing_data(self):
        # The deployed Phase 02 database has these four tables; webhook_event is new.
        existing_tables = [
            devcore.Task.__table__,
            devcore.AuditLog.__table__,
            devcore.CodeProposal.__table__,
            devcore.AIReviewRun.__table__,
        ]
        with devcore.app.app_context():
            devcore.db.metadata.create_all(
                bind=devcore.db.engine, tables=existing_tables
            )
            devcore.db.session.add(
                devcore.Task(title="Preserve existing task", instruction="Migration test")
            )
            devcore.db.session.commit()

        runner = devcore.app.test_cli_runner()
        stamped = runner.invoke(args=["db", "stamp", "0001_initial_schema"])
        self.assertEqual(stamped.exit_code, 0, msg=stamped.output)

        upgraded = runner.invoke(args=["db", "upgrade"])
        self.assertEqual(upgraded.exit_code, 0, msg=upgraded.output)

        with devcore.app.app_context():
            tables = set(inspect(devcore.db.engine).get_table_names())
            self.assertIn("webhook_event", tables)
            self.assertIn("development_run", tables)
            self.assertIn("run_event", tables)
            task = devcore.Task.query.filter_by(
                title="Preserve existing task"
            ).one()
            self.assertEqual(task.instruction, "Migration test")
        self.assertEqual(self.current_revision(), "0003_development_runs")


if __name__ == "__main__":
    unittest.main()
