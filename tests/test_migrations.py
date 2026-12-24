"""Tests for the Alembic baseline migration."""

import unittest

from sqlalchemy import inspect

import app as devcore


class MigrationTests(unittest.TestCase):
    def setUp(self):
        devcore.app.config.update(TESTING=True)
        with devcore.app.app_context():
            devcore.db.drop_all()

    def test_initial_migration_upgrades_empty_database(self):
        runner = devcore.app.test_cli_runner()
        result = runner.invoke(args=["db", "upgrade"])
        self.assertEqual(result.exit_code, 0, msg=result.output)

        with devcore.app.app_context():
            tables = set(inspect(devcore.db.engine).get_table_names())
            self.assertTrue(
                {"task", "audit_log", "code_proposal", "webhook_event", "ai_review_run", "alembic_version"}
                .issubset(tables)
            )

        current = runner.invoke(args=["db", "current"])
        self.assertEqual(current.exit_code, 0, msg=current.output)
        self.assertIn("0001_initial_schema", current.output)


if __name__ == "__main__":
    unittest.main()
