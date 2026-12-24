"""Admin API tests for durable orchestration run records."""
import os
import re
import unittest

from werkzeug.security import generate_password_hash

os.environ.setdefault("SECRET_KEY", "test-only-secret")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD_HASH", generate_password_hash("test-password"))
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("AI_ENABLED", "false")

import app as devcore


class OrchestrationApiTests(unittest.TestCase):
    def setUp(self):
        devcore.app.config.update(TESTING=True)
        with devcore.app.app_context():
            devcore.db.drop_all()
            devcore.db.create_all()
            devcore.db.session.add(
                devcore.Task(title="Orchestration API", instruction="Test only")
            )
            devcore.db.session.commit()
            self.task_id = devcore.Task.query.one().id
        self.client = devcore.app.test_client()

    def csrf(self, response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def login(self):
        page = self.client.get("/login")
        response = self.client.post(
            "/login",
            data={
                "username": "admin",
                "password": "test-password",
                "csrf_token": self.csrf(page),
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_run_endpoints_require_admin(self):
        self.assertEqual(self.client.get("/api/runs").status_code, 302)
        self.assertEqual(
            self.client.post(
                f"/api/tasks/{self.task_id}/runs",
                data={"idempotency_key": "key"},
            ).status_code,
            302,
        )

    def test_create_is_idempotent_and_auditable_without_raw_key(self):
        self.login()
        page = self.client.get("/dashboard")
        token = self.csrf(page)
        data = {"idempotency_key": "client-request-001", "csrf_token": token}
        first = self.client.post(f"/api/tasks/{self.task_id}/runs", data=data)
        second = self.client.post(f"/api/tasks/{self.task_id}/runs", data=data)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.get_json()["run_id"], second.get_json()["run_id"])
        self.assertFalse(first.get_json()["duplicate"])
        self.assertTrue(second.get_json()["duplicate"])

        with devcore.app.app_context():
            self.assertEqual(devcore.DevelopmentRun.query.count(), 1)
            self.assertEqual(devcore.RunEvent.query.count(), 1)
            run = devcore.DevelopmentRun.query.one()
            self.assertNotEqual(run.idempotency_key_hash, "client-request-001")
            self.assertEqual(run.state, "QUEUED")
            event = devcore.RunEvent.query.one()
            self.assertNotIn("client-request-001", event.redacted_summary)
            self.assertEqual(event.redacted_summary, "STATE_CHANGED: NONE -> QUEUED")

    def test_create_rejects_missing_idempotency_key_and_csrf(self):
        self.login()
        no_token = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"idempotency_key": "key"},
        )
        self.assertEqual(no_token.status_code, 400)
        page = self.client.get("/dashboard")
        missing_key = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"csrf_token": self.csrf(page)},
        )
        self.assertEqual(missing_key.status_code, 400)

    def test_admin_can_cancel_and_event_is_recorded(self):
        self.login()
        token = self.csrf(self.client.get("/dashboard"))
        created = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"idempotency_key": "cancel-me", "csrf_token": token},
        ).get_json()
        cancelled = self.client.post(
            f"/api/runs/{created['run_id']}/actions",
            data={"action": "cancel", "csrf_token": token},
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.get_json()["state"], "CANCELLED")
        detail = self.client.get(f"/api/runs/{created['run_id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.get_json()["events"]), 2)

    def test_invalid_action_does_not_mutate_state(self):
        self.login()
        token = self.csrf(self.client.get("/dashboard"))
        created = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"idempotency_key": "bad-action", "csrf_token": token},
        ).get_json()
        response = self.client.post(
            f"/api/runs/{created['run_id']}/actions",
            data={"action": "merge", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 409)
        with devcore.app.app_context():
            run = devcore.db.session.get(devcore.DevelopmentRun, created["run_id"])
            self.assertEqual(run.state, "QUEUED")
            self.assertEqual(devcore.RunEvent.query.filter_by(run_id=run.id).count(), 1)

    def test_retry_requires_failed_state_and_enforces_attempt_limit(self):
        self.login()
        token = self.csrf(self.client.get("/dashboard"))
        created = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"idempotency_key": "retry-api", "csrf_token": token},
        ).get_json()
        run_id = created["run_id"]

        with devcore.app.app_context():
            run = devcore.db.session.get(devcore.DevelopmentRun, run_id)
            run.state = "FAILED"
            run.safe_error_code = "PROVIDER_TIMEOUT"
            devcore.db.session.commit()

        retried = self.client.post(
            f"/api/runs/{run_id}/actions",
            data={"action": "retry", "csrf_token": token},
        )
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.get_json()["state"], "QUEUED")
        self.assertEqual(retried.get_json()["attempt_count"], 1)

        with devcore.app.app_context():
            run = devcore.db.session.get(devcore.DevelopmentRun, run_id)
            self.assertEqual(run.state, "QUEUED")
            self.assertEqual(run.attempt_count, 1)
            self.assertEqual(run.safe_error_code, "")
            self.assertEqual(
                devcore.RunEvent.query.filter_by(run_id=run_id).count(), 2
            )

            run.state = "FAILED"
            run.attempt_count = 3
            run.safe_error_code = "PROVIDER_TIMEOUT"
            devcore.db.session.commit()

        blocked = self.client.post(
            f"/api/runs/{run_id}/actions",
            data={"action": "retry", "csrf_token": token},
        )
        self.assertEqual(blocked.status_code, 409)
        with devcore.app.app_context():
            run = devcore.db.session.get(devcore.DevelopmentRun, run_id)
            self.assertEqual(run.state, "FAILED")
            self.assertEqual(run.attempt_count, 3)
            self.assertEqual(
                devcore.RunEvent.query.filter_by(run_id=run_id).count(), 2
            )

    def test_invalid_csrf_cannot_cancel(self):
        self.login()
        token = self.csrf(self.client.get("/dashboard"))
        created = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"idempotency_key": "csrf-check", "csrf_token": token},
        ).get_json()
        response = self.client.post(
            f"/api/runs/{created['run_id']}/actions",
            data={"action": "cancel"},
        )
        self.assertEqual(response.status_code, 400)


    def test_orchestration_console_requires_admin_and_renders_for_admin(self):
        denied = self.client.get("/admin/orchestration")
        self.assertEqual(denied.status_code, 302)
        self.login()
        page = self.client.get("/admin/orchestration")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Điều phối nhiệm vụ".encode(), page.data)

    def test_run_events_are_available_to_console_after_creation(self):
        self.login()
        token = self.csrf(self.client.get("/dashboard"))
        created = self.client.post(
            f"/api/tasks/{self.task_id}/runs",
            data={"idempotency_key": "timeline-test", "csrf_token": token},
        ).get_json()
        page = self.client.get("/admin/orchestration")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"STATE_CHANGED: NONE -&gt; QUEUED", page.data)


if __name__ == "__main__":
    unittest.main()
