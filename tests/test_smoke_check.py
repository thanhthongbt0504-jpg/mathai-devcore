import unittest

from scripts.smoke_check import validate_release_payloads


class ReleaseSmokeCheckTests(unittest.TestCase):
    def setUp(self):
        self.health = {
            "status": "ok",
            "database": "connected",
            "service": "mathai-devcore-phase10",
        }
        self.version = {
            "service": "MATHAI DEVCORE",
            "version": "1.0.0-rc.1",
            "release_channel": "candidate",
            "phase": "10-release-readiness",
            "approval_mode": "manual",
            "automatic_code_execution": False,
            "automatic_merge": False,
            "automatic_deployment": False,
        }

    def test_accepts_consistent_release_candidate(self):
        validate_release_payloads(self.health, self.version)

    def test_rejects_stale_health_phase_marker(self):
        health = dict(self.health, service="mathai-devcore-phase08")
        with self.assertRaisesRegex(RuntimeError, "health service marker"):
            validate_release_payloads(health, self.version)

    def test_rejects_unapproved_automatic_deployment(self):
        version = dict(self.version, automatic_deployment=True)
        with self.assertRaisesRegex(RuntimeError, "approval policy"):
            validate_release_payloads(self.health, version)


if __name__ == "__main__":
    unittest.main()
