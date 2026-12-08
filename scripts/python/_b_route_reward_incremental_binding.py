#!/usr/bin/env python3
"""Read-only Story 5.3 Reward incremental Task & Stage-4/5 binding verifier.

Verifies all five Story 5.3 acceptance criteria against formally published
B-route records, Taskmaster triplet, cumulative MVG baselines, M1 BCL-only
contracts, standalone Reward.tscn protected human zones, Stage-4/Stage-5
semantics, Chapter 5 readiness, Chapter 6 gate, and isolated replay/recovery/
anti-bypass probes without modifying any repository file.
"""
from __future__ import annotations

import atexit
import base64
import contextlib
import copy
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any
import xml.etree.ElementTree as ET

import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as commit_projection
import _b_route_consumer_alignment as alignment
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_records as records
import _b_route_stage5_obligations as s5_obligations
import _b_route_task_resolver as task_resolver
import account_b_route_sources as sources_cli
import check_b_route_chapter6_gate as ch6_gate_cli
import compile_b_route_tasks as comp_cli
import preview_b_route_task_changes as prev_cli
import reconcile_b_route_chapter5_readiness as ch5_readiness_cli
import validate_overlay_execution as overlay_exec

SCHEMA_VERSION = "newrouge.b-route-reward-incremental-binding.v1"
STORY_KEY_ID = "5-3-以存量增量路径承接真实任务和实施绑定"

DEFAULT_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
DEFAULT_ADOPTION_OPERATION_ID = "OP-reward-52-adopt-20261126"
DEFAULT_3C_OPERATION_ID = "OP-reward-53-3c-20261128"
DEFAULT_CH4_OPERATION_ID = "OP-reward-53-ch4-20261128"
DEFAULT_STAGE5_OPERATION_ID = "OP-reward-53-s5-20261128"

EXPECTED_FLOW_ID = "FLOW-52ab5bfcaf7946d99fa3b303b262a8a8"
EXPECTED_LOGICAL_FLOW_KEY = "combat-reward-return"
EXPECTED_SCENE_PATH = "Game.Godot/Scenes/Reward.tscn"
INCREMENTAL_GDD_PATH = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
OVERLAY_CONTRACTS_PATH = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md"
OVERLAY_SLICE_PATH = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Feature-Slice-M1-Warrior.md"
CORE_CSPROJ_PATH = "Game.Core/Game.Core.csproj"

CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
REWARD_SCOPE_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
TASKS_MASTER_PATH = ".taskmaster/tasks/tasks.json"
TASKS_BACK_PATH = ".taskmaster/tasks/tasks_back.json"
TASKS_GAMEPLAY_PATH = ".taskmaster/tasks/tasks_gameplay.json"
MVG_CRITICAL_PATH = "docs/testing/mvg/m1-critical.json"
MVG_FULL_PATH = "docs/testing/mvg/m1-full.json"
MVG_PILOT_PATH = "docs/testing/mvg/reward-pilot.json"

LEGACY_REWARD_TASK_IDS = (61, 83, 84, 85, 114, 115, 128)
LEGACY_MASTER_TASK_COUNT = 133
LEGACY_BACK_TASK_COUNT = 89
LEGACY_GAMEPLAY_TASK_COUNT = 124
LEGACY_DONE_COUNT = 127
LEGACY_CANCELLED_COUNT = 6

EXPECTED_PRODUCER_TASK_ID = 134
EXPECTED_CONSUMER_TASK_ID = 135
ALLOWED_GOVERNED_STATUSES = frozenset({"pending", "in-progress", "review", "done"})
REQUIRED_NON_TASK_SINKS = (
    "governance:b-route-reward-scope-verify",
    "manual:reward-visual-and-feel-signoff",
)
REQUIRED_COMMAND_IDS = (
    "reward-enter-and-lock-offers",
    "reward-confirm-command",
    "reward-skip-command",
    "reward-route-return-command",
    "reward-continue-load-validation-command",
)
REQUIRED_STATE_IDS = (
    "reward-offer-lock-state",
    "reward-presentation-snapshot-state",
    "reward-persistence-and-route-state",
)
REQUIRED_HUMAN_ZONES = ("animation", "art", "layout")
REQUIRED_MVG_TEST_IDS = (
    "combat-core",
    "combat-scene",
    "reward-core",
    "reward-input",
    "reward-idempotency",
    "reward-route",
)

KNOWLEDGE_POINTER_CANDIDATES = (
    "knowledge/current",
    "knowledge/last-known-good",
    "knowledge/latest.json",
)

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_FAKE_ID_RE = re.compile(
    r"(?:for[-_]?test\b|\bfake[-_a-z0-9]+|\bmock[-_a-z0-9]+)",
    re.IGNORECASE,
)
_GODOT_USING_RE = re.compile(r"^\s*using\s+(?:static\s+)?Godot(?:\b|\.)", re.MULTILINE)
_PREMATURE_WITNESS_MARKERS = (
    "fake_witness_task",
    "witness_task",
    "reward-scope-witness",
)

INVARIANTS: dict[str, bool] = {
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}

_CACHED_AC5_PROBE_TEMPLATE: tuple[Any, Path, dict[str, bytes], dict[str, Any]] | None = None


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _classify_read_exc(exc: BaseException) -> codec.ReasonCode:
    if isinstance(exc, FileNotFoundError):
        return codec.ReasonCode.FILE_NOT_FOUND
    if isinstance(exc, UnicodeDecodeError):
        return codec.ReasonCode.INVALID_UTF8
    if isinstance(exc, ValueError):
        return codec.ReasonCode.UNSAFE_PATH
    return codec.ReasonCode.READ_ERROR


def validate_id_arg(value: Any, name: str) -> str:
    if type(value) is not str or not value.strip() or value != value.strip() or not _ID_RE.fullmatch(value):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            name,
            f"safe nonempty identifier for --{name.replace('_', '-')}",
            value,
            None,
        ))
    return value


def _safe_path(root: Path, rel: str, *, allow_logs: bool = False) -> Path:
    target = inventory.safe_input(root, rel, allow_logs=allow_logs)
    observability._check_ancestors_no_reparse(root, target)
    if os.path.lexists(target):
        inventory.no_reparse(target)
    return target


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    target = _safe_path(root, rel, allow_logs=allow_logs)
    if not os.path.lexists(target):
        raise FileNotFoundError(rel)
    if not target.is_file():
        raise OSError(f"not a regular file: {rel}")
    return target.read_bytes()


def _safe_read_json(
    root: Path,
    rel: str,
    diagnostics: list[dict[str, Any]],
    *,
    allow_logs: bool = False,
    optional: bool = False,
) -> tuple[Any, str | None, bytes | None]:
    try:
        raw = _safe_read_bytes(root, rel, allow_logs=allow_logs)
    except FileNotFoundError:
        if optional:
            return None, None, None
        diagnostics.append(_diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            rel,
            "existing repository JSON file",
            "missing",
            rel,
        ))
        return None, None, None
    except (OSError, ValueError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.PATH,
            rel,
            "readable non-reparse repository JSON file",
            str(exc)[:200],
            rel,
        ))
        return None, None, None
    try:
        doc = codec.strict_json_loads(raw)
    except codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = rel
        if d.get("resume_ref") is None:
            d["resume_ref"] = rel
        diagnostics.append(d)
        return None, codec.raw_digest(raw), raw
    return doc, codec.raw_digest(raw), raw


def _encode_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _write_temp_file(base: Path, rel: str, data: bytes) -> Path:
    dest = base.joinpath(*rel.split("/"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def _invoke_cli_json(fn: Any, argv: list[str]) -> tuple[int, dict[str, Any] | None]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(argv)
    raw_out = buf.getvalue().strip()
    if not raw_out:
        return rc, None
    try:
        parsed = codec.strict_json_loads(raw_out.encode("utf-8"))
        if type(parsed) is dict:
            return rc, parsed
    except codec.CodecError:
        pass
    return rc, None


def _snapshot_knowledge_pointers(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in KNOWLEDGE_POINTER_CANDIDATES:
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=False)
            snap[rel] = codec.raw_digest(raw)
        except (OSError, ValueError):
            snap[rel] = None
    return snap


# ---------------------------------------------------------------------------
# AC-1: Legacy 133 Preservation, Cumulative MVG Retention & Real-Gap B Tasks
# ---------------------------------------------------------------------------

def _verify_ac1_incremental_gap_and_legacy_preservation(
    root: Path,
    plan_id: str,
    origins_doc: dict[str, Any] | None,
    b1_doc: dict[str, Any] | None,
    b2_doc: dict[str, Any] | None,
    active_binding_doc: dict[str, Any] | None,
    manifests_by_path: dict[str, dict[str, Any]],
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[int, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[int], bool]:
    start_len = len(diagnostics)

    master_doc, _, _ = _safe_read_json(root, TASKS_MASTER_PATH, diagnostics)
    back_doc, _, _ = _safe_read_json(root, TASKS_BACK_PATH, diagnostics)
    gameplay_doc, _, _ = _safe_read_json(root, TASKS_GAMEPLAY_PATH, diagnostics)

    master_rows = (
        ((master_doc.get("master") or {}).get("tasks") or [])
        if type(master_doc) is dict and type(master_doc.get("master")) is dict
        else []
    )
    back_rows = back_doc if type(back_doc) is list else []
    gameplay_rows = gameplay_doc if type(gameplay_doc) is list else []

    master_by_id: dict[int, dict[str, Any]] = {
        r["id"]: r for r in master_rows if type(r) is dict and type(r.get("id")) is int
    }
    back_by_tid: dict[int, dict[str, Any]] = {
        r["taskmaster_id"]: r for r in back_rows if type(r) is dict and type(r.get("taskmaster_id")) is int
    }
    gameplay_by_tid: dict[int, dict[str, Any]] = {
        r["taskmaster_id"]: r for r in gameplay_rows if type(r) is dict and type(r.get("taskmaster_id")) is int
    }

    legacy_ids = sorted(tid for tid in master_by_id if 1 <= tid <= LEGACY_MASTER_TASK_COUNT)
    legacy_done = sum(1 for tid in legacy_ids if master_by_id[tid].get("status") == "done")
    legacy_cancelled = sum(1 for tid in legacy_ids if master_by_id[tid].get("status") == "cancelled")
    legacy_back_count = sum(1 for tid in back_by_tid if 1 <= tid <= LEGACY_MASTER_TASK_COUNT)
    legacy_gameplay_count = sum(1 for tid in gameplay_by_tid if 1 <= tid <= LEGACY_MASTER_TASK_COUNT)

    witness_hits: list[int] = []
    for tid in legacy_ids:
        row_l = json.dumps(master_by_id[tid], ensure_ascii=True).lower()
        if any(m in row_l for m in _PREMATURE_WITNESS_MARKERS):
            witness_hits.append(tid)

    legacy_133_intact = (
        legacy_ids == list(range(1, LEGACY_MASTER_TASK_COUNT + 1))
        and legacy_done == LEGACY_DONE_COUNT
        and legacy_cancelled == LEGACY_CANCELLED_COUNT
        and legacy_back_count == LEGACY_BACK_TASK_COUNT
        and legacy_gameplay_count == LEGACY_GAMEPLAY_TASK_COUNT
        and not witness_hits
    )
    if not legacy_133_intact:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            TASKS_MASTER_PATH,
            {
                "legacy_master_count": LEGACY_MASTER_TASK_COUNT,
                "legacy_done": LEGACY_DONE_COUNT,
                "legacy_cancelled": LEGACY_CANCELLED_COUNT,
                "legacy_back_count": LEGACY_BACK_TASK_COUNT,
                "legacy_gameplay_count": LEGACY_GAMEPLAY_TASK_COUNT,
                "witness_hits": [],
            },
            {
                "legacy_master_count": len(legacy_ids),
                "legacy_done": legacy_done,
                "legacy_cancelled": legacy_cancelled,
                "legacy_back_count": legacy_back_count,
                "legacy_gameplay_count": legacy_gameplay_count,
                "witness_hits": witness_hits,
            },
            TASKS_MASTER_PATH,
        ))

    origins_tids = {
        r.get("task_id")
        for r in ((origins_doc.get("tasks") or []) if type(origins_doc) is dict else [])
        if type(r) is dict and type(r.get("task_id")) is int
    }
    legacy_reward_preserved = True
    for rtid in LEGACY_REWARD_TASK_IDS:
        mrow = master_by_id.get(rtid)
        if not isinstance(mrow, dict) or mrow.get("status") != "done" or rtid in origins_tids:
            legacy_reward_preserved = False
            break
        if rtid != 61 and rtid not in back_by_tid:
            legacy_reward_preserved = False
            break
        if rtid not in gameplay_by_tid:
            legacy_reward_preserved = False
            break
    if not legacy_reward_preserved:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "legacy_reward_tasks",
            {"ids": list(LEGACY_REWARD_TASK_IDS), "status": "done", "rewritten_in_b_origins": False},
            {"rewritten_ids": sorted(set(LEGACY_REWARD_TASK_IDS) & origins_tids)},
            TASKS_MASTER_PATH,
        ))

    # Cumulative MVG retention across m1-critical.json, m1-full.json, reward-pilot.json
    mvg_preserved = True
    for mpath in (MVG_CRITICAL_PATH, MVG_FULL_PATH, MVG_PILOT_PATH):
        mdoc = manifests_by_path.get(mpath)
        if not isinstance(mdoc, dict):
            mvg_preserved = False
            continue
        flows = {
            f.get("id"): f
            for f in (mdoc.get("flows") or [])
            if isinstance(f, dict) and type(f.get("id")) is str
        }
        if mpath == MVG_PILOT_PATH:
            if "reward-claim-and-return" not in flows:
                mvg_preserved = False
                continue
            pilot_tests = set(flows["reward-claim-and-return"].get("test_ids") or [])
            if not {"reward-core", "reward-input", "reward-idempotency"}.issubset(pilot_tests):
                mvg_preserved = False
        else:
            if EXPECTED_LOGICAL_FLOW_KEY not in flows:
                mvg_preserved = False
                continue
            if mpath == MVG_FULL_PATH:
                f_tests = set(flows[EXPECTED_LOGICAL_FLOW_KEY].get("test_ids") or [])
                if not set(REQUIRED_MVG_TEST_IDS).issubset(f_tests):
                    mvg_preserved = False
    if not mvg_preserved:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            MVG_FULL_PATH,
            {"flow": EXPECTED_LOGICAL_FLOW_KEY, "required_tests": list(REQUIRED_MVG_TEST_IDS)},
            {"loaded_manifests": sorted(manifests_by_path)},
            MVG_FULL_PATH,
        ))

    # Real-gap B-origin tasks mapped to plan_id across 1.json, 2.json, and active Stage-5 binding
    bindings_clean = True
    for b_idx, bdoc in enumerate((b1_doc, b2_doc, active_binding_doc), start=1):
        if type(bdoc) is not dict or type(bdoc.get("task_mappings")) is not list:
            bindings_clean = False
            continue
        tmaps = bdoc["task_mappings"]
        if len(tmaps) == 0 or len(tmaps) == 4:
            bindings_clean = False
        for tm in tmaps:
            if type(tm) is not dict or type(tm.get("task_id")) is not int or tm["task_id"] <= LEGACY_MASTER_TASK_COUNT:
                bindings_clean = False

    # Verify legacy 1..133 reference tasks match committed Story 5.1 reward-scope-baseline.v1.json
    baseline_doc, _, _ = _safe_read_json(root, REWARD_SCOPE_BASELINE_PATH, diagnostics, allow_logs=False)
    baseline_ref_slice_ok = False
    if type(baseline_doc) is dict:
        ref_block = ((baseline_doc.get("reuse_gap_map") or {}).get("inspection_reference_tasks") or {})
        ref_entries = ref_block.get("entries") if type(ref_block) is dict else None
        if type(ref_entries) is list and len(ref_entries) == len(LEGACY_REWARD_TASK_IDS):
            expected_pairs = [
                (e.get("task_id"), e.get("master_status"))
                for e in ref_entries
                if type(e) is dict
            ]
            actual_pairs = [
                (rtid, (master_by_id.get(rtid) or {}).get("status"))
                for rtid in LEGACY_REWARD_TASK_IDS
            ]
            baseline_ref_slice_ok = (
                expected_pairs == actual_pairs
                and [tid for tid, _ in expected_pairs] == list(LEGACY_REWARD_TASK_IDS)
            )
    if not baseline_ref_slice_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            REWARD_SCOPE_BASELINE_PATH,
            {"reference_tasks": list(LEGACY_REWARD_TASK_IDS), "matches_committed_baseline": True},
            {"baseline_ref_slice_ok": baseline_ref_slice_ok},
            REWARD_SCOPE_BASELINE_PATH,
        ))

    mapped_b_tids = sorted(
        m["task_id"]
        for m in ((active_binding_doc.get("task_mappings") or []) if isinstance(active_binding_doc, dict) else [])
        if isinstance(m, dict) and type(m.get("task_id")) is int
    )
    not_mechanical_four_split = len(mapped_b_tids) == 2 and len(mapped_b_tids) != 4 and bindings_clean
    prod_ok = (
        EXPECTED_PRODUCER_TASK_ID in mapped_b_tids
        and EXPECTED_PRODUCER_TASK_ID in master_by_id
        and (EXPECTED_PRODUCER_TASK_ID in back_by_tid or EXPECTED_PRODUCER_TASK_ID in gameplay_by_tid)
        and master_by_id[EXPECTED_PRODUCER_TASK_ID].get("status") in ALLOWED_GOVERNED_STATUSES
        and set(master_by_id[EXPECTED_PRODUCER_TASK_ID].get("dependencies") or []) >= {84, 114}
    )
    cons_ok = (
        EXPECTED_CONSUMER_TASK_ID in mapped_b_tids
        and EXPECTED_CONSUMER_TASK_ID in master_by_id
        and EXPECTED_CONSUMER_TASK_ID in gameplay_by_tid
        and master_by_id[EXPECTED_CONSUMER_TASK_ID].get("status") in ALLOWED_GOVERNED_STATUSES
        and set(master_by_id[EXPECTED_CONSUMER_TASK_ID].get("dependencies") or []) >= {61, 83, 85, 115, 128, EXPECTED_PRODUCER_TASK_ID}
    )
    if not (not_mechanical_four_split and prod_ok and cons_ok):
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.BUNDLE,
            plan_id,
            {
                "incremental_b_task_ids": [EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID],
                "not_mechanical_four_split": True,
                "producer_in_view": True,
                "consumer_in_gameplay": True,
            },
            {
                "mapped_b_task_ids": mapped_b_tids,
                "bindings_clean": bindings_clean,
                "producer_ok": prod_ok,
                "consumer_ok": cons_ok,
            },
            ORIGINS_PATH,
        ))

    ac1_old_done_guards_ok = bool(bindings_clean and baseline_ref_slice_ok and legacy_reward_preserved)
    return (
        {
            "ok": len(diagnostics) == start_len,
            "legacy_master_count": len(legacy_ids),
            "legacy_done_count": legacy_done,
            "legacy_cancelled_count": legacy_cancelled,
            "legacy_reward_reference_ids": list(LEGACY_REWARD_TASK_IDS),
            "legacy_reward_preserved": legacy_reward_preserved,
            "baseline_reference_slice_verified": baseline_ref_slice_ok,
            "bindings_no_four_split_no_legacy_rewrite": bindings_clean,
            "mvg_baselines_preserved": mvg_preserved,
            "incremental_b_task_ids": mapped_b_tids,
            "incremental_task_count": len(mapped_b_tids),
            "not_mechanical_four_split": not_mechanical_four_split,
            "old_done_satisfies_new_obligations": not ac1_old_done_guards_ok,
        },
        master_by_id,
        back_rows,
        gameplay_rows,
        mapped_b_tids,
        ac1_old_done_guards_ok,
    )


# ---------------------------------------------------------------------------
# AC-2: Shared Publication, Flow/Requirement Keys & Dual-Path Lineage
# ---------------------------------------------------------------------------

def _verify_ac2_dual_lineage_and_shared_publication(
    root: Path,
    plan_id: str,
    adoption_op_id: str,
    compile_op_id: str,
    ch4_op_id: str,
    s5_op_id: str,
    diagnostics: list[dict[str, Any]],
    *,
    iset_by_tid: dict[int, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    start_len = len(diagnostics)

    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    b1_rel = f"docs/planning/b-route/bindings/{plan_id}/1.json"
    b2_rel = f"docs/planning/b-route/bindings/{plan_id}/2.json"
    b3_rel = f"docs/planning/b-route/bindings/{plan_id}/3.json"
    adopt_rel = f"docs/planning/b-route/commits/{adoption_op_id}.json"
    c3c_rel = f"docs/planning/b-route/commits/{compile_op_id}.json"
    ch4_rel = f"docs/planning/b-route/commits/{ch4_op_id}.json"
    s5_rel = f"docs/planning/b-route/commits/{s5_op_id}.json"

    formal_rels = (
        CATALOG_PATH,
        POLICY_PATH,
        ORIGINS_PATH,
        plan_rel,
        b1_rel,
        b2_rel,
        b3_rel,
        adopt_rel,
        c3c_rel,
        ch4_rel,
        s5_rel,
    )
    loaded: dict[str, Any] = {}
    record_digests: dict[str, str | None] = {}
    schema_valid: dict[str, bool] = {}

    for rel in formal_rels:
        doc, dg, raw = _safe_read_json(root, rel, diagnostics, allow_logs=False)
        loaded[rel] = doc
        record_digests[rel] = dg
        if raw is not None:
            chk = records.validate_record(raw, path=rel)
            schema_valid[rel] = bool(chk.ok)
            if not chk.ok and chk.diagnostic is not None:
                diagnostics.append(chk.diagnostic.to_dict())
        else:
            schema_valid[rel] = False

    cat_doc = loaded.get(CATALOG_PATH)
    origins_doc = loaded.get(ORIGINS_PATH)
    plan_doc = loaded.get(plan_rel)
    b1_doc = loaded.get(b1_rel)
    b2_doc = loaded.get(b2_rel)
    b3_doc = loaded.get(b3_rel)
    adopt_doc = loaded.get(adopt_rel)
    c3c_doc = loaded.get(c3c_rel)
    ch4_doc = loaded.get(ch4_rel)
    s5_doc = loaded.get(s5_rel)

    # Active Stage-5 binding in catalog (revision >= 3, forward-compatible if later stories bump revision)
    active_binding_doc = b3_doc
    active_binding_rel = b3_rel
    if isinstance(cat_doc, dict):
        for sh in cat_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            for bref in sh.get("binding_refs") or []:
                if isinstance(bref, dict) and bref.get("entity_id") == plan_id and type(bref.get("path")) is str:
                    if bref["path"] != b3_rel:
                        active_binding_rel = bref["path"]
                        extra_b, _, extra_raw = _safe_read_json(root, active_binding_rel, diagnostics, allow_logs=False)
                        if extra_raw is not None:
                            chk_e = records.validate_record(extra_raw, path=active_binding_rel)
                            if not chk_e.ok and chk_e.diagnostic is not None:
                                diagnostics.append(chk_e.diagnostic.to_dict())
                        if isinstance(extra_b, dict):
                            active_binding_doc = extra_b
                    break

    stages_ok = (
        isinstance(b1_doc, dict) and b1_doc.get("stage") == "3C" and b1_doc.get("binding_revision") == 1
        and isinstance(b2_doc, dict) and b2_doc.get("stage") == "4" and b2_doc.get("binding_revision") == 2
        and isinstance(b3_doc, dict) and b3_doc.get("stage") == "5" and b3_doc.get("binding_revision") == 3
        and isinstance(active_binding_doc, dict) and active_binding_doc.get("stage") == "5"
        and isinstance(cat_doc, dict) and type(cat_doc.get("revision")) is int and cat_doc["revision"] >= 4
        and isinstance(origins_doc, dict) and type(origins_doc.get("revision")) is int and origins_doc["revision"] >= 3
    )
    if not stages_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.REVISION_MISMATCH,
            codec.Stage.BUNDLE,
            plan_id,
            {"b1_stage": "3C", "b2_stage": "4", "b3_stage": "5", "catalog_revision_min": 4, "origins_revision_min": 3},
            {
                "b1_stage": (b1_doc or {}).get("stage") if isinstance(b1_doc, dict) else None,
                "b2_stage": (b2_doc or {}).get("stage") if isinstance(b2_doc, dict) else None,
                "b3_stage": (b3_doc or {}).get("stage") if isinstance(b3_doc, dict) else None,
                "catalog_revision": (cat_doc or {}).get("revision") if isinstance(cat_doc, dict) else None,
                "origins_revision": (origins_doc or {}).get("revision") if isinstance(origins_doc, dict) else None,
            },
            CATALOG_PATH,
        ))

    # Single Flow identity & Requirement verification/route membership preservation
    flow_defs = ((plan_doc or {}).get("definitions") or {}).get("flows") or [] if isinstance(plan_doc, dict) else []
    cat_flow_owners = [
        r for r in ((cat_doc or {}).get("definition_owners") or [])
        if isinstance(r, dict) and r.get("kind") == "flow" and (r.get("plan_ref") or {}).get("entity_id") == plan_id
    ] if isinstance(cat_doc, dict) else []
    single_flow_preserved = (
        len(flow_defs) == 1
        and flow_defs[0].get("id") == EXPECTED_FLOW_ID
        and len(cat_flow_owners) == 1
        and cat_flow_owners[0].get("definition_id") == EXPECTED_FLOW_ID
        and EXPECTED_LOGICAL_FLOW_KEY in json.dumps(plan_doc, ensure_ascii=True)
    )
    if not single_flow_preserved:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            plan_id,
            {"single_flow_id": EXPECTED_FLOW_ID, "logical_flow": EXPECTED_LOGICAL_FLOW_KEY},
            {"plan_flows": [f.get("id") for f in flow_defs if isinstance(f, dict)], "catalog_flow_owners": cat_flow_owners},
            plan_rel,
        ))

    req_verif = (plan_doc or {}).get("requirement_verification") or [] if isinstance(plan_doc, dict) else []
    route_members = (plan_doc or {}).get("requirement_route_memberships") or [] if isinstance(plan_doc, dict) else []
    plan_reqs = {r.get("requirement_id") for r in req_verif if isinstance(r, dict) and r.get("requirement_id")}
    sinks_present = {r.get("sink_id") for r in req_verif if isinstance(r, dict) and r.get("sink_id")}
    b_Reqs_3c = {
        rid for m in ((b1_doc or {}).get("task_mappings") or []) if isinstance(m, dict) for rid in (m.get("requirement_ids") or [])
    }
    b_Reqs_s5 = {
        rid for m in ((active_binding_doc or {}).get("task_mappings") or []) if isinstance(m, dict) for rid in (m.get("requirement_ids") or [])
    }
    membership_consistent = (
        len(plan_reqs) == 9
        and len(route_members) == 6
        and set(REQUIRED_NON_TASK_SINKS).issubset(sinks_present)
        and b_Reqs_3c == plan_reqs
        and b_Reqs_s5 == plan_reqs
    )
    if not membership_consistent:
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.BUNDLE,
            plan_id,
            {"requirement_count": 9, "route_memberships": 6, "sinks": list(REQUIRED_NON_TASK_SINKS)},
            {"plan_reqs": len(plan_reqs), "b3c_reqs": len(b_Reqs_3c), "bs5_reqs": len(b_Reqs_s5), "sinks": sorted(sinks_present)},
            b3_rel,
        ))

    # Reverse task_index & Story 3.3 resolve_task_origin parity
    origin_res_summary: dict[str, Any] = {}
    applicable_digests: set[str] = set()
    task_index_by_tid = {
        r["task_id"]: r
        for r in ((cat_doc or {}).get("task_index") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    } if isinstance(cat_doc, dict) else {}
    origins_by_tid = {
        r["task_id"]: r
        for r in ((origins_doc or {}).get("tasks") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    } if isinstance(origins_doc, dict) else {}

    origin_parity_ok = True
    for tid in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
        if tid not in task_index_by_tid or tid not in origins_by_tid:
            origin_parity_ok = False
            continue
        if task_index_by_tid[tid].get("plan_refs") != origins_by_tid[tid].get("plan_refs"):
            origin_parity_ok = False
        if task_index_by_tid[tid].get("binding_refs") != origins_by_tid[tid].get("binding_refs"):
            origin_parity_ok = False
        cached_iset = iset_by_tid.get(tid) if isinstance(iset_by_tid, dict) else None
        if isinstance(cached_iset, dict) and cached_iset.get("ok") is True and cached_iset.get("stable") is True:
            res_plan_ids = sorted({
                item["details"]["plan_id"]
                for item in (cached_iset.get("items") or [])
                if isinstance(item, dict)
                and item.get("category") == "plan"
                and isinstance(item.get("details"), dict)
                and type(item["details"].get("plan_id")) is str
            })
            res_ok = True
            res_stable = True
            res_route = cached_iset.get("route")
            app_dg = cached_iset.get("applicable_set_digest")
        else:
            res = task_resolver.resolve_task_origin(root, tid)
            res_plan_ids = [
                p.get("entity_id")
                for p in (res.get("plan_refs") or [])
                if isinstance(p, dict) and type(p.get("entity_id")) is str
            ]
            res_ok = res.get("ok") is True
            res_stable = res.get("stable") is True
            res_route = res.get("route")
            app_dg = res.get("applicable_set_digest")
        origin_res_summary[str(tid)] = {
            "ok": res_ok,
            "stable": res_stable,
            "route": res_route,
            "applicable_plan_ids": res_plan_ids,
            "applicable_set_digest": app_dg,
        }
        if not (res_ok and res_stable and res_route == "B"):
            origin_parity_ok = False
        if res_plan_ids != [plan_id]:
            origin_parity_ok = False
        if type(app_dg) is str and app_dg.startswith("sha256:"):
            applicable_digests.add(app_dg)
        else:
            origin_parity_ok = False

    if not origin_parity_ok or len(applicable_digests) < 1:
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.BUNDLE,
            "task_origin_parity",
            {"tasks": [EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID], "route": "B", "consistent_applicable_set": True},
            {"origin_res": origin_res_summary, "unique_applicable_digests": len(applicable_digests)},
            ORIGINS_PATH,
        ))

    # Dual-path lineage proof: Path 1 (pre-Task rev 1) -> Path 2 (incremental rev 2..4)
    pre_task_ok = (
        isinstance(adopt_doc, dict)
        and adopt_doc.get("operation_id") == adoption_op_id
        and adopt_doc.get("revision") == 1
        and adopt_doc.get("binding_refs") == []
        and not any(isinstance(s, str) and s.startswith("task:") for s in (adopt_doc.get("scopes") or []))
        and not any(
            isinstance(t, dict) and str(t.get("path") or "").startswith(".taskmaster/")
            for t in (adopt_doc.get("targets") or [])
        )
    )
    post_adoption_ok = (
        isinstance(c3c_doc, dict)
        and any(t.get("verification_mode") == "task_definition_projection" for t in (c3c_doc.get("targets") or []) if isinstance(t, dict))
        and f"task:{EXPECTED_PRODUCER_TASK_ID}" in (c3c_doc.get("scopes") or [])
        and f"task:{EXPECTED_CONSUMER_TASK_ID}" in (c3c_doc.get("scopes") or [])
        and isinstance(ch4_doc, dict)
        and any(b.get("path") == b2_rel for b in (ch4_doc.get("binding_refs") or []) if isinstance(b, dict))
        and isinstance(s5_doc, dict)
        and any(b.get("path") == b3_rel for b in (s5_doc.get("binding_refs") or []) if isinstance(b, dict))
    )
    if not (pre_task_ok and post_adoption_ok):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "dual_lineage",
            {"pre_task_adoption_verified": True, "post_adoption_incremental_verified": True},
            {"pre_task_adoption_verified": pre_task_ok, "post_adoption_incremental_verified": post_adoption_ok},
            CATALOG_PATH,
        ))

    return (
        {
            "ok": len(diagnostics) == start_len,
            "record_digests": record_digests,
            "schema_valid": schema_valid,
            "single_flow_preserved": single_flow_preserved,
            "membership_consistent": membership_consistent,
            "origin_resolution": origin_res_summary,
            "pre_task_lineage_verified": pre_task_ok,
            "post_adoption_incremental_lineage_verified": post_adoption_ok,
            "active_stage5_binding_path": active_binding_rel,
        },
        {
            "catalog": cat_doc,
            "origins": origins_doc,
            "plan": plan_doc,
            "b1": b1_doc,
            "b2": b2_doc,
            "b3": b3_doc,
            "active_binding": active_binding_doc,
            "active_stage5_binding_path": active_binding_rel,
            "ch4_receipt": ch4_doc,
        },
    )


# ---------------------------------------------------------------------------
# AC-3: Stage-4 Production Boundary, M1 BCL-Only Reuse & Protected Human Zones
# ---------------------------------------------------------------------------

def _verify_ac3_stage4_production_boundary_and_bcl_reuse(
    root: Path,
    plan_doc: dict[str, Any] | None,
    b2_doc: dict[str, Any] | None,
    active_binding_doc: dict[str, Any] | None,
    ch4_receipt: dict[str, Any] | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    if not isinstance(plan_doc, dict) or not isinstance(b2_doc, dict) or not isinstance(active_binding_doc, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.BUNDLE,
            "stage4_inputs",
            "valid plan, stage-4 binding, and active stage-5 binding",
            "missing",
            None,
        ))
        return {"ok": False}

    sem4: dict[str, Any] | None = None
    sem4_on_s5_ok = False
    try:
        sem4 = ch4_binding.extract_stage4_semantics(plan_doc, b2_doc)
        sem4_s5 = ch4_binding.extract_stage4_semantics(plan_doc, active_binding_doc)
        sem4_on_s5_ok = isinstance(sem4_s5, dict) and len(sem4_s5.get("commands") or []) >= 5
    except codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return {"ok": False}

    cmds_by_id = {c["id"]: c for c in sem4.get("commands", [])}
    states_by_id = {s["id"]: s for s in sem4.get("read_only_states", [])}
    adapters = sem4.get("adapters", [])
    bindings_list = sem4.get("bindings", [])
    scenes = sem4.get("scenes_and_resources", [])
    ui_slice = sem4.get("ui_slice", {})

    def _is_valid_cmd_entry(cid: str, c: dict[str, Any]) -> bool:
        if _FAKE_ID_RE.search(str(c.get("expected_type") or "")):
            return False
        if EXPECTED_PRODUCER_TASK_ID not in (c.get("responsible_task_ids") or []):
            return False
        if cid.startswith("command:") and cid.removeprefix("command:") in REQUIRED_COMMAND_IDS and not c.get("owner"):
            return True
        return c.get("owner") == "RewardProductionStateOwner"

    def _is_valid_state_entry(sid: str, s: dict[str, Any]) -> bool:
        if sid.startswith("state:") and sid.removeprefix("state:") in REQUIRED_STATE_IDS and not s.get("single_owner"):
            return EXPECTED_PRODUCER_TASK_ID in (s.get("responsible_task_ids") or [])
        return (
            s.get("single_owner") == "RewardProductionStateOwner"
            and {"adapter", "ui"}.issubset(set(s.get("forbidden_direct_writers") or []))
        )

    cmds_ok = (
        set(REQUIRED_COMMAND_IDS).issubset(set(cmds_by_id))
        and all(cmds_by_id[cid].get("owner") == "RewardProductionStateOwner" for cid in REQUIRED_COMMAND_IDS if cid in cmds_by_id)
        and all(_is_valid_cmd_entry(cid, c) for cid, c in cmds_by_id.items())
    )
    states_ok = (
        set(REQUIRED_STATE_IDS).issubset(set(states_by_id))
        and all(
            states_by_id[sid].get("single_owner") == "RewardProductionStateOwner"
            and {"adapter", "ui"}.issubset(set(states_by_id[sid].get("forbidden_direct_writers") or []))
            for sid in REQUIRED_STATE_IDS
            if sid in states_by_id
        )
        and all(_is_valid_state_entry(sid, s) for sid, s in states_by_id.items())
    )
    adapters_ok = (
        len(adapters) >= 1
        and all(
            a.get("forbidden_arbitration") is True
            and bool(str(a.get("lifecycle_spec") or "").strip())
            and EXPECTED_CONSUMER_TASK_ID in (a.get("responsible_task_ids") or [])
            for a in adapters
        )
    )
    controls = [
        ct
        for b in bindings_list
        for ct in (b.get("control_to_target") or [])
        if isinstance(ct, dict)
    ]
    bindings_ok = (
        len(controls) >= 4
        and all(
            ct.get("direct_state_write") is False
            and ct.get("via_command") in cmds_by_id
            and ct.get("reads_state") in states_by_id
            and ct.get("target_resource") == EXPECTED_SCENE_PATH
            for ct in controls
        )
    )
    human_zones_ok = (
        ui_slice.get("applicable") is True
        and ui_slice.get("chapter7_required") is True
        and set(REQUIRED_HUMAN_ZONES).issubset(set(ui_slice.get("human_zones") or []))
        and bool(ui_slice.get("inputs"))
        and bool(ui_slice.get("methods"))
        and bool(ui_slice.get("wiring"))
    )

    scene_exists_valid = False
    try:
        scene_text = _safe_read_bytes(root, EXPECTED_SCENE_PATH).decode("utf-8", errors="strict")
        scene_exists_valid = (
            "[gd_scene" in scene_text
            and 'name="RewardScene"' in scene_text
            and 'type="Control"' in scene_text
            and len(scenes) >= 1
        )
    except (OSError, UnicodeDecodeError, ValueError):
        scene_exists_valid = False

    # Verify BCL-only purity on Game.Core/Game.Core.csproj and Game.Core/Contracts/**/*.cs
    bcl_only_ok = True
    godot_hits: list[str] = []
    try:
        csproj_text = _safe_read_bytes(root, CORE_CSPROJ_PATH).decode("utf-8", errors="strict")
        csproj_root = ET.fromstring(csproj_text)
        ref_tags = {"PackageReference", "ProjectReference", "Reference"}
        for elem in csproj_root.iter():
            local_tag = elem.tag.rsplit("}", 1)[-1] if "}" in elem.tag else elem.tag
            if local_tag not in ref_tags:
                continue
            for attr_name in ("Include", "Update"):
                attr_val = elem.attrib.get(attr_name, "")
                if "godot" in attr_val.lower():
                    bcl_only_ok = False
                    godot_hits.append(f"{CORE_CSPROJ_PATH}:{local_tag}:{attr_val}")
    except (OSError, UnicodeDecodeError, ValueError, ET.ParseError):
        bcl_only_ok = False
        godot_hits.append(CORE_CSPROJ_PATH)

    contract_file_count = 0
    try:
        contracts_dir = _safe_path(root, "Game.Core/Contracts")
        observability._check_ancestors_no_reparse(root, contracts_dir)
        if os.path.lexists(contracts_dir):
            inventory.no_reparse(contracts_dir)
        if contracts_dir.is_dir():
            for rel_cs in _iter_safe_rel_files(root, "Game.Core/Contracts", suffix=".cs", recursive=True):
                contract_file_count += 1
                cs_text = _safe_read_bytes(root, rel_cs, allow_logs=False).decode("utf-8", errors="strict")
                if _GODOT_USING_RE.search(cs_text):
                    bcl_only_ok = False
                    godot_hits.append(rel_cs)
        else:
            bcl_only_ok = False
    except (OSError, UnicodeDecodeError, ValueError):
        bcl_only_ok = False
        godot_hits.append("Game.Core/Contracts")

    ch4_target_paths = [
        t.get("path")
        for t in ((ch4_receipt or {}).get("targets") or [])
        if isinstance(t, dict) and type(t.get("path")) is str
    ]
    no_gratuitous_dto = not any(p.startswith("Game.Core/Contracts/") for p in ch4_target_paths)

    if not (
        sem4_on_s5_ok
        and cmds_ok
        and states_ok
        and adapters_ok
        and bindings_ok
        and human_zones_ok
        and scene_exists_valid
        and bcl_only_ok
        and no_gratuitous_dto
    ):
        diagnostics.append(_diag(
            codec.ReasonCode.SEMANTIC_ERROR,
            codec.Stage.CONTENT,
            "stage4_boundary",
            {
                "sem4_preserved_in_stage5": True,
                "commands_ok": True,
                "states_ok": True,
                "adapters_ok": True,
                "bindings_ok": True,
                "human_zones_ok": True,
                "scene_exists_valid": True,
                "bcl_only_ok": True,
                "no_gratuitous_dto": True,
            },
            {
                "sem4_preserved_in_stage5": sem4_on_s5_ok,
                "commands_ok": cmds_ok,
                "states_ok": states_ok,
                "adapters_ok": adapters_ok,
                "bindings_ok": bindings_ok,
                "human_zones_ok": human_zones_ok,
                "scene_exists_valid": scene_exists_valid,
                "bcl_only_ok": bcl_only_ok,
                "godot_hits": godot_hits,
                "no_gratuitous_dto": no_gratuitous_dto,
            },
            f"docs/planning/b-route/bindings/{plan_doc.get('plan_id')}/2.json",
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "command_ids": sorted(cmds_by_id),
        "state_ids": sorted(states_by_id),
        "single_state_owner": "RewardProductionStateOwner",
        "adapter_count": len(adapters),
        "control_binding_count": len(controls),
        "protected_human_zones": sorted(ui_slice.get("human_zones") or []),
        "scene_verified": scene_exists_valid,
        "bcl_only_verified": bcl_only_ok,
        "contract_file_count": contract_file_count,
        "zero_gratuitous_new_dtos": no_gratuitous_dto,
        "stage4_preserved_in_stage5": sem4_on_s5_ok,
    }


# ---------------------------------------------------------------------------
# AC-4: Stage-5 Semantics, Chapter 5 Readiness, Chapter 6 Gate & Negative Probes
# ---------------------------------------------------------------------------

_SKIP_DIR_NAMES = frozenset({"bin", "obj", "__pycache__", ".godot", ".import"})
_SKIP_FILE_SUFFIXES = frozenset({".uid", ".import", ".pyc"})


def _iter_safe_rel_files(
    root: Path,
    rel_dir: str,
    *,
    suffix: str | None = None,
    prefix: str | None = None,
    recursive: bool = True,
) -> list[str]:
    """Walk a bounded relative directory with ancestor + entry no_reparse checks."""
    base_dir = _safe_path(root, rel_dir, allow_logs=False)
    observability._check_ancestors_no_reparse(root, base_dir)
    if not os.path.lexists(base_dir):
        return []
    inventory.no_reparse(base_dir)
    if not base_dir.is_dir():
        return []

    found: list[str] = []
    stack: list[Path] = [base_dir]
    while stack:
        current = stack.pop()
        entries = sorted(os.scandir(current), key=lambda e: e.name)
        subdirs: list[Path] = []
        for entry in entries:
            epath = Path(entry.path)
            inventory.no_reparse(epath)
            if entry.is_dir(follow_symlinks=False):
                if recursive and entry.name not in _SKIP_DIR_NAMES:
                    subdirs.append(epath)
                continue
            if not entry.is_file(follow_symlinks=False):
                continue
            if epath.suffix in _SKIP_FILE_SUFFIXES:
                continue
            if suffix is not None and not entry.name.endswith(suffix):
                continue
            if prefix is not None and not entry.name.startswith(prefix):
                continue
            found.append(epath.relative_to(root).as_posix())
        for sd in reversed(subdirs):
            stack.append(sd)
    found.sort()
    return found


def _norm_rel(raw: str) -> str:
    norm = raw.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _collect_nested_ref_paths(node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("files", "authority", "targets") and isinstance(v, list):
                for item in v:
                    if isinstance(item, dict) and type(item.get("path")) is str:
                        norm = _norm_rel(item["path"])
                        if norm and not norm.startswith("logs/"):
                            out.add(norm)
            _collect_nested_ref_paths(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_nested_ref_paths(item, out)


def _seed_clean_stage5_workspace(source_root: Path, dest_root: Path, plan_id: str) -> None:
    """Copy ONLY formal governed non-log authorities into dest_root with strict no_reparse safety."""
    copied: set[str] = set()

    def _copy_file(rel: str) -> None:
        norm = _norm_rel(rel)
        if not norm or norm.startswith("logs/") or norm in copied:
            return
        try:
            raw = _safe_read_bytes(source_root, norm, allow_logs=False)
        except (OSError, ValueError):
            return
        _write_temp_file(dest_root, norm, raw)
        copied.add(norm)

    def _copy_dir(
        rel_dir: str,
        *,
        suffix: str | None = None,
        prefix: str | None = None,
        recursive: bool = True,
    ) -> None:
        try:
            rels = _iter_safe_rel_files(
                source_root,
                rel_dir,
                suffix=suffix,
                prefix=prefix,
                recursive=recursive,
            )
        except (OSError, ValueError):
            return
        for rel in rels:
            _copy_file(rel)

    explicit_files = (
        CATALOG_PATH,
        POLICY_PATH,
        ORIGINS_PATH,
        REWARD_SCOPE_BASELINE_PATH,
        TASKS_MASTER_PATH,
        TASKS_BACK_PATH,
        TASKS_GAMEPLAY_PATH,
        ".taskmaster/docs/prd.txt",
        "docs/architecture/ADR_INDEX_GODOT.md",
        "docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md",
        INCREMENTAL_GDD_PATH,
        "docs/gdd/GDD-NEWROUGE-V1.md",
        "docs/gdd/ui-gdd-flow.md",
        "_bmad-output/gdd.md",
        "docs/workflows/chapter3-source-set.json",
        "docs/workflows/b-route-reward-source-set.json",
        "docs/workflows/chapter7-profile.json",
        "AGENTS.md",
        "DELIVERY_PROFILE.md",
        "README.md",
        "project.godot",
        CORE_CSPROJ_PATH,
        EXPECTED_SCENE_PATH,
        "Game.Godot/Scripts/Main.gd",
        "Game.Godot/Scripts/RewardScene.gd",
    )
    for rel in explicit_files:
        _copy_file(rel)

    _copy_dir("docs/planning/b-route/schemas", suffix=".schema.json", recursive=False)
    _copy_dir("docs/planning/b-route/plans", suffix=".json", recursive=True)
    _copy_dir("docs/planning/b-route/bindings", suffix=".json", recursive=True)
    _copy_dir("docs/planning/b-route/commits", suffix=".json", recursive=True)
    _copy_dir("docs/adr", prefix="ADR-", suffix=".md", recursive=False)
    _copy_dir("docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08", recursive=True)
    _copy_dir("docs/testing/mvg", suffix=".json", recursive=False)
    _copy_dir("knowledge/policies", suffix=".json", recursive=False)
    _copy_dir("Game.Core/Contracts", suffix=".cs", recursive=True)
    _copy_dir("Game.Core/Services", suffix=".cs", recursive=True)
    _copy_dir("Game.Godot/Scripts/Reward", suffix=".cs", recursive=True)

    # Copy any non-log files referenced by bindings/**/*.json, commits/*.json, MVG tests, or 134/135 test_refs.
    referenced_paths: set[str] = set()
    for rel_sub in ("docs/planning/b-route/bindings", "docs/planning/b-route/commits"):
        for rel_jf in _iter_safe_rel_files(source_root, rel_sub, suffix=".json", recursive=True):
            try:
                _collect_nested_ref_paths(
                    codec.strict_json_loads(_safe_read_bytes(source_root, rel_jf, allow_logs=False)),
                    referenced_paths,
                )
            except (OSError, ValueError, codec.CodecError):
                pass
    for mrel in (MVG_CRITICAL_PATH, MVG_FULL_PATH, MVG_PILOT_PATH):
        try:
            mdoc = codec.strict_json_loads(_safe_read_bytes(source_root, mrel, allow_logs=False))
            if isinstance(mdoc, dict):
                for trow in mdoc.get("tests") or []:
                    if isinstance(trow, dict) and type(trow.get("path")) is str:
                        referenced_paths.add(_norm_rel(trow["path"]))
                for frow in mdoc.get("flows") or []:
                    if isinstance(frow, dict):
                        for sp in frow.get("source_paths") or []:
                            if type(sp) is str:
                                referenced_paths.add(_norm_rel(sp))
                        for hrow in frow.get("handoffs") or []:
                            if isinstance(hrow, dict) and type(hrow.get("contract_ref")) is str:
                                referenced_paths.add(_norm_rel(hrow["contract_ref"]))
        except (OSError, ValueError, codec.CodecError):
            pass
    for vrel in (TASKS_BACK_PATH, TASKS_GAMEPLAY_PATH):
        try:
            vdoc = codec.strict_json_loads(_safe_read_bytes(source_root, vrel, allow_logs=False))
            if isinstance(vdoc, list):
                for row in vdoc:
                    if isinstance(row, dict) and row.get("taskmaster_id") in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
                        for tref in row.get("test_refs") or []:
                            if type(tref) is str:
                                referenced_paths.add(_norm_rel(tref))
        except (OSError, ValueError, codec.CodecError):
            pass

    for ov_md_rel in _iter_safe_rel_files(
        source_root,
        "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08",
        suffix=".md",
        recursive=True,
    ):
        try:
            ov_text = _safe_read_bytes(source_root, ov_md_rel, allow_logs=False).decode("utf-8")
            for bt_ref in overlay_exec.extract_backtick_paths(ov_text):
                if not overlay_exec.should_check_path(bt_ref):
                    continue
                bt_norm = _norm_rel(bt_ref.rstrip("/"))
                if not bt_norm or bt_norm.startswith("logs/"):
                    continue
                src_bt = inventory.safe_input(source_root, bt_norm, allow_logs=False)
                if src_bt.is_dir():
                    (dest_root / bt_norm).mkdir(parents=True, exist_ok=True)
                    _copy_dir(bt_norm, recursive=False)
                elif src_bt.is_file():
                    referenced_paths.add(bt_norm)
        except (OSError, ValueError, UnicodeDecodeError):
            pass

    for ref_rel in sorted(referenced_paths):
        _copy_file(ref_rel)


def _collect_log_refs_in_formal_doc(node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "files" and isinstance(v, list):
                for item in v:
                    if isinstance(item, dict) and type(item.get("path")) is str:
                        norm = _norm_rel(item["path"])
                        if norm.startswith("logs/"):
                            out.add(norm)
            _collect_log_refs_in_formal_doc(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_log_refs_in_formal_doc(item, out)


def _compact_receipt_chain_in_workspace(ws_root: Path, plan_id: str) -> None:
    """Compact unreferenced historical logs/ authority pins ONLY inside an isolated temp workspace."""
    ref_logs: set[str] = set()
    for formal_rel in (
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        POLICY_PATH,
        ORIGINS_PATH,
    ):
        fp = ws_root / formal_rel
        if fp.is_file():
            try:
                _collect_log_refs_in_formal_doc(codec.strict_json_loads(fp.read_bytes()), ref_logs)
            except codec.CodecError:
                pass
    bindings_dir = ws_root / f"docs/planning/b-route/bindings/{plan_id}"
    if bindings_dir.is_dir():
        for bf in sorted(bindings_dir.glob("*.json")):
            try:
                _collect_log_refs_in_formal_doc(codec.strict_json_loads(bf.read_bytes()), ref_logs)
            except codec.CodecError:
                pass

    commits_dir = ws_root / "docs/planning/b-route/commits"
    if not commits_dir.is_dir():
        return
    commit_rels = [f"docs/planning/b-route/commits/{p.name}" for p in sorted(commits_dir.glob("*.json"))]
    commit_docs: dict[str, dict[str, Any]] = {}
    for crel in commit_rels:
        try:
            doc = codec.strict_json_loads((ws_root / crel).read_bytes())
            if isinstance(doc, dict) and doc.get("schema_version") == "newrouge.b-route-commit.v1":
                commit_docs[crel] = doc
        except codec.CodecError:
            pass
    if not commit_docs:
        return

    digest_remap: dict[str, str] = {
        crel: codec.raw_digest((ws_root / crel).read_bytes()) for crel in commit_docs
    }
    for _ in range(len(commit_docs) + 1):
        for crel, cdoc in commit_docs.items():
            auth_list = cdoc.get("authority")
            if isinstance(auth_list, list):
                filtered_auth: list[dict[str, Any]] = []
                for pin in auth_list:
                    if not isinstance(pin, dict) or type(pin.get("path")) is not str:
                        continue
                    pnorm = _norm_rel(pin["path"])
                    if pnorm.startswith("logs/") and pnorm not in ref_logs:
                        continue
                    pin_copy = dict(pin)
                    if pnorm in digest_remap:
                        pin_copy["before_digest"] = digest_remap[pnorm]
                        pin_copy["after_digest"] = digest_remap[pnorm]
                    filtered_auth.append(pin_copy)
                cdoc["authority"] = filtered_auth
            digest_remap[crel] = codec.raw_digest(commit_projection.serialized(cdoc))

    for crel, cdoc in commit_docs.items():
        (ws_root / crel).write_bytes(commit_projection.serialized(cdoc))

    cat_path = ws_root / CATALOG_PATH
    if cat_path.is_file():
        try:
            cat_doc = codec.strict_json_loads(cat_path.read_bytes())
            if isinstance(cat_doc, dict) and isinstance(cat_doc.get("scope_heads"), list):
                keep_exact = {
                    EXPECTED_LOGICAL_FLOW_KEY,
                    f"task:{EXPECTED_PRODUCER_TASK_ID}",
                    f"task:{EXPECTED_CONSUMER_TASK_ID}",
                    "policy:default",
                }
                trimmed_heads = []
                for sh in cat_doc["scope_heads"]:
                    if not isinstance(sh, dict):
                        continue
                    sid = str(sh.get("scope_id") or "")
                    rpath_orig = _norm_rel(str(((sh.get("receipt_ref") or {}).get("path")) or ""))
                    if (
                        sid in keep_exact
                        or sid.startswith(("plan:", "flow:", "policy:"))
                        or rpath_orig == "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"
                    ):
                        sh_copy = copy.deepcopy(sh)
                        if isinstance(sh_copy.get("receipt_ref"), dict):
                            rpath = _norm_rel(str(sh_copy["receipt_ref"].get("path") or ""))
                            if rpath in digest_remap:
                                sh_copy["receipt_ref"]["digest"] = digest_remap[rpath]
                        trimmed_heads.append(sh_copy)
                if trimmed_heads:
                    cat_doc["scope_heads"] = trimmed_heads
                cat_path.write_bytes(commit_projection.serialized(cat_doc))
        except codec.CodecError:
            pass


_CACHED_AC4_PROBE_OUT: dict[str, tuple[dict[str, Any], bool]] = {}
_CACHED_AC5_PROBE_OUT: dict[str, Any] | None = None


def _build_ch5_decisions_for_task(
    root: Path,
    tid: int,
    plan_id: str,
    *,
    active_stage5_binding_path: str | None = None,
) -> dict[str, Any]:
    master_doc = codec.strict_json_loads((root / TASKS_MASTER_PATH).read_bytes())
    master_row = next(r for r in master_doc["master"]["tasks"] if r["id"] == tid)
    is_producer = tid == EXPECTED_PRODUCER_TASK_ID
    back_rows = codec.strict_json_loads((root / TASKS_BACK_PATH).read_bytes())
    gp_rows = codec.strict_json_loads((root / TASKS_GAMEPLAY_PATH).read_bytes())
    matched_views = [
        r for r in (back_rows + gp_rows) if isinstance(r, dict) and r.get("taskmaster_id") == tid
    ]

    acc_entries: list[str] = []
    adr_raw_refs: set[str] = {"ADR-0004", "ADR-0032"}
    overlay_set: set[str] = set()
    contract_set: set[str] = set()
    test_refs: list[str] = []
    overlap_candidates: set[str] = set()

    if isinstance(master_row.get("overlay"), str) and master_row["overlay"].strip():
        overlay_set.add(master_row["overlay"].strip().replace("\\", "/"))
    for c in master_row.get("contractRefs") or []:
        if isinstance(c, str) and c.strip():
            contract_set.add(c.strip().replace("\\", "/"))

    for vrow in matched_views:
        for acc in vrow.get("acceptance") or []:
            txt = str(acc or "").strip()
            if txt and txt not in acc_entries:
                acc_entries.append(txt)
        for a in vrow.get("adr_refs") or []:
            if str(a).strip():
                adr_raw_refs.add(str(a).strip())
        for o in vrow.get("overlay_refs") or []:
            if str(o).strip():
                overlay_set.add(str(o).strip().replace("\\", "/"))
        for c in vrow.get("contractRefs") or []:
            if str(c).strip():
                contract_set.add(str(c).strip().replace("\\", "/"))
        for tref in vrow.get("test_refs") or []:
            ts = str(tref or "").strip().replace("\\", "/")
            if ts and ts not in test_refs:
                test_refs.append(ts)
        for ov in vrow.get("implementation_overlap_candidates") or []:
            if str(ov or "").strip():
                overlap_candidates.add(str(ov).strip())

    active_b_rel = active_stage5_binding_path or f"docs/planning/b-route/bindings/{plan_id}/3.json"
    b3_path = root / active_b_rel
    plan_path = root / f"docs/planning/b-route/plans/{plan_id}/1.json"
    if b3_path.is_file():
        b3_doc = codec.strict_json_loads(b3_path.read_bytes())
        for obj in b3_doc.get("implementation_objects") or []:
            if tid not in (obj.get("responsible_task_ids") or []):
                continue
            tref = obj.get("target_ref")
            if isinstance(tref, dict) and tref.get("ref"):
                rval = str(tref["ref"]).strip().replace("\\", "/")
                if tref.get("owner") == "overlay":
                    overlay_set.add(rval)
                elif tref.get("owner") == "contract":
                    contract_set.add(rval)
                elif tref.get("owner") == "adr":
                    adr_raw_refs.add(rval)
        if plan_path.is_file():
            plan_doc_d = codec.strict_json_loads(plan_path.read_bytes())
            try:
                s4_sem = ch4_binding.extract_stage4_semantics(plan_doc_d, b3_doc)
                for row_s4 in (s4_sem.get("commands") or []) + (s4_sem.get("read_only_states") or []):
                    if row_s4.get("contract_ref"):
                        contract_set.add(str(row_s4["contract_ref"]))
            except codec.CodecError:
                pass

    for mrel in (MVG_CRITICAL_PATH, MVG_FULL_PATH, MVG_PILOT_PATH):
        mp = root / mrel
        if mp.is_file():
            mdoc_d = codec.strict_json_loads(mp.read_bytes())
            for flw in mdoc_d.get("flows") or []:
                for hnd in flw.get("handoffs") or []:
                    if isinstance(hnd, dict) and hnd.get("contract_ref"):
                        contract_set.add(str(hnd["contract_ref"]))

    for orel in sorted(overlay_set):
        opath = root / orel
        if opath.is_file():
            otext = opath.read_text(encoding="utf-8")
            for tok in re.findall(r"\bADR-\d{3,5}\b", otext, flags=re.IGNORECASE):
                adr_raw_refs.add(tok.upper())

    adr_slug_re = re.compile(r"^(ADR-\d{3,5})(?:-[A-Za-z0-9._-]+)?(?:\.md)?$", re.IGNORECASE)
    existing_adrs_set: set[str] = set()
    for aref in sorted(adr_raw_refs):
        if "/" not in aref:
            sm = adr_slug_re.fullmatch(aref)
            if sm is not None:
                canon = sm.group(1).upper()
                if (root / "docs/adr").is_dir() and list((root / "docs/adr").glob(canon + "*.md")):
                    existing_adrs_set.add(canon)
        else:
            if (root / aref).is_file():
                existing_adrs_set.add(aref)
    existing_adrs = sorted(existing_adrs_set)

    other_req_ids = {
        "RQ-9f626520531f469baf53297cc6943a95",
        "RQ-6e256744b6e642c1881e7e4f29ac147c",
        "RQ-5dd6dfcf1478454fb8223dacacb31b02",
    }

    acc_links = []
    for idx, acc_text in enumerate(acc_entries, start=1):
        m = re.match(r"^(RQ-[0-9a-f-]+):", str(acc_text).strip())
        rid = m.group(1) if m else "RQ-b023f383557a44c58cb257f2b6423191"
        if rid in other_req_ids:
            acc_links.append({
                "acceptance_index": idx,
                "requirement_ids": [rid],
                "authority_refs": [INCREMENTAL_GDD_PATH, "ADR-0004"],
                "test_refs": [INCREMENTAL_GDD_PATH],
            })
        else:
            acc_links.append({
                "acceptance_index": idx,
                "requirement_ids": [rid],
                "authority_refs": ["ADR-0004", "ADR-0032", OVERLAY_CONTRACTS_PATH],
                "test_refs": list(test_refs),
            })

    auth_decs = []
    for orel in sorted(overlay_set):
        auth_decs.append({
            "authority_ref": orel,
            "status": "compatible",
            "rationale": f"Overlay {orel} aligns with combat-reward-return Stage-4/5 REUSE boundary.",
        })
    for aref in existing_adrs:
        auth_decs.append({
            "authority_ref": aref,
            "status": "compatible",
            "rationale": f"{aref} invariants hold across BCL-only Reward commands and thin scene adapter.",
        })
    for cref in sorted(contract_set):
        auth_decs.append({
            "authority_ref": cref,
            "status": "compatible",
            "rationale": f"BCL-only contract {cref} is reused directly without Godot references.",
        })

    dep_ids: set[int] = {int(d) for d in (master_row.get("dependencies") or [])}
    bg_to_tid: dict[str, int] = {}
    for vr in back_rows + gp_rows:
        if isinstance(vr, dict) and vr.get("id") and vr.get("taskmaster_id") is not None:
            bg_to_tid[str(vr["id"])] = int(vr["taskmaster_id"])
    for vr in matched_views:
        for d in vr.get("depends_on") or []:
            ds = str(d).strip()
            if ds.isdigit():
                dep_ids.add(int(ds))
            elif ds in bg_to_tid:
                dep_ids.add(bg_to_tid[ds])

    dep_decs = []
    for dep_id in sorted(dep_ids):
        if not is_producer and dep_id == EXPECTED_PRODUCER_TASK_ID:
            dep_decs.append({
                "dependency_id": dep_id,
                "action": "keep",
                "relation": "producer_consumer",
                "dependency_reason": f"Consumer thin-adapter Task {tid} consumes governed commands from Producer Task {dep_id}.",
                "dependency_evidence": [f"{EXPECTED_FLOW_ID} producer-consumer {dep_id}->{tid}"],
            })
        elif dep_id == 61:
            dep_decs.append({
                "dependency_id": dep_id,
                "action": "keep",
                "relation": "asset_scene_availability",
                "dependency_reason": f"Task {tid} reuses standalone Reward.tscn route availability from preserved Task {dep_id}.",
                "dependency_evidence": [f"combat-reward-return scene baseline {dep_id}"],
            })
        else:
            dep_decs.append({
                "dependency_id": dep_id,
                "action": "keep",
                "relation": "state",
                "dependency_reason": f"Task {tid} builds incrementally on preserved Reward state/offer baseline Task {dep_id}.",
                "dependency_evidence": [f"combat-reward-return legacy reuse baseline {dep_id}"],
            })

    overlap_decs = []
    seen_ov: set[str] = set()
    for ov in sorted(overlap_candidates):
        oid = str(bg_to_tid.get(ov, ov))
        if oid.upper().startswith("NG-") and oid[3:].isdigit():
            oid = str(int(oid[3:]))
        if oid in seen_ov:
            continue
        seen_ov.add(oid)
        overlap_decs.append({
            "other_task_id": oid,
            "status": "keep_separate",
            "rationale": f"Task {tid} and Task {oid} maintain orthogonal producer/consumer or preserved legacy baseline boundaries without duplicate state ownership.",
        })

    return {
        "acceptance_links": acc_links,
        "authority_decisions": auth_decs,
        "dependency_decisions": dep_decs,
        "overlap_decisions": overlap_decs,
    }


def _verify_ac4_stage5_readiness_and_chapter6_gate(
    root: Path,
    plan_id: str,
    plan_doc: dict[str, Any] | None,
    active_binding_doc: dict[str, Any] | None,
    master_by_id: dict[int, dict[str, Any]],
    manifests_by_path: dict[str, dict[str, Any]],
    include_contract_probes: bool,
    diagnostics: list[dict[str, Any]],
    *,
    active_stage5_binding_path: str | None = None,
    iset_by_tid: dict[int, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], bool]:
    start_len = len(diagnostics)
    active_b_rel = active_stage5_binding_path or f"docs/planning/b-route/bindings/{plan_id}/3.json"
    if not isinstance(plan_doc, dict) or not isinstance(active_binding_doc, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.BUNDLE,
            "stage5_inputs",
            "valid plan and active Stage-5 binding",
            "missing",
            None,
        ))
        return {"ok": False}, False

    try:
        sem5 = s5_obligations.extract_stage5_semantics(
            plan_doc,
            active_binding_doc,
            master_tasks=master_by_id,
            manifests=manifests_by_path,
        )
    except codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return {"ok": False}, False

    by_cat = sem5.get("impact_classification") or sem5.get("by_category") or {}
    obls_by_id = {o["id"]: o for o in sem5.get("obligations") or [] if isinstance(o, dict) and o.get("id")}
    rev_tasks = ((sem5.get("reverification_summary") or {}).get("tasks") or sem5.get("reverification_by_task") or [])
    reverify_by_tid = {
        r["task_id"]: r for r in rev_tasks if isinstance(r, dict) and type(r.get("task_id")) is int
    }

    sem5_ok = (
        len(by_cat.get("existing_required") or []) >= 1
        and len(by_cat.get("current_new") or []) >= 3
        and EXPECTED_PRODUCER_TASK_ID in reverify_by_tid
        and EXPECTED_CONSUMER_TASK_ID in reverify_by_tid
        and reverify_by_tid[EXPECTED_PRODUCER_TASK_ID].get("requires_reverification_on_done") is True
        and reverify_by_tid[EXPECTED_CONSUMER_TASK_ID].get("requires_reverification_on_done") is True
        and any(
            o.get("stage5_meta", {}).get("exemption_basis") == "3b_applicability"
            or (
                not o.get("flow_ids")
                and any(
                    v.get("owner") == "other_verification"
                    for v in (o.get("verification_refs") or [])
                    if isinstance(v, dict)
                )
            )
            for o in obls_by_id.values()
        )
    )
    if not sem5_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.SEMANTIC_ERROR,
            codec.Stage.CONTENT,
            "stage5_semantics",
            "valid existing_required + current_new + 3b_applicability non-Flow obligations and reverification flags",
            {"categories": {k: len(v) for k, v in by_cat.items()}},
            active_b_rel,
        ))

    kp_before = _snapshot_knowledge_pointers(root)
    r134_path = _safe_path(root, f"logs/ci/chapter5/readiness/task-{EXPECTED_PRODUCER_TASK_ID}.json", allow_logs=True)
    r135_path = _safe_path(root, f"logs/ci/chapter5/readiness/task-{EXPECTED_CONSUMER_TASK_ID}.json", allow_logs=True)
    has_live_readiness = r134_path.is_file() and r135_path.is_file()
    log_retention_mode = "retained_local_logs" if has_live_readiness else "clean_clone_formal_only"

    # Verify Story 3.5 InputSet & live Chapter 5 readiness / Chapter 6 gate without redundant hashing:
    # When live readiness exists and status is pending, b-route-chapter6-gate already runs
    # 3.3 -> 3.5 (resolve_input_set) -> 3.6 -> 3.7 in a single pass.
    iset_summary: dict[str, Any] = {}
    iset_ok = True
    old_done_covers_false_all = True
    live_gate_summary: dict[str, Any] = {}
    for tid in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
        live_status = (master_by_id.get(tid) or {}).get("status")
        if has_live_readiness and live_status == "pending":
            rc_gate, gate_doc = _invoke_cli_json(
                ch6_gate_cli.main,
                ["--root", str(root), "--task-id", str(tid)],
            )
            gate_dict = gate_doc if isinstance(gate_doc, dict) else {}
            gate_ok = gate_dict.get("ok") is True
            gate_digest = gate_dict.get("input_set_digest")
            gate_route = gate_dict.get("route")
            valid_iset = bool(gate_ok and type(gate_digest) is str and gate_digest.startswith("sha256:"))
            iset_summary[str(tid)] = {
                "ok": gate_ok,
                "valid_input_set": valid_iset,
                "route": gate_route,
                "input_set_digest": gate_digest,
            }
            if not (gate_ok and valid_iset and gate_route == "B"):
                iset_ok = False

            rdy_on_disk = codec.strict_json_loads(
                _safe_read_bytes(root, f"logs/ci/chapter5/readiness/task-{tid}.json", allow_logs=True)
            )
            chk_closure_allowed = (
                rdy_on_disk.get("closure_allowed") if isinstance(rdy_on_disk, dict) else None
            )
            rdy_old_done_covers = (
                rdy_on_disk.get("old_done_covers_new_obligations") if isinstance(rdy_on_disk, dict) else None
            )
            if rdy_old_done_covers is not False:
                old_done_covers_false_all = False
            rdy_verdict = gate_dict.get("readiness")
            digest_matches = (
                isinstance(rdy_on_disk, dict)
                and type(rdy_on_disk.get("input_set_digest")) is str
                and rdy_on_disk.get("input_set_digest") == gate_digest
            )
            live_gate_summary[str(tid)] = {
                "readiness_verdict": rdy_verdict,
                "closure_allowed": chk_closure_allowed,
                "old_done_covers_new_obligations": rdy_old_done_covers,
                "input_set_digest_matches": digest_matches,
                "gate_rc": rc_gate,
                "gate_ok": gate_dict.get("ok"),
                "route": gate_route,
                "self_done_required": gate_dict.get("self_done_required"),
            }
            if not (
                rdy_verdict in ("READY", "CONCERNS")
                and chk_closure_allowed is True
                and rdy_old_done_covers is False
                and digest_matches
                and rc_gate == 0
                and gate_ok
                and gate_route == "B"
                and gate_dict.get("self_done_required") is False
            ):
                diagnostics.append(_diag(
                    codec.ReasonCode.UNPUBLISHED,
                    codec.Stage.BUNDLE,
                    str(tid),
                    "valid live Chapter 5 readiness and Chapter 6 gate pass with self_done_required=False",
                    live_gate_summary[str(tid)],
                    f"logs/ci/chapter5/readiness/task-{tid}.json",
                ))
        else:
            if has_live_readiness:
                live_gate_summary[str(tid)] = {
                    "skipped_non_pending_status": live_status,
                }
            iset = (
                iset_by_tid[tid]
                if isinstance(iset_by_tid, dict) and tid in iset_by_tid
                else input_set.resolve_input_set(root, tid)
            )
            iset_summary[str(tid)] = {
                "ok": iset.get("ok"),
                "valid_input_set": iset.get("valid_input_set"),
                "route": iset.get("route"),
                "input_set_digest": iset.get("input_set_digest"),
            }
            if not (iset.get("ok") is True and iset.get("valid_input_set") is True and iset.get("route") == "B"):
                iset_ok = False

    if not iset_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "input_set_resolution",
            "valid_input_set=True and route='B' for 134 and 135",
            iset_summary,
            CATALOG_PATH,
        ))

    kp_after = _snapshot_knowledge_pointers(root)
    knowledge_pointers_unchanged = kp_before == kp_after
    if not knowledge_pointers_unchanged:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "knowledge_pointers",
            kp_before,
            kp_after,
            None,
        ))

    probes: dict[str, Any] = {}
    if include_contract_probes:
        probe_key_parts = [plan_id, active_b_rel]
        for krel in (
            f"docs/planning/b-route/plans/{plan_id}/1.json",
            active_b_rel,
            OVERLAY_CONTRACTS_PATH,
            OVERLAY_SLICE_PATH,
        ):
            try:
                probe_key_parts.append(codec.raw_digest(_safe_read_bytes(root, krel, allow_logs=False)))
            except (OSError, ValueError):
                probe_key_parts.append("missing")
        for trel in (TASKS_MASTER_PATH, TASKS_BACK_PATH, TASKS_GAMEPLAY_PATH):
            try:
                probe_key_parts.append(records.task_document_digest(trel, _safe_read_bytes(root, trel, allow_logs=False)))
            except (OSError, ValueError, codec.CodecError):
                probe_key_parts.append("missing")
        probe_cache_key = hashlib.sha256("|".join(probe_key_parts).encode("utf-8")).hexdigest()

        if probe_cache_key in _CACHED_AC4_PROBE_OUT:
            cached_probes, cached_old_done_false = _CACHED_AC4_PROBE_OUT[probe_cache_key]
            probes = copy.deepcopy(cached_probes)
            if not cached_old_done_false:
                old_done_covers_false_all = False
            if not all((probes.get(k) or {}).get("ok") is True for k in (
                "positive_clean_clone_planned_and_non_done_gate",
                "negative_stale_binding_or_overlay_drift_blocked",
                "negative_missing_stage5_binding_blocked",
                "negative_unknown_requirement_binding_blocked",
            )):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.BUNDLE,
                    "ac4_contract_probes",
                    "positive clean-clone gate pass and all negative missing/stale/unknown binding probes blocked",
                    probes,
                    None,
                ))
        else:
            probe_old_done_false = True
            with tempfile.TemporaryDirectory(prefix="b_route_s53_ac4_") as td:
                probe_root = Path(td).resolve()
                _seed_clean_stage5_workspace(root, probe_root, plan_id)
                _compact_receipt_chain_in_workspace(probe_root, plan_id)

                # In Story 5.4-5.11, 134/135 may advance to in-progress/done; reset status in probe_root
                # (task_definition_projection ignores status so OP-53-3c remains valid!).
                probe_tm_path = probe_root / TASKS_MASTER_PATH
                if probe_tm_path.is_file():
                    probe_tm = codec.strict_json_loads(probe_tm_path.read_bytes())
                    tm_changed = False
                    for trow in ((probe_tm.get("master") or {}).get("tasks") or []):
                        if isinstance(trow, dict) and trow.get("id") in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
                            if trow.get("status") != "pending":
                                trow["status"] = "pending"
                                tm_changed = True
                    if tm_changed:
                        probe_tm_path.write_bytes(commit_projection.serialized(probe_tm))
                for vrel in (TASKS_BACK_PATH, TASKS_GAMEPLAY_PATH):
                    vp = probe_root / vrel
                    if vp.is_file():
                        vdoc = codec.strict_json_loads(vp.read_bytes())
                        v_changed = False
                        if isinstance(vdoc, list):
                            for vrow in vdoc:
                                if isinstance(vrow, dict) and vrow.get("taskmaster_id") in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
                                    if vrow.get("status") != "pending":
                                        vrow["status"] = "pending"
                                        v_changed = True
                        if v_changed:
                            vp.write_bytes(commit_projection.serialized(vdoc))

                # Positive clean-clone readiness + Chapter 6 gate probe on planned/non-done tasks 134 & 135
                pos_ok = True
                for tid in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
                    dec_rel = f"logs/ci/probe-decisions/task-{tid}.json"
                    _write_temp_file(
                        probe_root,
                        dec_rel,
                        _encode_json_bytes(
                            _build_ch5_decisions_for_task(
                                probe_root,
                                tid,
                                plan_id,
                                active_stage5_binding_path=active_b_rel,
                            )
                        ),
                    )
                    rc_rec, rec_doc = _invoke_cli_json(
                        ch5_readiness_cli.main,
                        ["--root", str(probe_root), "--stage", "reconcile", "--task-id", str(tid), "--decisions", dec_rel],
                    )
                    rc_g, g_doc = _invoke_cli_json(
                        ch6_gate_cli.main,
                        ["--root", str(probe_root), "--task-id", str(tid)],
                    )
                    rec_metrics = (rec_doc or {}).get("metrics") or {}
                    if (rec_doc or {}).get("old_done_covers_new_obligations") is not False:
                        probe_old_done_false = False
                        old_done_covers_false_all = False
                    if not (
                        rc_rec == 0
                        and (rec_doc or {}).get("ok") is True
                        and (rec_doc or {}).get("closure_allowed") is True
                        and (rec_doc or {}).get("old_done_covers_new_obligations") is False
                        and rec_metrics.get("model_invocation_count") == 0
                        and rec_metrics.get("source_audit_reused") is True
                        and rc_g == 0
                        and (g_doc or {}).get("ok") is True
                        and (g_doc or {}).get("route") == "B"
                        and (g_doc or {}).get("self_done_required") is False
                    ):
                        pos_ok = False
                probes["positive_clean_clone_planned_and_non_done_gate"] = {"ok": pos_ok}

                # Negative Probe 1: stale input_set_digest (contract/overlay drift after readiness) -> gate blocks
                orig_overlay = (probe_root / OVERLAY_CONTRACTS_PATH).read_bytes()
                (probe_root / OVERLAY_CONTRACTS_PATH).write_bytes(orig_overlay + b"\n<!-- drift probe -->\n")
                rc_stale, stale_doc = _invoke_cli_json(
                    ch6_gate_cli.main,
                    ["--root", str(probe_root), "--task-id", str(EXPECTED_PRODUCER_TASK_ID)],
                )
                (probe_root / OVERLAY_CONTRACTS_PATH).write_bytes(orig_overlay)
                stale_blocked = rc_stale != 0 and (stale_doc or {}).get("ok") is False
                probes["negative_stale_binding_or_overlay_drift_blocked"] = {"ok": stale_blocked, "rc": rc_stale}

                # Negative Probe 2: missing active Stage-5 binding file -> gate blocks
                b_active_p = probe_root / active_b_rel
                orig_b_active = b_active_p.read_bytes()
                b_active_p.unlink()
                rc_miss, miss_doc = _invoke_cli_json(
                    ch6_gate_cli.main,
                    ["--root", str(probe_root), "--task-id", str(EXPECTED_PRODUCER_TASK_ID)],
                )
                b_active_p.write_bytes(orig_b_active)
                missing_blocked = rc_miss != 0 and (miss_doc or {}).get("ok") is False
                probes["negative_missing_stage5_binding_blocked"] = {"ok": missing_blocked, "rc": rc_miss}

                # Negative Probe 3: out-of-scope / unknown requirement claim in decisions -> readiness blocks
                bad_dec = _build_ch5_decisions_for_task(
                    probe_root,
                    EXPECTED_PRODUCER_TASK_ID,
                    plan_id,
                    active_stage5_binding_path=active_b_rel,
                )
                bad_dec["acceptance_links"][0]["requirement_ids"] = ["RQ-ffffffffffffffffffffffffffffffff"]
                bad_dec_rel = "logs/ci/probe-decisions/bad-task-134.json"
                _write_temp_file(probe_root, bad_dec_rel, _encode_json_bytes(bad_dec))
                rc_unk, unk_doc = _invoke_cli_json(
                    ch5_readiness_cli.main,
                    ["--root", str(probe_root), "--stage", "reconcile", "--task-id", str(EXPECTED_PRODUCER_TASK_ID), "--decisions", bad_dec_rel],
                )
                unknown_blocked = rc_unk != 0 or (unk_doc or {}).get("closure_allowed") is False
                probes["negative_unknown_requirement_binding_blocked"] = {"ok": unknown_blocked, "rc": rc_unk}

                if pos_ok and stale_blocked and missing_blocked and unknown_blocked:
                    _CACHED_AC4_PROBE_OUT[probe_cache_key] = (copy.deepcopy(probes), probe_old_done_false)
                else:
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.BUNDLE,
                        "ac4_contract_probes",
                        "positive clean-clone gate pass and all negative missing/stale/unknown binding probes blocked",
                        probes,
                        None,
                    ))

    return (
        {
            "ok": len(diagnostics) == start_len,
            "log_retention_mode": log_retention_mode,
            "stage5_semantics_ok": sem5_ok,
            "input_set_resolution": iset_summary,
            "live_gate_summary": live_gate_summary,
            "knowledge_pointers_unchanged": knowledge_pointers_unchanged,
            "old_done_covers_new_obligations_verified_false": old_done_covers_false_all,
            "probes": probes,
        },
        old_done_covers_false_all,
    )


# ---------------------------------------------------------------------------
# AC-5: Idempotent Replay Preserving Live Status, Pre-Image Recovery & Anti-Bypass
# ---------------------------------------------------------------------------

_EMBEDDED_OFFLINE_RUNNER = '''#!/usr/bin/env python3
import argparse
import base64
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SCRIPTS_DIR = __SCRIPTS_DIR__
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import _b_route_codec as codec
from _b_route_source_audit import decode_producer_input

MODEL = "probe-fixture/verified-model-v1"


def _cite(file_obj, block):
    raw = base64.b64decode(file_obj["raw_base64"])
    lines = raw.decode("utf-8").splitlines(keepends=True)
    start = len("".join(lines[:block["line_start"] - 1]).encode("utf-8"))
    quote = "".join(lines[block["line_start"] - 1:block["line_end"]])
    return {
        "path": file_obj["path"],
        "raw_digest": file_obj["raw_digest"],
        "block_id": block["block_id"],
        "byte_start": start,
        "byte_end": start + len(quote.encode("utf-8")),
        "quote": quote,
    }


def _wire(req, out):
    tr = req.get("producer_transport", {})
    if tr.get("schema_version") not in ("input-identity-span-ref.v3", "input-identity-span-ref.v4", "input-identity-span-ref.v5"):
        return out
    files = [req["payload"]["file"]] if req["phase"] == "extract" else req["payload"]["files"]
    originals = {f["path"]: base64.b64decode(f["raw_base64"]) for f in files}
    keys = ("path", "raw_digest", "block_id", "byte_start", "byte_end")
    spans = {tuple(r[k] for k in keys): r["span_ref"] for r in tr["spans"]}
    slots = (("coverage", "basis"), ("obligations", "citations")) if req["phase"] == "extract" else (
        ("disposition_reviews", "basis"), ("obligation_reviews", "basis"), ("findings", "citations")
    )
    for grp, fld in slots:
        for row in out[grp]:
            for idx, c in enumerate(row[fld]):
                k = tuple(c[n] for n in keys)
                if k in spans and originals[c["path"]][c["byte_start"]:c["byte_end"]] == c["quote"].encode("utf-8"):
                    row[fld][idx] = {"span_ref": spans[k]}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--describe", action="store_true")
    for n in ("workspace", "prompt-file", "output", "output-schema", "timeout-sec", "model-request-budget"):
        p.add_argument("--" + n)
    args = p.parse_args()
    if args.describe:
        print(json.dumps({
            "schema_version": "newrouge.isolated-model-runner.v1",
            "filesystem_scope": "prompt_only",
            "fresh_session_per_invocation": True,
            "can_read_outside_workspace": False,
            "model": MODEL,
            "model_tools": [],
            "supports_request_budget": True,
            "synthetic": False,
        }))
        return
    ws = Path(args.workspace)
    req = codec.strict_json_loads((ws / "input.json").read_bytes())
    if req.get("schema_version") == "newrouge.b-route-source-producer-input.v5":
        req = decode_producer_input(req, req["producer_schema_policy"])
    ident = req["input_identity"]
    data = req["payload"]
    if req["phase"] == "extract":
        f = data["file"]
        out = {
            "schema_version": "newrouge.b-route-source-audit.v1.extract",
            "input_identity": ident,
            "file": {"path": f["path"], "raw_digest": f["raw_digest"]},
            "file_review": "Complete probe review.",
            "coverage": [{"block_id": b["block_id"], "disposition": "obligation", "reason": "Covered.", "basis": []} for b in f["blocks"]],
            "obligations": [{"local_id": f"loc-{i}", "statement": b["raw_text"], "kind": "obligation", "citations": [_cite(f, b)]} for i, b in enumerate(f["blocks"])],
        }
    else:
        files, exts = data["files"], data["extractions"]
        props = [pr["proposal_id"] for pr in data["proposals"]["proposals"]]
        out = {
            "schema_version": "newrouge.b-route-source-audit.v1.compare",
            "input_identity": ident,
            "file_reviews": [{"file": {"path": f["path"], "raw_digest": f["raw_digest"]}, "reason": "Reviewed."} for f in files],
            "disposition_reviews": [{"path": f["path"], "block_id": b["block_id"], "decision": "accepted", "reason": "Accepted.", "basis": [], "finding_ids": []} for f in files for b in f["blocks"]],
            "obligation_reviews": [{"path": e["file"]["path"], "local_id": r["local_id"], "decision": "represented", "proposal_ids": props[:1], "reason": "Represented.", "basis": [], "finding_ids": []} for e in exts for r in e["obligations"]],
            "findings": [],
        }
    wired = _wire(req, out)
    out_bytes = (json.dumps(wired, ensure_ascii=True) + "\\n").encode("utf-8")
    Path(args.output).write_bytes(out_bytes)
    print(json.dumps({
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": MODEL,
        "model_identity": MODEL,
        "model_identity_verified": True,
        "model_identity_source": "probe-fixture",
        "model_identity_evidence": [{"source": "probe-fixture", "model": MODEL}],
        "model_tools": [],
        "request_count_observable": True,
        "model_request_count": 1,
        "runner_invocations": 1,
        "workspace": ws.as_posix(),
        "output_chars": len(out_bytes.decode("utf-8")),
        "synthetic": False,
    }))


if __name__ == "__main__":
    main()
'''


def _get_cached_ac5_probe_workspace() -> tuple[Path, dict[str, bytes], dict[str, Any]]:
    global _CACHED_AC5_PROBE_TEMPLATE
    if _CACHED_AC5_PROBE_TEMPLATE is not None:
        _td, wroot, base_files, meta = _CACHED_AC5_PROBE_TEMPLATE
        for path in sorted(wroot.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_file() or path.is_symlink():
                rel = path.relative_to(wroot).as_posix()
                if rel not in base_files:
                    path.unlink()
            elif path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    pass
        for rel, raw in base_files.items():
            tgt = wroot / rel
            if not tgt.is_file() or tgt.read_bytes() != raw:
                tgt.parent.mkdir(parents=True, exist_ok=True)
                tgt.write_bytes(raw)
        return wroot, base_files, meta

    td = tempfile.TemporaryDirectory(prefix="b_route_s53_ac5_cache_")
    atexit.register(td.cleanup)
    wroot = Path(td.name).resolve()
    scripts_dir = str(Path(__file__).resolve().parent)

    _write_temp_file(
        wroot,
        "docs/gdd/reward-probe.md",
        b"# Reward Probe\n\n## Governed Command\nConfirm reward command writes once and preserves legacy tasks.\n",
    )
    _write_temp_file(
        wroot,
        "docs/workflows/chapter3-source-set.json",
        _encode_json_bytes({
            "schema_version": "chapter3.source-set.v1",
            "active_patterns": ["docs/gdd/reward-probe.md"],
            "active_sources": ["docs/gdd/reward-probe.md"],
            "retirements": [],
        }),
    )
    runner_src = _EMBEDDED_OFFLINE_RUNNER.replace(
        '"fresh_session_per_invocation": True",',
        '"fresh_session_per_invocation": True,',
    ).replace("__SCRIPTS_DIR__", repr(scripts_dir))
    _write_temp_file(wroot, "probe_runner.py", runner_src.encode("utf-8"))

    scope_id = "combat-reward-return"
    plan_id = "PLAN-s53probe0001"
    date_str = dt.datetime.now(dt.timezone.utc).date().isoformat()

    rc_p, _ = _invoke_cli_json(sources_cli.main, [
        "--stage", "prepare", "--root", str(wroot), "--run-id", "r3a", "--scope-id", scope_id,
        "--attempt-id", "p1", "--source-set", "docs/workflows/chapter3-source-set.json",
    ])
    if rc_p != 0:
        raise RuntimeError(f"AC-5 probe 3A prepare failed: rc={rc_p}")
    prep_dir = f"logs/ci/{date_str}/b-route-sources/r3a/p1/prepare"
    cand = codec.strict_json_loads((wroot / f"{prep_dir}/candidate.json").read_bytes())
    block_ids = [b["block_id"] for b in cand["block_results"]]
    for b in cand["block_results"]:
        b["delivery_potential"] = True
        b.update(
            disposition="atomized",
            atoms=[{
                "proposal_id": "proposal:reward-cmd",
                "kind": "functional",
                "statement": "Confirm reward command writes once.",
                "source_block_ids": block_ids,
                "acceptance_intent": "Verify confirm command writes once.",
                "prior_requirement_ids": ["FR-T0001"],
                "non_task_sinks": [],
            }],
        )
    for bs in cand["batch_summaries"]:
        bs["output_accounted_count"] = bs["input_block_count"]
    _write_temp_file(wroot, "logs/ci/3a-cand.json", _encode_json_bytes(cand))
    rc_a, _ = _invoke_cli_json(sources_cli.main, [
        "--stage", "account", "--root", str(wroot), "--run-id", "r3a", "--scope-id", scope_id,
        "--attempt-id", "a1", "--prepared", f"{prep_dir}/prepared.json", "--candidate", "logs/ci/3a-cand.json",
    ])
    if rc_a != 0:
        raise RuntimeError(f"AC-5 probe 3A account failed: rc={rc_a}")
    acc_ref = f"logs/ci/{date_str}/b-route-sources/r3a/a1/account/report.json"
    rc_aud, _ = _invoke_cli_json(sources_cli.main, [
        "--stage", "audit", "--root", str(wroot), "--run-id", "r3a-aud", "--scope-id", scope_id,
        "--attempt-id", "aud1", "--accounted", acc_ref, "--runner", "probe_runner.py",
        "--expected-model", "probe-fixture/verified-model-v1",
        "--request-budget", "4", "--active-budget-seconds", "300", "--timeout-seconds", "60",
    ])
    if rc_aud != 0:
        raise RuntimeError(f"AC-5 probe 3A audit failed: rc={rc_aud}")
    audit_ref = f"logs/ci/{date_str}/b-route-source-audit/r3a-aud/aud1/report.json"

    manifest_rel = f"{prep_dir}/source-manifest.json"
    ledger_rel = f"{prep_dir}/source-blocks.json"
    manifest_raw = (wroot / manifest_rel).read_bytes()
    ledger_raw = (wroot / ledger_rel).read_bytes()
    manifest_doc = codec.strict_json_loads(manifest_raw)

    auth_note_raw = _write_temp_file(wroot, "docs/workflows/auth.md", b"# Auth\n").read_bytes()
    adr_raw = _write_temp_file(wroot, "docs/adr/ADR-0004-probe.md", b"# ADR-0004\n").read_bytes()
    proof_raw = _write_temp_file(wroot, "logs/ci/adopt-proof.json", _encode_json_bytes({"ok": True})).read_bytes()
    test_cs_raw = _write_temp_file(wroot, "Game.Core.Tests/ProbeTests.cs", b"namespace Game.Core.Tests { public class ProbeTests {} }\n").read_bytes()
    _ = test_cs_raw

    # Legacy task 1 (done)
    _write_temp_file(wroot, TASKS_MASTER_PATH, _encode_json_bytes({
        "master": {"tasks": [{
            "id": 1, "title": "Legacy reward baseline", "description": "Legacy baseline.",
            "status": "done", "priority": "P1", "dependencies": [], "subtasks": [],
        }]}
    }))
    _write_temp_file(wroot, TASKS_BACK_PATH, _encode_json_bytes([{
        "id": "FR-T0001", "taskmaster_id": 1, "title": "Legacy reward baseline",
        "description": "Legacy baseline.", "layer": "core", "priority": "P1", "status": "done",
        "depends_on": [], "adr_refs": ["ADR-0004"], "chapter_refs": ["CH04"], "overlay_refs": [],
        "contractRefs": [], "acceptance": ["Legacy reward works. Refs: Game.Core.Tests/ProbeTests.cs"],
        "test_refs": ["Game.Core.Tests/ProbeTests.cs"], "test_strategy": ["unit"],
    }]))
    _write_temp_file(wroot, TASKS_GAMEPLAY_PATH, _encode_json_bytes([]))

    req_id = "RQ-probe0001"
    flow_id = "FLOW-probe0001"
    plan_doc = {
        "schema_version": "newrouge.b-route-plan.v1",
        "plan_id": plan_id,
        "revision": 1,
        "lineage": {"previous_plan_ref": None, "change_summary": "Probe 3B plan.", "identity_alignment": []},
        "source_identity": {
            "manifest_ref": {"owner": "source_manifest", "ref": manifest_rel, "files": [{"path": manifest_rel, "raw_digest": codec.raw_digest(manifest_raw)}]},
            "ledger_ref": {"owner": "source_ledger", "ref": ledger_rel, "files": [{"path": ledger_rel, "raw_digest": codec.raw_digest(ledger_raw)}]},
            "source_revision": manifest_doc["source_revision"],
            "source_manifest_digest": manifest_doc["manifest_sha256"],
        },
        "requirements": [{
            "requirement_id": req_id,
            "source_block_ids": block_ids,
            "acceptance_intent": "Verify confirm command writes once.",
            "non_task_sinks": [],
            "prior_requirement_ids": ["FR-T0001"],
        }],
        "definitions": {
            "flows": [{
                "id": flow_id,
                "requirement_ids": [req_id],
                "entry": "combat_win",
                "entry_condition": "player_won_combat",
                "success_end": "map_ready",
                "branches": [
                    {"kind": "failure", "rationale": "Failure branch.", "description": "Reject invalid index."},
                    {"kind": "cancel", "rationale": "Cancel branch.", "description": "Skip reward."},
                    {"kind": "return", "rationale": "Return branch.", "description": "Return to map."},
                ],
                "handoffs": [{
                    "id": f"ho:{flow_id}",
                    "responsibility": "Deliver selected reward to run state.",
                    "state_uses": [],
                    "result": "reward_applied",
                }],
                "state_owners": [],
                "parts": [
                    {"kind": "domain_rules", "applicability": "applicable", "rationale": "Core command.", "responsibilities": ["Implement confirm command."]},
                    {"kind": "csharp_adapter", "applicability": "not_applicable", "rationale": "Core slice.", "responsibilities": []},
                    {"kind": "binding", "applicability": "not_applicable", "rationale": "Reuse contract.", "responsibilities": []},
                    {"kind": "scene", "applicability": "not_applicable", "rationale": "No scene delta.", "responsibilities": []},
                ],
                "observable_result": "Single writeback.",
                "verification_targets": ["Game.Core.Tests/ProbeTests.cs"],
                "loops": [],
            }],
            "commands": [],
            "states": [],
        },
        "logical_references": [],
        "requirement_verification": [{"requirement_id": req_id, "disposition": "flow", "flow_id": flow_id, "rationale": "Verified on flow.", "sink_id": None, "verification_ref": None, "authority_ref": None, "evidence_ids": []}],
        "requirement_route_memberships": [{"requirement_id": req_id, "flow_id": flow_id, "observable_role": "Confirm command."}],
        "requirement_evidence": [],
        "evidence_source_refs": [],
        "coverage_table": [{"requirement_id": req_id, "disposition": "flow", "flow_id": flow_id, "rationale": "Verified on flow.", "sink_id": None, "verification_ref": None, "authority_ref": None}],
        "applicability": [{"requirement_id": req_id, "disposition": "flow", "rationale": "Verified on flow.", "other_verification_refs": []}],
        "adoption_proof_refs": [{"owner": "planning_proof", "ref": "logs/ci/adopt-proof.json", "files": [{"path": "logs/ci/adopt-proof.json", "raw_digest": codec.raw_digest(proof_raw)}]}],
    }
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    plan_raw = commit_projection.serialized(plan_doc)
    _write_temp_file(wroot, plan_rel, plan_raw)
    plan_ref = commit_projection.reference(plan_rel, plan_raw)

    policy_doc = {
        "schema_version": "newrouge.b-route-policy.v1",
        "policy_id": "policy",
        "policy_revision": 1,
        "switch_boundary": {
            "default_route": "A",
            "a_write_allowed": True,
            "allowed_a_operations": ["run-single-task-chapter6"],
            "authority_refs": [{"owner": "authority", "ref": "docs/workflows/auth.md", "files": [{"path": "docs/workflows/auth.md", "raw_digest": codec.raw_digest(auth_note_raw)}]}],
        },
        "frozen_a_refs": [{"owner": "frozen_a_inventory", "ref": "docs/adr/ADR-0004-probe.md", "files": [{"path": "docs/adr/ADR-0004-probe.md", "raw_digest": codec.raw_digest(adr_raw)}]}],
    }
    policy_raw = commit_projection.serialized(policy_doc)
    _write_temp_file(wroot, POLICY_PATH, policy_raw)
    policy_ref = commit_projection.reference(POLICY_PATH, policy_raw)

    origins_doc = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": 1,
        "tasks": [],
        "frozen_legacy_refs": [],
    }
    origins_raw = commit_projection.serialized(origins_doc)
    _write_temp_file(wroot, ORIGINS_PATH, origins_raw)
    origins_ref = commit_projection.reference(ORIGINS_PATH, origins_raw)

    rcpt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": "OP-probe-adopt",
        "revision": 1,
        "operation_digest": codec.canonical_digest({"op": "OP-probe-adopt"}),
        "scopes": [scope_id],
        "authority": [
            {"path": p, "before_digest": codec.raw_digest(b), "after_digest": codec.raw_digest(b)}
            for p, b in [
                ("docs/workflows/auth.md", auth_note_raw),
                ("docs/adr/ADR-0004-probe.md", adr_raw),
                (manifest_rel, manifest_raw),
                (ledger_rel, ledger_raw),
                ("logs/ci/adopt-proof.json", proof_raw),
            ]
        ],
        "targets": [
            {"path": p, "before_digest": None, "after_digest": codec.raw_digest(b), "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": codec.raw_digest(b)}
            for p, b in [(POLICY_PATH, policy_raw), (ORIGINS_PATH, origins_raw), (plan_rel, plan_raw)]
        ],
        "plan_refs": [plan_ref],
        "binding_refs": [],
        "resolved_definitions": [],
        "result": {"target_paths": [POLICY_PATH, ORIGINS_PATH, plan_rel], "scope_ids": [scope_id]},
    }
    rcpt_rel = "docs/planning/b-route/commits/OP-probe-adopt.json"
    rcpt_raw = commit_projection.serialized(rcpt_doc)
    _write_temp_file(wroot, rcpt_rel, rcpt_raw)
    rcpt_ref = commit_projection.reference(rcpt_rel, rcpt_raw)

    cat_doc = {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog",
        "revision": 1,
        "policy_ref": policy_ref,
        "origins_ref": origins_ref,
        "scope_heads": [{"scope_id": scope_id, "plan_refs": [plan_ref], "binding_refs": [], "receipt_ref": rcpt_ref}],
        "definition_owners": [{"kind": "flow", "definition_id": flow_id, "plan_ref": plan_ref}],
        "task_index": [],
    }
    _write_temp_file(wroot, CATALOG_PATH, commit_projection.serialized(cat_doc))

    ci_rel = "logs/ci/probe-change-intents.json"
    _write_temp_file(wroot, ci_rel, _encode_json_bytes({
        "schema_version": "newrouge.b-route-task-change-intents.v1",
        "operations": [{
            "action": "create",
            "view": "back",
            "candidate_key": "cand-probe-producer",
            "title": "Implement governed confirm command",
            "requirement_ids": [req_id],
            "flow_ids": [flow_id],
            "part_kinds": ["domain_rules"],
            "roles": ["producer"],
            "rationale": "Incremental gap for governed confirm command.",
            "proposed_fields": {
                "description": "Implement governed confirm command.",
                "depends_on": ["1"],
                "layer": "core",
                "owner": "architecture",
                "priority": "P1",
                "adr_refs": ["ADR-0004"],
                "overlay_refs": [],
                "contractRefs": [],
                "test_refs": ["Game.Core.Tests/ProbeTests.cs"],
            },
        }],
    }))
    rc_prev, prev_doc = _invoke_cli_json(prev_cli.main, [
        "--root", str(wroot), "--plan-id", plan_id, "--scope-id", scope_id,
        "--audit-ref", audit_ref, "--change-intents", ci_rel, "--run-id", "probe-prev-01",
    ])
    if rc_prev != 0 or not (prev_doc or {}).get("ok"):
        raise RuntimeError(f"AC-5 probe 3.1 preview failed: rc={rc_prev}")

    base_files = {
        p.relative_to(wroot).as_posix(): p.read_bytes()
        for p in sorted(wroot.rglob("*"))
        if p.is_file()
    }
    meta = {
        "plan_id": plan_id,
        "scope_id": scope_id,
        "audit_ref": audit_ref,
        "preview_path": prev_doc["report_path"],
        "change_intents_path": ci_rel,
    }
    _CACHED_AC5_PROBE_TEMPLATE = (td, wroot, base_files, meta)
    return wroot, base_files, meta


def _raw_ref_on(root: Path, rel: str, schema_ver: str) -> dict[str, Any]:
    raw = (root / rel).read_bytes()
    return {"path": rel, "schema_version": schema_ver, "raw_digest": codec.raw_digest(raw)}


def _verify_ac5_replay_recovery_and_ungoverned_edit_block(
    include_contract_probes: bool,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    global _CACHED_AC5_PROBE_OUT
    start_len = len(diagnostics)
    if not include_contract_probes:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "ac5_probes",
            "include_contract_probes=True",
            False,
            None,
        ))
        return {"ok": False}

    if _CACHED_AC5_PROBE_OUT is not None:
        return copy.deepcopy(_CACHED_AC5_PROBE_OUT)

    probes: dict[str, Any] = {}

    # Probe A & C: Complete 3C compile -> advance Task 2 status to in-progress -> repeat publish noop=True preserves in-progress -> direct ungoverned tasks.json definition edit blocks!
    wroot, _, meta = _get_cached_ac5_probe_workspace()
    op_a = "OP-probe-3c-replay"
    audit_doc = codec.strict_json_loads((wroot / meta["audit_ref"]).read_bytes())
    req_rel = "logs/ci/probe-comp-req.json"
    _write_temp_file(wroot, req_rel, _encode_json_bytes({
        "schema_version": "newrouge.b-route-task-compilation-request.v1",
        "producer": "task_compilation",
        "operation_id": op_a,
        "plan_id": meta["plan_id"],
        "scope_id": meta["scope_id"],
        "audit_ref": _raw_ref_on(wroot, meta["audit_ref"], audit_doc["schema_version"]),
        "preview_ref": _raw_ref_on(wroot, meta["preview_path"], "newrouge.b-route-task-preview.v1"),
        "change_intents_ref": _raw_ref_on(wroot, meta["change_intents_path"], "newrouge.b-route-task-change-intents.v1"),
    }))
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "prepare", "--operation-id", op_a, "--request", req_rel])
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "reserve", "--operation-id", op_a])
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "apply", "--operation-id", op_a])
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "verify", "--operation-id", op_a])
    rc_pub1, pub1 = _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "publish", "--operation-id", op_a])

    # Lawfully advance Task 2 status in tasks.json to "in-progress" (simulating Chapter 6 execution progress)
    tm_doc = codec.strict_json_loads((wroot / TASKS_MASTER_PATH).read_bytes())
    for r in tm_doc["master"]["tasks"]:
        if r["id"] == 2:
            r["status"] = "in-progress"
    _write_temp_file(wroot, TASKS_MASTER_PATH, commit_projection.serialized(tm_doc))

    rc_pub2, pub2 = _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "publish", "--operation-id", op_a])
    tm_after = codec.strict_json_loads((wroot / TASKS_MASTER_PATH).read_bytes())
    t2_status = next(r["status"] for r in tm_after["master"]["tasks"] if r["id"] == 2)
    noop_preserved_status = (
        rc_pub1 == 0
        and (pub1 or {}).get("published") is True
        and rc_pub2 == 0
        and (pub2 or {}).get("noop") is True
        and t2_status == "in-progress"
    )
    probes["idempotent_publish_noop_preserves_advanced_status"] = {
        "ok": noop_preserved_status,
        "noop": (pub2 or {}).get("noop"),
        "task_status_after_noop": t2_status,
    }

    # Probe C: Direct ungoverned edit to tasks.json bypassing b-route-task-compile -> blocked fail-closed!
    tm_tamper = copy.deepcopy(tm_after)
    for r in tm_tamper["master"]["tasks"]:
        if r["id"] == 2:
            r["title"] = "UNGOVERNED HAND-EDITED TITLE BYPASSING 3C"
    tm_tamper["master"]["tasks"].append({
        "id": 999,
        "title": "Ungoverned rogue task",
        "description": "Injected directly into tasks.json.",
        "status": "pending",
        "priority": "P1",
        "dependencies": [],
        "subtasks": [],
    })
    _write_temp_file(wroot, TASKS_MASTER_PATH, commit_projection.serialized(tm_tamper))
    rc_read_tamper, _ = _invoke_cli_json(comp_cli.main, ["--root", str(wroot), "--stage", "read", "--operation-id", op_a])
    orig_999 = task_resolver.resolve_task_origin(wroot, 999)
    iset_2 = input_set.resolve_input_set(wroot, 2)
    ungoverned_blocked = (
        rc_read_tamper != 0
        and (orig_999.get("ok") is False or orig_999.get("route") != "B")
        and iset_2.get("valid_input_set") is False
    )
    probes["direct_ungoverned_tasks_json_edit_blocked"] = {
        "ok": ungoverned_blocked,
        "read_rc": rc_read_tamper,
        "rogue_task_route": orig_999.get("route"),
        "tampered_task_valid_input_set": iset_2.get("valid_input_set"),
    }

    # Probe B: Interrupted mid-apply operation checks original before-image and rolls forward via recover!
    wroot_b, _, meta_b = _get_cached_ac5_probe_workspace()
    op_b = "OP-probe-3c-recover"
    audit_doc_b = codec.strict_json_loads((wroot_b / meta_b["audit_ref"]).read_bytes())
    req_rel_b = "logs/ci/probe-comp-req-b.json"
    _write_temp_file(wroot_b, req_rel_b, _encode_json_bytes({
        "schema_version": "newrouge.b-route-task-compilation-request.v1",
        "producer": "task_compilation",
        "operation_id": op_b,
        "plan_id": meta_b["plan_id"],
        "scope_id": meta_b["scope_id"],
        "audit_ref": _raw_ref_on(wroot_b, meta_b["audit_ref"], audit_doc_b["schema_version"]),
        "preview_ref": _raw_ref_on(wroot_b, meta_b["preview_path"], "newrouge.b-route-task-preview.v1"),
        "change_intents_ref": _raw_ref_on(wroot_b, meta_b["change_intents_path"], "newrouge.b-route-task-change-intents.v1"),
    }))
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot_b), "--stage", "prepare", "--operation-id", op_b, "--request", req_rel_b])
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot_b), "--stage", "reserve", "--operation-id", op_b])

    orig_back_bytes = (wroot_b / TASKS_BACK_PATH).read_bytes()
    orig_gp_bytes = (wroot_b / TASKS_GAMEPLAY_PATH).read_bytes()
    _invoke_cli_json(comp_cli.main, ["--root", str(wroot_b), "--stage", "apply", "--operation-id", op_b])

    # Simulate crash mid-apply: revert tasks_back.json and tasks_gameplay.json to before-image while commit.json + pending marker exist,
    # and first tamper tasks_back.json to verify strict pre-image check rejects corrupted before-image!
    intent_rel, _ = commit._paths(op_b)
    intent_path = wroot_b / intent_rel
    intent_obj = codec.strict_json_loads(intent_path.read_bytes())
    intent_obj["phase"] = "intent"
    intent_sealed = commit._seal(intent_obj)
    intent_path.write_bytes(commit_projection.serialized(intent_sealed))

    (wroot_b / TASKS_BACK_PATH).write_bytes(orig_back_bytes + b"\n")
    (wroot_b / TASKS_GAMEPLAY_PATH).write_bytes(orig_gp_bytes)
    # Tamper content of tasks_back.json so neither before nor after projection matches
    bad_back = codec.strict_json_loads(orig_back_bytes)
    bad_back[0]["title"] = "CORRUPTED BEFORE IMAGE"
    _write_temp_file(wroot_b, TASKS_BACK_PATH, commit_projection.serialized(bad_back))
    rc_tamper_rec, _ = _invoke_cli_json(comp_cli.main, ["--root", str(wroot_b), "--stage", "recover-inspect", "--operation-id", op_b])

    # Restore exact original before-image on tasks_back.json -> recover-inspect sees partial & recover rolls forward to complete!
    (wroot_b / TASKS_BACK_PATH).write_bytes(orig_back_bytes)
    rc_insp, insp_doc = _invoke_cli_json(comp_cli.main, ["--root", str(wroot_b), "--stage", "recover-inspect", "--operation-id", op_b])
    rc_rec, rec_out = _invoke_cli_json(comp_cli.main, ["--root", str(wroot_b), "--stage", "recover", "--operation-id", op_b])
    recover_ok = (
        rc_tamper_rec != 0
        and rc_insp == 0
        and (insp_doc or {}).get("physical_state") == "partial"
        and rc_rec == 0
        and (rec_out or {}).get("published") is True
        and (rec_out or {}).get("state") == "complete"
    )
    probes["interrupted_preimage_check_and_recover_rollforward"] = {
        "ok": recover_ok,
        "tampered_before_image_rc": rc_tamper_rec,
        "inspected_physical_state": (insp_doc or {}).get("physical_state"),
        "recover_rc": rc_rec,
        "recovered_state": (rec_out or {}).get("state"),
    }

    if not (noop_preserved_status and ungoverned_blocked and recover_ok):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "ac5_replay_recover_probes",
            "idempotent noop preserves live status, interrupted op verifies pre-image & recovers, and ungoverned tasks.json edit blocks",
            probes,
            None,
        ))

    res_ac5 = {
        "ok": len(diagnostics) == start_len,
        "probes": probes,
    }
    if res_ac5["ok"]:
        _CACHED_AC5_PROBE_OUT = copy.deepcopy(res_ac5)
    return res_ac5


# ---------------------------------------------------------------------------
# Public Entrypoints & Exclusive Report Helpers
# ---------------------------------------------------------------------------

def validate_binding_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return alignment.validate_alignment_report_path(root, report_rel)


def write_binding_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return alignment.write_alignment_report(root, report_rel, payload)


def verify_reward_incremental_binding(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    adoption_operation_id: str = DEFAULT_ADOPTION_OPERATION_ID,
    compile_operation_id: str = DEFAULT_3C_OPERATION_ID,
    chapter4_operation_id: str = DEFAULT_CH4_OPERATION_ID,
    stage5_operation_id: str = DEFAULT_STAGE5_OPERATION_ID,
    include_contract_probes: bool = True,
) -> dict[str, Any]:
    """Execute read-only Story 5.3 verification covering AC-1 through AC-5."""
    root_resolved = observability._validate_root(root)
    pl_id = validate_id_arg(plan_id, "plan_id")
    adopt_op = validate_id_arg(adoption_operation_id, "adoption_operation_id")
    comp_op = validate_id_arg(compile_operation_id, "compile_operation_id")
    ch4_op = validate_id_arg(chapter4_operation_id, "chapter4_operation_id")
    s5_op = validate_id_arg(stage5_operation_id, "stage5_operation_id")

    diagnostics: list[dict[str, Any]] = []

    manifests_by_path: dict[str, dict[str, Any]] = {}
    for mpath in (MVG_CRITICAL_PATH, MVG_FULL_PATH, MVG_PILOT_PATH):
        mdoc, _, _ = _safe_read_json(root_resolved, mpath, diagnostics, allow_logs=False)
        if isinstance(mdoc, dict):
            manifests_by_path[mpath] = mdoc

    r134_live = _safe_path(root_resolved, f"logs/ci/chapter5/readiness/task-{EXPECTED_PRODUCER_TASK_ID}.json", allow_logs=True)
    r135_live = _safe_path(root_resolved, f"logs/ci/chapter5/readiness/task-{EXPECTED_CONSUMER_TASK_ID}.json", allow_logs=True)
    has_live_readiness = r134_live.is_file() and r135_live.is_file()
    iset_by_tid: dict[int, dict[str, Any]] | None = None
    if not has_live_readiness:
        iset_by_tid = {
            tid: input_set.resolve_input_set(root_resolved, tid)
            for tid in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID)
        }

    ac2, docs = _verify_ac2_dual_lineage_and_shared_publication(
        root_resolved,
        pl_id,
        adopt_op,
        comp_op,
        ch4_op,
        s5_op,
        diagnostics,
        iset_by_tid=iset_by_tid,
    )
    active_stage5_binding_path = docs.get("active_stage5_binding_path") or f"docs/planning/b-route/bindings/{pl_id}/3.json"
    ac1, master_by_id, _back_rows, _gp_rows, _b_tids, ac1_old_done_guards_ok = _verify_ac1_incremental_gap_and_legacy_preservation(
        root_resolved,
        pl_id,
        docs.get("origins"),
        docs.get("b1"),
        docs.get("b2"),
        docs.get("active_binding"),
        manifests_by_path,
        diagnostics,
    )
    ac3 = _verify_ac3_stage4_production_boundary_and_bcl_reuse(
        root_resolved,
        docs.get("plan"),
        docs.get("b2"),
        docs.get("active_binding"),
        docs.get("ch4_receipt"),
        diagnostics,
    )
    ac4, ac4_old_done_covers_false = _verify_ac4_stage5_readiness_and_chapter6_gate(
        root_resolved,
        pl_id,
        docs.get("plan"),
        docs.get("active_binding"),
        master_by_id,
        manifests_by_path,
        include_contract_probes,
        diagnostics,
        active_stage5_binding_path=active_stage5_binding_path,
        iset_by_tid=iset_by_tid,
    )
    ac5 = _verify_ac5_replay_recovery_and_ungoverned_edit_block(
        include_contract_probes,
        diagnostics,
    )

    old_done_satisfies_new_obligations = not (ac1_old_done_guards_ok and ac4_old_done_covers_false)
    ac1["old_done_satisfies_new_obligations"] = old_done_satisfies_new_obligations
    if old_done_satisfies_new_obligations:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "old_done_satisfies_new_obligations",
            False,
            True,
            active_stage5_binding_path,
        ))

    ok = len(diagnostics) == 0
    invariants_out = {
        "incremental_binding_verified": bool(ok),
        **INVARIANTS,
        "old_done_satisfies_new_obligations": old_done_satisfies_new_obligations,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "adoption_operation_id": adopt_op,
        "compile_operation_id": comp_op,
        "chapter4_operation_id": ch4_op,
        "stage5_operation_id": s5_op,
        "include_contract_probes": bool(include_contract_probes),
        "ac1_incremental_gap_and_legacy_preservation": ac1,
        "ac2_dual_lineage_and_shared_publication": ac2,
        "ac3_stage4_production_boundary_and_bcl_reuse": ac3,
        "ac4_stage5_readiness_and_chapter6_gate": ac4,
        "ac5_replay_recovery_and_ungoverned_edit_block": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
