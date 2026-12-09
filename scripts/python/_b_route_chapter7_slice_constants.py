"""Scene, adapter, UI evidence, and classification constants for slice evaluation."""

from __future__ import annotations

import re

_STATIC_EVIDENCE_KINDS = frozenset(
    {
        "static_wiring",
        "static_grep",
        "tscn_text_check",
        "scene_text_grep",
        "wiring_only",
    }
)
_METHOD_CALL_EVIDENCE_KINDS = frozenset(
    {
        "method_call_only",
        "dotnet_unit",
        "unit_only",
        "core_unit",
    }
)
_REAL_ENGINE_EVIDENCE_KINDS = frozenset(
    {
        "gdunit_engine_input",
        "gdunit_scene",
        "scene_integration",
        "engine_input",
        "godot_ui_runtime",
        "chapter6_ui_runtime",
    }
)

_UI_KEYWORD_RE = re.compile(
    r"\b(?:ui|screen|scene|panel|button|dialog|hud|overlay|menu|click|drag|input|tooltip|widget|modal)\b",
    re.IGNORECASE,
)

# Minimal Godot 4 node inheritance table (child -> direct parent) for honest type checks.
_GODOT_TYPE_PARENT: dict[str, str] = {
    "Control": "CanvasItem",
    "Node2D": "CanvasItem",
    "CanvasItem": "Node",
    "CanvasLayer": "Node",
    "AnimationPlayer": "Node",
    "AudioStreamPlayer": "Node",
    "AudioStreamPlayer2D": "Node2D",
    "GPUParticles2D": "Node2D",
    "CPUParticles2D": "Node2D",
    "Camera2D": "Node2D",
    "Timer": "Node",
    "BaseButton": "Control",
    "Button": "BaseButton",
    "MenuButton": "Button",
    "CheckBox": "Button",
    "CheckButton": "CheckBox",
    "OptionButton": "Button",
    "TextureButton": "BaseButton",
    "LinkButton": "BaseButton",
    "Label": "Control",
    "RichTextLabel": "Control",
    "LineEdit": "Control",
    "TextEdit": "Control",
    "TextureRect": "Control",
    "NinePatchRect": "Control",
    "ColorRect": "Control",
    "Panel": "Control",
    "Container": "Control",
    "PanelContainer": "Container",
    "MarginContainer": "Container",
    "CenterContainer": "Container",
    "AspectRatioContainer": "Container",
    "FlowContainer": "Container",
    "HFlowContainer": "FlowContainer",
    "VFlowContainer": "FlowContainer",
    "ScrollContainer": "Container",
    "GridContainer": "Container",
    "BoxContainer": "Container",
    "VBoxContainer": "BoxContainer",
    "HBoxContainer": "BoxContainer",
    "TabContainer": "Container",
    "SplitContainer": "Container",
    "HSplitContainer": "SplitContainer",
    "VSplitContainer": "SplitContainer",
    "SubViewportContainer": "Container",
    "SubViewport": "Viewport",
    "Separator": "Control",
    "HSeparator": "Separator",
    "VSeparator": "Separator",
    "ProgressBar": "Range",
    "TextureProgressBar": "Range",
    "Slider": "Range",
    "HSlider": "Slider",
    "VSlider": "Slider",
    "SpinBox": "Range",
    "Range": "Control",
    "ItemList": "Control",
    "Tree": "Control",
    "Popup": "Window",
    "PopupPanel": "Popup",
    "PopupMenu": "Popup",
    "AcceptDialog": "Window",
    "ConfirmationDialog": "AcceptDialog",
    "Window": "Viewport",
    "Viewport": "Node",
    "Sprite2D": "Node2D",
    "CharacterBody2D": "Node2D",
    "Area2D": "Node2D",
}

_GODOT_BUILTIN_NODE_METHODS = frozenset(
    {
        "hide",
        "show",
        "queue_free",
        "free",
        "set_visible",
        "set_process",
        "set_physics_process",
        "grab_focus",
        "release_focus",
        "play",
        "stop",
        "start",
        "clear",
        "popup",
        "popup_centered",
        "Hide",
        "Show",
        "QueueFree",
        "Free",
        "SetVisible",
        "GrabFocus",
        "Play",
        "Stop",
        "Start",
        "Clear",
        "Popup",
        "PopupCentered",
    }
)

_EXT_RES_RE = re.compile(
    r'^\[ext_resource\b[^\]]*?\bpath="([^"]+)"[^\]]*?\bid="([^"]+)"',
    re.MULTILINE,
)
_EXT_RES_ALT_RE = re.compile(
    r'^\[ext_resource\b[^\]]*?\bid="([^"]+)"[^\]]*?\bpath="([^"]+)"',
    re.MULTILINE,
)
_NODE_HEADER_RE = re.compile(r"^\[node\b([^\]]+)\]$")
_CONN_HEADER_RE = re.compile(r"^\[connection\b([^\]]+)\]$")
_SUB_RES_HEADER_RE = re.compile(r"^\[sub_resource\b([^\]]+)\]$")
_ATTR_RE = re.compile(r'(\w+)="([^"]*)"')
_SCRIPT_EXT_RE = re.compile(r'^script\s*=\s*ExtResource\(\s*"?([^"\)]+)"?\s*\)')
_INSTANCE_EXT_RE = re.compile(r'\binstance\s*=\s*ExtResource\(\s*"?([^"\)]+)"?\s*\)')

_CS_GETNODE_RE = re.compile(
    r'\bGetNode(?:OrNull)?\s*<\s*([A-Za-z_][A-Za-z0-9_\.]*)\s*>\s*\(\s*"([^"]+)"\s*\)'
)
_CS_GETNODE_UNTYPED_RE = re.compile(
    r'\bGetNode(?:OrNull)?\s*\(\s*"([^"]+)"\s*\)'
)
_CS_CLASS_RE = re.compile(
    r"\b(?:public|internal|private|protected)?\s*(?:sealed\s+|abstract\s+|partial\s+)*class\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?::\s*([A-Za-z_][A-Za-z0-9_\.]*))?"
)
_GD_NODE_REF_RE = re.compile(r'(?:get_node(_or_null)?\(\s*"([^"]+)"\s*\)|\$(?:"([^"]+)"|([A-Za-z0-9_/%]+)))')
_GD_PREV_IDENT_DOT_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*$")
_GD_NULL_FALLBACK_IF_RE = re.compile(r"^\s*if\s+([A-Za-z_][A-Za-z0-9_]*)\s*==\s*null\s*:")
_GD_ASSIGN_LHS_RE = re.compile(r"^\s*(?:var\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=\s*")
_PROJECT_AUTOLOAD_ENTRY_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\"\*?res://([^\"]+)\"")
_GD_FUNC_RE = re.compile(r"^\s*func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", re.MULTILINE)
_CS_METHOD_RE = re.compile(
    r"(?:^|[;\}\n])\s*(?:(?:public|private|protected|internal)\s+)?(?:(?:static|virtual|override|async|sealed|new|partial)\s+)*(?:void|Task(?:<[^>]+>)?|[A-Za-z_][A-Za-z0-9_<>\.\?]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    re.MULTILINE,
)
_CS_CONTROL_KEYWORDS = frozenset(
    {"if", "for", "foreach", "while", "switch", "catch", "lock", "using", "return", "new", "typeof", "sizeof", "nameof", "fixed"}
)

_MANUAL_PROP_PREFIXES = (
    "offset_left",
    "offset_top",
    "offset_right",
    "offset_bottom",
    "anchor_left",
    "anchor_top",
    "anchor_right",
    "anchor_bottom",
    "layout_mode",
    "anchors_preset",
    "size_flags_",
    "theme_override_",
    "custom_minimum_size",
    "modulate",
    "self_modulate",
    "position",
    "scale",
    "rotation",
    "pivot_offset",
    "z_index",
    "theme",
)

_MATURE_DONE_STATUSES = frozenset({"done", "completed", "complete"})

_DEFAULT_PROFILE_PLACEHOLDERS = frozenset(
    {
        "Unclassified UI surface",
        "Use the configured product flow",
        "Show the configured governed runtime state",
        "Configure an explicit project bucket or fallback.",
    }
)

_TEST_SKIP_PATTERNS = (
    re.compile(r"\[[^\]]*\b(?:Fact|Theory|SkippableFact|SkippableTheory|TestCase)\b[^\]]*\bSkip\s*=", re.IGNORECASE),
    re.compile(r"\[\s*Ignore\b", re.IGNORECASE),
    re.compile(r"\[\s*IgnoreUntil\b", re.IGNORECASE),
    re.compile(r"\bAssert\.Skip\s*\(", re.IGNORECASE),
    re.compile(r"^\s*#if\s+(?:false|0)\b", re.IGNORECASE | re.MULTILINE),
    re.compile(r"\bskip_test\s*(?:=\s*True|\()", re.IGNORECASE),
    re.compile(r"\bdo_skip\s*\(", re.IGNORECASE),
)
_CS_TEST_ATTR_RE = re.compile(
    r"\[[^\]]*\b(?:Fact|Theory|SkippableFact|SkippableTheory|TestCase|Test|TestMethod)\b",
    re.IGNORECASE,
)
_GD_TEST_FUNC_RE = re.compile(r"^\s*func\s+test_", re.MULTILINE)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "into",
        "from",
        "wire",
        "wiring",
        "ui",
        "task",
        "flow",
        "slice",
        "implement",
        "add",
        "create",
        "update",
        "fix",
        "surface",
        "surfaces",
        "screen",
        "scene",
        "panel",
    }
)


PUBLIC_DOCUMENTATION = """Read-only B-route target-slice Chapter 7 UI closure, Chapter 6 evidence reuse, and governed handoff.

Responsibilities (Story 3.11):
- AC-1 (SLICE_SCOPE): Evaluate ONLY the selected target Flow / backlog slice / Task set
  without waiting for unrelated game Tasks or unrelated profile buckets to become done.
  Consume Flow/binding-declared UI obligations (scene entry/return, real engine input,
  feedback, four-part bindings, manual obligations) and chapter7-profile.json contracts.
  Return ui_applicability="not_applicable" ONLY for committed non-UI/non-Flow scopes with
  substantive rationale and live adoption_proof_refs / other_verification_refs; fail closed
  if player-facing UI fields are merely blank or undeclared.
- AC-2 (EVIDENCE_REUSE): Match Chapter 6 / runtime UI evidence against current live
  InputSet digest, committed binding/condition identity, and live test file sha256.
  Reuse verified implementations/obligations preserving original Task/Flow/binding/evidence
  identity without proposing synonymous duplicate Tasks. Reject stale InputSet, mismatched
  condition, static-wiring-only, or method-call-only evidence from satisfying real engine
  input obligations.
- AC-3 (HONEST_WIRING): Deterministically inspect target-slice .tscn scenes and C#/GD
  adapters for broken node/signal bindings, Godot control/node type mismatches, lifecycle
  mismatches, and empty/skipped/planned/unexecuted test evidence. Keep manual visual/feel
  obligations independent and never claim Flow full completion from partial UI closure.
- AC-4 (GOV_GAP_PATCH): Route definition/contract/ownership/binding gaps to exact
  owning_stage (3A..5) via Story 3.10 defect routing; emit read-only Story 3.1/3.2
  governed business-view delta candidates without writing .taskmaster/tasks/*.json or
  allocating permanent IDs; protect mature done status and native .tscn manual regions.
- AC-5 (HANDOFF_NOKCP): Emit traceable target-slice handoff separating verified_items,
  pending_items, manual_items, and blocked_items with binding_ref/task_id/flow_id/
  evidence_ref on every item; preserve downstream Flow and cumulative milestone closure
  responsibilities; NEVER trigger implicit global Knowledge refresh; maintain
  runtime_verified=False and default_b_enabled=False unconditionally.
"""
