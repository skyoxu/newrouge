"""Scope runner constants."""

from __future__ import annotations

import re

RECEIPT_SCHEMA = "newrouge.b-route-execution-receipt.v1"

INVARIANT_FLAGS: dict[str, bool] = {
    "authorizes_task_status_write": False,
    "task_completed": False,
    "flow_completed": False,
    "milestone_completed": False,
    "default_b_enabled": False,
    "build_reuse_implies_test_pass": False,
    "manual_satisfied_by_machine_reuse": False,
    "planning_adoption_interchangeable": False,
    "speedup_or_cost_gate_enforced": False,
    "reserved_budget_claimed_as_savings": False,
}

SIX_EVIDENCE_TIERS: tuple[str, ...] = (
    "domain-xunit",
    "godot-gdunit",
    "static-wiring",
    "scene-method",
    "engine-input",
    "manual",
)

_VOLATILE_RECEIPT_FIELDS = frozenset({"receipt_id", "generated_at", "finished_at"})

_PROTOCOL_FIXTURE_EXTS = (".py", ".bat", ".cmd", ".ps1", ".sh")
_PROTOCOL_FIXTURE_MARKERS = ("fixture", "fake", "mock", "stub", "harness")

_ENGINE_INPUT_CONSTRUCT_PATTERNS = (
    re.compile(r"\bInputEventAction\b"),
    re.compile(r"\bInputEventKey\b"),
    re.compile(r"\bInputEventMouseButton\b"),
    re.compile(r"\bInputEventJoypadButton\b"),
    re.compile(r"\bInputEventMouseMotion\b"),
    re.compile(r"\bInputEventScreenTouch\b"),
)

_ENGINE_INPUT_DISPATCH_PATTERNS = (
    re.compile(r"\bpush_input\s*\("),
    re.compile(r"\bparse_input_event\s*\("),
    re.compile(r"\bsimulate_(?:action|key|mouse)[A-Za-z0-9_]*\s*\("),
    re.compile(r"\b_input\s*\("),
    re.compile(r"\b_unhandled_input\s*\("),
)

_FIXTURE_SETUP_PATTERNS = (
    re.compile(r"\bfixture\b", re.IGNORECASE),
    re.compile(r"\b(?:setup|prepare|seed|before_test|load_scene|auto_free|add_child)\w*\s*\("),
    re.compile(r"\bpreload\s*\("),
)

_FORBIDDEN_BACKDOOR_MASKED_PATTERNS = (
    re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*ForTest)\s*\("),
    re.compile(r"\b([A-Za-z0-9_]*_for_test)\s*\("),
    re.compile(r"\b(for_test_[A-Za-z0-9_]+)\s*\("),
    re.compile(r"\.pressed\.emit\s*\("),
)

_FORBIDDEN_BACKDOOR_RAW_PATTERNS = (
    re.compile(r"""\.\s*call(?:_deferred)?\s*\(\s*["']([^"']*(?:ForTest|_for_test))["']"""),
    re.compile(r"""\bemit_signal\s*\(\s*["']pressed["']"""),
)

_READONLY_FOR_TEST_PREFIX_RE = re.compile(r"^(?:(?:Get|Is|Has)[A-Z0-9_]|(?:get|is|has)_[a-z0-9_])")
_GD_TOP_FUNC_RE = re.compile(r"^(?:static\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_GD_FIXTURE_LIFECYCLE_FUNCS = frozenset({"before", "before_test", "after", "after_test"})

_GD_PRELOAD_RE = re.compile(r"""(?:preload|load)\s*\(\s*["']res://([^"']+\.gd)["']\s*\)""")
_GD_EXTENDS_RE = re.compile(r"""^\s*extends\s+["']res://([^"']+\.gd)["']""", re.MULTILINE)
_SCRIPT_PRELOAD_RE = re.compile(r"""(?:preload|load)\s*\(\s*["']res://([^"']+\.(?:cs|gd))["']\s*\)""")
_CS_GETNODE_ASSIGN_RE = re.compile(
    r"""(?:(?:var|[A-Za-z_][A-Za-z0-9_<>.?]*)\s+)?([A-Za-z_][A-Za-z0-9_]*)(?:\s*\[\s*([^\]]+)\s*\])?\s*=\s*(?:[A-Za-z_][A-Za-z0-9_.]*\.)?GetNode(?:OrNull)?(?:<[^>]+>)?\s*\(\s*"([^"]+)"\s*\)"""
)
_CS_BUTTON_HELPER_DECL_RE = re.compile(
    r"""\b(?:public|private|protected|internal)\s+(?:(?:static|virtual|override|async|sealed|new)\s+)*[A-Za-z_][A-Za-z0-9_<>,.\[\]?]*\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*(?:BaseButton|Button|TextureButton|LinkButton|CheckButton|MenuButton)\??\s+([A-Za-z_][A-Za-z0-9_]*)\b[^)]*\)\s*\{"""
)
_CS_VAR_PRESSED_ADD_RE = re.compile(
    r"""\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\?\.|\.)\s*Pressed\s*\+=\s*([A-Za-z_][A-Za-z0-9_]*)"""
)
_CS_VAR_PRESSED_LAMBDA_RE = re.compile(
    r"""\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\?\.|\.)\s*Pressed\s*\+=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)\s*=>"""
)
_CS_VAR_CONNECT_PRESSED_RE = re.compile(
    r"""\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\?\.|\.)\s*Connect\s*\(\s*(?:BaseButton\.SignalName\.Pressed|"pressed"|StringName\(\s*"pressed"\s*\))\s*,\s*(?:Callable\.From\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)|new\s+Callable\s*\([^,]+,\s*(?:MethodName\.([A-Za-z_][A-Za-z0-9_]*)|"([A-Za-z_][A-Za-z0-9_]*)")\s*\))"""
)
_CS_INLINE_PRESSED_ADD_RE = re.compile(
    r"""GetNode(?:OrNull)?(?:<[^>]+>)?\s*\(\s*"([^"]+)"\s*\)\s*(?:\?\.|\.)\s*Pressed\s*\+=\s*([A-Za-z_][A-Za-z0-9_]*)"""
)
_CS_SELF_PRESSED_ADD_RE = re.compile(
    r"""(?<![A-Za-z0-9_.])(?:this\.)?Pressed\s*\+=\s*([A-Za-z_][A-Za-z0-9_]*)"""
)
_GD_GETNODE_ASSIGN_RE = re.compile(
    r"""(?:^|\n)\s*(?:@onready\s+)?(?:var\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=\n]+)?=\s*(?:get_node(?:_or_null)?\s*\(\s*["']([^"']+)["']\s*\)|\$["']?([A-Za-z0-9_/]+)["']?|%["']?([A-Za-z0-9_/]+)["']?)"""
)
_GD_VAR_PRESSED_CONNECT_RE = re.compile(
    r"""\b([A-Za-z_][A-Za-z0-9_]*)\.pressed\.connect\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)"""
)
_GD_VAR_CONNECT_STR_RE = re.compile(
    r"""\b([A-Za-z_][A-Za-z0-9_]*)\.connect\s*\(\s*["']pressed["']\s*,\s*(?:Callable\s*\([^,]+,\s*["']([A-Za-z_][A-Za-z0-9_]*)["']\s*\)|([A-Za-z_][A-Za-z0-9_]*))"""
)
_GD_INLINE_PRESSED_CONNECT_RE = re.compile(
    r"""(?:\$["']?([A-Za-z0-9_/]+)["']?|%["']?([A-Za-z0-9_/]+)["']?|get_node(?:_or_null)?\s*\(\s*["']([^"']+)["']\s*\))\.pressed\.connect\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)"""
)
_GD_SELF_PRESSED_CONNECT_RE = re.compile(
    r"""(?<![A-Za-z0-9_.])(?:self\.)?pressed\.connect\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)"""
)
_CS_METHOD_DECL_RE = re.compile(
    r"""\b(?:public|private|protected|internal)\s+(?:(?:static|virtual|override|async|sealed|new)\s+)*[A-Za-z_][A-Za-z0-9_<>,.\[\]?]*\s+([A-Za-z_][A-Za-z0-9_]*)\s*\("""
)
_GD_FUNC_DECL_RE = re.compile(r"""^\s*(?:static\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(""", re.MULTILINE)
_CS_HANDLER_PRESSED_RE = re.compile(r"\b(?:public|private|protected|internal)?\s*(?:async\s+)?void\s+(On[A-Za-z0-9_]*Pressed)\s*\(")
_GD_HANDLER_PRESSED_RE = re.compile(r"\bfunc\s+(_on_[A-Za-z0-9_]*pressed)\s*\(")
_BUTTON_NODE_TYPES = frozenset({"Button", "BaseButton", "TextureButton", "LinkButton", "CheckButton", "MenuButton"})
_EXT_RES_PATH_RE = re.compile(r"""\[ext_resource\b[^\]]*\bpath="res://([^"]+)\"""")
_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
_DOTNET_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9._-]+)?$")
_GODOT_VERSION_RE = re.compile(
    r"(?:\bgodot\b[^\r\n]*\d+\.\d+|^\d+\.\d+(?:\.\d+)?\.(?:stable|rc\d*|beta\d*|alpha\d*|dev\d*)\.(?:mono\.)?(?:official|custom_build)\b)",
    re.IGNORECASE,
)
