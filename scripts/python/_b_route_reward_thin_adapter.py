"""Read-only Story 5.5 Reward native scene C# thin adapter verifier service.

Verifies Task 135 (GM-0235) B-route origin, standalone native Reward.tscn
integrity, C# thin adapter & session bridge governance, production GDScript
decoupling from *ForTest and mutable state hooks, static .tscn/adapter wiring,
fail-closed control/lifecycle guards, duplicate-submit protection, GdUnit4
suite integrity, and Story 5.6/5.7 handoff boundaries without mutating any
repository file.
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import _b_route_chapter7_slice as ch7_slice
import _b_route_codec as codec
import _b_route_observability as observability
import _b_route_reward_core_commands as reward_core

SCHEMA_VERSION = "newrouge.b-route-reward-thin-adapter.v1"
STORY_KEY_ID = "5-5"

DEFAULT_PLAN_ID = reward_core.DEFAULT_PLAN_ID
EXPECTED_CONSUMER_TASK_ID = 135
EXPECTED_BUSINESS_ID = "GM-0235"
EXPECTED_FLOW_ID = reward_core.EXPECTED_FLOW_ID
EXPECTED_LOGICAL_FLOW_KEY = reward_core.EXPECTED_LOGICAL_FLOW_KEY

REWARD_SCENE_PATH = "Game.Godot/Scenes/Reward.tscn"
REWARD_SCENE_RAW_DIGEST = "sha256:182d5fd751460f448a120286d2ebba72c187fd00bbdceb03844d1c5cf549f6c0"
THIN_ADAPTER_PATH = "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs"
SESSION_BRIDGE_PATH = "Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs"
REWARD_GD_PATH = "Game.Godot/Scripts/RewardScene.gd"
MAIN_GD_PATH = "Game.Godot/Scripts/Main.gd"
EVENT_TYPES_PATH = "Game.Core/Contracts/EventTypes.cs"

NON_TARGET_SCENES: tuple[str, ...] = (
    "Game.Godot/Scenes/Combat.tscn",
    "Game.Godot/Scenes/Map/Map.tscn",
    "Game.Godot/Scenes/Shop.tscn",
)

NEW_GDUNIT_SUITE_PATH = "Tests.Godot/tests/Scenes/Reward/test_reward_thin_adapter_production_flow.gd"
EXISTING_GDUNIT_SUITES: tuple[str, ...] = (
    "Tests.Godot/tests/Integration/Mvg/test_reward_input_journey.gd",
    "Tests.Godot/tests/Integration/Mvg/test_reward_claim_idempotency.gd",
    "Tests.Godot/tests/Scenes/Reward/test_reward_scene_route_roundtrip.gd",
)

REQUIRED_GDUNIT_SUITE_NAMES: tuple[str, ...] = (
    "test_reward_thin_adapter_production_flow",
    "test_reward_scene_route_roundtrip",
    "test_reward_input_journey",
    "test_reward_claim_idempotency",
)

REQUIRED_ADAPTER_METHODS: tuple[str, ...] = (
    "OnSelectCandidate",
    "OnConfirmPressed",
    "OnSkipPressed",
    "OnRouteReturnRequested",
    "BindScene",
    "_ExitTree",
)

FORBIDDEN_GDSCRIPT_PROD_SYMBOLS: tuple[str, ...] = (
    "ResolveRewardForTest",
    "SkipRemainingRewardsForTest",
    "SelectChoiceForTest",
    "ConfirmSelectedForTest",
    "SkipForTest",
    "GetRewardOfferSnapshotForScene",
    "_reward_selection_state_by_context",
)

REQUIRED_LOCALIZATION_KEYS: tuple[str, ...] = (
    "ui.reward.title",
    "ui.reward.confirm",
    "ui.reward.skip",
    "ui.reward.skip_all",
    "ui.menu.cancel",
)

TRANSLATION_FILES: tuple[str, ...] = (
    "Game.Godot/Translations/en.csv",
    "Game.Godot/Translations/zh-CN.csv",
)

INVARIANTS: dict[str, bool] = {
    "thin_adapter_scope_only": True,
    "native_scene_manual_regions_preserved": True,
    "runtime_verified": False,
    "flow_completed": False,
    "cumulative_milestone_completed": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}

_GD_FUNC_HEADER_RE = re.compile(r"^(?:static\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_GD_TEST_FUNC_RE = re.compile(r"^func\s+(test_[A-Za-z0-9_]+)\s*\(", re.MULTILINE)
_GD_SKIP_MARKERS_RE = re.compile(
    r"\b(?:skip_test|mark_test_skipped|GDUNIT_SKIP|assert_not_yet_implemented)\b|@\s*(?:skip|ignore)\b",
    re.IGNORECASE,
)
_GD_GENERIC_FORTEST_RE = re.compile(
    r"""(?:\b[A-Za-z0-9_]*ForTest\b|["'][A-Za-z0-9_]*ForTest["'])"""
)
_GD_SNAPSHOT_CALL_RE = re.compile(r"\bGetRewardOfferSnapshotForScene\s*\(")
_GD_MUTABLE_STATE_RE = re.compile(r"\b_reward_selection_state_by_context\b")
_CS_FOR_TEST_ANY_RE = re.compile(
    r"""(?:\b[A-Za-z0-9_]*ForTest\b|["'][A-Za-z0-9_]*ForTest["'])"""
)
_XML_FORBIDDEN_ENTITY_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_CS_METHOD_DECL_RE_TMPL = r"\bpublic\s+(?:override\s+|virtual\s+|static\s+)?[A-Za-z0-9_<>.,:?\[\]\s]+\b{name}\s*\("


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _strip_gd_comments(text: str) -> str:
    out: list[str] = []
    for line in text.splitlines():
        in_sq = False
        in_dq = False
        esc = False
        cut = len(line)
        for idx, ch in enumerate(line):
            if esc:
                esc = False
                continue
            if ch == "\\" and (in_sq or in_dq):
                esc = True
                continue
            if ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
            elif ch == "#" and not in_sq and not in_dq:
                cut = idx
                break
        out.append(line[:cut])
    return "\n".join(out)


def _extract_cs_method_body(clean_text: str, signature_prefix: str) -> str:
    """Extract a full C# method declaration and balanced { ... } body."""
    pos = clean_text.find(signature_prefix)
    if pos < 0:
        return ""
    length = len(clean_text)
    idx = pos
    in_dq = False
    in_sq = False
    verbatim = False
    depth = 0
    started = False
    while idx < length:
        ch = clean_text[idx]
        if in_dq:
            if verbatim:
                if ch == '"':
                    if idx + 1 < length and clean_text[idx + 1] == '"':
                        idx += 2
                        continue
                    in_dq = False
                    verbatim = False
            else:
                if ch == "\\":
                    idx += 2
                    continue
                if ch == '"':
                    in_dq = False
            idx += 1
            continue
        if in_sq:
            if ch == "\\":
                idx += 2
                continue
            if ch == "'":
                in_sq = False
            idx += 1
            continue
        if ch == "@" and idx + 1 < length and clean_text[idx + 1] == '"':
            in_dq = True
            verbatim = True
            idx += 2
            continue
        if ch == '"':
            in_dq = True
            verbatim = False
            idx += 1
            continue
        if ch == "'":
            in_sq = True
            idx += 1
            continue
        if ch == "{":
            depth += 1
            started = True
        elif ch == "}":
            if started:
                depth -= 1
                if depth == 0:
                    return clean_text[pos : idx + 1]
        idx += 1
    return ""


def _find_gd_production_forbidden_hits(
    text: str,
    *,
    allow_snapshot_def: bool = False,
) -> list[dict[str, Any]]:
    """Scan GDScript outside explicit *ForTest function bodies for forbidden production hooks."""
    cleaned_lines = _strip_gd_comments(text).splitlines()
    hits: list[dict[str, Any]] = []
    current_func: str | None = None
    for lineno, line in enumerate(cleaned_lines, start=1):
        stripped = line.lstrip(" \t")
        is_top_level = len(line) == len(stripped) and bool(stripped)
        scan_line = line
        if is_top_level:
            m = _GD_FUNC_HEADER_RE.match(stripped)
            if m:
                current_func = m.group(1)
                if current_func.endswith("ForTest"):
                    continue
                if allow_snapshot_def and current_func == "GetRewardOfferSnapshotForScene":
                    scan_line = stripped[m.end() - 1 :]
            elif stripped.startswith(("class ", "signal ", "var ", "const ", "enum ", "@")):
                current_func = None
        if current_func is not None and current_func.endswith("ForTest"):
            continue
        seen_on_line: set[str] = set()
        for match in _GD_GENERIC_FORTEST_RE.finditer(scan_line):
            sym = match.group(0).strip("\"'")
            if sym not in seen_on_line:
                seen_on_line.add(sym)
                hits.append({
                    "line": lineno,
                    "function": current_func or "<module>",
                    "symbol": sym,
                })
        if _GD_SNAPSHOT_CALL_RE.search(scan_line):
            if "GetRewardOfferSnapshotForScene" not in seen_on_line:
                seen_on_line.add("GetRewardOfferSnapshotForScene")
                hits.append({
                    "line": lineno,
                    "function": current_func or "<module>",
                    "symbol": "GetRewardOfferSnapshotForScene",
                })
        if _GD_MUTABLE_STATE_RE.search(scan_line):
            if "_reward_selection_state_by_context" not in seen_on_line:
                seen_on_line.add("_reward_selection_state_by_context")
                hits.append({
                    "line": lineno,
                    "function": current_func or "<module>",
                    "symbol": "_reward_selection_state_by_context",
                })
    return hits


def _inspect_gdunit_suite(root: Path, rel: str, *, min_tests: int, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    text = reward_core._safe_read_text(root, rel, diagnostics)
    if text is None:
        return {"path": rel, "exists": False, "test_count": 0, "ok": False}
    stripped = _strip_gd_comments(text)
    if not stripped.strip():
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "non-empty GdUnit4 suite", "empty", rel))
        return {"path": rel, "exists": True, "test_count": 0, "ok": False}
    skip_match = _GD_SKIP_MARKERS_RE.search(stripped)
    if skip_match:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "zero skip/ignore markers", skip_match.group(0), rel))
    # Parse test functions and reject empty/pass-only or early-return-only test bodies.
    lines = stripped.splitlines()
    test_names: list[str] = []
    empty_tests: list[str] = []
    idx = 0
    while idx < len(lines):
        m = _GD_TEST_FUNC_RE.match(lines[idx])
        if not m:
            idx += 1
            continue
        tname = m.group(1)
        test_names.append(tname)
        idx += 1
        body_lines: list[str] = []
        while idx < len(lines):
            raw_line = lines[idx]
            if raw_line and not raw_line[0].isspace():
                break
            if raw_line.strip():
                body_lines.append(raw_line.strip())
            idx += 1
        if not body_lines or all(bl in {"pass", "return", "return null"} for bl in body_lines):
            empty_tests.append(tname)
    if len(test_names) < min_tests:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, f">= {min_tests} func test_ methods", len(test_names), rel))
    if empty_tests:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "non-empty test bodies", empty_tests, rel))
    ok = (len(test_names) >= min_tests) and not empty_tests and skip_match is None
    return {"path": rel, "exists": True, "test_count": len(test_names), "test_names": test_names, "ok": ok}


def _validate_optional_log_report(root: Path, rel: Any, name: str, *, allow_xml: bool = False) -> tuple[str, Path]:
    if type(rel) is not str or not rel.strip() or rel != rel.strip():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT, codec.Stage.PATH, name,
            "nonempty repository-relative logs/** report path", rel, None,
        ))
    norm = rel.replace("\\", "/")
    suffixes = (".json", ".xml") if allow_xml else (".json",)
    if not (norm.startswith("logs/") and norm.endswith(suffixes)):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH, name,
            f"repository-relative logs/**/*{suffixes} path", rel, None,
        ))
    target = reward_core._safe_path(root, norm, allow_logs=True)
    if not target.is_file():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.FILE_NOT_FOUND, codec.Stage.PATH, norm,
            "existing report file under logs/**", "missing", norm,
        ))
    return norm, target


def _verify_ac1(
    root: Path,
    plan_id: str,
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    start_len = len(diagnostics)
    sources: dict[str, str] = {}
    catalog = reward_core._safe_read_json(root, "docs/planning/b-route/catalog.v1.json", diagnostics)
    policy = reward_core._safe_read_json(root, "docs/planning/b-route/policy.v1.json", diagnostics)
    origins = reward_core._safe_read_json(root, "docs/planning/b-route/task-origins.v1.json", diagnostics)
    plan_doc = reward_core._safe_read_json(root, f"docs/planning/b-route/plans/{plan_id}/1.json", diagnostics)
    binding2 = reward_core._safe_read_json(root, f"docs/planning/b-route/bindings/{plan_id}/2.json", diagnostics)
    binding3 = reward_core._safe_read_json(root, f"docs/planning/b-route/bindings/{plan_id}/3.json", diagnostics)
    tasks_master = reward_core._safe_read_json(root, ".taskmaster/tasks/tasks.json", diagnostics)
    tasks_gameplay = None
    try:
        raw_gp = reward_core._safe_read_bytes(root, ".taskmaster/tasks/tasks_gameplay.json")
        parsed_gp = codec.strict_json_loads(raw_gp)
        if isinstance(parsed_gp, list):
            tasks_gameplay = parsed_gp
        else:
            diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, ".taskmaster/tasks/tasks_gameplay.json", "JSON array", type(parsed_gp).__name__, ".taskmaster/tasks/tasks_gameplay.json"))
    except (OSError, ValueError, codec.CodecError) as exc:
        diagnostics.append(_diag(reward_core._classify_read_exc(exc), codec.Stage.PATH, ".taskmaster/tasks/tasks_gameplay.json", "readable tasks_gameplay.json", str(exc)[:200], ".taskmaster/tasks/tasks_gameplay.json"))

    # Origin & Task 135 / GM-0235 verification
    origin_entry = None
    if isinstance(origins, dict):
        for rec in origins.get("tasks") or []:
            if isinstance(rec, dict) and rec.get("task_id") == EXPECTED_CONSUMER_TASK_ID:
                origin_entry = rec
                break
    origin_plan_ids = [
        ref.get("entity_id")
        for ref in (origin_entry.get("plan_refs") or [])
        if isinstance(ref, dict)
    ] if isinstance(origin_entry, dict) else []
    origin_binding_revs = [
        ref.get("revision")
        for ref in (origin_entry.get("binding_refs") or [])
        if isinstance(ref, dict) and ref.get("entity_id") == plan_id
    ] if isinstance(origin_entry, dict) else []
    origin_ok = isinstance(origin_entry, dict) and plan_id in origin_plan_ids and any(type(rv) is int and rv >= 3 for rv in origin_binding_revs)
    if not origin_ok:
        diagnostics.append(_diag(codec.ReasonCode.MAPPING_MISMATCH, codec.Stage.CONTENT, "task_135_origin", f"B-route origin with plan_refs={plan_id} and binding revision >= 3", origin_entry, "docs/planning/b-route/task-origins.v1.json"))

    gp_task = next((t for t in (tasks_gameplay or []) if isinstance(t, dict) and t.get("taskmaster_id") == EXPECTED_CONSUMER_TASK_ID), None)
    gp_ok = isinstance(gp_task, dict) and gp_task.get("id") == EXPECTED_BUSINESS_ID and gp_task.get("layer") == "adapter" and "consumer" in (gp_task.get("labels") or [])
    if not gp_ok:
        diagnostics.append(_diag(codec.ReasonCode.MAPPING_MISMATCH, codec.Stage.CONTENT, EXPECTED_BUSINESS_ID, "taskmaster_id=135, layer=adapter, consumer label", gp_task and gp_task.get("id"), ".taskmaster/tasks/tasks_gameplay.json"))

    # Stage-4/5 binding verification
    b2_ok = isinstance(binding2, dict) and binding2.get("stage") == "4" and binding2.get("plan_id") == plan_id
    b3_ok = isinstance(binding3, dict) and binding3.get("stage") == "5" and binding3.get("plan_id") == plan_id
    if not (b2_ok and b3_ok):
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "stage4_stage5_bindings", "binding 2 stage=4 and binding 3 stage=5", {"b2": binding2 and binding2.get("stage"), "b3": binding3 and binding3.get("stage")}, f"docs/planning/b-route/bindings/{plan_id}/3.json"))

    impl_objs = {obj.get("id"): obj for obj in (binding3.get("implementation_objects") or []) if isinstance(obj, dict)} if isinstance(binding3, dict) else {}
    adp_obj = impl_objs.get("ADP-REWARD-THIN-SCENE")
    bind_obj = impl_objs.get("BIND-REWARD-SCENE-CONTROLS")
    scene_obj = impl_objs.get("SCENE-REWARD-NATIVE")
    objects_ok = (
        isinstance(adp_obj, dict)
        and adp_obj.get("expected_type") == "Game.Godot.Scripts.Reward.RewardSceneThinAdapter"
        and EXPECTED_CONSUMER_TASK_ID in (adp_obj.get("responsible_task_ids") or [])
        and isinstance(bind_obj, dict)
        and EXPECTED_CONSUMER_TASK_ID in (bind_obj.get("responsible_task_ids") or [])
        and isinstance(scene_obj, dict)
        and EXPECTED_CONSUMER_TASK_ID in (scene_obj.get("responsible_task_ids") or [])
    )
    if not objects_ok:
        diagnostics.append(_diag(codec.ReasonCode.MAPPING_MISMATCH, codec.Stage.CONTENT, "stage4_impl_objects", "ADP-REWARD-THIN-SCENE, BIND-REWARD-SCENE-CONTROLS, SCENE-REWARD-NATIVE bound to Task 135", sorted(impl_objs), f"docs/planning/b-route/bindings/{plan_id}/3.json"))

    # Standalone Reward.tscn & exact raw digest check
    reward_raw_digest = None
    reward_standalone = False
    try:
        reward_bytes = reward_core._safe_read_bytes(root, REWARD_SCENE_PATH)
        reward_raw_digest = codec.raw_digest(reward_bytes)
        reward_text = reward_bytes.decode("utf-8", errors="strict")
        sources[REWARD_SCENE_PATH] = reward_text
        reward_standalone = '[node name="RewardScene" type="Control"]' in reward_text
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_diag(reward_core._classify_read_exc(exc), codec.Stage.PATH, REWARD_SCENE_PATH, "readable native Reward.tscn", str(exc)[:200], REWARD_SCENE_PATH))
    if reward_raw_digest != REWARD_SCENE_RAW_DIGEST:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, REWARD_SCENE_PATH, REWARD_SCENE_RAW_DIGEST, reward_raw_digest, REWARD_SCENE_PATH))
    if not reward_standalone:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, REWARD_SCENE_PATH, '[node name="RewardScene" type="Control"]', "missing_root_control", REWARD_SCENE_PATH))

    combat_text = reward_core._safe_read_text(root, "Game.Godot/Scenes/Combat.tscn", diagnostics)
    reward_embedded_in_combat = bool(combat_text and ("Reward.tscn" in combat_text or "RewardScene" in combat_text))
    if reward_embedded_in_combat:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "Game.Godot/Scenes/Combat.tscn", "Reward.tscn NOT embedded in Combat.tscn", "embedded_reference_found", "Game.Godot/Scenes/Combat.tscn"))

    # C# Thin Adapter & Session Bridge checks
    adapter_text = reward_core._safe_read_text(root, THIN_ADAPTER_PATH, diagnostics)
    bridge_text = reward_core._safe_read_text(root, SESSION_BRIDGE_PATH, diagnostics)
    adapter_clean = reward_core._strip_cs_comments(adapter_text) if adapter_text is not None else ""
    bridge_clean = reward_core._strip_cs_comments(bridge_text) if bridge_text is not None else ""
    if adapter_text is not None:
        sources[THIN_ADAPTER_PATH] = adapter_text
    if bridge_text is not None:
        sources[SESSION_BRIDGE_PATH] = bridge_text

    if adapter_clean:
        if "namespace Game.Godot.Scripts.Reward" not in adapter_clean:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "namespace Game.Godot.Scripts.Reward", "missing_namespace", THIN_ADAPTER_PATH))
        if not re.search(r"\[GlobalClass\][\s\r\n]+public\s+partial\s+class\s+RewardSceneThinAdapter\s*:\s*Node\b", adapter_clean):
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "[GlobalClass] public partial class RewardSceneThinAdapter : Node", "missing_class_declaration", THIN_ADAPTER_PATH))
        missing_methods = [m for m in REQUIRED_ADAPTER_METHODS if not re.search(_CS_METHOD_DECL_RE_TMPL.format(name=re.escape(m)), adapter_clean)]
        if missing_methods:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, list(REQUIRED_ADAPTER_METHODS), {"missing_methods": missing_methods}, THIN_ADAPTER_PATH))
        if "RewardProductionSessionBridge" not in adapter_clean:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "delegation to RewardProductionSessionBridge", "missing_bridge_ref", THIN_ADAPTER_PATH))
        if re.search(r"\b(?:DeterministicOfferService|IOfferService|OfferService)\b", adapter_clean):
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "zero OfferService re-implementation in thin adapter", "offer_service_reference_found", THIN_ADAPTER_PATH))
        fortest_hits = _CS_FOR_TEST_ANY_RE.findall(adapter_clean)
        if fortest_hits:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "zero *ForTest occurrences in RewardSceneThinAdapter.cs", fortest_hits, THIN_ADAPTER_PATH))

    if bridge_clean:
        if "RewardProductionCommandService" not in bridge_clean or "RewardProductionStateOwner" not in bridge_clean:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, SESSION_BRIDGE_PATH, "delegation to RewardProductionCommandService and RewardProductionStateOwner", "missing_core_delegation", SESSION_BRIDGE_PATH))
        bridge_outside_fortest = bridge_clean
        for allowed_sig in (
            "public void ResetForTest()",
            "public void SetSimulateAtomicWriteFailureForTest(bool enabled)",
        ):
            decl = _extract_cs_method_body(bridge_outside_fortest, allowed_sig)
            if decl:
                bridge_outside_fortest = bridge_outside_fortest.replace(decl, "", 1)
        bridge_fortest_hits = _CS_FOR_TEST_ANY_RE.findall(bridge_outside_fortest)
        if bridge_fortest_hits:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, SESSION_BRIDGE_PATH, "zero *ForTest calls outside allowed test-only declarations in RewardProductionSessionBridge.cs", bridge_fortest_hits, SESSION_BRIDGE_PATH))

    # GDScript production decoupling checks
    reward_gd_text = reward_core._safe_read_text(root, REWARD_GD_PATH, diagnostics)
    main_gd_text = reward_core._safe_read_text(root, MAIN_GD_PATH, diagnostics)
    reward_gd_hits = _find_gd_production_forbidden_hits(reward_gd_text, allow_snapshot_def=False) if reward_gd_text is not None else []
    main_gd_hits = _find_gd_production_forbidden_hits(main_gd_text, allow_snapshot_def=True) if main_gd_text is not None else []
    if reward_gd_hits:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, REWARD_GD_PATH, "zero forbidden *ForTest/mutable hooks in production RewardScene.gd", reward_gd_hits, REWARD_GD_PATH))
    if main_gd_hits:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, MAIN_GD_PATH, "zero forbidden *ForTest/mutable hooks in production Main.gd", main_gd_hits, MAIN_GD_PATH))

    ctx = {
        "catalog_present": isinstance(catalog, dict),
        "policy_present": isinstance(policy, dict),
        "plan_present": isinstance(plan_doc, dict),
        "tasks_master_present": isinstance(tasks_master, dict),
        "gp_task": gp_task,
        "binding3": binding3,
    }
    ac1 = {
        "ok": len(diagnostics) == start_len,
        "task_id": EXPECTED_CONSUMER_TASK_ID,
        "business_id": EXPECTED_BUSINESS_ID,
        "origin_b_verified": origin_ok,
        "stage4_stage5_bindings_verified": b2_ok and b3_ok and objects_ok,
        "reward_scene_standalone": reward_standalone and not reward_embedded_in_combat,
        "reward_scene_raw_digest": reward_raw_digest,
        "reward_scene_raw_digest_matches": reward_raw_digest == REWARD_SCENE_RAW_DIGEST,
        "reward_gd_production_forbidden_hits": reward_gd_hits,
        "main_gd_production_forbidden_hits": main_gd_hits,
    }
    return ac1, ctx, sources


def _verify_ac2(
    root: Path,
    ctx: dict[str, Any],
    sources: dict[str, str],
    baseline_digests: dict[str, str],
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    start_len = len(diagnostics)
    binding3 = ctx.get("binding3") or {}
    binding_objects = list(binding3.get("implementation_objects") or []) if isinstance(binding3, dict) else []
    wiring = ch7_slice.inspect_scene_and_adapter_wiring(
        root,
        scene_paths=[REWARD_SCENE_PATH],
        adapter_paths=[REWARD_GD_PATH, THIN_ADAPTER_PATH],
        binding_objects=binding_objects,
    )
    if not wiring.get("wiring_static_ok") or wiring.get("findings"):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "scene_adapter_static_wiring",
            "wiring_static_ok=True and findings=[]",
            wiring.get("findings"),
            THIN_ADAPTER_PATH,
        ))

    # Manual zones, 3-card slots, card art texture refs, and ZH/EN localization keys
    reward_text = sources.get(REWARD_SCENE_PATH, "")
    adapter_text = sources.get(THIN_ADAPTER_PATH, "")
    slots_present = all(f'[node name="CardSlot{i}"' in reward_text for i in (1, 2, 3))
    manual_props_present = all(tok in reward_text for tok in ("offset_left = 12.0", "theme_override_constants/margin_left = 48", "custom_minimum_size = Vector2(220, 300)"))
    art_refs_present = "Assets/Textures/Cards/" in adapter_text
    if not (slots_present and manual_props_present and art_refs_present):
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, REWARD_SCENE_PATH, "3 CardSlots, manual layout props, and card art refs preserved", {"slots": slots_present, "manual_props": manual_props_present, "art_refs": art_refs_present}, REWARD_SCENE_PATH))

    missing_i18n: dict[str, list[str]] = {}
    for csv_rel in TRANSLATION_FILES:
        csv_text = reward_core._safe_read_text(root, csv_rel, diagnostics)
        if csv_text is not None:
            keys_in_file = {line.split(",", 1)[0].strip() for line in csv_text.splitlines() if "," in line}
            miss = [k for k in REQUIRED_LOCALIZATION_KEYS if k not in keys_in_file]
            if miss:
                missing_i18n[csv_rel] = miss
    if missing_i18n:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "localization_keys", list(REQUIRED_LOCALIZATION_KEYS), missing_i18n, "Game.Godot/Translations"))

    # Non-target scenes and Game.Core/Contracts untouched vs baseline
    non_target_ok = True
    for srel in NON_TARGET_SCENES:
        stext = reward_core._safe_read_text(root, srel, diagnostics)
        if stext is None or "Reward.tscn" in stext:
            non_target_ok = False
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, srel, "non-target scene intact without Reward.tscn embedding", "missing_or_embedded", srel))

    contract_mismatches: list[str] = []
    for crel in reward_core.M1_PRESERVED_CONTRACTS:
        expected_digest = baseline_digests.get(crel)
        if not expected_digest:
            continue
        try:
            actual_digest = reward_core._normalized_text_digest(reward_core._safe_read_bytes(root, crel))
            if actual_digest != expected_digest:
                contract_mismatches.append(crel)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            contract_mismatches.append(f"{crel}:{exc}")
    if contract_mismatches:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "m1_contracts_preserved", "Game.Core/Contracts untouched vs reward-scope-baseline.v1.json", contract_mismatches, "Game.Core/Contracts"))

    ac2 = {
        "ok": len(diagnostics) == start_len,
        "wiring_static_ok": bool(wiring.get("wiring_static_ok")),
        "wiring_findings_count": len(wiring.get("findings") or []),
        "manual_regions_preserved": manual_props_present and slots_present,
        "card_art_refs_preserved": art_refs_present,
        "localization_keys_preserved": len(missing_i18n) == 0,
        "non_target_scenes_untouched": non_target_ok,
        "contracts_preserved": len(contract_mismatches) == 0,
    }
    return ac2, wiring


def _verify_ac3(
    root: Path,
    sources: dict[str, str],
    wiring: dict[str, Any],
    gdunit_report: str | None,
    chapter7_report: str | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    adapter_clean = reward_core._strip_cs_comments(sources.get(THIN_ADAPTER_PATH, ""))

    guard_tokens = (
        "IsBindingValid",
        "BindingErrorCode",
        "missing_control:",
        "control_type_mismatch:",
        "ValidateControl<",
        "adapter_lifecycle_ended",
        "DisconnectAllControls",
    )
    missing_guards = [tok for tok in guard_tokens if tok not in adapter_clean]
    if missing_guards:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, list(guard_tokens), {"missing_guards": missing_guards}, THIN_ADAPTER_PATH))

    # Reject fake node fabrication inside complete BindScene / ValidateControl method bodies
    fake_node_re = re.compile(r"\bnew\s+(?:Control|Button|Label|TextureButton|PanelContainer|VBoxContainer|GridContainer)\s*\(")
    bind_region = _extract_cs_method_body(adapter_clean, "public bool BindScene(")
    val_region = _extract_cs_method_body(adapter_clean, "private bool ValidateControl<")
    if not bind_region or not val_region:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "balanced BindScene and ValidateControl method bodies", {"bind_found": bool(bind_region), "validate_found": bool(val_region)}, THIN_ADAPTER_PATH))
    elif fake_node_re.search(bind_region) or fake_node_re.search(val_region):
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "no fake control node fabrication in BindScene/ValidateControl", "fake_node_instantiation_found", THIN_ADAPTER_PATH))

    # Optional external evidence reports validation (never upgrades top-level runtime_verified!)
    gdunit_info: dict[str, Any] = {"supplied": False, "status": "not_supplied"}
    if gdunit_report is not None:
        norm_gd, target_gd = _validate_optional_log_report(root, gdunit_report, "gdunit_report", allow_xml=True)
        gdunit_info = {"supplied": True, "path": norm_gd, "status": "blocked"}
        if norm_gd.endswith(".xml"):
            try:
                raw_xml = target_gd.read_text(encoding="utf-8", errors="strict")
            except (OSError, UnicodeDecodeError) as exc:
                diagnostics.append(_diag(codec.ReasonCode.PARSE_ERROR, codec.Stage.CONTENT, norm_gd, "readable UTF-8 GdUnit4 JUnit XML", str(exc)[:200], norm_gd))
                raw_xml = None
            if raw_xml is not None:
                if _XML_FORBIDDEN_ENTITY_RE.search(raw_xml):
                    diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm_gd, "XML without <!DOCTYPE or <!ENTITY declarations", "forbidden_xml_dtd_or_entity", norm_gd))
                else:
                    try:
                        tree_root = ET.fromstring(raw_xml)
                        root_tag = tree_root.tag.split("}")[-1]
                        if root_tag == "testsuite":
                            suites = [tree_root]
                        elif root_tag == "testsuites":
                            suites = [el for el in tree_root.findall(".//*") if el.tag.split("}")[-1] == "testsuite"]
                        else:
                            suites = []
                        total_tests = 0
                        total_fail = 0
                        total_skip = 0
                        counts_valid = bool(suites)
                        executed_suites: set[str] = set()
                        for ts in suites:
                            t_cnt = int(ts.attrib.get("tests", 0))
                            f_cnt = int(ts.attrib.get("failures", 0))
                            e_cnt = int(ts.attrib.get("errors", 0))
                            s_cnt = int(ts.attrib.get("skipped", 0))
                            if min(t_cnt, f_cnt, e_cnt, s_cnt) < 0:
                                counts_valid = False
                            total_tests += t_cnt
                            total_fail += f_cnt + e_cnt
                            total_skip += s_cnt
                            ts_name = str(ts.attrib.get("name") or "").strip()
                            if ts_name:
                                executed_suites.add(ts_name)
                            for tc in ts.findall(".//*"):
                                if tc.tag.split("}")[-1] != "testcase":
                                    continue
                                for attr in ("classname", "class"):
                                    cls_name = str(tc.attrib.get(attr) or "").strip()
                                    if cls_name:
                                        executed_suites.add(cls_name)
                        missing_suites = [name for name in REQUIRED_GDUNIT_SUITE_NAMES if name not in executed_suites]
                        gd_ok = counts_valid and total_tests > 0 and total_fail == 0 and total_skip == 0 and not missing_suites
                        gdunit_info = {
                            "supplied": True,
                            "path": norm_gd,
                            "tests": total_tests,
                            "failures": total_fail,
                            "skipped": total_skip,
                            "missing_suites": missing_suites,
                            "status": "passed" if gd_ok else "blocked",
                        }
                        if not gd_ok:
                            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm_gd, "tests>0, failures=0, skipped=0, and all 4 Reward suites present", gdunit_info, norm_gd))
                    except (ET.ParseError, ValueError) as exc:
                        diagnostics.append(_diag(codec.ReasonCode.PARSE_ERROR, codec.Stage.CONTENT, norm_gd, "valid GdUnit4 JUnit XML", str(exc)[:200], norm_gd))
        else:
            parsed_gd = reward_core._safe_read_json(root, norm_gd, diagnostics, allow_logs=True)
            if isinstance(parsed_gd, dict):
                if "ui_evidence" in parsed_gd:
                    raw_recs = parsed_gd.get("ui_evidence")
                    recs = raw_recs if isinstance(raw_recs, list) and raw_recs and all(isinstance(r, dict) for r in raw_recs) else []
                else:
                    recs = [parsed_gd]
                total_tests = 0
                total_fail = 0
                total_skip = 0
                counts_valid = bool(recs)
                for rec in recs:
                    t_val = rec.get("tests")
                    f_val = rec.get("failures", 0)
                    e_val = rec.get("errors", 0)
                    s_val = rec.get("skipped", 0)
                    if not all(type(v) is int and v >= 0 for v in (t_val, f_val, e_val, s_val)):
                        counts_valid = False
                        break
                    total_tests += t_val
                    total_fail += f_val + e_val
                    total_skip += s_val
                gd_ok = counts_valid and total_tests > 0 and total_fail == 0 and total_skip == 0
                gdunit_info = {
                    "supplied": True,
                    "path": norm_gd,
                    "tests": total_tests,
                    "failures": total_fail,
                    "skipped": total_skip,
                    "status": "passed" if gd_ok else "blocked",
                }
                if not gd_ok:
                    diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm_gd, "strict non-negative integer tests>0, failures=0, errors=0, skipped=0", gdunit_info, norm_gd))

    ch7_info: dict[str, Any] = {"supplied": False, "status": "not_supplied"}
    if chapter7_report is not None:
        norm_c7, _target_c7 = _validate_optional_log_report(root, chapter7_report, "chapter7_report", allow_xml=False)
        ch7_info = {"supplied": True, "path": norm_c7, "status": "blocked"}
        parsed_c7 = reward_core._safe_read_json(root, norm_c7, diagnostics, allow_logs=True)
        if isinstance(parsed_c7, dict):
            target_task_ids = parsed_c7.get("target_task_ids")
            c7_ok = (
                parsed_c7.get("ok") is True
                and parsed_c7.get("route") == "B"
                and parsed_c7.get("target_flow_id") == EXPECTED_FLOW_ID
                and isinstance(target_task_ids, list)
                and EXPECTED_CONSUMER_TASK_ID in target_task_ids
                and parsed_c7.get("native_scene_manual_regions_preserved") is True
                and parsed_c7.get("flow_completed") is False
                and parsed_c7.get("cumulative_milestone_completed") is False
                and parsed_c7.get("runtime_verified") is False
                and parsed_c7.get("default_b_enabled") is False
                and parsed_c7.get("task_triplet_written", False) is False
            )
            ch7_info = {
                "supplied": True,
                "path": norm_c7,
                "ok": parsed_c7.get("ok"),
                "route": parsed_c7.get("route"),
                "target_flow_id": parsed_c7.get("target_flow_id"),
                "status": "passed" if c7_ok else "blocked",
            }
            if not c7_ok:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm_c7, "valid passed chapter7 slice report with honest invariants and Task 135 / FLOW match", ch7_info, norm_c7))

    supplied_statuses = [
        info["status"]
        for info in (gdunit_info, ch7_info)
        if info.get("supplied") is True
    ]
    if not supplied_statuses:
        real_engine_status = "not_supplied"
    elif all(st == "passed" for st in supplied_statuses):
        real_engine_status = "evidence_validated_pre_5_7"
    else:
        real_engine_status = "blocked"

    evidence_levels = {
        "static_wiring": {"status": "passed" if wiring.get("wiring_static_ok") else "blocked", "substitutes_for_runtime": False},
        "csharp_compile": {"status": "external_gate", "substitutes_for_runtime": False},
        "scene_method_unit": {"status": "external_gate", "substitutes_for_runtime": False},
        "real_engine_input": {
            "status": real_engine_status,
            "gdunit_report": gdunit_info,
            "chapter7_report": ch7_info,
            "upgrades_top_level_runtime_verified": False,
        },
    }
    return {
        "ok": len(diagnostics) == start_len,
        "fail_closed_guards_verified": len(missing_guards) == 0,
        "evidence_levels": evidence_levels,
        "runtime_verified": False,
    }


def _verify_ac4(
    root: Path,
    sources: dict[str, str],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    adapter_clean = reward_core._strip_cs_comments(sources.get(THIN_ADAPTER_PATH, ""))
    bridge_clean = reward_core._strip_cs_comments(sources.get(SESSION_BRIDGE_PATH, ""))

    dup_guard_ok = "_submissionInFlight" in adapter_clean and "submission_in_flight" in adapter_clean
    bridge_guard_ok = all(tok in bridge_clean for tok in ("ClaimWritebackCount", "SkipWritebackCount", "CommandService.Confirm", "CommandService.Skip", "CommandService.ResolveRouteReturn"))
    if not dup_guard_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, THIN_ADAPTER_PATH, "duplicate-submit guard (_submissionInFlight / submission_in_flight)", "missing_guard", THIN_ADAPTER_PATH))
    if not bridge_guard_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, SESSION_BRIDGE_PATH, "writeback counters and governed CommandService Confirm/Skip/ResolveRouteReturn delegation", "missing_bridge_delegation", SESSION_BRIDGE_PATH))

    new_suite = _inspect_gdunit_suite(root, NEW_GDUNIT_SUITE_PATH, min_tests=5, diagnostics=diagnostics)
    existing_suites = [_inspect_gdunit_suite(root, srel, min_tests=1, diagnostics=diagnostics) for srel in EXISTING_GDUNIT_SUITES]
    return {
        "ok": len(diagnostics) == start_len,
        "duplicate_submit_guard_verified": dup_guard_ok and bridge_guard_ok,
        "new_gdunit_suite": new_suite,
        "existing_gdunit_suites": existing_suites,
    }


def _verify_ac5(
    root: Path,
    ctx: dict[str, Any],
    before_knowledge: dict[str, str | None],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    gp_task = ctx.get("gp_task") or {}
    contract_refs = list(gp_task.get("contractRefs") or []) if isinstance(gp_task, dict) else []
    event_types_text = reward_core._safe_read_text(root, EVENT_TYPES_PATH, diagnostics) or ""
    missing_refs = [cref for cref in contract_refs if f'"{cref}"' not in event_types_text]
    if not contract_refs or missing_refs:
        diagnostics.append(_diag(codec.ReasonCode.MAPPING_MISMATCH, codec.Stage.CONTENT, EVENT_TYPES_PATH, contract_refs or "nonempty Task 135 contractRefs", {"missing_refs": missing_refs}, EVENT_TYPES_PATH))

    after_knowledge = reward_core._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "knowledge_pointers", before_knowledge, after_knowledge, None))

    pending_downstream_obligations = [
        {"id": "story_5_6_cross_restart_continue_persistence", "story": "5-6", "status": "pending_downstream"},
        {"id": "story_5_7_windows_dual_path_and_manual_signoff", "story": "5-7", "status": "pending_downstream"},
        {"id": "manual:reward-visual-and-feel-signoff", "task_id": EXPECTED_CONSUMER_TASK_ID, "story": "5-7", "status": "pending_manual_signoff", "owner": "human_qa"},
    ]
    return {
        "ok": len(diagnostics) == start_len,
        "task_id": EXPECTED_CONSUMER_TASK_ID,
        "business_id": EXPECTED_BUSINESS_ID,
        "contract_refs_verified": contract_refs,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "pending_downstream_obligations": pending_downstream_obligations,
    }


def validate_adapter_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    return reward_core.validate_core_report_path(root, report_rel)


def write_adapter_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    return reward_core.write_core_report(root, report_rel, payload)


def verify_reward_thin_adapter(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    gdunit_report: str | None = None,
    chapter7_report: str | None = None,
) -> dict[str, Any]:
    """Execute fast read-only Story 5.5 verification covering AC-1 through AC-5."""
    root_resolved = observability._validate_root(root)
    pl_id = reward_core.validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, Any]] = []

    before_knowledge = reward_core._snapshot_knowledge_pointers(root_resolved)
    baseline_doc = reward_core._safe_read_json(root_resolved, reward_core.REWARD_SCOPE_BASELINE_PATH, diagnostics)
    baseline_digests: dict[str, str] = {}
    if isinstance(baseline_doc, dict):
        rgm = baseline_doc.get("reuse_gap_map")
        if isinstance(rgm, dict) and isinstance(rgm.get("tracked_file_digests"), list):
            for entry in rgm["tracked_file_digests"]:
                if isinstance(entry, dict) and isinstance(entry.get("path"), str) and isinstance(entry.get("normalized_digest"), str):
                    baseline_digests[entry["path"]] = entry["normalized_digest"]

    ac1, ctx, sources = _verify_ac1(root_resolved, pl_id, diagnostics)
    ac2, wiring = _verify_ac2(root_resolved, ctx, sources, baseline_digests, diagnostics)
    ac3 = _verify_ac3(root_resolved, sources, wiring, gdunit_report, chapter7_report, diagnostics)
    ac4 = _verify_ac4(root_resolved, sources, diagnostics)
    ac5 = _verify_ac5(root_resolved, ctx, before_knowledge, diagnostics)

    ok = len(diagnostics) == 0
    invariants_out = {"thin_adapter_verified": bool(ok), **INVARIANTS}
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "consumer_task_id": EXPECTED_CONSUMER_TASK_ID,
        "business_id": EXPECTED_BUSINESS_ID,
        "flow_id": EXPECTED_FLOW_ID,
        "logical_flow_key": EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_task135_origin_standalone_scene_and_thin_adapter": ac1,
        "ac2_manual_zones_assets_localization_and_bounded_scope": ac2,
        "ac3_fail_closed_bindings_and_evidence_tier_separation": ac3,
        "ac4_duplicate_submit_guard_and_session_handoff_to_5_6": ac4,
        "ac5_chapter7_slice_traceability_and_preserved_obligations": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
