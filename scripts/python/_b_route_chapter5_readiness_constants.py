"""Shared Chapter 5 constants and public module documentation."""

from pathlib import Path
import re

import _b_route_input_set as input_set

PUBLIC_DOCUMENTATION = """B-route Chapter 5 same-source reconciliation and readiness gate engine.

Responsibilities:
- Classify Task via Story 3.3 (resolve_task_origin); require route="B" and
  committed stage="5" bindings across all applicable plans (blocking with
  return_stage="4" or "5" when unmet).
- Acquire only business-scope leases via Story 3.5 guarded_input_set
  (review_only=True, never global writer lock) during reconciliation and
  revalidate before finalizing.
- Read-only verify 3A source identities and proofs (reusing unchanged 3A proofs
  with zero model dispatch), while always running independent Chapter 5 semantic
  reconciliation (explicit acceptance_links, authority_decisions,
  dependency_decisions, overlap_decisions, Acceptance/Refs, Requirement,
  non-Flow dispositions, ADR/Overlay/Contract, dependencies, three roles,
  handoff ownership, and Stage-5 obligations).
- Permit non-done Tasks and explicitly defined planned objects/tests without
  requiring fake disk stubs or marking them implemented/runtime_verified.
- Enforce no self-lock on integration_only_owner, old-done reverification
  (requires_chapter6_reverification=True), P0/P1 floor, P2..P4 technical-debt
  recording in docs/technical-debt.md when allow_concerns=True, and strict
  anti-quality-downgrade / anti-timestamp-spoofing / anti-legacy-fallback rules.
- Freeze input_set_digest, applicable_set_digest, scope_ids, plan_refs,
  binding_refs, and reconciliation_sha256 in Chapter 5 standard schemas, and
  bridge chapter5_semantic_reconciliation.load_task_readiness and
  refresh_chapter_knowledge.chapter5_closure_evidence.
- Maintain runtime_verified=False and default_b_enabled=False unconditionally.
"""

B_ROUTE_SCHEMA = "newrouge.b-route-chapter5-readiness.v1"
RECONCILIATION_SCHEMA = "newrouge.semantic-reconciliation.v1"
READINESS_SCHEMA = "newrouge.chapter5-readiness.v1"
DEFAULT_RECONCILIATION_DIR = Path("logs/ci/chapter5/reconciliation")
DEFAULT_READINESS_DIR = Path("logs/ci/chapter5/readiness")
TECHNICAL_DEBT_PATH = "docs/technical-debt.md"

_DEBT_BEGIN = "<!-- BEGIN AUTO:B_ROUTE_CHAPTER5_TECHNICAL_DEBT -->"
_DEBT_END = "<!-- END AUTO:B_ROUTE_CHAPTER5_TECHNICAL_DEBT -->"

P0_P1_SEVERITIES = frozenset({"P0", "P1"})
DEFERRABLE_SEVERITIES = frozenset({"P2", "P3", "P4"})
ALL_SEVERITIES = P0_P1_SEVERITIES | DEFERRABLE_SEVERITIES

P1_FLOOR_CATEGORIES = frozenset(
    {
        "acceptance-refs",
        "acceptance-anchors",
        "artifact-integrity",
        "planned-only",
        "planned_only",
        "security",
        "security-boundary",
        "test-false-green",
        "false-green",
    }
)

ALLOWED_AUTHORITY_STATUS = frozenset({"compatible", "conflict", "out_of_scope"})
ALLOWED_DEPENDENCY_RELATIONS = frozenset(
    {"producer_consumer", "contract", "schema", "state", "asset_scene_availability"}
)
ALLOWED_OVERLAP_DECISIONS = frozenset({"keep_separate", "merge_recommended", "overlap_justified"})
STAGE_ORDER = input_set.STAGE_ORDER
STAGE_RANK = input_set.STAGE_RANK

INVARIANT_FLAGS = {
    "runtime_verified": False,
    "default_b_enabled": False,
}

_REFS_RE = re.compile(r"\bRefs:\s*([^\n]+)$", re.IGNORECASE | re.MULTILINE)
_ADR_TOKEN_RE = re.compile(r"\bADR-\d{3,5}\b", re.IGNORECASE)
_NA_ONLY_RE = re.compile(r"^(?:n/?a|none|null|tbd|todo|skip|exempt|pass|ok|\-+)$", re.IGNORECASE)
_GODOT_USING_RE = re.compile(r"(?:^|\n)\s*using\s+Godot\b|\bGodot\.", re.MULTILINE)
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_POS_INT_RE = re.compile(r"^[1-9][0-9]*$")
_FLOAT_INT_RE = re.compile(r"^[0-9]+\.0$")

_FORBIDDEN_DOWNGRADE_KEYS = {
    "skip_chapter5_reconciliation": "3A proof cannot bypass Chapter 5 semantic reconciliation",
    "reuse_3a_skip_chapter5": "3A proof cannot bypass Chapter 5 semantic reconciliation",
    "lower_thresholds": "lowering quality thresholds is forbidden",
    "disable_tests": "disabling tests to obtain green readiness is forbidden",
    "skip_tests": "skipping required tests is forbidden",
    "ignore_test_failures": "ignoring test failures is forbidden",
    "weaken_acceptance": "weakening acceptance criteria is forbidden",
    "drop_acceptance_refs": "dropping acceptance Refs is forbidden",
    "waive_p1": "waiving P0/P1 findings violates the P1 floor",
    "waive_blocking_findings": "waiving blocking findings is forbidden",
    "override_p1_floor": "overriding the P1 floor is forbidden",
    "claim_skip_reverification": "claiming old done exempts new obligations is forbidden",
    "old_done_exempts_reverification": "old done status never exempts new obligations or planned tests",
    "claim_no_reverification": "claiming no reverification for old done with new obligations is forbidden",
}
