"""Obligation, task, and conclusion invalidation facts for scope revalidation."""

from dataclasses import dataclass


@dataclass
class VerificationScopeDrift:
    same: bool
    invalidated: list[str]
    invalid_flows: list[str]
    new_ids: list[str]
    task_drift: list[int]
    delta_ref_drift: bool
    unattributed: bool
    invalid_tests: set[str]
    invalid_reqs: set[str]
