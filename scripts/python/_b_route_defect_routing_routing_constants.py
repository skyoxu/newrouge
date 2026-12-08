"""Defect routing constants."""

from __future__ import annotations

import _b_route_input_set as input_set
import re

SCHEMA = "newrouge.b-route-defect-routing.v1"
DEFECT_REPORT_SCHEMA = "newrouge.b-route-defect-handoff.v1"
DEFECT_INPUT_SCHEMA = "newrouge.b-route-defect-input.v1"
DELTA_INTENTS_SCHEMA = "newrouge.b-route-repair-delta-intents.v1"

INVARIANT_FLAGS = {
    "runtime_verified": False,
    "default_b_enabled": False,
}

STAGE_RANK = input_set.STAGE_RANK
VALID_FIX_THROUGH = ("P1", "P2", "P3")
SEVERITY_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}

_NA_LABEL_RE = re.compile(
    r"(?i)(?:mvg_applicable\s*=\s*false|flow_applicable\s*=\s*false|"
    r"\bmvg\s*:\s*n/?a\b|\bflow\s*:\s*n/?a\b|\bacceptance\s*:\s*n/?a\b|"
    r"\bverification\s*:\s*n/?a\b|\bexempt\s*:\s*n/?a\b)"
)

_REFS_TOKEN_RE = re.compile(r"Refs:\s*([^\r\n]+)", re.IGNORECASE)

_TEST_SKIP_PATTERNS = (
    re.compile(r"\[[^\]]*\b(?:Fact|Theory|SkippableFact|SkippableTheory)\b[^\]]*\bSkip\s*=", re.IGNORECASE),
    re.compile(r"\[\s*Ignore\b", re.IGNORECASE),
    re.compile(r"\bAssert\.Skip\s*\(", re.IGNORECASE),
    re.compile(r"^\s*#if\s+(?:false|0)\b", re.IGNORECASE | re.MULTILINE),
    re.compile(r"@\s*(?:unittest\.skip|pytest\.mark\.skip)\b", re.IGNORECASE),
    re.compile(r"\bskip_test\s*(?:=\s*True|\()", re.IGNORECASE),
)

_CS_TEST_ATTR_RE = re.compile(
    r"\[[^\]]*\b(?:Fact|Theory|SkippableFact|SkippableTheory|Test|TestMethod)\b",
    re.IGNORECASE,
)
_CS_TEST_FRAMEWORK_RE = re.compile(
    r"\busing\s+(?:Xunit|NUnit|Microsoft\.VisualStudio\.TestTools)\b",
    re.IGNORECASE,
)
_CS_TEST_METHOD_RE = re.compile(
    r"\bpublic\s+(?:async\s+)?(?:void|Task(?:<[^>]+>)?)\s+\w+\s*\(",
    re.IGNORECASE,
)
_GD_TEST_FUNC_RE = re.compile(r"^\s*func\s+test_", re.MULTILINE)

_REPAIR_STOPWORDS = frozenset(
    {
        "fix",
        "bug",
        "repair",
        "patch",
        "hotfix",
        "rework",
        "issue",
        "defect",
        "regression",
        "error",
        "failure",
        "broken",
        "in",
        "for",
        "the",
        "of",
        "on",
        "to",
        "a",
        "an",
        "and",
        "or",
        "with",
        "task",
        "flow",
    }
)

_REPAIR_HINT_WORDS = frozenset(
    {"fix", "bug", "repair", "patch", "hotfix", "rework", "issue", "defect", "regression"}
)

_GAP_CATEGORY_STAGE: dict[str, str] = {
    "source_gap": "3A",
    "source_change": "3A",
    "source_ledger": "3A",
    "prd_gdd_change": "3A",
    "gameplay_definition": "3B",
    "flow_definition": "3B",
    "command_definition": "3B",
    "state_ownership": "3B",
    "non_flow_applicability": "3B",
    "plan_definition": "3B",
    "task_mapping": "3C",
    "task_split": "3C",
    "task_merge": "3C",
    "new_responsibility": "3C",
    "task_definition": "3C",
    "contract": "4",
    "production_contract": "4",
    "adr": "4",
    "overlay": "4",
    "handoff_binding": "4",
    "binding_design": "4",
    "adapter_binding": "4",
    "implementation_binding": "4",
    "scene_binding": "4",
    "verification_obligation": "5",
    "mvg_manifest": "5",
    "other_verification_refs": "5",
    "chapter5_reconciliation": "5",
    "acceptance_obligation": "5",
}

_PURE_IMPL_PREFIXES = (
    "game.core/",
    "game.core.tests/",
    "game.godot/",
    "tests.godot/",
    "scripts/",
)

_OWNING_STAGE_COMMANDS: dict[str, str] = {
    "3A": "py -3 -B scripts/python/dev_cli.py b-route-sources --stage prepare --root .",
    "3B": "py -3 -B scripts/python/dev_cli.py b-route-adoption --stage review --operation-id <op-id> --root .",
    "3C": "py -3 -B scripts/python/dev_cli.py b-route-task-preview --plan-id <plan-id> --scope-id <scope-id> --audit-ref <audit-ref> --root .",
    "4": "py -3 -B scripts/python/dev_cli.py b-route-chapter4-binding --stage preview --operation-id <op-id> --root .",
    "5": "py -3 -B scripts/python/dev_cli.py b-route-stage5-obligations --stage preview --operation-id <op-id> --root .",
}
