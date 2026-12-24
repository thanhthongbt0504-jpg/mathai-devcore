"""Tests for fresh installs and the existing Phase 02 schema upgrade path."""

import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, timezone

from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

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

    def test_run_event_is_append_only_after_upgrade(self):
        result = devcore.app.test_cli_runner().invoke(args=["db", "upgrade"])
        self.assertEqual(result.exit_code, 0, msg=result.output)
        with devcore.app.app_context():
            task = devcore.Task(title="Immutable event", instruction="Migration test")
            devcore.db.session.add(task)
            devcore.db.session.flush()
            run = devcore.DevelopmentRun(
                id=str(uuid.uuid4()), task_id=task.id, state="QUEUED",
                idempotency_key_hash="a" * 64,
            )
            devcore.db.session.add(run)
            devcore.db.session.flush()
            event = devcore.RunEvent(
                run_id=run.id, event_type="STATE_CHANGED", from_state="",
                to_state="QUEUED", actor_type="ADMIN",
                redacted_summary="STATE_CHANGED: NONE -> QUEUED",
            )
            devcore.db.session.add(event)
            devcore.db.session.commit()
            event_id = event.id

            with self.assertRaises(SQLAlchemyError):
                devcore.db.session.execute(
                    text("UPDATE run_event SET redacted_summary = 'tampered' WHERE id = :id"),
                    {"id": event_id},
                )
                devcore.db.session.commit()
            devcore.db.session.rollback()

            with self.assertRaises(SQLAlchemyError):
                devcore.db.session.execute(
                    text("DELETE FROM run_event WHERE id = :id"), {"id": event_id}
                )
                devcore.db.session.commit()
            devcore.db.session.rollback()
            self.assertEqual(devcore.RunEvent.query.filter_by(id=event_id).count(), 1)

    def test_concurrent_duplicate_idempotency_is_rejected_by_database(self):
        with devcore.app.app_context():
            if devcore.db.engine.dialect.name != "postgresql":
                self.skipTest("Concurrent idempotency race is exercised on PostgreSQL CI.")
            task = devcore.Task(title="Concurrent run", instruction="Migration test")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id

        barrier = Barrier(2)
        digest = "b" * 64
        timestamp = datetime.now(timezone.utc)

        def insert_run():
            try:
                with devcore.db.engine.begin() as connection:
                    barrier.wait(timeout=10)
                    connection.execute(text("""
                        INSERT INTO development_run
                        (id, task_id, state, idempotency_key_hash, attempt_count,
                         safe_error_code, created_at, updated_at)
                        VALUES (:id, :task_id, 'QUEUED', :digest, 0, '', :created, :updated)
                    """), {
                        "id": str(uuid.uuid4()), "task_id": task_id, "digest": digest,
                        "created": timestamp, "updated": timestamp,
                    })
                return "inserted"
            except IntegrityError:
                return "duplicate_rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: insert_run(), range(2)))
        self.assertCountEqual(outcomes, ["inserted", "duplicate_rejected"])
        with devcore.app.app_context():
            self.assertEqual(
                devcore.DevelopmentRun.query.filter_by(idempotency_key_hash=digest).count(), 1
            )

    def test_run_event_is_append_only_after_upgrade(self):
        result = devcore.app.test_cli_runner().invoke(args=["db", "upgrade"])
        self.assertEqual(result.exit_code, 0, msg=result.output)
        with devcore.app.app_context():
            task = devcore.Task(title="Immutable event", instruction="Migration test")
            devcore.db.session.add(task)
            devcore.db.session.flush()
            run = devcore.DevelopmentRun(
                id=str(uuid.uuid4()), task_id=task.id, state="QUEUED",
                idempotency_key_hash="a" * 64,
            )
            devcore.db.session.add(run)
            devcore.db.session.flush()
            event = devcore.RunEvent(
                run_id=run.id, event_type="STATE_CHANGED", from_state="",
                to_state="QUEUED", actor_type="ADMIN",
                redacted_summary="STATE_CHANGED: NONE -> QUEUED",
            )
            devcore.db.session.add(event)
            devcore.db.session.commit()
            event_id = event.id

            with self.assertRaises(SQLAlchemyError):
                devcore.db.session.execute(
                    text("UPDATE run_event SET redacted_summary = 'tampered' WHERE id = :id"),
                    {"id": event_id},
                )
                devcore.db.session.commit()
            devcore.db.session.rollback()

            with self.assertRaises(SQLAlchemyError):
                devcore.db.session.execute(
                    text("DELETE FROM run_event WHERE id = :id"), {"id": event_id}
                )
                devcore.db.session.commit()
            devcore.db.session.rollback()
            self.assertEqual(devcore.RunEvent.query.filter_by(id=event_id).count(), 1)

    def test_concurrent_duplicate_idempotency_is_rejected_by_database(self):
        with devcore.app.app_context():
            if devcore.db.engine.dialect.name != "postgresql":
                self.skipTest("Concurrent idempotency race is exercised on PostgreSQL CI.")
            task = devcore.Task(title="Concurrent run", instruction="Migration test")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id

        barrier = Barrier(2)
        digest = "b" * 64
        timestamp = datetime.now(timezone.utc)

        def insert_run():
            try:
                with devcore.db.engine.begin() as connection:
                    barrier.wait(timeout=10)
                    connection.execute(text("""
                        INSERT INTO development_run
                        (id, task_id, state, idempotency_key_hash, attempt_count,
                         safe_error_code, created_at, updated_at)
                        VALUES (:id, :task_id, 'QUEUED', :digest, 0, '', :created, :updated)
                    """), {
                        "id": str(uuid.uuid4()), "task_id": task_id, "digest": digest,
                        "created": timestamp, "updated": timestamp,
                    })
                return "inserted"
            except IntegrityError:
                return "duplicate_rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: insert_run(), range(2)))
        self.assertCountEqual(outcomes, ["inserted", "duplicate_rejected"])
        with devcore.app.app_context():
            self.assertEqual(
                devcore.DevelopmentRun.query.filter_by(idempotency_key_hash=digest).count(), 1
            )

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
