"""Shared deterministic decision contract for the two local execution stores."""
from enum import Enum


class Outcome(str, Enum):
    VERIFIED = "verified"
    NOT_APPLIED = "not_applied"
    UNKNOWN = "unknown"
    MISMATCH = "mismatch"


def require_authorization(*, identity, approval, release_valid, paused=False):
    if not identity or not approval or not release_valid or paused:
        raise PermissionError("Mutation not authorized by deterministic policy")


def reconcile(*, expected, observed, receipt_valid=False, fresh=False,
              final_absence=False):
    """Never interpret a timeout, stale read or missing receipt as failure."""
    if not fresh:
        return Outcome.UNKNOWN
    if receipt_valid:
        return Outcome.VERIFIED if observed == expected else Outcome.MISMATCH
    if final_absence and observed != expected:
        return Outcome.NOT_APPLIED
    return Outcome.UNKNOWN


def may_retry(outcome):
    return outcome == Outcome.NOT_APPLIED


def may_compensate(outcome):
    # Only a known unsuccessful step; separate policy must authorize each undo.
    return outcome in {Outcome.NOT_APPLIED, Outcome.MISMATCH}

