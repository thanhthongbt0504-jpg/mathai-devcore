"""Regression tests for the Phase 02 Flask admin surface.

All tests use an in-memory SQLite database and keep AI calls disabled.
"""
import hashlib
import hmac
import os
import re
import unittest

from werkzeug.security import generate_password_hash

os.environ["SECRET_KEY"] = "test-only-secret"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD_HASH"] = generate_password_hash("test-password")
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["COOKIE_SECURE"] = "false"
os.environ["AI_ENABLED"] = "false"

import app as devcore


class AdminAppTests(unittest.TestCase):
    def setUp(self):
        devcore.app.config.update(TESTING=True)
        with devcore.app.app_context():
            devcore.db.drop_all()
            devcore.db.create_all()
        self.client = devcore.app.test_client()

    def csrf_from(self, response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match, "Expected a CSRF token in the rendered form")
        return match.group(1).decode()

    def login(self):
        page = self.client.get("/login")
        token = self.csrf_from(page)
        response = self.client.post(
            "/login",
            data={"username": "admin", "password": "test-password", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"].split("?")[0], "/dashboard")

    def test_database_url_fails_closed_outside_development(self):
        original_database_url = os.environ.get("DATABASE_URL")
        original_app_env = os.environ.get("APP_ENV")
        try:
            os.environ.pop("DATABASE_URL", None)
            os.environ["APP_ENV"] = "production"
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL is required"):
                devcore.resolve_database_url()

            os.environ["APP_ENV"] = "development"
            self.assertEqual(
                devcore.resolve_database_url(), "sqlite:///devcore_local.db"
            )
        finally:
            if original_database_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = original_database_url
            if original_app_env is None:
                os.environ.pop("APP_ENV", None)
            else:
                os.environ["APP_ENV"] = original_app_env

    def test_dashboard_requires_admin(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_rejects_missing_csrf(self):
        response = self.client.post(
            "/login", data={"username": "admin", "password": "test-password"}
        )
        self.assertEqual(response.status_code, 400)

    def test_admin_can_create_task_with_csrf(self):
        self.login()
        page = self.client.get("/tasks/new")
        token = self.csrf_from(page)
        response = self.client.post(
            "/tasks/new",
            data={
                "title": "Regression test task",
                "instruction": "Verify the admin task form.",
                "csrf_token": token,
            },
        )
        self.assertEqual(response.status_code, 302)
        with devcore.app.app_context():
            task = devcore.Task.query.filter_by(title="Regression test task").one()
            self.assertEqual(task.status, "queued")

    def test_dashboard_search_and_status_filter(self):
        self.login()
        with devcore.app.app_context():
            devcore.db.session.add_all([
                devcore.Task(title="Algebra task", instruction="Solve equations", status="queued"),
                devcore.Task(title="Geometry task", instruction="Find triangle area", status="completed"),
            ])
            devcore.db.session.commit()

        search = self.client.get("/dashboard?q=Algebra")
        self.assertEqual(search.status_code, 200)
        self.assertIn(b"Algebra task", search.data)
        self.assertNotIn(b"Geometry task", search.data)

        filtered = self.client.get("/dashboard?status=completed")
        self.assertEqual(filtered.status_code, 200)
        self.assertIn(b"Geometry task", filtered.data)
        self.assertNotIn(b"Algebra task", filtered.data)

    def test_dashboard_paginates_tasks(self):
        self.login()
        with devcore.app.app_context():
            devcore.db.session.add_all([
                devcore.Task(title=f"Task {i:02d}", instruction="Pagination test")
                for i in range(25)
            ])
            devcore.db.session.commit()

        first = self.client.get("/dashboard")
        second = self.client.get("/dashboard?page=2")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertIn(b"Trang 1 / 2", first.data)
        self.assertIn(b"Trang 2 / 2", second.data)
        self.assertIn(b"Task 00", second.data)

    def test_ai_actions_stay_disabled_without_api_calls(self):
        self.login()
        with devcore.app.app_context():
            task = devcore.Task(title="No AI", instruction="Do not call external APIs.")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id

        analyze = self.client.post(f"/tasks/{task_id}/analyze")
        build_pr = self.client.post(f"/tasks/{task_id}/build-pr")
        self.assertEqual(analyze.status_code, 302)
        self.assertEqual(build_pr.status_code, 302)
        with devcore.app.app_context():
            self.assertEqual(devcore.AIReviewRun.query.count(), 0)
            self.assertEqual(devcore.CodeProposal.query.count(), 0)

    def test_logout_rejects_missing_csrf(self):
        self.login()
        response = self.client.post("/logout")
        self.assertEqual(response.status_code, 400)

    def test_security_headers_are_present(self):
        response = self.client.get("/login")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("camera=()", response.headers.get("Permissions-Policy", ""))

    def test_authenticated_pages_are_not_cached(self):
        self.login()
        response = self.client.get("/dashboard")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_failed_login_is_audited_without_username(self):
        page = self.client.get("/login")
        token = self.csrf_from(page)
        response = self.client.post(
            "/login",
            data={"username": "unknown-user", "password": "wrong-password", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 200)
        with devcore.app.app_context():
            event = devcore.AuditLog.query.filter_by(event="admin_login_failed").one()
            self.assertEqual(event.detail, "Login attempt rejected")
            self.assertNotIn("unknown-user", event.detail)

    def test_task_status_transition_requires_admin(self):
        with devcore.app.app_context():
            task = devcore.Task(title="Status access", instruction="Test auth")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id
        response = self.client.post(f"/tasks/{task_id}/status", data={"status": "running"})
        self.assertEqual(response.status_code, 302)
        with devcore.app.app_context():
            self.assertEqual(devcore.db.session.get(devcore.Task, task_id).status, "queued")

    def test_admin_can_follow_valid_task_status_transitions(self):
        self.login()
        with devcore.app.app_context():
            task = devcore.Task(title="Status flow", instruction="Test transitions")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id

        for new_status in ("running", "completed"):
            page = self.client.get(f"/tasks/{task_id}")
            token = self.csrf_from(page)
            response = self.client.post(
                f"/tasks/{task_id}/status",
                data={"status": new_status, "csrf_token": token},
            )
            self.assertEqual(response.status_code, 302)

        with devcore.app.app_context():
            task = devcore.db.session.get(devcore.Task, task_id)
            self.assertEqual(task.status, "completed")
            self.assertEqual(
                devcore.AuditLog.query.filter_by(event="task_status_changed").count(), 2
            )

    def test_invalid_or_terminal_task_transition_is_rejected(self):
        self.login()
        with devcore.app.app_context():
            task = devcore.Task(title="Terminal task", instruction="Test invalid transition", status="completed")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id
        page = self.client.get(f"/tasks/{task_id}")
        token = self.csrf_from(page)
        response = self.client.post(
            f"/tasks/{task_id}/status",
            data={"status": "queued", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        with devcore.app.app_context():
            self.assertEqual(devcore.db.session.get(devcore.Task, task_id).status, "completed")
            self.assertEqual(devcore.AuditLog.query.filter_by(event="task_status_changed").count(), 0)

    def test_task_status_transition_rejects_missing_csrf(self):
        self.login()
        with devcore.app.app_context():
            task = devcore.Task(title="CSRF workflow", instruction="Must not change")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id
        response = self.client.post(f"/tasks/{task_id}/status", data={"status": "running"})
        self.assertEqual(response.status_code, 400)
        with devcore.app.app_context():
            self.assertEqual(devcore.db.session.get(devcore.Task, task_id).status, "queued")

    def test_failed_task_can_only_be_manually_requeued(self):
        self.login()
        with devcore.app.app_context():
            task = devcore.Task(title="Manual retry", instruction="No automatic execution", status="failed")
            devcore.db.session.add(task)
            devcore.db.session.commit()
            task_id = task.id
        page = self.client.get(f"/tasks/{task_id}")
        token = self.csrf_from(page)
        response = self.client.post(
            f"/tasks/{task_id}/status",
            data={"status": "queued", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        with devcore.app.app_context():
            self.assertEqual(devcore.db.session.get(devcore.Task, task_id).status, "queued")

    def test_api_status_requires_admin_and_reports_counts(self):
        denied = self.client.get("/api/status")
        self.assertEqual(denied.status_code, 302)
        self.login()
        with devcore.app.app_context():
            devcore.db.session.add_all([
                devcore.Task(title="Status queued", instruction="x", status="queued"),
                devcore.Task(title="Status done", instruction="y", status="completed"),
            ])
            devcore.db.session.commit()
        response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["tasks_total"], 2)
        self.assertEqual(response.get_json()["tasks_queued"], 1)
        self.assertEqual(response.get_json()["deployment_approval"], "manual")
        self.assertEqual(response.get_json()["phase"], "10-release-readiness")

    def test_task_form_rejects_oversized_fields(self):
        self.login()
        page = self.client.get("/tasks/new")
        token = self.csrf_from(page)
        response = self.client.post(
            "/tasks/new",
            data={"title": "Too long", "instruction": "x" * 10001, "csrf_token": token},
        )
        self.assertEqual(response.status_code, 200)
        with devcore.app.app_context():
            self.assertEqual(devcore.Task.query.count(), 0)

    def test_github_webhook_rejects_invalid_signature(self):
        os.environ["GITHUB_WEBHOOK_SECRET"] = "test-webhook-secret"
        response = self.client.post(
            "/webhooks/github",
            data='{"action":"opened"}',
            content_type="application/json",
            headers={"X-GitHub-Delivery": "delivery-invalid", "X-GitHub-Event": "pull_request", "X-Hub-Signature-256": "sha256=invalid"},
        )
        self.assertEqual(response.status_code, 403)
        with devcore.app.app_context():
            self.assertEqual(devcore.WebhookEvent.query.count(), 0)
        os.environ.pop("GITHUB_WEBHOOK_SECRET", None)

    def test_github_webhook_verifies_signature_and_deduplicates(self):
        os.environ["GITHUB_WEBHOOK_SECRET"] = "test-webhook-secret"
        payload = b'{"action":"opened","number":7}'
        signature = "sha256=" + hmac.new(
            b"test-webhook-secret", payload, hashlib.sha256
        ).hexdigest()
        headers = {
            "X-GitHub-Delivery": "delivery-unique-001",
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": signature,
        }
        first = self.client.post(
            "/webhooks/github", data=payload, content_type="application/json", headers=headers
        )
        second = self.client.post(
            "/webhooks/github", data=payload, content_type="application/json", headers=headers
        )
        self.assertEqual(first.status_code, 202)
        self.assertFalse(first.get_json()["duplicate"])
        self.assertEqual(second.status_code, 202)
        self.assertTrue(second.get_json()["duplicate"])
        with devcore.app.app_context():
            event = devcore.WebhookEvent.query.filter_by(delivery_id="delivery-unique-001").one()
            self.assertEqual(event.event_name, "pull_request")
            self.assertEqual(event.action, "opened")
            self.assertEqual(event.payload_sha256, hashlib.sha256(payload).hexdigest())
            self.assertEqual(devcore.WebhookEvent.query.count(), 1)
            self.assertNotIn("test-webhook-secret", event.payload_sha256)
        os.environ.pop("GITHUB_WEBHOOK_SECRET", None)

    def test_github_webhook_returns_not_configured_without_secret(self):
        os.environ.pop("GITHUB_WEBHOOK_SECRET", None)
        response = self.client.post(
            "/webhooks/github", data="{}", content_type="application/json"
        )
        self.assertEqual(response.status_code, 503)

    def test_task_csv_export_requires_admin(self):
        response = self.client.get("/admin/export/tasks.csv")
        self.assertEqual(response.status_code, 302)

    def test_admin_task_csv_export_is_no_store_and_formula_safe(self):
        self.login()
        with devcore.app.app_context():
            devcore.db.session.add(
                devcore.Task(
                    title="=HYPERLINK(\\\"https://example.invalid\\\")",
                    instruction="  =SUM(1,1)",
                    status="queued",
                )
            )
            devcore.db.session.commit()
        response = self.client.get("/admin/export/tasks.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.headers.get("Content-Type", ""))
        self.assertIn("attachment;", response.headers.get("Content-Disposition", ""))
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        body = response.get_data(as_text=True)
        self.assertIn("'=HYPERLINK", body)
        self.assertIn("'  =SUM(1,1)", body)
        self.assertIn("'  =SUM(1,1)", body)
        self.assertNotIn("SECRET_KEY", body)
        with devcore.app.app_context():
            self.assertEqual(devcore.AuditLog.query.filter_by(event="tasks_exported").count(), 1)

    def test_diagnostics_requires_admin(self):
        response = self.client.get("/api/diagnostics")
        self.assertEqual(response.status_code, 302)

    def test_diagnostics_reports_readiness_without_secret_values(self):
        self.login()
        os.environ["GITHUB_TOKEN"] = "test-secret-value"
        response = self.client.get("/api/diagnostics")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["phase"], "10-release-readiness")
        self.assertEqual(data["database"], "connected")
        self.assertFalse(data["secrets_exposed"])
        self.assertTrue(data["configuration"]["github_token"])
        self.assertNotIn("test-secret-value", response.get_data(as_text=True))
        os.environ.pop("GITHUB_TOKEN", None)

    def test_public_version_endpoint_exposes_only_release_metadata(self):
        response = self.client.get("/api/version")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["version"], "1.0.0-rc.1")
        self.assertEqual(data["release_channel"], "candidate")
        self.assertEqual(data["phase"], "10-release-readiness")
        self.assertEqual(data["service"], "MATHAI DEVCORE")
        self.assertEqual(data["approval_mode"], "manual")
        self.assertFalse(data["automatic_code_execution"])
        self.assertFalse(data["automatic_merge"])
        self.assertFalse(data["automatic_deployment"])
        self.assertNotIn("SECRET_KEY", response.get_data(as_text=True))

    def test_health_endpoint_checks_database(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["database"], "connected")
        self.assertEqual(response.get_json()["service"], "mathai-devcore-phase10")


if __name__ == "__main__":
    unittest.main()
