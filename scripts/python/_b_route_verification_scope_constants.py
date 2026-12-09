"""Verification scope constants."""

from __future__ import annotations

import _b_route_impact_closure as closure
import re



SCHEMA = "newrouge.b-route-verification-scope.v1"
REVALIDATION_SCHEMA = "newrouge.b-route-verification-scope-revalidation.v1"
VALIDATION_SCHEMA = "newrouge.b-route-verification-scope-validation.v1"
DELTA_SCHEMA = "newrouge.b-route-verification-scope-delta.v1"
PLAN_SCHEMA = "newrouge.b-route-plan.v1"
BINDING_SCHEMA = "newrouge.b-route-binding.v1"
MANIFEST_DIR = closure.MANIFEST_DIR
CATALOG_PATH = closure.CATALOG_PATH

TIERS = ("existing_required", "current_new", "out_of_scope_future")
TIER_RANK = {tier: index for index, tier in enumerate(TIERS)}
CURRENT_TIERS = frozenset({"existing_required", "current_new"})
OPEN_STATUSES = frozenset({"pending", "blocked"})
FORBIDDEN_REASON_TOKENS = frozenset({"broken", "skip", "skipped", "na", "todo", "green", "flaky", "flake",
                                     "timeout", "crash", "fail", "failed", "failure"})
FORBIDDEN_REASON_STEMS = ("fail", "crash", "flak", "timeout", "timedout", "skipped", "workaround", "unlaunchable",
                          "cannotlaunch", "cannotstart", "cannotrun", "cantlaunch", "cantstart", "wontstart",
                          "wontlaunch", "missingtest", "unimplementedtest", "testmissing", "notestexists")
FORBIDDEN_REASON_PHRASES = ("n_a", "no_test", "can_t_launch", "can_t_start", "won_t_start", "not_launch")
MIN_DELTA_REASON_CHARS = 12
GD_LOAD_RE = re.compile(r'\b(?:preload|load)\(\s*"res://([^"]+)"\s*\)')
DELTA_ACTIONS = frozenset({"reclassify", "retire", "remove", "shrink"})
WEAKENING_ACTIONS = frozenset({"retire", "remove", "shrink"})
DELTA_TARGET_TIERS = frozenset(TIERS) | {"planned"}
FUTURE_FOLLOW_UP = ("update_stage4_or_stage5_binding_when_in_scope", "implement_and_verify_before_flow_closure")
SCRIPT_SUFFIXES = (".py", ".ps1")
TRIVIAL_RATIONALES = frozenset({"", "n/a", "na", "none", "tbd", "todo", "-", "null", "r"})
MIN_RATIONALE_LENGTH = 8
EVIDENCE_LEVELS = {"dotnet": ("domain-integration",), "gdunit": ("scene-method", "engine-input")}
DEFAULT_LEVEL = {"dotnet": "domain-integration", "gdunit": "scene-method"}
DEFINITION_FIELDS = {"rule": "rules", "state": "states", "command": "commands"}
REF_KEYS = frozenset({"path", "schema_version", "entity_id", "revision", "digest", "verification_mode", "codec_version"})
VOLATILE_FIELDS = frozenset({"ok", "status", "operation", "reason_code", "diagnostics", "report_path", "metrics",
                             "scope_id", "generated_at"})
INVALID_ARGUMENT_CODES = closure.INVALID_ARGUMENT_CODES | {"invalid_enum"}

INVARIANT_FLAGS = {
    "scope_authorizes_verification_only": True,
    "task_completed": False,
    "flow_completed": False,
    "milestone_completed": False,
    "runtime_verified": False,
    "task_status_mutated": False,
    "publish_pointer_mutated": False,
    "default_b_enabled": False,
}
