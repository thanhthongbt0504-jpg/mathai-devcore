"""Regression tests for the Phase 02 Flask admin surface.

All tests use an in-memory SQLite database and keep AI calls disabled.
"""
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

    def test_health_endpoint_checks_database(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["database"], "connected")


if __name__ == "__main__":
    unittest.main()
