"""Phase 11 orchestration policy: deterministic state transitions and bounded retries.

This module is deliberately side-effect free. It never invokes providers, GitHub,
subprocesses, shell commands, or application code.
"""
from dataclasses import dataclass
from enum import Enum
import hashlib
import re


class RunState(str, Enum):
    QUEUED = "QUEUED"
    PLANNING = "PLANNING"
    PLAN_REVIEW = "PLAN_REVIEW"
    READY_FOR_PROPOSAL = "READY_FOR_PROPOSAL"
    PATCH_PROPOSED = "PATCH_PROPOSED"
    PATCH_REVIEW = "PATCH_REVIEW"
    DRAFT_PR_CREATED = "DRAFT_PR_CREATED"
    NEEDS_ADMIN = "NEEDS_ADMIN"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class Actor(str, Enum):
    SYSTEM = "SYSTEM"
    ADMIN = "ADMIN"


class RunPolicyError(ValueError):
    """Raised when a requested lifecycle operation violates policy."""


MAX_ATTEMPTS = 3
SAFE_ERROR_CODES = frozenset({
    "PROVIDER_TIMEOUT",
    "PROVIDER_UNAVAILABLE",
    "PROVIDER_REJECTED",
    "INVALID_OUTPUT",
    "GITHUB_UNAVAILABLE",
    "GITHUB_REJECTED",
    "INTERNAL_ERROR",
    "CANCELLED_BY_ADMIN",
    "ADMIN_APPROVAL_REQUIRED",
})

TRANSITIONS = {
    RunState.QUEUED: {RunState.PLANNING, RunState.CANCELLED},
    RunState.PLANNING: {RunState.PLAN_REVIEW, RunState.NEEDS_ADMIN, RunState.FAILED, RunState.CANCELLED},
    RunState.PLAN_REVIEW: {RunState.READY_FOR_PROPOSAL, RunState.REJECTED, RunState.NEEDS_ADMIN, RunState.FAILED, RunState.CANCELLED},
    RunState.READY_FOR_PROPOSAL: {RunState.PATCH_PROPOSED, RunState.NEEDS_ADMIN, RunState.FAILED, RunState.CANCELLED},
    RunState.PATCH_PROPOSED: {RunState.PATCH_REVIEW, RunState.FAILED, RunState.CANCELLED},
    RunState.PATCH_REVIEW: {RunState.DRAFT_PR_CREATED, RunState.REJECTED, RunState.NEEDS_ADMIN, RunState.FAILED, RunState.CANCELLED},
    RunState.DRAFT_PR_CREATED: {RunState.COMPLETED},
    RunState.NEEDS_ADMIN: {RunState.PLANNING, RunState.PLAN_REVIEW, RunState.READY_FOR_PROPOSAL, RunState.PATCH_REVIEW, RunState.CANCELLED},
    RunState.FAILED: {RunState.QUEUED},
    RunState.REJECTED: set(),
    RunState.CANCELLED: set(),
    RunState.COMPLETED: set(),
}

@dataclass(frozen=True)
class Transition:
    previous: RunState
    current: RunState
    actor: Actor


def transition(current, requested, actor):
    """Validate a transition; retries and admin-gated paths require Admin."""
    try:
        current = RunState(current)
        requested = RunState(requested)
        actor = Actor(actor)
    except ValueError as exc:
        raise RunPolicyError("Unknown state or actor.") from exc

    if requested not in TRANSITIONS[current]:
        raise RunPolicyError("Transition is not allowed.")
    if current == RunState.FAILED and requested == RunState.QUEUED and actor != Actor.ADMIN:
        raise RunPolicyError("Retry requires Admin authorization.")
    if current == RunState.NEEDS_ADMIN and actor != Actor.ADMIN:
        raise RunPolicyError("This transition requires Admin authorization.")
    if requested == RunState.CANCELLED and actor != Actor.ADMIN:
        raise RunPolicyError("Cancellation requires Admin authorization.")
    if requested == RunState.DRAFT_PR_CREATED and actor != Actor.SYSTEM:
        raise RunPolicyError("Draft PR creation is performed only by the approved adapter.")
    return Transition(current, requested, actor)


def validate_attempt_count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > MAX_ATTEMPTS:
        raise RunPolicyError("Attempt count is outside the allowed range.")
    return value


def next_attempt(value, actor):
    value = validate_attempt_count(value)
    if Actor(actor) != Actor.ADMIN:
        raise RunPolicyError("Retry requires Admin authorization.")
    if value >= MAX_ATTEMPTS:
        raise RunPolicyError("Retry limit reached.")
    return value + 1


def validate_error_code(value):
    if value not in SAFE_ERROR_CODES:
        raise RunPolicyError("Error code is not in the safe allowlist.")
    return value


def idempotency_key_hash(value):
    """Return a one-way digest; callers must never persist the raw key."""
    if not isinstance(value, str) or not value or len(value) > 256:
        raise RunPolicyError("Idempotency key must contain 1–256 characters.")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def safe_event_summary(event_type, previous, current):
    """Build a bounded summary from enums only; never accept prompt/error text."""
    allowed_events = {"STATE_CHANGED", "RETRY_REQUESTED", "CANCEL_REQUESTED"}
    if event_type not in allowed_events:
        raise RunPolicyError("Event type is not allowed.")
    try:
        old_state = RunState(previous).value if previous is not None else "NONE"
        new_state = RunState(current).value
    except ValueError as exc:
        raise RunPolicyError("Unknown state.") from exc
    summary = f"{event_type}: {old_state} -> {new_state}"
    if not re.fullmatch(r"[A-Z_]+: [A-Z_]+ -> [A-Z_]+", summary):
        raise RunPolicyError("Could not produce a safe event summary.")
    return summary
