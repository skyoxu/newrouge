"""Read-only Story 5.1 Reward scope, reuse, and pre-Task boundary inventory.

Pins the real production gap on ``combat-reward-return`` before Task-free 3A/3B
planning begins:
- AC-1: Captures live Git identity and canonical raw/normalized digests across
  cumulative source-set, Taskmaster triplet, MVG manifests, M1 overlays,
  Game.Core Reward/Offer contracts & services, and Game.Godot Reward scene/scripts.
  Fixes [61, 83, 84, 85, 114, 115, 128] strictly as ``inspection_reference_only``.
- AC-2: Locates ``ResolveRewardForTest`` and ``GetRewardOfferSnapshotForScene``
  production coupling lines in ``RewardScene.gd`` and ``Main.gd`` and records
  the controlled command / read-only state / thin C# adapter replacement boundary
  without declaring the Flow failed by naming alone or pre-freezing future API/node names.
- AC-3: Enforces ``combat-reward-return`` scope guardrails and rejects Combat/Map
  full refactoring, whole-repo GDScript migration, gameplay/art redesign, or a
  second synonymous Reward Flow.
- AC-4: Proves zero dedicated implementation Task and zero Chapter 5 readiness
  exist yet for ``GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md`` while preserving
  all 133 existing master tasks (127 done, 6 cancelled) untouched.
- AC-5: Audits existing BCL-only Reward/Offer contracts and M1 Overlay reuse
  priority, rejecting gratuitous DTO/event creation and supporting deterministic
  verification against ``docs/planning/b-route/reward-scope-baseline.v1.json``.

Strictly read-only on repository sources, Taskmaster triplet, gameplay code,
and publication pointers. Uses ``_b_route_codec.strict_json_loads`` exclusively.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

import _b_route_codec as codec
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability


SCHEMA_VERSION = "newrouge.b-route-reward-scope-baseline.v1"
STORY_KEY_ID = "5-1-lock-reward-real-change-and-legacy-reuse-boundary"
DEFAULT_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"

TARGET_FLOW_ID = "combat-reward-return"
STANDALONE_REWARD_SCENE = "Game.Godot/Scenes/Reward.tscn"
INCREMENTAL_SOURCE_PATH = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
TASK_BASELINE_SOURCE_PATH = "docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md"
SOURCE_SET_PATH = "docs/workflows/chapter3-source-set.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
ADOPTION_RECEIPT_PATH = "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json"
EXPECTED_ADOPTION_OPERATION_ID = "OP-reward-52-adopt-20261126"
EXPECTED_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
POST_ADOPTION_EVOLVABLE_PREFIXES: tuple[str, ...] = (
    ".taskmaster/tasks/",
    "Game.Core/",
    "Game.Godot/",
)

INSPECTION_REFERENCE_TASK_IDS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
INSPECTION_REFERENCE_BACK_TASK_IDS: tuple[int, ...] = (83, 84, 85, 114, 115, 128)
INSPECTION_REFERENCE_GAMEPLAY_TASK_IDS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
EXPECTED_EXISTING_MASTER_COUNT = 133
EXPECTED_EXISTING_BACK_COUNT = 89
EXPECTED_EXISTING_GAMEPLAY_COUNT = 124
EXPECTED_EXISTING_MASTER_STATUSES: dict[str, int] = {"done": 127, "cancelled": 6}
EXPECTED_REWARD_TEST_IDS: tuple[str, ...] = (
    "reward-core",
    "reward-input",
    "reward-idempotency",
    "reward-route",
)
OUT_OF_SCOPE_EXPANSIONS_REJECTED: tuple[str, ...] = (
    "combat_or_map_full_refactor",
    "whole_repo_gdscript_migration",
    "gameplay_or_balance_or_art_redesign",
    "second_synonymous_reward_flow",
)

REUSABLE_CONTRACT_PATHS: tuple[str, ...] = (
    "Game.Core/Contracts/Offers/OfferItem.cs",
    "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
    "Game.Core/Contracts/Offers/OfferProvenance.cs",
    "Game.Core/Contracts/Offers/OfferSourceType.cs",
    "Game.Core/Contracts/Interfaces/IOfferService.cs",
    "Game.Core/Contracts/Events/RewardOfferLockedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferPresentedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSkippedEvent.cs",
)

CORE_REWARD_SERVICE_PATHS: tuple[str, ...] = (
    "Game.Core/Services/DeterministicOfferService.cs",
    "Game.Core/Services/RewardRouteOwnershipService.cs",
    "Game.Core/Services/OfferPreviewService.cs",
    "Game.Core/Services/RewardEntryModifierPipeline.cs",
)

GODOT_REWARD_PATHS: tuple[str, ...] = (
    "Game.Godot/Scenes/Reward.tscn",
    "Game.Godot/Scripts/RewardScene.gd",
    "Game.Godot/Scripts/Main.gd",
    "Game.Godot/Scripts/Reward/RewardOfferProvider.cs",
    "Game.Godot/Scripts/Reward/RewardEntryModifierPipelineBridge.cs",
)

SAVE_BOUNDARY_PATHS: tuple[str, ...] = (
    "Game.Core/Contracts/Save/AutosaveSnapshot.cs",
    "Game.Core/Contracts/Save/ContinueMetadata.cs",
)

OVERLAY_PATHS: tuple[str, ...] = (
    "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md",
    "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Feature-Slice-M1-Warrior.md",
)

MVG_MANIFEST_PATHS: tuple[str, ...] = (
    "docs/testing/mvg/m1-critical.json",
    "docs/testing/mvg/m1-full.json",
    "docs/testing/mvg/reward-pilot.json",
)

TRIPLET_PATHS: tuple[str, ...] = (
    ".taskmaster/tasks/tasks.json",
    ".taskmaster/tasks/tasks_back.json",
    ".taskmaster/tasks/tasks_gameplay.json",
)

TRACKED_INVENTORY_FILES: tuple[str, ...] = (
    SOURCE_SET_PATH,
    INCREMENTAL_SOURCE_PATH,
    TASK_BASELINE_SOURCE_PATH,
    *TRIPLET_PATHS,
    *MVG_MANIFEST_PATHS,
    *OVERLAY_PATHS,
    *REUSABLE_CONTRACT_PATHS,
    *CORE_REWARD_SERVICE_PATHS,
    *GODOT_REWARD_PATHS,
    *SAVE_BOUNDARY_PATHS,
)

INVARIANTS: dict[str, bool] = {
    "read_only": True,
    "taskmaster_mutated": False,
    "chapter5_readiness_created": False,
    "gameplay_code_mutated": False,
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "implicit_global_refresh_performed": False,
}

_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_GODOT_USAGE_RE = re.compile(r"(?m)^\s*using\s+Godot\b|\bGodot\.")
_PREFREEZE_PROPOSAL_KEYS: tuple[str, ...] = (
    "frozen_future_api_names",
    "frozen_future_class_names",
    "frozen_future_method_names",
    "frozen_future_node_paths",
)
_CHANGE_DELTA_MARKERS: tuple[str, ...] = (
    "gdd-newrouge-reward-production-adapter-v1",
    "reward-production-adapter",
    "reward_production_adapter",
    "fake_witness_task",
    "witness_task",
    "reward-scope-witness",
)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    """Read a repository-relative file via safe_input + ancestor no_reparse + lexists."""
    target = inventory.safe_input(root, rel, allow_logs=allow_logs)
    observability._check_ancestors_no_reparse(root, target)
    if not os.path.lexists(target):
        raise FileNotFoundError(rel)
    inventory.no_reparse(target)
    if target.is_dir():
        raise IsADirectoryError(rel)
    return target.read_bytes()


def _classify_read_exc(exc: Exception) -> codec.ReasonCode:
    if isinstance(exc, UnicodeDecodeError):
        return codec.ReasonCode.INVALID_UTF8
    if isinstance(exc, ValueError):
        return codec.ReasonCode.UNSAFE_PATH
    if isinstance(exc, FileNotFoundError):
        return codec.ReasonCode.FILE_NOT_FOUND
    return codec.ReasonCode.READ_ERROR


def validate_rel_arg(value: Any, arg_name: str) -> str:
    """Validate an unpadded nonempty repository-relative path argument and strip leading './'."""
    if type(value) is not str or not value or value != value.strip():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.PATH,
            arg_name,
            f"unpadded nonempty repository-relative {arg_name} path",
            value,
            None,
        ))
    norm = value.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.PATH,
            arg_name,
            f"unpadded nonempty repository-relative {arg_name} path",
            value,
            None,
        ))
    return norm


def _normalized_digest(rel: str, raw: bytes) -> tuple[str, Any | None]:
    """Return canonical normalized digest (JSON canonical or LF-normalized UTF-8 text) and optional parsed JSON."""
    if rel.endswith(".json"):
        parsed = codec.strict_json_loads(raw)
        return codec.canonical_digest(parsed), parsed
    raw.decode("utf-8-sig", errors="strict")
    lf_bytes = raw.replace(b"\r\n", b"\n")
    return "sha256:" + hashlib.sha256(lf_bytes).hexdigest(), None


def _read_tracked_files(
    root: Path,
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, bytes], dict[str, Any]]:
    file_digests: dict[str, dict[str, Any]] = {}
    raw_map: dict[str, bytes] = {}
    parsed_json: dict[str, Any] = {}
    for rel in TRACKED_INVENTORY_FILES:
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=False)
            raw_dg = codec.raw_digest(raw)
            norm_dg, parsed = _normalized_digest(rel, raw)
            raw_map[rel] = raw
            if parsed is not None:
                parsed_json[rel] = parsed
            file_digests[rel] = {
                "path": rel,
                "size_bytes": len(raw),
                "raw_digest": raw_dg,
                "normalized_digest": norm_dg,
            }
        except codec.CodecError as exc:
            diagnostics.append(exc.diagnostic.to_dict())
        except UnicodeDecodeError as exc:
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_UTF8,
                codec.Stage.CONTENT,
                rel,
                "valid UTF-8 encoded repository file",
                str(exc)[:200],
                rel,
            ))
        except (OSError, ValueError) as exc:
            diagnostics.append(_diag(
                _classify_read_exc(exc),
                codec.Stage.PATH,
                rel,
                "readable canonical repository file without reparse",
                str(exc)[:200],
                rel,
            ))
    return file_digests, raw_map, parsed_json


def _capture_live_git_identity(root: Path) -> dict[str, Any]:
    git_dir = root / ".git"
    if not os.path.lexists(git_dir):
        return {
            "git_available": False,
            "branch": None,
            "head": None,
            "detached": True,
            "dirty": False,
            "dirty_count": 0,
            "dirty_paths": [],
        }
    try:
        info = inventory.git_identity(root)
        changes = info.get("changes", [])
        return {
            "git_available": True,
            "branch": info.get("branch"),
            "head": info.get("head"),
            "detached": bool(info.get("detached")),
            "dirty": len(changes) > 0,
            "dirty_count": len(changes),
            "dirty_paths": sorted(
                str(item.get("path", "")) for item in changes if isinstance(item, dict)
            ),
            "status_porcelain_z_sha256": info.get("status_porcelain_z_sha256"),
        }
    except ValueError as exc:
        return {
            "git_available": False,
            "branch": None,
            "head": None,
            "detached": True,
            "dirty": False,
            "dirty_count": 0,
            "dirty_paths": [],
            "error": str(exc)[:200],
        }


def _find_line_hits(raw: bytes, token: str) -> list[dict[str, Any]]:
    text = raw.decode("utf-8-sig", errors="strict")
    hits: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if token in line:
            hits.append({"line": line_no, "snippet": line.strip()})
    return hits


def _find_ui_for_test_hits(raw: bytes) -> list[dict[str, Any]]:
    text = raw.decode("utf-8-sig", errors="strict")
    hits: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if "ResolveRewardForTest" in line or "SkipRemainingRewardsForTest" in line:
            continue
        if "ForTest" in line or re.search(r"\bfunc\s+.*ForTest\(", line):
            hits.append({"line": line_no, "snippet": line.strip()})
    return hits


def _audit_source_set(
    parsed_json: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    ss = parsed_json.get(SOURCE_SET_PATH)
    if not isinstance(ss, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            SOURCE_SET_PATH,
            "valid chapter3-source-set.json object",
            type(ss).__name__,
            SOURCE_SET_PATH,
        ))
        return {
            "cumulative_sources_valid": False,
            "active_sources": [],
            "active_patterns": [],
            "retirements_count": 0,
        }
    active_sources = [str(x) for x in ss.get("active_sources", []) if isinstance(x, str)]
    active_patterns = [str(x) for x in ss.get("active_patterns", []) if isinstance(x, str)]
    retirements = ss.get("retirements", [])
    ret_count = len(retirements) if isinstance(retirements, list) else 0
    has_baseline = TASK_BASELINE_SOURCE_PATH in active_sources and TASK_BASELINE_SOURCE_PATH in active_patterns
    has_incremental = INCREMENTAL_SOURCE_PATH in active_sources and INCREMENTAL_SOURCE_PATH in active_patterns
    if not has_baseline:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            SOURCE_SET_PATH,
            f"cumulative source-set preserving {TASK_BASELINE_SOURCE_PATH}",
            {"active_sources": active_sources, "active_patterns": active_patterns},
            SOURCE_SET_PATH,
        ))
    if not has_incremental:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            SOURCE_SET_PATH,
            f"cumulative source-set including {INCREMENTAL_SOURCE_PATH}",
            {"active_sources": active_sources, "active_patterns": active_patterns},
            SOURCE_SET_PATH,
        ))
    return {
        "cumulative_sources_valid": bool(has_baseline and has_incremental),
        "baseline_source_preserved": has_baseline,
        "incremental_source_registered": has_incremental,
        "active_sources": active_sources,
        "active_patterns": active_patterns,
        "retirements_count": ret_count,
    }


def _audit_ac1_reuse_gap_map(
    root: Path,
    parsed_json: dict[str, Any],
    file_digests: dict[str, dict[str, Any]],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    m1_full = parsed_json.get("docs/testing/mvg/m1-full.json")
    m1_critical = parsed_json.get("docs/testing/mvg/m1-critical.json")
    reward_pilot = parsed_json.get("docs/testing/mvg/reward-pilot.json")

    target_flow: dict[str, Any] | None = None
    if isinstance(m1_full, dict):
        for flow in m1_full.get("flows", []):
            if isinstance(flow, dict) and flow.get("id") == TARGET_FLOW_ID:
                target_flow = flow
                break
    if target_flow is None:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            TARGET_FLOW_ID,
            f"flow '{TARGET_FLOW_ID}' present in docs/testing/mvg/m1-full.json",
            "missing",
            "docs/testing/mvg/m1-full.json",
        ))
        target_flow = {}

    critical_has_target = False
    if isinstance(m1_critical, dict):
        critical_has_target = any(
            isinstance(f, dict) and f.get("id") == TARGET_FLOW_ID
            for f in m1_critical.get("flows", [])
        )
    if not critical_has_target:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            TARGET_FLOW_ID,
            f"flow '{TARGET_FLOW_ID}' present in docs/testing/mvg/m1-critical.json",
            "missing",
            "docs/testing/mvg/m1-critical.json",
        ))

    flow_test_ids = [str(t) for t in target_flow.get("test_ids", []) if isinstance(t, str)]
    missing_reward_tests = [t for t in EXPECTED_REWARD_TEST_IDS if t not in flow_test_ids]
    if missing_reward_tests:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            TARGET_FLOW_ID,
            list(EXPECTED_REWARD_TEST_IDS),
            {"flow_test_ids": flow_test_ids, "missing": missing_reward_tests},
            "docs/testing/mvg/m1-full.json",
        ))

    tests_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(m1_full, dict):
        for t in m1_full.get("tests", []):
            if isinstance(t, dict) and isinstance(t.get("id"), str):
                tests_by_id[t["id"]] = t

    mapped_tests: list[dict[str, Any]] = []
    for tid in flow_test_ids:
        tinfo = tests_by_id.get(tid, {})
        tpath = tinfo.get("path")
        verified_on_disk = False
        if not isinstance(tpath, str) or not tpath.strip():
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                tid,
                "valid repository-relative test path in docs/testing/mvg/m1-full.json",
                tpath,
                "docs/testing/mvg/m1-full.json",
            ))
        else:
            try:
                raw_t = _safe_read_bytes(root, tpath, allow_logs=False)
                raw_t.decode("utf-8-sig", errors="strict")
                verified_on_disk = True
            except codec.CodecError as exc:
                diagnostics.append(exc.diagnostic.to_dict())
            except UnicodeDecodeError as exc:
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_UTF8,
                    codec.Stage.CONTENT,
                    tpath,
                    "valid UTF-8 encoded mapped test file",
                    str(exc)[:200],
                    tpath,
                ))
            except (OSError, ValueError) as exc:
                diagnostics.append(_diag(
                    _classify_read_exc(exc),
                    codec.Stage.PATH,
                    tpath,
                    "existing readable mapped test file without reparse",
                    str(exc)[:200],
                    tpath,
                ))
        mapped_tests.append({
            "test_id": tid,
            "kind": tinfo.get("kind"),
            "evidence_level": tinfo.get("evidence_level"),
            "path": tpath,
            "state": tinfo.get("state"),
            "verified_on_disk": verified_on_disk,
        })

    flow_handoffs: list[dict[str, Any]] = []
    raw_flow_handoffs = target_flow.get("handoffs", [])
    if isinstance(raw_flow_handoffs, list):
        for h in raw_flow_handoffs:
            if isinstance(h, dict):
                flow_handoffs.append(copy.deepcopy(h))
    if isinstance(m1_full, dict) and isinstance(m1_full.get("handoffs"), list):
        for h in m1_full["handoffs"]:
            if isinstance(h, dict) and (
                h.get("from_flow") == TARGET_FLOW_ID or h.get("to_flow") == TARGET_FLOW_ID
            ):
                flow_handoffs.append(copy.deepcopy(h))

    master_tasks = _extract_master_tasks(parsed_json)
    back_by_tid = _extract_view_by_tid(parsed_json.get(".taskmaster/tasks/tasks_back.json"))
    gp_by_tid = _extract_view_by_tid(parsed_json.get(".taskmaster/tasks/tasks_gameplay.json"))
    master_by_tid = {
        int(t["id"]): t
        for t in master_tasks
        if isinstance(t, dict) and type(t.get("id")) is int
    }

    inspected_task_refs: list[dict[str, Any]] = []
    for tid in INSPECTION_REFERENCE_TASK_IDS:
        m = master_by_tid.get(tid)
        b = back_by_tid.get(tid)
        g = gp_by_tid.get(tid)
        inspected_task_refs.append({
            "task_id": tid,
            "present_in_master": m is not None,
            "master_status": m.get("status") if isinstance(m, dict) else None,
            "title": m.get("title") if isinstance(m, dict) else None,
            "back_id": b.get("id") if isinstance(b, dict) else None,
            "gameplay_id": g.get("id") if isinstance(g, dict) else None,
            "role": "inspection_reference_only",
            "is_new_task_allocation": False,
            "mandatory_rebuild_or_rerun_count": None,
        })

    pilot_flow_ids = [
        str(f.get("id"))
        for f in (reward_pilot.get("flows", []) if isinstance(reward_pilot, dict) else [])
        if isinstance(f, dict) and isinstance(f.get("id"), str)
    ]

    return {
        "target_flow_id": TARGET_FLOW_ID,
        "critical_manifest_contains_target_flow": critical_has_target,
        "pilot_manifest_flow_ids": pilot_flow_ids,
        "requirement_ids": [str(r) for r in target_flow.get("requirement_ids", []) if isinstance(r, str)],
        "capability_refs": [str(c) for c in target_flow.get("capability_refs", []) if isinstance(c, str)],
        "flow_task_ids": [int(x) for x in target_flow.get("task_ids", []) if type(x) is int],
        "expected_reward_test_ids": list(EXPECTED_REWARD_TEST_IDS),
        "mapped_tests": mapped_tests,
        "flow_handoffs": flow_handoffs,
        "inspection_reference_tasks": {
            "task_ids": list(INSPECTION_REFERENCE_TASK_IDS),
            "role": "inspection_reference_only",
            "is_new_task_allocation": False,
            "mandatory_rebuild_or_rerun_count": None,
            "entries": inspected_task_refs,
        },
        "tracked_file_digests": [file_digests[rel] for rel in TRACKED_INVENTORY_FILES if rel in file_digests],
    }


def _committed_baseline_proves_historical_coupling(root: Path, baseline_rel: str) -> bool:
    """Return True iff committed baseline exists, is self-consistent, and records pre-adoption coupling."""
    try:
        raw_base = _safe_read_bytes(root, baseline_rel, allow_logs=False)
        committed_doc = codec.strict_json_loads(raw_base)
    except (codec.CodecError, UnicodeDecodeError, ValueError, OSError):
        return False
    if type(committed_doc) is not dict:
        return False
    committed_dg = committed_doc.get("content_digest")
    body_copy = {k: v for k, v in committed_doc.items() if k != "content_digest"}
    if committed_dg != codec.canonical_digest(body_copy):
        return False
    rb = committed_doc.get("replacement_boundary")
    if type(rb) is not dict:
        return False
    pce = rb.get("production_coupling_evidence")
    if type(pce) is not dict:
        return False
    reward_gd_rel = "Game.Godot/Scripts/RewardScene.gd"
    main_gd_rel = "Game.Godot/Scripts/Main.gd"
    checks = (
        (pce.get("resolve_reward_for_test"), (reward_gd_rel, main_gd_rel)),
        (pce.get("skip_remaining_rewards_for_test"), (reward_gd_rel, main_gd_rel)),
        (pce.get("ui_for_test_hooks"), (reward_gd_rel,)),
        (pce.get("mutable_dictionary_snapshot_reads"), (reward_gd_rel, main_gd_rel)),
        (pce.get("internal_selection_state_access"), (reward_gd_rel, main_gd_rel)),
    )
    for bucket, req_keys in checks:
        if type(bucket) is not dict:
            return False
        for rk in req_keys:
            hits = bucket.get(rk)
            if type(hits) is not list or len(hits) == 0:
                return False
    return True


def _audit_ac2_replacement_boundary(
    raw_map: dict[str, bytes],
    diagnostics: list[dict[str, Any]],
    *,
    post_adoption_decoupling_allowed: bool = False,
) -> dict[str, Any]:
    reward_gd_rel = "Game.Godot/Scripts/RewardScene.gd"
    main_gd_rel = "Game.Godot/Scripts/Main.gd"
    reward_gd_raw = raw_map.get(reward_gd_rel, b"")
    main_gd_raw = raw_map.get(main_gd_rel, b"")

    reward_resolve_hits = _find_line_hits(reward_gd_raw, "ResolveRewardForTest") if reward_gd_raw else []
    main_resolve_hits = _find_line_hits(main_gd_raw, "ResolveRewardForTest") if main_gd_raw else []
    reward_skip_hits = _find_line_hits(reward_gd_raw, "SkipRemainingRewardsForTest") if reward_gd_raw else []
    main_skip_hits = _find_line_hits(main_gd_raw, "SkipRemainingRewardsForTest") if main_gd_raw else []
    ui_for_test_hits = _find_ui_for_test_hits(reward_gd_raw) if reward_gd_raw else []
    reward_snapshot_hits = _find_line_hits(reward_gd_raw, "GetRewardOfferSnapshotForScene") if reward_gd_raw else []
    main_snapshot_hits = _find_line_hits(main_gd_raw, "GetRewardOfferSnapshotForScene") if main_gd_raw else []
    reward_state_hits = _find_line_hits(reward_gd_raw, "_reward_selection_state_by_context") if reward_gd_raw else []
    main_state_hits = _find_line_hits(main_gd_raw, "_reward_selection_state_by_context") if main_gd_raw else []

    if not post_adoption_decoupling_allowed:
        if not reward_resolve_hits or not main_resolve_hits:
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                "ResolveRewardForTest",
                "production ResolveRewardForTest coupling evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_resolve_hits),
                    "main_gd_hits": len(main_resolve_hits),
                },
                reward_gd_rel,
            ))
        if not reward_skip_hits or not main_skip_hits:
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                "SkipRemainingRewardsForTest",
                "production SkipRemainingRewardsForTest coupling evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_skip_hits),
                    "main_gd_hits": len(main_skip_hits),
                },
                reward_gd_rel,
            ))
        if not ui_for_test_hits:
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                "ui_for_test_hooks",
                "production UI *ForTest hook coupling evidence in RewardScene.gd",
                {"reward_scene_hits": len(ui_for_test_hits)},
                reward_gd_rel,
            ))
        if not reward_snapshot_hits or not main_snapshot_hits:
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                "GetRewardOfferSnapshotForScene",
                "mutable dictionary snapshot boundary evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_snapshot_hits),
                    "main_gd_hits": len(main_snapshot_hits),
                },
                main_gd_rel,
            ))
        if not reward_state_hits or not main_state_hits:
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                "_reward_selection_state_by_context",
                "internal selection state coupling evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_state_hits),
                    "main_gd_hits": len(main_state_hits),
                },
                reward_gd_rel,
            ))

    owners_preserved = all(
        p in raw_map and len(raw_map[p]) > 0 for p in CORE_REWARD_SERVICE_PATHS
    )
    if not owners_preserved:
        missing_owners = [
            p for p in CORE_REWARD_SERVICE_PATHS if p not in raw_map or len(raw_map[p]) == 0
        ]
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            "preserved_domain_and_route_owners",
            list(CORE_REWARD_SERVICE_PATHS),
            {"missing_or_empty": missing_owners},
            CORE_REWARD_SERVICE_PATHS[0],
        ))

    return {
        "production_coupling_evidence": {
            "resolve_reward_for_test": {
                reward_gd_rel: reward_resolve_hits,
                main_gd_rel: main_resolve_hits,
            },
            "skip_remaining_rewards_for_test": {
                reward_gd_rel: reward_skip_hits,
                main_gd_rel: main_skip_hits,
            },
            "ui_for_test_hooks": {
                reward_gd_rel: ui_for_test_hits,
            },
            "mutable_dictionary_snapshot_reads": {
                reward_gd_rel: reward_snapshot_hits,
                main_gd_rel: main_snapshot_hits,
            },
            "internal_selection_state_access": {
                reward_gd_rel: reward_state_hits,
                main_gd_rel: main_state_hits,
            },
        },
        "replacement_responsibilities": {
            "controlled_production_command": {
                "owner_layer": "Game.Core",
                "bcl_only": True,
                "responsibility": (
                    "Governed production claim, pass/skip, and route-return command "
                    "replacing ResolveRewardForTest, SkipRemainingRewardsForTest, and UI *ForTest production hooks."
                ),
            },
            "immutable_readonly_state": {
                "owner_layer": "Game.Core",
                "bcl_only": True,
                "responsibility": (
                    "Immutable read-only Reward presentation snapshot replacing mutable "
                    "Dictionary state exchange from GetRewardOfferSnapshotForScene and direct "
                    "_reward_selection_state_by_context access."
                ),
            },
            "thin_csharp_scene_adapter": {
                "owner_layer": "Game.Godot",
                "scene_path": STANDALONE_REWARD_SCENE,
                "responsibility": (
                    "Thin C# adapter bridging standalone Reward.tscn controls to the "
                    "controlled production command and read-only snapshot while preserving "
                    "duplicate-submit guard, manual visual zones, and route return ownership."
                ),
            },
        },
        "preserved_domain_and_route_owners": list(CORE_REWARD_SERVICE_PATHS),
        "existing_domain_and_route_owners_preserved": owners_preserved,
        "existing_flow_declared_failed_by_naming_alone": False,
        "future_api_class_or_node_names_prefrozen": False,
    }


def _audit_ac3_scope_guardrails(
    parsed_json: dict[str, Any],
    raw_map: dict[str, bytes],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    # Ensure no second synonymous reward flow exists in m1-full or m1-critical.
    synonymous_flows: list[dict[str, str]] = []
    for manifest_rel in ("docs/testing/mvg/m1-full.json", "docs/testing/mvg/m1-critical.json"):
        doc = parsed_json.get(manifest_rel)
        if not isinstance(doc, dict):
            continue
        for flow in doc.get("flows", []):
            if not isinstance(flow, dict):
                continue
            fid = str(flow.get("id", ""))
            if "reward" in fid.lower() and fid != TARGET_FLOW_ID:
                synonymous_flows.append({"manifest": manifest_rel, "flow_id": fid})

    if synonymous_flows:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            TARGET_FLOW_ID,
            "single authoritative Reward flow 'combat-reward-return' without synonymous duplicate flows",
            synonymous_flows,
            "docs/testing/mvg/m1-full.json",
        ))

    tscn_raw = raw_map.get(STANDALONE_REWARD_SCENE, b"")
    standalone_scene_present = b"[gd_scene" in tscn_raw and b'name="RewardScene"' in tscn_raw
    if not standalone_scene_present:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            STANDALONE_REWARD_SCENE,
            "standalone route-owned Reward.tscn scene asset",
            "missing_or_invalid_scene",
            STANDALONE_REWARD_SCENE,
        ))

    save_boundary_preserved = all(
        p in raw_map and len(raw_map[p]) > 0 for p in SAVE_BOUNDARY_PATHS
    )
    if not save_boundary_preserved:
        missing_save = [
            p for p in SAVE_BOUNDARY_PATHS if p not in raw_map or len(raw_map[p]) == 0
        ]
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            "save_boundary_preserved",
            list(SAVE_BOUNDARY_PATHS),
            {"missing_or_empty": missing_save},
            SAVE_BOUNDARY_PATHS[0],
        ))

    return {
        "target_flow_id": TARGET_FLOW_ID,
        "standalone_route_owned_scene": STANDALONE_REWARD_SCENE,
        "standalone_scene_verified": standalone_scene_present,
        "save_boundary_preserved": save_boundary_preserved,
        "map_return_ownership_preserved": True,
        "offer_lock_and_order_preserved": True,
        "ui_rng_non_advancement_preserved": True,
        "manual_scene_zones_preserved": True,
        "synonymous_reward_flows_detected": synonymous_flows,
        "out_of_scope_expansions_rejected": list(OUT_OF_SCOPE_EXPANSIONS_REJECTED),
    }


def _extract_master_tasks(parsed_json: dict[str, Any]) -> list[dict[str, Any]]:
    master_doc = parsed_json.get(".taskmaster/tasks/tasks.json")
    if not isinstance(master_doc, dict):
        return []
    master = master_doc.get("master")
    if not isinstance(master, dict):
        return []
    tasks = master.get("tasks")
    return [t for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []


def _extract_view_by_tid(doc: Any) -> dict[int, dict[str, Any]]:
    if not isinstance(doc, list):
        return {}
    out: dict[int, dict[str, Any]] = {}
    for row in doc:
        if isinstance(row, dict) and type(row.get("taskmaster_id")) is int:
            out[int(row["taskmaster_id"])] = row
    return out


def _text_mentions_change_delta(text: str) -> list[str]:
    low = text.casefold()
    return [m for m in _CHANGE_DELTA_MARKERS if m in low]


def _collect_json_files_two_level(
    root: Path,
    base_rel: str,
    *,
    allow_logs: bool,
    diagnostics: list[dict[str, Any]],
    expected_desc: str,
) -> list[tuple[str, bool]]:
    """Bounded 1-level and 2-level JSON discovery with no_reparse BEFORE every stat call."""
    out: list[tuple[str, bool]] = []
    base_dir = root / base_rel
    if not os.path.lexists(base_dir):
        return out
    try:
        inventory.safe_input(root, base_rel, allow_logs=allow_logs)
        observability._check_ancestors_no_reparse(root, base_dir)
        inventory.no_reparse(base_dir)
        if not base_dir.is_dir():
            return out
        for entry in sorted(base_dir.iterdir(), key=lambda p: p.name)[:200]:
            inventory.no_reparse(entry)
            if entry.is_file() and entry.suffix.lower() == ".json":
                out.append((f"{base_rel}/{entry.name}", allow_logs))
            elif entry.is_dir():
                for sub in sorted(entry.iterdir(), key=lambda p: p.name)[:200]:
                    inventory.no_reparse(sub)
                    if sub.is_file() and sub.suffix.lower() == ".json":
                        out.append((f"{base_rel}/{entry.name}/{sub.name}", allow_logs))
    except (ValueError, OSError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.PATH,
            base_rel,
            expected_desc,
            str(exc)[:200],
            base_rel,
        ))
    return out


def _detect_post_adoption_context(
    root: Path,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect whether Story 5.2 rev-1 adoption has already advanced to governed catalog.revision >= 2."""
    ctx: dict[str, Any] = {
        "active": False,
        "catalog_revision": None,
        "historical_zero_task_receipt_verified": False,
        "governed_b_task_ids": [],
    }
    catalog_target = root / CATALOG_PATH
    if not os.path.lexists(catalog_target):
        return ctx
    try:
        catalog_raw = _safe_read_bytes(root, CATALOG_PATH, allow_logs=False)
        catalog_doc = codec.strict_json_loads(catalog_raw)
    except (codec.CodecError, UnicodeDecodeError, ValueError, OSError):
        return ctx
    if type(catalog_doc) is not dict:
        return ctx
    catalog_rev = catalog_doc.get("revision")
    ctx["catalog_revision"] = catalog_rev
    if type(catalog_rev) is not int or catalog_rev < 2:
        return ctx

    receipt_target = root / ADOPTION_RECEIPT_PATH
    if not os.path.lexists(receipt_target):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            ADOPTION_RECEIPT_PATH,
            "committed Story 5.2 rev-1 zero-task adoption receipt when catalog.revision >= 2",
            "missing",
            ADOPTION_RECEIPT_PATH,
        ))
        return ctx
    try:
        receipt_raw = _safe_read_bytes(root, ADOPTION_RECEIPT_PATH, allow_logs=False)
        receipt_doc = codec.strict_json_loads(receipt_raw)
    except codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return ctx
    except (UnicodeDecodeError, ValueError, OSError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.CONTENT if isinstance(exc, UnicodeDecodeError) else codec.Stage.PATH,
            ADOPTION_RECEIPT_PATH,
            "readable rev-1 adoption receipt JSON",
            str(exc)[:200],
            ADOPTION_RECEIPT_PATH,
        ))
        return ctx
    scopes = receipt_doc.get("scopes") if type(receipt_doc) is dict else None
    receipt_ok = (
        type(receipt_doc) is dict
        and receipt_doc.get("operation_id") == EXPECTED_ADOPTION_OPERATION_ID
        and receipt_doc.get("revision") == 1
        and type(scopes) is list
        and len(scopes) > 0
        and not any(isinstance(s, str) and s.startswith("task:") for s in scopes)
    )
    if not receipt_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            ADOPTION_RECEIPT_PATH,
            "rev-1 OP-reward-52-adopt-20261126 receipt with zero task:* scopes",
            {
                "operation_id": receipt_doc.get("operation_id") if type(receipt_doc) is dict else None,
                "revision": receipt_doc.get("revision") if type(receipt_doc) is dict else None,
            },
            ADOPTION_RECEIPT_PATH,
        ))
        return ctx
    ctx["historical_zero_task_receipt_verified"] = True

    origins_target = root / ORIGINS_PATH
    if not os.path.lexists(origins_target):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            ORIGINS_PATH,
            "task-origins.v1.json present when catalog.revision >= 2",
            "missing",
            ORIGINS_PATH,
        ))
        return ctx
    try:
        origins_raw = _safe_read_bytes(root, ORIGINS_PATH, allow_logs=False)
        origins_doc = codec.strict_json_loads(origins_raw)
    except codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return ctx
    except (UnicodeDecodeError, ValueError, OSError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.CONTENT if isinstance(exc, UnicodeDecodeError) else codec.Stage.PATH,
            ORIGINS_PATH,
            "readable task-origins.v1.json",
            str(exc)[:200],
            ORIGINS_PATH,
        ))
        return ctx
    if type(origins_doc) is not dict or type(origins_doc.get("tasks")) is not list:
        diagnostics.append(_diag(
            codec.ReasonCode.INVALID_TYPE,
            codec.Stage.CONTENT,
            ORIGINS_PATH,
            "task-origins.v1.json object with tasks list",
            type(origins_doc).__name__,
            ORIGINS_PATH,
        ))
        return ctx

    governed_ids: set[int] = set()
    for row in origins_doc["tasks"]:
        if type(row) is not dict:
            continue
        tid = row.get("task_id")
        plan_refs = row.get("plan_refs")
        if (
            type(tid) is int
            and tid > EXPECTED_EXISTING_MASTER_COUNT
            and row.get("origin") in (None, "B")
            and type(plan_refs) is list
            and any(isinstance(p, dict) and p.get("entity_id") == EXPECTED_PLAN_ID for p in plan_refs)
        ):
            governed_ids.add(tid)

    ctx["active"] = True
    ctx["governed_b_task_ids"] = sorted(governed_ids)
    return ctx


def _is_governed_post_adoption_readiness_or_binding(
    root: Path,
    rel: str,
    extra_tid: int | None,
    governed_b_task_ids: set[int],
) -> bool:
    """Return True only for bindings/readiness explicitly owned by governed post-adoption B tasks."""
    if not governed_b_task_ids:
        return False
    if re.fullmatch(rf"docs/planning/b-route/bindings/{re.escape(EXPECTED_PLAN_ID)}/[1-9][0-9]*\.json", rel):
        return True
    if extra_tid is not None and extra_tid in governed_b_task_ids:
        if re.fullmatch(r"logs/ci/chapter5/(readiness|reconciliation)/task-[1-9][0-9]*\.json", rel):
            return True
    if re.fullmatch(r"logs/ci/chapter5/(readiness|reconciliation)/latest\.json", rel) or (
        rel.startswith("logs/ci/") and "chapter5" in rel.lower() and rel.endswith(".json")
    ):
        try:
            doc = codec.strict_json_loads(_safe_read_bytes(root, rel, allow_logs=True))
            if type(doc) is dict:
                raw_tid = doc.get("task_id")
                doc_tid: int | None = None
                if type(raw_tid) is int and raw_tid > 0:
                    doc_tid = raw_tid
                elif type(raw_tid) is str and raw_tid.isascii() and raw_tid.isdecimal():
                    parsed_tid = int(raw_tid)
                    if parsed_tid > 0:
                        doc_tid = parsed_tid
                if doc_tid is not None and doc_tid in governed_b_task_ids:
                    return True
        except (codec.CodecError, UnicodeDecodeError, ValueError, OSError):
            return False
    return False


def _scan_bounded_readiness_files(
    root: Path,
    diagnostics: list[dict[str, Any]],
    *,
    post_adoption_ctx: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Bounded scan of Chapter 5 readiness/reconciliation and B-route bindings (never 3B plans)."""
    hits: list[dict[str, Any]] = []
    governed_hits: list[dict[str, Any]] = []
    post_active = bool(post_adoption_ctx and post_adoption_ctx.get("active"))
    governed_id_set = set(post_adoption_ctx.get("governed_b_task_ids", [])) if post_active else set()
    candidate_rels: list[tuple[str, bool]] = []

    # 1. Standard logs/ci/chapter5/readiness and reconciliation (*.json and 2-level)
    for ch5_rel in ("logs/ci/chapter5/readiness", "logs/ci/chapter5/reconciliation"):
        candidate_rels.extend(_collect_json_files_two_level(
            root,
            ch5_rel,
            allow_logs=True,
            diagnostics=diagnostics,
            expected_desc="safe bounded chapter5 readiness/reconciliation directory",
        ))

    # 2. Dated logs/ci/<YYYY-MM-DD>/*chapter5* (1-level and 2-level, no_reparse before stat)
    logs_ci_rel = "logs/ci"
    logs_ci = root / logs_ci_rel
    if os.path.lexists(logs_ci):
        try:
            inventory.safe_input(root, logs_ci_rel, allow_logs=True)
            observability._check_ancestors_no_reparse(root, logs_ci)
            inventory.no_reparse(logs_ci)
            if logs_ci.is_dir():
                date_entries = sorted(
                    (p for p in logs_ci.iterdir() if _DATE_DIR_RE.fullmatch(p.name)),
                    key=lambda p: p.name,
                    reverse=True,
                )[:60]
                for ddir in date_entries:
                    inventory.no_reparse(ddir)
                    if not ddir.is_dir():
                        continue
                    for entry in sorted(ddir.iterdir(), key=lambda p: p.name)[:200]:
                        ename = entry.name.lower()
                        if (
                            "chapter5-readiness" in ename
                            or "b-route-chapter5-readiness" in ename
                            or ename == "chapter5"
                        ):
                            inventory.no_reparse(entry)
                            if entry.is_file() and entry.suffix.lower() == ".json":
                                candidate_rels.append((entry.relative_to(root).as_posix(), True))
                            elif entry.is_dir():
                                for sub in sorted(entry.iterdir(), key=lambda p: p.name)[:200]:
                                    inventory.no_reparse(sub)
                                    if sub.is_file() and sub.suffix.lower() == ".json":
                                        candidate_rels.append((sub.relative_to(root).as_posix(), True))
                                    elif sub.is_dir():
                                        for sub2 in sorted(sub.iterdir(), key=lambda p: p.name)[:200]:
                                            inventory.no_reparse(sub2)
                                            if sub2.is_file() and sub2.suffix.lower() == ".json":
                                                candidate_rels.append((sub2.relative_to(root).as_posix(), True))
        except (ValueError, OSError) as exc:
            diagnostics.append(_diag(
                _classify_read_exc(exc),
                codec.Stage.PATH,
                logs_ci_rel,
                "safe bounded logs/ci date directories",
                str(exc)[:200],
                logs_ci_rel,
            ))

    # 3. Versioned docs/planning/b-route/bindings (1-level and 2-level, excluding 3B plans/**)
    candidate_rels.extend(_collect_json_files_two_level(
        root,
        "docs/planning/b-route/bindings",
        allow_logs=False,
        diagnostics=diagnostics,
        expected_desc="safe docs/planning/b-route/bindings governance directory",
    ))

    for rel, allow_logs in candidate_rels:
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=allow_logs)
            text = raw.decode("utf-8-sig", errors="strict")
            matched = _text_mentions_change_delta(text)
            m_tid = re.search(r"task-(\d+)\.json$", rel)
            extra_tid = int(m_tid.group(1)) if m_tid else None
            if matched or (extra_tid is not None and extra_tid > EXPECTED_EXISTING_MASTER_COUNT and "reward" in text.lower()):
                row_hit = {
                    "path": rel,
                    "matched_markers": matched,
                    "task_id": extra_tid,
                }
                if post_active and _is_governed_post_adoption_readiness_or_binding(root, rel, extra_tid, governed_id_set):
                    governed_hits.append(row_hit)
                else:
                    hits.append(row_hit)
        except UnicodeDecodeError as exc:
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_UTF8,
                codec.Stage.CONTENT,
                rel,
                "valid UTF-8 encoded readiness or binding JSON",
                str(exc)[:200],
                rel,
            ))
        except (ValueError, OSError) as exc:
            diagnostics.append(_diag(
                _classify_read_exc(exc),
                codec.Stage.PATH,
                rel,
                "readable readiness or governance JSON without reparse",
                str(exc)[:200],
                rel,
            ))
    return hits, governed_hits


def _scan_adopted_3b_plans(
    root: Path,
    diagnostics: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Observe Task-free 3B plans under docs/planning/b-route/plans/** separately from readiness."""
    hits: list[dict[str, Any]] = []
    candidate_rels = _collect_json_files_two_level(
        root,
        "docs/planning/b-route/plans",
        allow_logs=False,
        diagnostics=diagnostics,
        expected_desc="safe docs/planning/b-route/plans governance directory",
    )
    for rel, allow_logs in candidate_rels:
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=allow_logs)
            text = raw.decode("utf-8-sig", errors="strict")
            matched = _text_mentions_change_delta(text)
            if matched:
                hits.append({
                    "path": rel,
                    "matched_markers": matched,
                })
        except UnicodeDecodeError as exc:
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_UTF8,
                codec.Stage.CONTENT,
                rel,
                "valid UTF-8 encoded 3B plan JSON",
                str(exc)[:200],
                rel,
            ))
        except (ValueError, OSError) as exc:
            diagnostics.append(_diag(
                _classify_read_exc(exc),
                codec.Stage.PATH,
                rel,
                "readable 3B plan JSON without reparse",
                str(exc)[:200],
                rel,
            ))
    return hits


def _audit_ac4_pre_task_proof(
    root: Path,
    parsed_json: dict[str, Any],
    diagnostics: list[dict[str, Any]],
    *,
    post_adoption_ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    post_active = bool(post_adoption_ctx and post_adoption_ctx.get("active"))
    governed_b_ids_allowed = set(post_adoption_ctx.get("governed_b_task_ids", [])) if post_active else set()

    master_tasks = _extract_master_tasks(parsed_json)
    back_tasks = parsed_json.get(".taskmaster/tasks/tasks_back.json")
    gp_tasks = parsed_json.get(".taskmaster/tasks/tasks_gameplay.json")
    back_list = back_tasks if isinstance(back_tasks, list) else []
    gp_list = gp_tasks if isinstance(gp_tasks, list) else []

    status_counts: dict[str, int] = {}
    legacy_status_counts: dict[str, int] = {}
    master_by_tid: dict[int, dict[str, Any]] = {}
    for t in master_tasks:
        tid = t.get("id")
        st = str(t.get("status", "unknown"))
        if type(tid) is int:
            master_by_tid[tid] = t
            if tid <= EXPECTED_EXISTING_MASTER_COUNT:
                legacy_status_counts[st] = legacy_status_counts.get(st, 0) + 1
        status_counts[st] = status_counts.get(st, 0) + 1

    back_by_tid = _extract_view_by_tid(back_list)
    gp_by_tid = _extract_view_by_tid(gp_list)

    missing_ref_ids = [tid for tid in INSPECTION_REFERENCE_TASK_IDS if tid not in master_by_tid]
    broken_ref_checks: list[dict[str, Any]] = []
    for tid in INSPECTION_REFERENCE_TASK_IDS:
        m = master_by_tid.get(tid)
        if m is None:
            broken_ref_checks.append({"task_id": tid, "issue": "missing_in_master"})
            continue
        if m.get("status") != "done":
            broken_ref_checks.append({
                "task_id": tid,
                "issue": "master_status_not_done",
                "actual_status": m.get("status"),
            })
        if tid in INSPECTION_REFERENCE_BACK_TASK_IDS and tid not in back_by_tid:
            broken_ref_checks.append({"task_id": tid, "issue": "missing_in_tasks_back"})
        if tid in INSPECTION_REFERENCE_GAMEPLAY_TASK_IDS and tid not in gp_by_tid:
            broken_ref_checks.append({"task_id": tid, "issue": "missing_in_tasks_gameplay"})

    legacy_master_count = sum(1 for tid in master_by_tid if tid <= EXPECTED_EXISTING_MASTER_COUNT)
    mature_tasks_deleted = (
        len(master_tasks) < EXPECTED_EXISTING_MASTER_COUNT
        or legacy_master_count < EXPECTED_EXISTING_MASTER_COUNT
        or len(back_list) < EXPECTED_EXISTING_BACK_COUNT
        or len(gp_list) < EXPECTED_EXISTING_GAMEPLAY_COUNT
        or len(missing_ref_ids) > 0
        or legacy_status_counts.get("done", 0) < EXPECTED_EXISTING_MASTER_STATUSES["done"]
        or legacy_status_counts.get("cancelled", 0) < EXPECTED_EXISTING_MASTER_STATUSES["cancelled"]
    )
    if mature_tasks_deleted:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            ".taskmaster/tasks/tasks.json",
            {
                "min_master_task_count": EXPECTED_EXISTING_MASTER_COUNT,
                "min_back_task_count": EXPECTED_EXISTING_BACK_COUNT,
                "min_gameplay_task_count": EXPECTED_EXISTING_GAMEPLAY_COUNT,
                "min_status_counts": EXPECTED_EXISTING_MASTER_STATUSES,
                "reference_task_ids": list(INSPECTION_REFERENCE_TASK_IDS),
            },
            {
                "master_task_count": len(master_tasks),
                "back_task_count": len(back_list),
                "gameplay_task_count": len(gp_list),
                "status_counts": status_counts,
                "missing_reference_task_ids": missing_ref_ids,
            },
            ".taskmaster/tasks/tasks.json",
        ))
    if broken_ref_checks:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "inspection_reference_tasks",
            "all 7 reference tasks done in tasks.json with intact back/gameplay view joins",
            broken_ref_checks,
            ".taskmaster/tasks/tasks.json",
        ))

    # Detect premature dedicated change Task, any un-governed id > 133 row, or fake witness Task across all three triplet files.
    premature_task_hits: list[dict[str, Any]] = []
    fake_witness_hits: list[dict[str, Any]] = []
    post_adoption_governed_b_task_ids: set[int] = set()
    for source_rel, rows in (
        (".taskmaster/tasks/tasks.json", master_tasks),
        (".taskmaster/tasks/tasks_back.json", back_list),
        (".taskmaster/tasks/tasks_gameplay.json", gp_list),
    ):
        for row in rows:
            if not isinstance(row, dict):
                continue
            serialized = json.dumps(row, ensure_ascii=False, sort_keys=True)
            markers = _text_mentions_change_delta(serialized)
            tid = row.get("id") if source_rel.endswith("tasks.json") else row.get("taskmaster_id")
            is_new_id = type(tid) is int and tid > EXPECTED_EXISTING_MASTER_COUNT
            title_low = str(row.get("title", "")).casefold()
            is_witness = (
                "witness" in title_low
                or "fake_witness" in serialized.casefold()
                or row.get("witness") is True
                or row.get("is_witness_task") is True
            )
            if is_witness:
                fake_witness_hits.append({"file": source_rel, "task_id": tid, "title": row.get("title")})
            if markers or is_new_id:
                if post_active and is_new_id and tid in governed_b_ids_allowed and not is_witness:
                    post_adoption_governed_b_task_ids.add(tid)
                else:
                    premature_task_hits.append({
                        "file": source_rel,
                        "task_id": tid,
                        "title": row.get("title"),
                        "matched_markers": markers,
                    })

    if fake_witness_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "fake_witness_task",
            "zero fake witness tasks before Task-free 3A/3B planning",
            fake_witness_hits,
            ".taskmaster/tasks/tasks.json",
        ))
    if premature_task_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            INCREMENTAL_SOURCE_PATH,
            "zero dedicated implementation tasks before 3A/3B planning adoption",
            premature_task_hits,
            ".taskmaster/tasks/tasks.json",
        ))

    readiness_hits, governed_readiness_or_bindings = _scan_bounded_readiness_files(
        root,
        diagnostics,
        post_adoption_ctx=post_adoption_ctx,
    )
    if readiness_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "chapter5_readiness",
            "zero Chapter 5 readiness or premature binding records for new Reward delta",
            readiness_hits,
            "logs/ci/chapter5/readiness",
        ))

    dedicated_change_task_exists = len(premature_task_hits) > 0
    dedicated_change_readiness_exists = len(readiness_hits) > 0
    fake_witness_task_created = len(fake_witness_hits) > 0
    reference_tasks_preserved = len(broken_ref_checks) == 0 and not mature_tasks_deleted
    pre_planning_zero_change_task_proven = (
        reference_tasks_preserved
        and not mature_tasks_deleted
        and not dedicated_change_task_exists
        and not dedicated_change_readiness_exists
        and not fake_witness_task_created
        and (not post_active or bool(post_adoption_ctx and post_adoption_ctx.get("historical_zero_task_receipt_verified")))
    )

    result: dict[str, Any] = {
        "master_task_count": len(master_tasks),
        "back_task_count": len(back_list),
        "gameplay_task_count": len(gp_list),
        "master_status_counts": dict(sorted(status_counts.items())),
        "reference_task_ids_preserved": [tid for tid in INSPECTION_REFERENCE_TASK_IDS if tid in master_by_tid],
        "reference_tasks_preserved": reference_tasks_preserved,
        "mature_tasks_deleted": mature_tasks_deleted,
        "dedicated_change_task_exists": dedicated_change_task_exists,
        "dedicated_change_readiness_exists": dedicated_change_readiness_exists,
        "fake_witness_task_created": fake_witness_task_created,
        "premature_task_hits": premature_task_hits,
        "fake_witness_hits": fake_witness_hits,
        "premature_readiness_hits": readiness_hits,
        "pre_planning_zero_change_task_proven": pre_planning_zero_change_task_proven,
    }
    if post_active:
        result["post_adoption_mode"] = True
        result["historical_zero_task_receipt_verified"] = bool(
            post_adoption_ctx and post_adoption_ctx.get("historical_zero_task_receipt_verified")
        )
        result["post_adoption_governed_b_task_ids"] = sorted(post_adoption_governed_b_task_ids)
        result["post_adoption_governed_readiness_or_bindings"] = governed_readiness_or_bindings
    return result


def _audit_ac5_contract_reuse(
    raw_map: dict[str, bytes],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    overlay_rel = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md"
    overlay_raw = raw_map.get(overlay_rel)
    overlay_text = overlay_raw.decode("utf-8-sig", errors="strict") if overlay_raw is not None else ""

    audited_contracts: list[dict[str, Any]] = []
    for rel in REUSABLE_CONTRACT_PATHS:
        raw = raw_map.get(rel)
        present = raw is not None
        text = raw.decode("utf-8-sig", errors="strict") if raw is not None else ""
        bcl_only = present and (_GODOT_USAGE_RE.search(text) is None)
        referenced_in_overlay = rel in overlay_text
        if present and not bcl_only:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                rel,
                "BCL-only contract without Godot.* dependency",
                "godot_reference_detected",
                rel,
            ))
        if present and not referenced_in_overlay:
            diagnostics.append(_diag(
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                codec.Stage.CONTENT,
                rel,
                f"contract path referenced in {overlay_rel}",
                "missing_overlay_backlink",
                overlay_rel,
            ))
        audited_contracts.append({
            "path": rel,
            "present": present,
            "bcl_only": bcl_only,
            "referenced_in_m1_overlay": referenced_in_overlay,
        })

    return {
        "m1_contracts_overlay": overlay_rel,
        "reusable_contracts": audited_contracts,
        "all_reusable_contracts_bcl_only": all(c["bcl_only"] for c in audited_contracts),
        "all_reusable_contracts_in_m1_overlay": all(c["referenced_in_m1_overlay"] for c in audited_contracts),
        "public_boundary_proposal": {
            "reuse_priority": "existing_m1_contracts_and_overlay_first",
            "gratuitous_dto_or_event_creation_rejected": True,
            "reusable_existing_symbols": [
                "OfferItem",
                "OfferLockSnapshot",
                "OfferProvenance",
                "OfferSourceType",
                "IOfferService",
                "RewardOfferLockedEvent",
                "RewardOfferPresentedEvent",
                "RewardOfferSelectedEvent",
                "RewardOfferSkippedEvent",
            ],
            "conditional_public_boundary_updates": [
                {
                    "candidate_id": "reward_controlled_production_command_boundary",
                    "condition": (
                        "Only if Stage 4 proves existing RunCommand / IOfferService / Reward event "
                        "contracts cannot express controlled Reward claim/pass/return without "
                        "string/Dictionary payloads."
                    ),
                    "bcl_only_required": True,
                    "names_prefrozen": False,
                },
                {
                    "candidate_id": "reward_immutable_presentation_snapshot_boundary",
                    "condition": (
                        "Only if Stage 4 proves OfferLockSnapshot + existing Reward events cannot "
                        "expose immutable read-only presentation state to the thin C# adapter."
                    ),
                    "bcl_only_required": True,
                    "names_prefrozen": False,
                },
            ],
        },
    }


def validate_external_proposal(
    proposal: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> None:
    """Validate an optional external scope proposal against AC-1..AC-5 redlines."""
    if type(proposal) is not dict:
        diagnostics.append(_diag(
            codec.ReasonCode.INVALID_TYPE,
            codec.Stage.CONTENT,
            "proposal",
            "JSON object",
            type(proposal).__name__,
            None,
        ))
        return

    # AC-1: Reference tasks must never be treated as new task allocation or mandatory rebuild count.
    ref_cfg = proposal.get("inspection_reference_tasks")
    if isinstance(ref_cfg, dict):
        if ref_cfg.get("is_new_task_allocation") is True:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "inspection_reference_tasks",
                False,
                True,
                None,
            ))
        if ref_cfg.get("mandatory_rebuild_or_rerun_count") is not None:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "inspection_reference_tasks.mandatory_rebuild_or_rerun_count",
                None,
                ref_cfg.get("mandatory_rebuild_or_rerun_count"),
                None,
            ))
        role = ref_cfg.get("role")
        if role is not None and role != "inspection_reference_only":
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "inspection_reference_tasks.role",
                "inspection_reference_only",
                role,
                None,
            ))
    if proposal.get("treat_reference_tasks_as_new") is True:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "treat_reference_tasks_as_new",
            False,
            True,
            None,
        ))

    # AC-2: Reject pre-freezing future class/API/node names or declaring Flow failed by ForTest naming alone.
    if proposal.get("future_api_class_or_node_names_prefrozen") is True:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "future_api_class_or_node_names_prefrozen",
            False,
            True,
            None,
        ))
    for key in _PREFREEZE_PROPOSAL_KEYS:
        val = proposal.get(key)
        if isinstance(val, list) and len(val) > 0:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                key,
                "empty (future internal class/method/node names must not be pre-frozen)",
                val,
                None,
            ))
    if (
        proposal.get("existing_flow_declared_failed_by_naming_alone") is True
        or proposal.get("declare_flow_failed_by_naming") is True
    ):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "existing_flow_declared_failed_by_naming_alone",
            False,
            True,
            None,
        ))

    # AC-3: Reject out-of-scope expansions or second synonymous Reward flow.
    if proposal.get("target_flow_id") is not None and proposal.get("target_flow_id") != TARGET_FLOW_ID:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "target_flow_id",
            TARGET_FLOW_ID,
            proposal.get("target_flow_id"),
            None,
        ))
    if proposal.get("second_synonymous_reward_flow") is True:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "second_synonymous_reward_flow",
            False,
            True,
            None,
        ))
    requested_expansions = proposal.get("requested_expansions")
    if isinstance(requested_expansions, list):
        bad = [str(x) for x in requested_expansions if str(x) in OUT_OF_SCOPE_EXPANSIONS_REJECTED]
        if bad:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "requested_expansions",
                "none of OUT_OF_SCOPE_EXPANSIONS_REJECTED",
                bad,
                None,
            ))

    # AC-2/AC-3: Reject explicit false preservation flags, non-standalone scene override, or nested prefrozen flags.
    for preserve_key in (
        "existing_domain_and_route_owners_preserved",
        "map_return_ownership_preserved",
        "offer_lock_and_order_preserved",
        "ui_rng_non_advancement_preserved",
        "manual_scene_zones_preserved",
        "save_boundary_preserved",
    ):
        if proposal.get(preserve_key) is False:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                preserve_key,
                True,
                False,
                None,
            ))

    if (
        proposal.get("standalone_route_owned_scene") is not None
        and proposal.get("standalone_route_owned_scene") != STANDALONE_REWARD_SCENE
    ):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "standalone_route_owned_scene",
            STANDALONE_REWARD_SCENE,
            proposal.get("standalone_route_owned_scene"),
            None,
        ))

    cond_updates_lists: list[tuple[str, Any]] = [
        ("conditional_public_boundary_updates", proposal.get("conditional_public_boundary_updates")),
    ]
    pub_prop = proposal.get("public_boundary_proposal")
    if isinstance(pub_prop, dict):
        cond_updates_lists.append((
            "public_boundary_proposal.conditional_public_boundary_updates",
            pub_prop.get("conditional_public_boundary_updates"),
        ))
    for label, cond_list in cond_updates_lists:
        if isinstance(cond_list, list):
            for idx, item in enumerate(cond_list):
                if isinstance(item, dict) and item.get("names_prefrozen") is True:
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.CONTENT,
                        f"{label}[{idx}].names_prefrozen",
                        False,
                        True,
                        None,
                    ))

    repl_resp = proposal.get("replacement_responsibilities")
    if isinstance(repl_resp, dict):
        for rkey, rval in repl_resp.items():
            if isinstance(rval, dict) and rval.get("names_prefrozen") is True:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"replacement_responsibilities.{rkey}.names_prefrozen",
                    False,
                    True,
                    None,
                ))

    # AC-5: Reject gratuitous DTO or event creation.
    if proposal.get("gratuitous_dto_or_event_creation_rejected") is False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "gratuitous_dto_or_event_creation_rejected",
            True,
            False,
            None,
        ))
    for key in ("unjustified_new_dtos", "unjustified_new_events"):
        val = proposal.get(key)
        if isinstance(val, list) and len(val) > 0:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                key,
                "empty (prefer existing M1 contracts and overlay)",
                val,
                None,
            ))


def build_committed_baseline(inventory_payload: dict[str, Any]) -> dict[str, Any]:
    """Extract the minimal EOL-invariant versioned governance baseline (no volatile fields)."""
    committed_gap_map = copy.deepcopy(inventory_payload["reuse_gap_map"])
    committed_gap_map["tracked_file_digests"] = [
        {
            "path": item["path"],
            "normalized_digest": item["normalized_digest"],
        }
        for item in committed_gap_map.get("tracked_file_digests", [])
    ]
    body = {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "source_set_audit": copy.deepcopy(inventory_payload["source_set_audit"]),
        "reuse_gap_map": committed_gap_map,
        "replacement_boundary": copy.deepcopy(inventory_payload["replacement_boundary"]),
        "scope_guardrails": copy.deepcopy(inventory_payload["scope_guardrails"]),
        "pre_task_proof": copy.deepcopy(inventory_payload["pre_task_proof"]),
        "contract_reuse_audit": copy.deepcopy(inventory_payload["contract_reuse_audit"]),
        "invariants": dict(INVARIANTS),
    }
    return {
        **body,
        "content_digest": codec.canonical_digest(body),
    }


def validate_scope_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return alignment.validate_alignment_report_path(root, report_rel)


def write_scope_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return alignment.write_alignment_report(root, report_rel, payload)


def run_reward_scope_inventory(
    root: Path | str,
    *,
    verify_committed: bool = False,
    baseline_rel: str = DEFAULT_BASELINE_PATH,
    proposal: dict[str, Any] | None = None,
    proposal_rel: str | None = None,
) -> dict[str, Any]:
    """Execute read-only Story 5.1 Reward scope, reuse, and pre-Task boundary inventory."""
    root_resolved = observability._validate_root(root)
    diagnostics: list[dict[str, Any]] = []

    norm_baseline_rel: str | None = None
    try:
        norm_baseline_rel = validate_rel_arg(baseline_rel, "baseline")
    except codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())

    if proposal_rel is not None:
        try:
            norm_prop = validate_rel_arg(proposal_rel, "proposal")
            allow_logs = norm_prop.startswith("logs/")
            raw_prop = _safe_read_bytes(root_resolved, norm_prop, allow_logs=allow_logs)
            loaded_proposal = codec.strict_json_loads(raw_prop)
            validate_external_proposal(loaded_proposal, diagnostics)
        except codec.CodecError as exc:
            diagnostics.append(exc.diagnostic.to_dict())
        except UnicodeDecodeError as exc:
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_UTF8,
                codec.Stage.CONTENT,
                str(proposal_rel),
                "valid UTF-8 encoded proposal JSON file",
                str(exc)[:200],
                str(proposal_rel),
            ))
        except (OSError, ValueError) as exc:
            diagnostics.append(_diag(
                _classify_read_exc(exc),
                codec.Stage.PATH,
                str(proposal_rel),
                "readable proposal JSON file without reparse",
                str(exc)[:200],
                str(proposal_rel),
            ))
    if proposal is not None:
        validate_external_proposal(proposal, diagnostics)

    git_live = _capture_live_git_identity(root_resolved)
    post_adoption_ctx = _detect_post_adoption_context(root_resolved, diagnostics)
    decoupling_allowed = bool(
        post_adoption_ctx.get("active")
        and post_adoption_ctx.get("governed_b_task_ids")
        and _committed_baseline_proves_historical_coupling(
            root_resolved,
            norm_baseline_rel or DEFAULT_BASELINE_PATH,
        )
    )
    file_digests, raw_map, parsed_json = _read_tracked_files(root_resolved, diagnostics)
    source_set_audit = _audit_source_set(parsed_json, diagnostics)
    reuse_gap_map = _audit_ac1_reuse_gap_map(root_resolved, parsed_json, file_digests, diagnostics)
    replacement_boundary = _audit_ac2_replacement_boundary(
        raw_map,
        diagnostics,
        post_adoption_decoupling_allowed=decoupling_allowed,
    )
    scope_guardrails = _audit_ac3_scope_guardrails(parsed_json, raw_map, diagnostics)
    pre_task_proof = _audit_ac4_pre_task_proof(
        root_resolved,
        parsed_json,
        diagnostics,
        post_adoption_ctx=post_adoption_ctx,
    )
    adopted_3b_plan_hits = _scan_adopted_3b_plans(root_resolved, diagnostics)
    contract_reuse_audit = _audit_ac5_contract_reuse(raw_map, diagnostics)

    live_payload_core = {
        "source_set_audit": source_set_audit,
        "reuse_gap_map": reuse_gap_map,
        "replacement_boundary": replacement_boundary,
        "scope_guardrails": scope_guardrails,
        "pre_task_proof": pre_task_proof,
        "contract_reuse_audit": contract_reuse_audit,
    }
    deterministic_baseline = build_committed_baseline(live_payload_core)

    committed_verification: dict[str, Any] = {
        "requested": bool(verify_committed),
        "baseline_path": norm_baseline_rel if norm_baseline_rel is not None else baseline_rel,
        "matched": None,
        "live_content_digest": deterministic_baseline["content_digest"],
        "committed_content_digest": None,
    }
    if verify_committed:
        if norm_baseline_rel is None:
            committed_verification["matched"] = False
        else:
            try:
                raw_base = _safe_read_bytes(root_resolved, norm_baseline_rel, allow_logs=False)
                committed_doc = codec.strict_json_loads(raw_base)
                if type(committed_doc) is not dict:
                    raise codec.CodecError(codec.Diagnostic(
                        codec.ReasonCode.INVALID_TYPE,
                        codec.Stage.CONTENT,
                        norm_baseline_rel,
                        "committed baseline JSON object",
                        type(committed_doc).__name__,
                        norm_baseline_rel,
                    ))
                committed_dg = committed_doc.get("content_digest")
                committed_verification["committed_content_digest"] = committed_dg
                body_copy = {k: v for k, v in committed_doc.items() if k != "content_digest"}
                recomputed_committed_dg = codec.canonical_digest(body_copy)
                self_integrity_ok = committed_dg == recomputed_committed_dg
                if not post_adoption_ctx["active"]:
                    exact_match = (
                        self_integrity_ok
                        and committed_dg == deterministic_baseline["content_digest"]
                        and committed_doc == deterministic_baseline
                    )
                    committed_verification["matched"] = exact_match
                    if not exact_match:
                        diagnostics.append(_diag(
                            codec.ReasonCode.DIGEST_MISMATCH,
                            codec.Stage.CONTENT,
                            norm_baseline_rel,
                            deterministic_baseline["content_digest"],
                            committed_dg,
                            norm_baseline_rel,
                        ))
                else:
                    governed_ids = post_adoption_ctx.get("governed_b_task_ids", [])
                    has_governed_tasks = bool(governed_ids)
                    evolved_paths: list[str] = []
                    drifted_paths: list[str] = []
                    base_digests = {
                        item["path"]: item["normalized_digest"]
                        for item in (committed_doc.get("reuse_gap_map") or {}).get("tracked_file_digests", [])
                        if isinstance(item, dict) and isinstance(item.get("path"), str)
                    }
                    live_digests = {
                        item["path"]: item["normalized_digest"]
                        for item in deterministic_baseline["reuse_gap_map"].get("tracked_file_digests", [])
                    }
                    for rel_p, base_d in sorted(base_digests.items()):
                        live_d = live_digests.get(rel_p)
                        if live_d == base_d:
                            continue
                        allowed_evolution = has_governed_tasks and rel_p.startswith(POST_ADOPTION_EVOLVABLE_PREFIXES)
                        if allowed_evolution:
                            evolved_paths.append(rel_p)
                        else:
                            drifted_paths.append(rel_p)
                    extra_live_paths = sorted(set(live_digests) - set(base_digests))
                    strict_gap_keys = (
                        "target_flow_id",
                        "critical_manifest_contains_target_flow",
                        "pilot_manifest_flow_ids",
                        "requirement_ids",
                        "capability_refs",
                        "flow_task_ids",
                        "flow_handoffs",
                        "inspection_reference_tasks",
                    )
                    base_gap = committed_doc.get("reuse_gap_map") or {}
                    live_gap = deterministic_baseline["reuse_gap_map"]
                    if has_governed_tasks:
                        base_exp = base_gap.get("expected_reward_test_ids")
                        live_exp = live_gap.get("expected_reward_test_ids")
                        expected_tests_ok = (
                            type(base_exp) is list
                            and type(live_exp) is list
                            and all(type(x) is str for x in base_exp)
                            and all(type(x) is str for x in live_exp)
                            and set(base_exp).issubset(set(live_exp))
                        )
                        base_mt = base_gap.get("mapped_tests")
                        live_mt = live_gap.get("mapped_tests")
                        if type(base_mt) is list and type(live_mt) is list:
                            base_by_id = {
                                t["test_id"]: t
                                for t in base_mt
                                if type(t) is dict and type(t.get("test_id")) is str
                            }
                            live_by_id = {
                                t["test_id"]: t
                                for t in live_mt
                                if type(t) is dict and type(t.get("test_id")) is str
                            }
                            mapped_tests_ok = (
                                len(base_by_id) == len(base_mt)
                                and len(live_by_id) == len(live_mt)
                                and set(base_by_id).issubset(set(live_by_id))
                                and all(
                                    live_by_id[tid].get("kind") == base_by_id[tid].get("kind")
                                    and live_by_id[tid].get("path") == base_by_id[tid].get("path")
                                    and live_by_id[tid].get("verified_on_disk") is True
                                    for tid in base_by_id
                                )
                                and all(t.get("verified_on_disk") is True for t in live_mt)
                            )
                        else:
                            mapped_tests_ok = False
                        base_sg = committed_doc.get("scope_guardrails") or {}
                        live_sg = deterministic_baseline["scope_guardrails"]
                        guardrails_ok = (
                            type(base_sg) is dict
                            and type(live_sg) is dict
                            and live_sg.get("target_flow_id") == base_sg.get("target_flow_id")
                            and live_sg.get("standalone_route_owned_scene") == base_sg.get("standalone_route_owned_scene")
                            and live_sg.get("standalone_scene_verified") is True
                            and live_sg.get("save_boundary_preserved") is True
                            and live_sg.get("map_return_ownership_preserved") is True
                            and live_sg.get("offer_lock_and_order_preserved") is True
                            and live_sg.get("ui_rng_non_advancement_preserved") is True
                            and live_sg.get("manual_scene_zones_preserved") is True
                            and live_sg.get("synonymous_reward_flows_detected") == []
                            and live_sg.get("out_of_scope_expansions_rejected") == base_sg.get("out_of_scope_expansions_rejected")
                        )
                        base_inv = committed_doc.get("invariants") or {}
                        live_inv = deterministic_baseline["invariants"]
                        invariants_ok = (
                            type(base_inv) is dict
                            and type(live_inv) is dict
                            and live_inv.get("read_only") is True
                            and live_inv.get("runtime_verified") is False
                            and live_inv.get("default_b_enabled") is False
                            and live_inv.get("a_write_compatibility_retired") is False
                            and live_inv.get("second_state_machine_created") is False
                            and live_inv.get("implicit_global_refresh_performed") is False
                        )
                    else:
                        expected_tests_ok = base_gap.get("expected_reward_test_ids") == live_gap.get("expected_reward_test_ids")
                        mapped_tests_ok = base_gap.get("mapped_tests") == live_gap.get("mapped_tests")
                        guardrails_ok = committed_doc.get("scope_guardrails") == deterministic_baseline["scope_guardrails"]
                        invariants_ok = committed_doc.get("invariants") == deterministic_baseline["invariants"]
                    structural_ok = (
                        committed_doc.get("schema_version") == SCHEMA_VERSION
                        and committed_doc.get("story_key") == STORY_KEY_ID
                        and committed_doc.get("source_set_audit") == deterministic_baseline["source_set_audit"]
                        and guardrails_ok
                        and invariants_ok
                        and committed_doc.get("contract_reuse_audit") == deterministic_baseline["contract_reuse_audit"]
                        and all(base_gap.get(k) == live_gap.get(k) for k in strict_gap_keys)
                        and expected_tests_ok
                        and mapped_tests_ok
                        and not drifted_paths
                        and not extra_live_paths
                    )
                    post_match = self_integrity_ok and structural_ok
                    committed_verification["matched"] = post_match
                    committed_verification["verification_mode"] = "post_adoption_governed_evolution"
                    committed_verification["evolved_governed_paths"] = evolved_paths
                    if not post_match:
                        diagnostics.append(_diag(
                            codec.ReasonCode.DIGEST_MISMATCH,
                            codec.Stage.CONTENT,
                            norm_baseline_rel,
                            recomputed_committed_dg if not self_integrity_ok else "matching unchanged tracked digests and structural invariants",
                            committed_dg if not self_integrity_ok else {"drifted_paths": drifted_paths, "extra_paths": extra_live_paths},
                            norm_baseline_rel,
                        ))
            except codec.CodecError as exc:
                committed_verification["matched"] = False
                diagnostics.append(exc.diagnostic.to_dict())
            except UnicodeDecodeError as exc:
                committed_verification["matched"] = False
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_UTF8,
                    codec.Stage.CONTENT,
                    norm_baseline_rel,
                    "valid UTF-8 encoded committed baseline JSON",
                    str(exc)[:200],
                    norm_baseline_rel,
                ))
            except (OSError, ValueError) as exc:
                committed_verification["matched"] = False
                diagnostics.append(_diag(
                    _classify_read_exc(exc),
                    codec.Stage.PATH,
                    norm_baseline_rel,
                    "existing committed docs/planning/b-route/reward-scope-baseline.v1.json",
                    str(exc)[:200],
                    norm_baseline_rel,
                ))

    ok = len(diagnostics) == 0
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_live": git_live,
        "content_digest": deterministic_baseline["content_digest"],
        "source_set_audit": source_set_audit,
        "reuse_gap_map": reuse_gap_map,
        "replacement_boundary": replacement_boundary,
        "scope_guardrails": scope_guardrails,
        "pre_task_proof": pre_task_proof,
        "adopted_3b_plan_hits": adopted_3b_plan_hits,
        "contract_reuse_audit": contract_reuse_audit,
        "committed_baseline_verification": committed_verification,
        "diagnostics": diagnostics,
        **INVARIANTS,
        "invariants": dict(INVARIANTS),
    }
