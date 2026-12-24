"""Focused tests for Phase 11's pure orchestration policy."""
import unittest

from services.orchestration import (
    Actor, MAX_ATTEMPTS, RunPolicyError, RunState,
    idempotency_key_hash, next_attempt, safe_event_summary,
    transition, validate_attempt_count, validate_error_code,
)


class OrchestrationPolicyTests(unittest.TestCase):
    def test_happy_path_requires_review_before_draft(self):
        path = [
            (RunState.QUEUED, RunState.PLANNING, Actor.SYSTEM),
            (RunState.PLANNING, RunState.PLAN_REVIEW, Actor.SYSTEM),
            (RunState.PLAN_REVIEW, RunState.READY_FOR_PROPOSAL, Actor.SYSTEM),
            (RunState.READY_FOR_PROPOSAL, RunState.PATCH_PROPOSED, Actor.SYSTEM),
            (RunState.PATCH_PROPOSED, RunState.PATCH_REVIEW, Actor.SYSTEM),
            (RunState.PATCH_REVIEW, RunState.DRAFT_PR_CREATED, Actor.SYSTEM),
            (RunState.DRAFT_PR_CREATED, RunState.COMPLETED, Actor.SYSTEM),
        ]
        for old, new, actor in path:
            self.assertEqual(transition(old, new, actor).current, new)

    def test_invalid_transition_is_rejected(self):
        with self.assertRaises(RunPolicyError):
            transition(RunState.QUEUED, RunState.COMPLETED, Actor.SYSTEM)

    def test_rejected_cancelled_and_completed_are_terminal(self):
        for state in (RunState.REJECTED, RunState.CANCELLED, RunState.COMPLETED):
            with self.assertRaises(RunPolicyError):
                transition(state, RunState.QUEUED, Actor.ADMIN)

    def test_cancel_requires_admin(self):
        with self.assertRaises(RunPolicyError):
            transition(RunState.PLANNING, RunState.CANCELLED, Actor.SYSTEM)
        self.assertEqual(
            transition(RunState.PLANNING, RunState.CANCELLED, Actor.ADMIN).current,
            RunState.CANCELLED,
        )

    def test_retry_requires_admin_and_is_bounded(self):
        with self.assertRaises(RunPolicyError):
            next_attempt(0, Actor.SYSTEM)
        self.assertEqual(next_attempt(0, Actor.ADMIN), 1)
        count = MAX_ATTEMPTS
        with self.assertRaises(RunPolicyError):
            next_attempt(count, Actor.ADMIN)

    def test_attempt_count_rejects_invalid_values(self):
        for value in (-1, MAX_ATTEMPTS + 1, True, "2"):
            with self.assertRaises(RunPolicyError):
                validate_attempt_count(value)

    def test_admin_gate_cannot_be_bypassed(self):
        with self.assertRaises(RunPolicyError):
            transition(RunState.NEEDS_ADMIN, RunState.PLANNING, Actor.SYSTEM)
        self.assertEqual(
            transition(RunState.NEEDS_ADMIN, RunState.PLANNING, Actor.ADMIN).current,
            RunState.PLANNING,
        )

    def test_idempotency_key_is_hashed_and_bounded(self):
        digest = idempotency_key_hash("request-123")
        self.assertEqual(len(digest), 64)
        self.assertNotEqual(digest, "request-123")
        self.assertEqual(digest, idempotency_key_hash("request-123"))
        with self.assertRaises(RunPolicyError):
            idempotency_key_hash("")

    def test_error_code_allowlist_rejects_raw_error_text(self):
        self.assertEqual(validate_error_code("PROVIDER_TIMEOUT"), "PROVIDER_TIMEOUT")
        with self.assertRaises(RunPolicyError):
            validate_error_code("secret=do-not-log")

    def test_event_summary_contains_only_enum_metadata(self):
        summary = safe_event_summary("STATE_CHANGED", "QUEUED", "PLANNING")
        self.assertEqual(summary, "STATE_CHANGED: QUEUED -> PLANNING")
        with self.assertRaises(RunPolicyError):
            safe_event_summary("STATE_CHANGED", "QUEUED", "password=abc")


if __name__ == "__main__":
    unittest.main()
