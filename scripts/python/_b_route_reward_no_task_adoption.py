#!/usr/bin/env python3
"""Read-only Story 5.2 Reward pre-Task formal adoption verifier.

Verifies all six Story 5.2 acceptance criteria against the formally published
B-route records, cumulative source sets, MVG baselines, Taskmaster triplet,
CLI/Planning Page/Knowledge Projection/Observability surfaces, and isolated
Stage-3B contract & replay/drift probes without modifying any repository file.
"""
from __future__ import annotations

import argparse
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

import _b_route_adoption as adoption_svc
import _b_route_codec as codec
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_knowledge_projection as projection
import _b_route_observability as observability
import _b_route_planning_input as planning_input
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_source_audit as source_audit
import _b_route_sources as route_sources
import b_route_adoption as adoption_cli
import build_source_ledger

SCHEMA_VERSION = "newrouge.b-route-reward-no-task-adoption.v1"
STORY_KEY_ID = "5-2-formally-adopt-reward-plan-without-change-tasks"

DEFAULT_OPERATION_ID = "OP-reward-52-adopt-20261126"
DEFAULT_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
EXPECTED_FLOW_ID = "FLOW-52ab5bfcaf7946d99fa3b303b262a8a8"
EXPECTED_LOGICAL_FLOW_KEY = "combat-reward-return"
EXPECTED_SCENE_PATH = "Game.Godot/Scenes/Reward.tscn"
EXPECTED_SOURCE_MANIFEST_DIGEST = (
    "sha256:42831406a9d1d060ef00e1e17264da8e3fd9bc8c564cdc7ca89b71865b4732e8"
)
EXPECTED_INPUT_IDENTITY_3B = (
    "sha256:760b00ef46e1011d7c8b05141eea2c84ad5a1d1047d16491a7b3738624ffa83d"
)

CUMULATIVE_SOURCE_SET_PATH = "docs/workflows/chapter3-source-set.json"
REWARD_SOURCE_SET_PATH = "docs/workflows/b-route-reward-source-set.json"
BASELINE_GDD_PATH = "docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md"
INCREMENTAL_GDD_PATH = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
REWARD_SCOPE_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
EXPECTED_RETIREMENTS = (
    "_bmad-output/gdd.md",
    "docs/gdd/GDD-NEWROUGE-V1.md",
    "docs/gdd/ui-gdd-flow.md",
)

CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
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

RETAINED_3A_ACCOUNT_REPORT = (
    "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/account-03/account/report.json"
)
RETAINED_3A_AUDIT_REPORT = (
    "logs/ci/2026-11-26/b-route-source-audit/reward-52-audit-r10/audit-01/report.json"
)
RETAINED_3A_VERIFY_REPORT = (
    "logs/ci/2026-11-26/b-route-source-audit/reward-52-audit-r10/verify-01/report.json"
)
RETAINED_3B_RUN_ID = "reward-52-mvg-r9"
RETAINED_3A_AUDIT_RUN_ID = "reward-52-audit-r10"
RETAINED_3B_HANDOFF = "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json"
RETAINED_3B_ADMISSION = "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json"
RETAINED_3B_GLOBAL_AUDITS_DIR = "logs/ci/mvg-planning/reward-52-mvg-r9/global-audits"
RETAINED_3B_CONTRACT = "logs/ci/2026-11-26/story-5-2-online/planning-contract.r8.json"
RETAINED_3B_PREPARED = (
    "logs/ci/2026-11-26/b-route-planning-input/reward-52-mvg-r8/"
    "760b00ef46e1011d7c8b05141eea2c84ad5a1d1047d16491a7b3738624ffa83d/prepared.json"
)
RETAINED_OPS_DIR = "logs/ci/b-route-operations"

REQUIRED_NON_TASK_SINKS = (
    "governance:b-route-reward-scope-verify",
    "manual:reward-visual-and-feel-signoff",
)
REQUIRED_FOUR_PART_KINDS = ("domain_rules", "csharp_adapter", "binding", "scene")
REQUIRED_COMMAND_IDS = (
    "reward-confirm-command",
    "reward-skip-command",
    "reward-route-return-command",
)
REQUIRED_BRANCH_KINDS = ("failure", "cancel", "return")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_REQ_ID_RE = re.compile(r"^RQ-[A-Za-z0-9._-]+$")
_SB_ID_RE = re.compile(r"^SB-[A-Za-z0-9._-]+$")
_FAKE_ID_RE = re.compile(
    r"(?:for[-_]?test\b|\bfake[-_a-z0-9]+|\bmock[-_a-z0-9]+)",
    re.IGNORECASE,
)
_PREMATURE_DELTA_MARKERS = (
    "gdd-newrouge-reward-production-adapter-v1",
    "reward-production-adapter",
    "reward_production_adapter",
    "fake_witness_task",
    "witness_task",
    "reward-scope-witness",
)
_GOVERNED_DOWNSTREAM_FLOW_STATES = frozenset({
    "3b_adopted_awaiting_3c",
    "partial_planning",
    "3c_compiled",
    "stage4_bound",
    "stage5_bound",
})

INVARIANTS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}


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


def _normalized_digest(rel: str, raw: bytes) -> str:
    if rel.endswith(".json"):
        parsed = codec.strict_json_loads(raw)
        return codec.canonical_digest(parsed)
    raw.decode("utf-8-sig", errors="strict")
    return "sha256:" + hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def _run_adoption_cli(root: Path, argv: list[str]) -> tuple[int, dict[str, Any] | None, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = adoption_cli.main(["--root", str(root), *argv])
    raw_out = buf.getvalue().strip()
    if not raw_out:
        return rc, None, ""
    try:
        parsed = codec.strict_json_loads(raw_out.encode("utf-8"))
        if type(parsed) is dict:
            return rc, parsed, raw_out
    except codec.CodecError:
        pass
    return rc, None, raw_out


def _formal_paths_for(plan_id: str, operation_id: str) -> tuple[str, ...]:
    return (
        CATALOG_PATH,
        POLICY_PATH,
        ORIGINS_PATH,
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        f"docs/planning/b-route/commits/{operation_id}.json",
    )


def _snapshot_raw_digests(root: Path, rel_paths: tuple[str, ...]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for rel in rel_paths:
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=rel.startswith("logs/"))
            out[rel] = codec.raw_digest(raw)
        except (OSError, ValueError):
            out[rel] = None
    return out


def _encode_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _write_temp_file(base: Path, rel: str, data: bytes) -> Path:
    dest = base.joinpath(*rel.split("/"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def _contains_key_recursive(obj: Any, target_key: str) -> bool:
    if isinstance(obj, dict):
        if target_key in obj:
            return True
        return any(_contains_key_recursive(v, target_key) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_key_recursive(item, target_key) for item in obj)
    return False


def _scan_bounded_json_paths(root: Path, base_rel: str, *, allow_logs: bool = False) -> list[str]:
    try:
        base = _safe_path(root, base_rel, allow_logs=allow_logs)
    except (OSError, ValueError):
        return []
    if not base.is_dir():
        return []
    found: list[str] = []
    try:
        entries = sorted(base.iterdir(), key=lambda p: p.name)[:200]
    except OSError:
        return []
    for entry in entries:
        try:
            inventory.no_reparse(entry)
        except ValueError:
            continue
        rel_e = f"{base_rel}/{entry.name}"
        if entry.is_file() and entry.suffix == ".json":
            found.append(rel_e)
        elif entry.is_dir():
            try:
                sub_entries = sorted(entry.iterdir(), key=lambda p: p.name)[:200]
            except OSError:
                continue
            for sub in sub_entries:
                try:
                    inventory.no_reparse(sub)
                except ValueError:
                    continue
                if sub.is_file() and sub.suffix == ".json":
                    found.append(f"{rel_e}/{sub.name}")
    return found


def _count_pre_created_task_or_readiness(
    root: Path,
    plan_doc: dict[str, Any] | None,
    commit_doc: dict[str, Any] | None,
    strict_pre_3c: bool,
) -> tuple[int, list[str]]:
    """Dynamically count any pre-created Reward change Task, binding, or Chapter 5 readiness hit."""
    hits: list[str] = []
    if isinstance(plan_doc, dict):
        if _contains_key_recursive(plan_doc, "task_id") or _contains_key_recursive(plan_doc, "task_ids"):
            hits.append("plan:task_id_present")
    if isinstance(commit_doc, dict):
        if commit_doc.get("binding_refs"):
            hits.append("commit:binding_refs_nonempty")
        for tgt in commit_doc.get("targets") or []:
            tpath = str(tgt.get("path") or "") if isinstance(tgt, dict) else ""
            if tpath.startswith((".taskmaster/", "Game.Core/", "Game.Godot/")) or "/bindings/" in tpath:
                hits.append(f"commit_target:{tpath}")
        for rpath in ((commit_doc.get("result") or {}).get("target_paths") or []):
            rp = str(rpath)
            if rp.startswith((".taskmaster/", "Game.Core/", "Game.Godot/")) or "/bindings/" in rp:
                hits.append(f"commit_result:{rp}")

    # Check legacy 1..133 tasks for injected fake-witness / delta markers in ALL modes
    try:
        t_raw = _safe_read_bytes(root, TASKS_MASTER_PATH, allow_logs=False)
        t_doc = codec.strict_json_loads(t_raw)
        rows = ((t_doc.get("master") or {}).get("tasks") or []) if isinstance(t_doc, dict) else []
        for row in rows:
            if not isinstance(row, dict):
                continue
            tid = row.get("id")
            if type(tid) is int and 1 <= tid <= LEGACY_MASTER_TASK_COUNT:
                text_l = json.dumps(row, ensure_ascii=True).lower()
                if any(m in text_l for m in _PREMATURE_DELTA_MARKERS):
                    hits.append(f"legacy_task_delta_marker:{tid}")
            elif strict_pre_3c and type(tid) is int and tid > LEGACY_MASTER_TASK_COUNT:
                hits.append(f"post_legacy_master_task:{tid}")
    except (OSError, ValueError, codec.CodecError):
        pass

    if strict_pre_3c:
        for bpath in _scan_bounded_json_paths(root, "docs/planning/b-route/bindings", allow_logs=False):
            hits.append(f"binding:{bpath}")
        for rdir, allow_l in (
            ("docs/workflows/chapter5-readiness", False),
            ("docs/planning/chapter5", False),
            ("logs/ci/chapter5-readiness", True),
        ):
            for rpath in _scan_bounded_json_paths(root, rdir, allow_logs=allow_l):
                try:
                    raw_r = _safe_read_bytes(root, rpath, allow_logs=allow_l)
                    low_r = raw_r.decode("utf-8", errors="ignore").lower()
                    if any(m in low_r for m in _PREMATURE_DELTA_MARKERS) or DEFAULT_PLAN_ID.lower() in low_r:
                        hits.append(f"readiness:{rpath}")
                except (OSError, ValueError):
                    continue

    unique_hits = sorted(set(hits))
    return len(unique_hits), unique_hits


# ---------------------------------------------------------------------------
# AC-1: Source Accounting & Independent 3A Audit
# ---------------------------------------------------------------------------

def _verify_ac1_source_accounting_and_audit(
    root: Path,
    plan_doc: dict[str, Any] | None,
    commit_doc: dict[str, Any] | None,
    plan_id: str,
    strict_pre_3c: bool,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    ch3_doc, ch3_dg, _ = _safe_read_json(root, CUMULATIVE_SOURCE_SET_PATH, diagnostics)
    rw_doc, rw_dg, _ = _safe_read_json(root, REWARD_SOURCE_SET_PATH, diagnostics)

    cumulative_preserved = False
    reward_source_set_valid = False
    if isinstance(ch3_doc, dict):
        active_ch3 = set(ch3_doc.get("active_sources") or [])
        retired_ch3 = {
            row.get("path") for row in (ch3_doc.get("retirements") or []) if isinstance(row, dict)
        }
        cumulative_preserved = (
            BASELINE_GDD_PATH in active_ch3
            and INCREMENTAL_GDD_PATH in active_ch3
            and set(EXPECTED_RETIREMENTS).issubset(retired_ch3)
        )
        if not cumulative_preserved:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                CUMULATIVE_SOURCE_SET_PATH,
                {"active_sources_include": [BASELINE_GDD_PATH, INCREMENTAL_GDD_PATH],
                 "retirements_include": list(EXPECTED_RETIREMENTS)},
                {"active_sources": sorted(active_ch3), "retirements": sorted(p for p in retired_ch3 if p)},
                CUMULATIVE_SOURCE_SET_PATH,
            ))

    if isinstance(rw_doc, dict):
        active_rw = set(rw_doc.get("active_sources") or [])
        retired_rw = {
            row.get("path") for row in (rw_doc.get("retirements") or []) if isinstance(row, dict)
        }
        reward_source_set_valid = (
            INCREMENTAL_GDD_PATH in active_rw
            and set(EXPECTED_RETIREMENTS).issubset(retired_rw)
        )
        if not reward_source_set_valid:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                REWARD_SOURCE_SET_PATH,
                {"active_sources_include": [INCREMENTAL_GDD_PATH],
                 "retirements_include": list(EXPECTED_RETIREMENTS)},
                {"active_sources": sorted(active_rw), "retirements": sorted(p for p in retired_rw if p)},
                REWARD_SOURCE_SET_PATH,
            ))

    # Recompute source manifest & 14 source blocks directly from live/clean-clone source files
    recomputed_manifest_digest: str | None = None
    recomputed_block_ids: set[str] = set()
    try:
        obs_src = route_sources.Observations(root)
        ns = argparse.Namespace(source_set=REWARD_SOURCE_SET_PATH, declaration=None, previous=None)
        src_set_obj, _decl, patterns, retired = route_sources.effective(obs_src, ns)
        prev_ledger, prior_sources = route_sources.previous_context(obs_src, ns, src_set_obj, retired)
        manifest_re, ledger_re = build_source_ledger.build_ledger(
            obs_src.root,
            patterns,
            "add",
            True,
            prev_ledger,
            retired,
            text_reader=obs_src.reader,
            previous_sources=prior_sources,
        )
        raw_m_sha = str(manifest_re.get("manifest_sha256") or "")
        recomputed_manifest_digest = (
            raw_m_sha if raw_m_sha.startswith("sha256:") else f"sha256:{raw_m_sha}"
        )
        recomputed_block_ids = {
            str(b.get("block_id"))
            for b in (ledger_re.get("blocks") or [])
            if isinstance(b, dict) and type(b.get("block_id")) is str
        }
        if len(recomputed_block_ids) != 14:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                INCREMENTAL_GDD_PATH,
                "14 recomputed source blocks from b-route-reward-source-set.json",
                len(recomputed_block_ids),
                INCREMENTAL_GDD_PATH,
            ))
    except (codec.CodecError, ValueError, OSError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc) if not isinstance(exc, codec.CodecError) else exc.diagnostic.reason_code,
            codec.Stage.CONTENT,
            REWARD_SOURCE_SET_PATH,
            "recomputable source manifest and 14 source blocks",
            str(exc)[:200],
            REWARD_SOURCE_SET_PATH,
        ))

    source_manifest_digest = None
    requirement_ids: list[str] = []
    source_block_ids: list[str] = []
    non_task_sinks: set[str] = set()
    prior_req_ids: set[str] = set()
    unresolved_dispositions: list[str] = []
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"

    if isinstance(plan_doc, dict):
        src_id = plan_doc.get("source_identity")
        if isinstance(src_id, dict):
            source_manifest_digest = src_id.get("source_manifest_digest")
            expected_m_dg = recomputed_manifest_digest or (
                EXPECTED_SOURCE_MANIFEST_DIGEST if plan_id == DEFAULT_PLAN_ID else None
            )
            if expected_m_dg is not None and source_manifest_digest != expected_m_dg:
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.CONTENT,
                    plan_rel,
                    expected_m_dg,
                    source_manifest_digest,
                    plan_rel,
                ))
            elif plan_id == DEFAULT_PLAN_ID and source_manifest_digest != EXPECTED_SOURCE_MANIFEST_DIGEST:
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.CONTENT,
                    plan_rel,
                    EXPECTED_SOURCE_MANIFEST_DIGEST,
                    source_manifest_digest,
                    plan_rel,
                ))
            elif type(source_manifest_digest) is not str or not source_manifest_digest.startswith("sha256:"):
                diagnostics.append(_diag(
                    codec.ReasonCode.MISSING_REQUIRED_FIELD,
                    codec.Stage.CONTENT,
                    plan_rel,
                    "sha256 source_manifest_digest",
                    source_manifest_digest,
                    plan_rel,
                ))
            for ref_key in ("manifest_ref", "ledger_ref"):
                ref_obj = src_id.get(ref_key)
                if isinstance(ref_obj, dict):
                    for frow in ref_obj.get("files") or []:
                        if isinstance(frow, dict) and type(frow.get("path")) is str:
                            fpath = frow["path"]
                            if fpath.startswith("logs/"):
                                try:
                                    raw_f = _safe_read_bytes(root, fpath, allow_logs=True)
                                    actual_dg = codec.raw_digest(raw_f)
                                    if actual_dg != frow.get("raw_digest"):
                                        diagnostics.append(_diag(
                                            codec.ReasonCode.DIGEST_MISMATCH,
                                            codec.Stage.REFERENCE,
                                            fpath,
                                            frow.get("raw_digest"),
                                            actual_dg,
                                            plan_rel,
                                        ))
                                except FileNotFoundError:
                                    pass
                                except (OSError, ValueError) as exc:
                                    diagnostics.append(_diag(
                                        _classify_read_exc(exc),
                                        codec.Stage.PATH,
                                        fpath,
                                        "readable retained source manifest/ledger file",
                                        str(exc)[:200],
                                        plan_rel,
                                    ))

        reqs = plan_doc.get("requirements") or []
        if not isinstance(reqs, list) or len(reqs) != 9:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "9 accounted requirements covering all Story 5.1/5.2 source blocks",
                len(reqs) if isinstance(reqs, list) else type(reqs).__name__,
                plan_rel,
            ))
        else:
            for item in reqs:
                if not isinstance(item, dict):
                    continue
                rid = item.get("requirement_id")
                sbs = item.get("source_block_ids") or []
                intent = item.get("acceptance_intent")
                sinks = item.get("non_task_sinks") or []
                priors = item.get("prior_requirement_ids") or []
                if type(rid) is str and _REQ_ID_RE.fullmatch(rid):
                    requirement_ids.append(rid)
                else:
                    diagnostics.append(_diag(
                        codec.ReasonCode.INVALID_TYPE,
                        codec.Stage.CONTENT,
                        plan_rel,
                        "valid RQ-* requirement_id",
                        rid,
                        plan_rel,
                    ))
                if not isinstance(sbs, list) or not sbs or not all(
                    type(s) is str and _SB_ID_RE.fullmatch(s) for s in sbs
                ):
                    diagnostics.append(_diag(
                        codec.ReasonCode.MISSING_REQUIRED_FIELD,
                        codec.Stage.CONTENT,
                        rid or plan_rel,
                        "nonempty SB-* source_block_ids",
                        sbs,
                        plan_rel,
                    ))
                else:
                    source_block_ids.extend(sbs)
                if type(intent) is not str or not intent.strip():
                    diagnostics.append(_diag(
                        codec.ReasonCode.MISSING_REQUIRED_FIELD,
                        codec.Stage.CONTENT,
                        rid or plan_rel,
                        "nonempty acceptance_intent",
                        intent,
                        plan_rel,
                    ))
                for sk in sinks:
                    if type(sk) is str:
                        non_task_sinks.add(sk)
                for pr in priors:
                    if type(pr) is str:
                        prior_req_ids.add(pr)

        if recomputed_block_ids and not set(source_block_ids).issubset(recomputed_block_ids):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "all requirement source_block_ids present in recomputed 14-block source ledger",
                sorted(set(source_block_ids) - recomputed_block_ids),
                plan_rel,
            ))

        missing_sinks = [sk for sk in REQUIRED_NON_TASK_SINKS if sk not in non_task_sinks]
        if missing_sinks:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                list(REQUIRED_NON_TASK_SINKS),
                sorted(non_task_sinks),
                plan_rel,
            ))

        coverage = plan_doc.get("coverage_table") or []
        cov_by_req = {
            row.get("requirement_id"): row for row in coverage if isinstance(row, dict)
        }
        for rid in requirement_ids:
            cov_row = cov_by_req.get(rid)
            if not cov_row or cov_row.get("disposition") not in ("flow", "other_verification"):
                unresolved_dispositions.append(rid)
        if unresolved_dispositions:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "all requirements covered by flow or other_verification without unresolved gaps",
                unresolved_dispositions,
                plan_rel,
            ))

    pre_created_count, pre_created_hits = _count_pre_created_task_or_readiness(
        root, plan_doc, commit_doc, strict_pre_3c
    )
    if pre_created_count != 0:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            plan_rel,
            "zero pre-created change Task, binding, or Chapter 5 readiness for Reward delta",
            pre_created_hits,
            plan_rel,
        ))

    # Verify committed authority digests on non-log repo files inside commit receipt
    committed_authority_verified = 0
    if isinstance(commit_doc, dict):
        for entry in commit_doc.get("authority") or []:
            if not isinstance(entry, dict):
                continue
            apath = entry.get("path")
            expected_dg = entry.get("after_digest")
            if type(apath) is not str or apath.startswith("logs/") or apath.startswith("docs/planning/b-route/commits/"):
                continue
            try:
                raw_a = _safe_read_bytes(root, apath, allow_logs=False)
                actual_dg = codec.raw_digest(raw_a)
                if actual_dg != expected_dg:
                    diagnostics.append(_diag(
                        codec.ReasonCode.DIGEST_MISMATCH,
                        codec.Stage.CONTENT,
                        apath,
                        expected_dg,
                        actual_dg,
                        apath,
                    ))
                else:
                    committed_authority_verified += 1
            except (OSError, ValueError) as exc:
                diagnostics.append(_diag(
                    _classify_read_exc(exc),
                    codec.Stage.PATH,
                    apath,
                    "readable committed authority file matching receipt digest",
                    str(exc)[:200],
                    apath,
                ))

    # Optional retained 3A logs verification (verified strictly when present, skipped cleanly in clean-clone)
    acc_doc, acc_dg, _ = _safe_read_json(
        root, RETAINED_3A_ACCOUNT_REPORT, diagnostics, allow_logs=True, optional=True
    )
    aud_doc, aud_dg, _ = _safe_read_json(
        root, RETAINED_3A_AUDIT_REPORT, diagnostics, allow_logs=True, optional=True
    )
    ver_doc, ver_dg, _ = _safe_read_json(
        root, RETAINED_3A_VERIFY_REPORT, diagnostics, allow_logs=True, optional=True
    )

    retained_logs_present = any(d is not None for d in (acc_doc, aud_doc, ver_doc))
    log_retention_mode = "retained_local_logs" if retained_logs_present else "clean_clone_formal_only"

    retained_3a_summary: dict[str, Any] = {
        "log_retention_mode": log_retention_mode,
        "account_report_present": acc_doc is not None,
        "audit_report_present": aud_doc is not None,
        "verify_report_present": ver_doc is not None,
    }
    if retained_logs_present:
        if not isinstance(acc_doc, dict) or not (
            acc_doc.get("accounting_complete") is True
            and acc_doc.get("satisfied") is False
            and acc_doc.get("formal_adoption") is False
            and acc_doc.get("unresolved") == []
            and acc_doc.get("source_block_count") == 14
            and acc_doc.get("proposal_count") == 9
            and acc_doc.get("exit_code") == 0
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                RETAINED_3A_ACCOUNT_REPORT,
                "valid completed 3A account report (14 blocks, 9 proposals, unresolved=[], satisfied=false)",
                acc_doc if isinstance(acc_doc, dict) else "missing_or_invalid",
                RETAINED_3A_ACCOUNT_REPORT,
            ))
        else:
            retained_3a_summary["account_report"] = {
                "path": RETAINED_3A_ACCOUNT_REPORT,
                "raw_digest": acc_dg,
                "source_block_count": acc_doc["source_block_count"],
                "proposal_count": acc_doc["proposal_count"],
                "unresolved_count": len(acc_doc["unresolved"]),
                "satisfied": acc_doc["satisfied"],
            }

        if not isinstance(aud_doc, dict) or not (
            aud_doc.get("execution_complete") is True
            and aud_doc.get("independent_audit") is True
            and aud_doc.get("planning_eligible") is True
            and aud_doc.get("formal_adoption") is False
            and aud_doc.get("semantic_blockers") == []
            and aud_doc.get("evidence_class") == "real_model"
            and aud_doc.get("actual_model_identity") == "google/gemini-4-carbon-high"
            and aud_doc.get("synthetic_dispatch_count") == 0
            and aud_doc.get("source_block_count") == 14
            and aud_doc.get("billed_cost") == "unknown"
            and aud_doc.get("budget_is_billing") is False
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                RETAINED_3A_AUDIT_REPORT,
                "valid real_model 3A independent audit report (google/gemini-4-carbon-high, planning_eligible=true)",
                aud_doc if isinstance(aud_doc, dict) else "missing_or_invalid",
                RETAINED_3A_AUDIT_REPORT,
            ))
        else:
            retained_3a_summary["audit_report"] = {
                "path": RETAINED_3A_AUDIT_REPORT,
                "raw_digest": aud_dg,
                "evidence_class": aud_doc["evidence_class"],
                "actual_model_identity": aud_doc["actual_model_identity"],
                "synthetic_dispatch_count": aud_doc["synthetic_dispatch_count"],
                "model_dispatch_count": aud_doc.get("model_dispatch_count"),
                "active_elapsed_seconds": aud_doc.get("active_elapsed_seconds"),
            }

        if not isinstance(ver_doc, dict) or not (
            ver_doc.get("execution_complete") is True
            and ver_doc.get("independent_audit") is True
            and ver_doc.get("planning_eligible") is True
            and ver_doc.get("termination_reason") == "verified"
            and ver_doc.get("evidence_class") == "real_model"
            and ver_doc.get("actual_model_identity") == "google/gemini-4-carbon-high"
            and ver_doc.get("synthetic_dispatch_count") == 0
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                RETAINED_3A_VERIFY_REPORT,
                "valid 3A verify-01 report (termination_reason='verified', real_model)",
                ver_doc if isinstance(ver_doc, dict) else "missing_or_invalid",
                RETAINED_3A_VERIFY_REPORT,
            ))
        else:
            retained_3a_summary["verify_report"] = {
                "path": RETAINED_3A_VERIFY_REPORT,
                "raw_digest": ver_dg,
                "termination_reason": ver_doc["termination_reason"],
                "reuse_reason": ver_doc.get("reuse_reason"),
            }

    return {
        "ok": len(diagnostics) == start_len,
        "log_retention_mode": log_retention_mode,
        "cumulative_source_set_preserved": cumulative_preserved,
        "reward_source_set_valid": reward_source_set_valid,
        "chapter3_source_set_digest": ch3_dg,
        "reward_source_set_digest": rw_dg,
        "source_manifest_digest": source_manifest_digest,
        "recomputed_source_manifest_digest": recomputed_manifest_digest,
        "recomputed_source_block_count": len(recomputed_block_ids),
        "requirement_count": len(requirement_ids),
        "requirement_ids": requirement_ids,
        "unique_source_block_count": len(set(source_block_ids)),
        "prior_requirement_ids": sorted(prior_req_ids),
        "non_task_sinks": sorted(non_task_sinks),
        "committed_authority_files_verified": committed_authority_verified,
        "accounted_gaps_marked_satisfied": len(unresolved_dispositions) > 0,
        "truncated_by_initial_flow_or_task_refs": len(recomputed_block_ids) != 14,
        "pre_created_task_or_readiness_count": pre_created_count,
        "retained_3a_logs": retained_3a_summary,
    }


# ---------------------------------------------------------------------------
# AC-2: Native 3B Semantic Planning & Independent Admission
# ---------------------------------------------------------------------------

def _scan_definitions_for_fake_interfaces(defs: dict[str, Any]) -> list[str]:
    """Scan adopted 3B definition identifiers and references for *ForTest / Fake* / Mock* tokens."""
    hits: list[str] = []

    def _walk_ids(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("id", "definition_id", "capability_id", "node_id", "flow_id") and type(v) is str:
                    if _FAKE_ID_RE.search(v):
                        hits.append(f"{k}:{v}")
                else:
                    _walk_ids(v)
        elif isinstance(node, list):
            for item in node:
                _walk_ids(item)

    _walk_ids(defs)
    return sorted(set(hits))


def _verify_ac2_native_3b_semantic_admission(
    root: Path,
    plan_doc: dict[str, Any] | None,
    plan_id: str,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"

    flow_ids: list[str] = []
    part_kinds: list[str] = []
    command_ids: list[str] = []
    state_ids: list[str] = []
    branch_kinds: list[str] = []
    verification_targets_ok = False
    scene_covered = False
    single_flow_exact = False
    logical_flow_mapped = False
    no_task_preallocated = False
    draft_or_allow_unready_used = False
    fake_interface_used = False
    fake_interface_hits: list[str] = []
    internal_names_prefrozen = False
    graph_valid = False
    graph_node_count = 0
    graph_loop_count = 0

    if isinstance(plan_doc, dict):
        defs = plan_doc.get("definitions") or {}
        flows = defs.get("flows") or []
        commands = defs.get("commands") or []
        states = defs.get("states") or []

        flow_ids = [f.get("id") for f in flows if isinstance(f, dict) and type(f.get("id")) is str]
        command_ids = [c.get("id") for c in commands if isinstance(c, dict) and type(c.get("id")) is str]
        state_ids = [s.get("id") for s in states if isinstance(s, dict) and type(s.get("id")) is str]

        single_flow_exact = (
            len(flows) == 1
            and flow_ids == [EXPECTED_FLOW_ID if plan_id == DEFAULT_PLAN_ID else flow_ids[0]]
        )
        if not single_flow_exact:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                f"exact single Flow {EXPECTED_FLOW_ID} (zero synonymous second Reward Flow)",
                flow_ids,
                plan_rel,
            ))

        flow_obj = flows[0] if flows and isinstance(flows[0], dict) else {}
        graph_obj = flow_obj.get("graph") if isinstance(flow_obj.get("graph"), dict) else {}
        g_nodes = graph_obj.get("nodes")
        g_loops = graph_obj.get("loops") if "loops" in graph_obj else flow_obj.get("loops", [])
        graph_node_count = len(g_nodes) if isinstance(g_nodes, list) else 0
        graph_loop_count = len(g_loops) if isinstance(g_loops, list) else -1
        graph_valid = isinstance(g_nodes, list) and len(g_nodes) >= 1 and isinstance(g_loops, list)
        if not graph_valid:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                "flow.graph with nonempty nodes list and valid loops list",
                {"nodes": type(g_nodes).__name__, "loops": type(g_loops).__name__},
                plan_rel,
            ))

        parts = flow_obj.get("parts") or []
        part_kinds = [
            p.get("kind") for p in parts
            if isinstance(p, dict) and p.get("applicability") == "applicable" and type(p.get("kind")) is str
        ]
        missing_parts = [k for k in REQUIRED_FOUR_PART_KINDS if k not in part_kinds]
        if missing_parts:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                list(REQUIRED_FOUR_PART_KINDS),
                part_kinds,
                plan_rel,
            ))

        missing_cmds = [c for c in REQUIRED_COMMAND_IDS if c not in command_ids]
        if missing_cmds:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                list(REQUIRED_COMMAND_IDS),
                command_ids,
                plan_rel,
            ))

        has_readonly_state = any(
            isinstance(s, dict)
            and "immutable" in str(s.get("responsibility", "")).lower()
            and "read-only" in str(s.get("responsibility", "")).lower()
            for s in states
        )
        if not has_readonly_state:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                "immutable read-only presentation snapshot state definition",
                state_ids,
                plan_rel,
            ))

        branches = flow_obj.get("branches") or []
        branch_kinds = [
            b.get("kind") for b in branches
            if isinstance(b, dict) and b.get("applicability") == "applicable" and type(b.get("kind")) is str
        ]
        missing_branches = [k for k in REQUIRED_BRANCH_KINDS if k not in branch_kinds]
        if missing_branches:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                list(REQUIRED_BRANCH_KINDS),
                branch_kinds,
                plan_rel,
            ))

        plan_text = json.dumps(plan_doc, ensure_ascii=True)
        logical_flow_mapped = EXPECTED_LOGICAL_FLOW_KEY in plan_text
        if not logical_flow_mapped:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                f"1-to-1 mapping to existing flow '{EXPECTED_LOGICAL_FLOW_KEY}'",
                "missing",
                plan_rel,
            ))

        scene_covered = (
            EXPECTED_SCENE_PATH in str(flow_obj.get("entry_condition", ""))
            and EXPECTED_SCENE_PATH in json.dumps(parts, ensure_ascii=True)
        )
        if not scene_covered:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                f"standalone scene {EXPECTED_SCENE_PATH} covered in entry_condition and scene part",
                "missing",
                plan_rel,
            ))

        vtargets = " ".join(str(x) for x in (flow_obj.get("verification_targets") or []))
        human_v = flow_obj.get("human_verification") or {}
        verification_targets_ok = (
            "xUnit" in vtargets
            and "GdUnit4" in vtargets
            and "static" in vtargets.lower()
            and "manual:reward-visual-and-feel-signoff" in vtargets
            and isinstance(human_v, dict)
            and human_v.get("applicability") == "applicable"
        )
        if not verification_targets_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                codec.Stage.CONTENT,
                plan_rel,
                "verification_targets covering xUnit, GdUnit4, static inspection, and manual:reward-visual-and-feel-signoff",
                flow_obj.get("verification_targets"),
                plan_rel,
            ))

        no_task_preallocated = not _contains_key_recursive(plan_doc, "task_id") and not _contains_key_recursive(plan_doc, "task_ids")
        if not no_task_preallocated:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "zero task_id/task_ids pre-allocated in Stage-3B adopted plan",
                "task_id_present_in_3b_plan",
                plan_rel,
            ))

        fake_interface_hits = _scan_definitions_for_fake_interfaces(defs if isinstance(defs, dict) else {})
        fake_interface_used = len(fake_interface_hits) > 0
        if fake_interface_used:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "zero *ForTest / Fake* / Mock* identifiers in adopted 3B definitions",
                fake_interface_hits,
                plan_rel,
            ))

        lower_text = plan_text.lower()
        draft_or_allow_unready_used = (
            "allow_unready_draft" in lower_text
            or "\"allow_unready\": true" in lower_text
            or "\"draft\": true" in lower_text
        )
        if draft_or_allow_unready_used:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "draft_or_allow_unready_used == False",
                True,
                plan_rel,
            ))

        internal_names_prefrozen = (
            "without pre-freezing future internal" not in lower_text
            and "free of pre-frozen future internal" not in lower_text
        )
        if internal_names_prefrozen:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                plan_rel,
                "explicit anti-prefreeze guarantee for future internal C# class/method/node names",
                "missing_anti_prefreeze_guarantee",
                plan_rel,
            ))

    # Optional retained 3B logs verification
    handoff_doc, handoff_dg, _ = _safe_read_json(
        root, RETAINED_3B_HANDOFF, diagnostics, allow_logs=True, optional=True
    )
    admit_doc, admit_dg, _ = _safe_read_json(
        root, RETAINED_3B_ADMISSION, diagnostics, allow_logs=True, optional=True
    )
    retained_3b_present = handoff_doc is not None or admit_doc is not None
    log_retention_mode = "retained_local_logs" if retained_3b_present else "clean_clone_formal_only"

    retained_3b_summary: dict[str, Any] = {
        "log_retention_mode": log_retention_mode,
        "handoff_present": handoff_doc is not None,
        "admission_review_present": admit_doc is not None,
    }
    if retained_3b_present and isinstance(plan_doc, dict):
        for ref_obj in plan_doc.get("adoption_proof_refs") or []:
            if not isinstance(ref_obj, dict):
                continue
            for frow in ref_obj.get("files") or []:
                if isinstance(frow, dict) and frow.get("path") == RETAINED_3B_ADMISSION:
                    if admit_dg != frow.get("raw_digest"):
                        diagnostics.append(_diag(
                            codec.ReasonCode.DIGEST_MISMATCH,
                            codec.Stage.REFERENCE,
                            RETAINED_3B_ADMISSION,
                            frow.get("raw_digest"),
                            admit_dg,
                            plan_rel,
                        ))
        native_ref = plan_doc.get("native_candidate_ref") or {}
        for frow in (native_ref.get("files") or []) if isinstance(native_ref, dict) else []:
            if isinstance(frow, dict) and frow.get("path") == RETAINED_3B_HANDOFF:
                if handoff_dg != frow.get("raw_digest"):
                    diagnostics.append(_diag(
                        codec.ReasonCode.DIGEST_MISMATCH,
                        codec.Stage.REFERENCE,
                        RETAINED_3B_HANDOFF,
                        frow.get("raw_digest"),
                        handoff_dg,
                        plan_rel,
                    ))

        ga_dir = _safe_path(root, RETAINED_3B_GLOBAL_AUDITS_DIR, allow_logs=True)
        if ga_dir.is_dir():
            ga_files = sorted(p for p in ga_dir.iterdir() if p.is_file() and p.suffix == ".json")
            matched_ga = None
            for gf in ga_files:
                rel_gf = f"{RETAINED_3B_GLOBAL_AUDITS_DIR}/{gf.name}"
                gdoc, gdg, _ = _safe_read_json(root, rel_gf, diagnostics, allow_logs=True)
                if isinstance(gdoc, dict) and gdoc.get("schema_version") == "newrouge.mvg-global-audit.v1":
                    matched_ga = (rel_gf, gdg, gdoc)
                    break
            if matched_ga is None:
                diagnostics.append(_diag(
                    codec.ReasonCode.FILE_NOT_FOUND,
                    codec.Stage.REFERENCE,
                    RETAINED_3B_GLOBAL_AUDITS_DIR,
                    "newrouge.mvg-global-audit.v1 artifact",
                    "missing",
                    RETAINED_3B_GLOBAL_AUDITS_DIR,
                ))
            else:
                rel_gf, gdg, gdoc = matched_ga
                budget = (gdoc.get("binding") or {}).get("budget") or {}
                lin = budget.get("lineage_invocations") or {}
                ga_ok = (
                    gdoc.get("status") == "passed"
                    and gdoc.get("complete_chain") is True
                    and gdoc.get("hard_conflicts") == []
                    and budget.get("total_invocations") == 61
                    and lin == {"candidate-1": 21, "candidate-2": 26, "candidate-3": 11}
                )
                if not ga_ok:
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.CONTENT,
                        rel_gf,
                        "passed complete_chain global audit with total_invocations=61 and lineage 21/26/11",
                        {"status": gdoc.get("status"), "complete_chain": gdoc.get("complete_chain"),
                         "total_invocations": budget.get("total_invocations"), "lineage_invocations": lin},
                        rel_gf,
                    ))
                planned_objs = (gdoc.get("planned_obligations") or {}).get("implementation_objects") or []
                planned_legal = bool(planned_objs) and all(
                    isinstance(o, dict) and o.get("availability") == "planned" and o.get("target_ref") is None
                    for o in planned_objs
                )
                if not planned_legal:
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.CONTENT,
                        rel_gf,
                        "Stage-3B planned_obligations.implementation_objects with availability='planned' and target_ref=null",
                        len(planned_objs),
                        rel_gf,
                    ))
                retained_3b_summary["global_audit"] = {
                    "path": rel_gf,
                    "raw_digest": gdg,
                    "status": gdoc.get("status"),
                    "complete_chain": gdoc.get("complete_chain"),
                    "total_invocations": budget.get("total_invocations"),
                    "lineage_invocations": lin,
                    "planned_implementation_object_count": len(planned_objs),
                }

    return {
        "ok": len(diagnostics) == start_len,
        "log_retention_mode": log_retention_mode,
        "flow_ids": flow_ids,
        "single_flow_exact": single_flow_exact,
        "logical_flow_mapped": logical_flow_mapped,
        "graph_valid": graph_valid,
        "graph_node_count": graph_node_count,
        "graph_loop_count": graph_loop_count,
        "four_parts_covered": part_kinds,
        "command_ids": command_ids,
        "state_ids": state_ids,
        "branch_kinds": branch_kinds,
        "standalone_scene_covered": scene_covered,
        "verification_targets_ok": verification_targets_ok,
        "no_task_preallocated": no_task_preallocated,
        "draft_or_allow_unready_used": draft_or_allow_unready_used,
        "fake_interface_used": fake_interface_used,
        "fake_interface_hits": fake_interface_hits,
        "internal_names_prefrozen": internal_names_prefrozen,
        "retained_3b_logs": retained_3b_summary,
    }


# ---------------------------------------------------------------------------
# AC-3: Shared Publication, Identity Preservation & Taskmaster Boundary
# ---------------------------------------------------------------------------

def _verify_ac3_shared_publication_and_identity(
    root: Path,
    operation_id: str,
    plan_id: str,
    strict_pre_3c: bool,
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    start_len = len(diagnostics)
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"

    catalog_doc, catalog_dg, catalog_raw = _safe_read_json(root, CATALOG_PATH, diagnostics)
    policy_doc, policy_dg, policy_raw = _safe_read_json(root, POLICY_PATH, diagnostics)
    origins_doc, origins_dg, origins_raw = _safe_read_json(root, ORIGINS_PATH, diagnostics)
    plan_doc, plan_dg, plan_raw = _safe_read_json(root, plan_rel, diagnostics)
    commit_doc, commit_dg, commit_raw = _safe_read_json(root, commit_rel, diagnostics)

    schema_checks: dict[str, bool] = {}
    for rel, raw in (
        (CATALOG_PATH, catalog_raw),
        (POLICY_PATH, policy_raw),
        (ORIGINS_PATH, origins_raw),
        (plan_rel, plan_raw),
        (commit_rel, commit_raw),
    ):
        if raw is None:
            schema_checks[rel] = False
            continue
        checked = records.validate_record(raw, path=rel)
        schema_checks[rel] = bool(checked.ok)
        if not checked.ok and checked.diagnostic is not None:
            diagnostics.append(checked.diagnostic.to_dict())

    # Resolve active scope head operation_id for plan_id (supports Story 5.3+ head advancement)
    active_head_ops: list[str] = []
    plan_head_ops: list[str] = []
    if isinstance(catalog_doc, dict):
        for sh in catalog_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            r_ref = sh.get("receipt_ref")
            ent = r_ref.get("entity_id") if isinstance(r_ref, dict) else None
            if type(ent) is str:
                active_head_ops.append(ent)
                if any(
                    isinstance(pr, dict) and pr.get("entity_id") == plan_id
                    for pr in (sh.get("plan_refs") or [])
                ):
                    plan_head_ops.append(ent)

    read_target_op_id = operation_id
    if strict_pre_3c:
        if operation_id not in set(active_head_ops):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                CATALOG_PATH,
                f"active scope_head == {operation_id} under strict_pre_3c=True",
                sorted(set(active_head_ops)),
                CATALOG_PATH,
            ))
    elif operation_id not in set(active_head_ops) and plan_head_ops:
        read_target_op_id = sorted(set(plan_head_ops))[0]

    # Validate via public b-route-adoption --stage read --context (AT MOST ONCE per verify call!)
    formal_paths = _formal_paths_for(plan_id, operation_id)
    before_read_digests = _snapshot_raw_digests(root, formal_paths)
    read_rc, read_out, _ = _run_adoption_cli(
        root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
    )
    after_read_digests = _snapshot_raw_digests(root, formal_paths)
    live_read_bytes_unchanged = before_read_digests == after_read_digests
    if read_rc != 0 or not isinstance(read_out, dict) or not (
        read_out.get("status") == "committed"
        and read_out.get("formal_adoption") is True
        and read_out.get("readiness") is False
        and read_out.get("runtime_verified") is False
        and read_out.get("default_b_enabled") is False
    ):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            read_target_op_id,
            "committed b-route-adoption read --context with formal_adoption=true and readiness/runtime_verified/default_b_enabled=false",
            {"rc": read_rc, "status": (read_out or {}).get("status"), "formal_adoption": (read_out or {}).get("formal_adoption")},
            commit_rel,
        ))

    # Policy boundary checks (rev 1 requires default_route='A' & a_write_allowed=True; rev > 1 allows Story 5.8 switch)
    policy_default_route = None
    a_write_allowed = None
    policy_revision = None
    if isinstance(policy_doc, dict):
        policy_revision = policy_doc.get("policy_revision")
        sw = policy_doc.get("switch_boundary") or {}
        policy_default_route = sw.get("default_route")
        a_write_allowed = sw.get("a_write_allowed")
        if strict_pre_3c or policy_revision == 1:
            if policy_default_route != "A" or a_write_allowed is not True:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    POLICY_PATH,
                    {"default_route": "A", "a_write_allowed": True},
                    {"default_route": policy_default_route, "a_write_allowed": a_write_allowed},
                    POLICY_PATH,
                ))
        else:
            if (
                not isinstance(policy_revision, int)
                or policy_revision < 1
                or policy_default_route not in ("A", "B")
                or type(a_write_allowed) is not bool
            ):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    POLICY_PATH,
                    "governed policy_revision > 1 with default_route in ('A','B') and boolean a_write_allowed",
                    {"policy_revision": policy_revision, "default_route": policy_default_route,
                     "a_write_allowed": a_write_allowed},
                    POLICY_PATH,
                ))

    # Pre-Task temporal order proof from immutable revision-1 plan & commit receipt
    pre_task_temporal_proof = False
    if isinstance(commit_doc, dict) and isinstance(plan_doc, dict):
        result_targets = (commit_doc.get("result") or {}).get("target_paths") or []
        receipt_target_paths = [
            str(t.get("path") or "") for t in (commit_doc.get("targets") or []) if isinstance(t, dict)
        ]
        all_tpaths = [*result_targets, *receipt_target_paths]
        pre_task_temporal_proof = (
            plan_doc.get("revision") == 1
            and commit_doc.get("revision") == 1
            and commit_doc.get("binding_refs") == []
            and not any(
                str(p).startswith((".taskmaster/", "Game.Core/", "Game.Godot/")) or "/bindings/" in str(p)
                for p in all_tpaths
            )
            and not _contains_key_recursive(plan_doc, "task_id")
            and not _contains_key_recursive(plan_doc, "task_ids")
        )
        if not pre_task_temporal_proof:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                commit_rel,
                "pre-Task temporal adoption proof (revision=1, binding_refs=[], zero task_id/taskmaster/gameplay mutation)",
                {"plan_rev": plan_doc.get("revision"), "commit_rev": commit_doc.get("revision"),
                 "binding_refs": commit_doc.get("binding_refs"), "target_paths": all_tpaths},
                commit_rel,
            ))

    # Under strict_pre_3c=True, verify Game.Core/** + Game.Godot/** normalized digests match reward-scope-baseline.v1.json
    gameplay_baseline_verified = True
    if strict_pre_3c:
        base_doc, _, _ = _safe_read_json(root, REWARD_SCOPE_BASELINE_PATH, diagnostics)
        if not isinstance(base_doc, dict):
            gameplay_baseline_verified = False
        else:
            tracked_rows = ((base_doc.get("reuse_gap_map") or {}).get("tracked_file_digests")) or []
            checked_code_files = 0
            for row in tracked_rows:
                if not isinstance(row, dict):
                    continue
                rpath = row.get("path")
                exp_norm = row.get("normalized_digest")
                if type(rpath) is not str or not rpath.startswith(("Game.Core/", "Game.Godot/")):
                    continue
                try:
                    raw_c = _safe_read_bytes(root, rpath, allow_logs=False)
                    act_norm = _normalized_digest(rpath, raw_c)
                    if act_norm != exp_norm:
                        gameplay_baseline_verified = False
                        diagnostics.append(_diag(
                            codec.ReasonCode.DIGEST_MISMATCH,
                            codec.Stage.CONTENT,
                            rpath,
                            exp_norm,
                            act_norm,
                            REWARD_SCOPE_BASELINE_PATH,
                        ))
                    else:
                        checked_code_files += 1
                except (OSError, ValueError, codec.CodecError) as exc:
                    gameplay_baseline_verified = False
                    diagnostics.append(_diag(
                        _classify_read_exc(exc) if not isinstance(exc, codec.CodecError) else exc.diagnostic.reason_code,
                        codec.Stage.PATH,
                        rpath,
                        exp_norm,
                        str(exc)[:200],
                        REWARD_SCOPE_BASELINE_PATH,
                    ))
            if checked_code_files == 0:
                gameplay_baseline_verified = False
                diagnostics.append(_diag(
                    codec.ReasonCode.MISSING_REQUIRED_FIELD,
                    codec.Stage.CONTENT,
                    REWARD_SCOPE_BASELINE_PATH,
                    "nonempty Game.Core/** and Game.Godot/** baseline digests",
                    0,
                    REWARD_SCOPE_BASELINE_PATH,
                ))

    # MVG cumulative baselines preserved + zero second synonymous Reward Flow
    mvg_checks: dict[str, bool] = {}
    for mpath, expected_flow in (
        (MVG_CRITICAL_PATH, EXPECTED_LOGICAL_FLOW_KEY),
        (MVG_FULL_PATH, EXPECTED_LOGICAL_FLOW_KEY),
        (MVG_PILOT_PATH, "reward-claim-and-return"),
    ):
        mdoc, _, _ = _safe_read_json(root, mpath, diagnostics)
        found = False
        synonymous_reward_flows: list[str] = []
        if isinstance(mdoc, dict):
            m_flows = [fl for fl in (mdoc.get("flows") or []) if isinstance(fl, dict)]
            found = any(fl.get("id") == expected_flow for fl in m_flows)
            synonymous_reward_flows = [
                str(fl.get("id"))
                for fl in m_flows
                if "reward" in str(fl.get("id") or "").lower() and fl.get("id") != expected_flow
            ]
        mvg_ok = found and not synonymous_reward_flows
        mvg_checks[mpath] = mvg_ok
        if not mvg_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                mpath,
                f"cumulative MVG baseline preserving exact single reward flow '{expected_flow}'",
                {"found": found, "extra_reward_flows": synonymous_reward_flows},
                mpath,
            ))

    # Taskmaster triplet legacy preservation & Story 5.3+ forward-compatible check
    tasks_doc, _, _ = _safe_read_json(root, TASKS_MASTER_PATH, diagnostics)
    back_doc, _, _ = _safe_read_json(root, TASKS_BACK_PATH, diagnostics)
    gameplay_doc, _, _ = _safe_read_json(root, TASKS_GAMEPLAY_PATH, diagnostics)

    master_tasks: list[dict[str, Any]] = []
    if isinstance(tasks_doc, dict):
        raw_tasks = ((tasks_doc.get("master") or {}).get("tasks")) if isinstance(tasks_doc.get("master"), dict) else None
        if isinstance(raw_tasks, list):
            master_tasks = [t for t in raw_tasks if isinstance(t, dict)]

    back_rows = [r for r in back_doc if isinstance(r, dict)] if isinstance(back_doc, list) else []
    gameplay_rows = [r for r in gameplay_doc if isinstance(r, dict)] if isinstance(gameplay_doc, list) else []
    legacy_back = [
        r for r in back_rows
        if type(r.get("taskmaster_id")) is int and 1 <= r["taskmaster_id"] <= LEGACY_MASTER_TASK_COUNT
    ]
    legacy_gameplay = [
        r for r in gameplay_rows
        if type(r.get("taskmaster_id")) is int and 1 <= r["taskmaster_id"] <= LEGACY_MASTER_TASK_COUNT
    ]

    legacy_tasks = [t for t in master_tasks if type(t.get("id")) is int and 1 <= t["id"] <= LEGACY_MASTER_TASK_COUNT]
    post_legacy_tasks = [t for t in master_tasks if type(t.get("id")) is int and t["id"] > LEGACY_MASTER_TASK_COUNT]
    legacy_done = sum(1 for t in legacy_tasks if t.get("status") == "done")
    legacy_cancelled = sum(1 for t in legacy_tasks if t.get("status") == "cancelled")
    legacy_ids_set = {t["id"] for t in legacy_tasks}
    legacy_reward_statuses = {
        t["id"]: t.get("status") for t in legacy_tasks if t["id"] in LEGACY_REWARD_TASK_IDS
    }

    legacy_preserved = (
        len(legacy_tasks) == LEGACY_MASTER_TASK_COUNT
        and len(legacy_back) == LEGACY_BACK_TASK_COUNT
        and len(legacy_gameplay) == LEGACY_GAMEPLAY_TASK_COUNT
        and legacy_done == LEGACY_DONE_COUNT
        and legacy_cancelled == LEGACY_CANCELLED_COUNT
        and all(tid in legacy_ids_set and legacy_reward_statuses.get(tid) == "done" for tid in LEGACY_REWARD_TASK_IDS)
    )
    if not legacy_preserved:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            TASKS_MASTER_PATH,
            f"all legacy triplet tasks preserved ({LEGACY_MASTER_TASK_COUNT} master / {LEGACY_BACK_TASK_COUNT} back / {LEGACY_GAMEPLAY_TASK_COUNT} gameplay)",
            {"legacy_master": len(legacy_tasks), "legacy_back": len(legacy_back),
             "legacy_gameplay": len(legacy_gameplay), "done": legacy_done,
             "cancelled": legacy_cancelled, "reward_statuses": legacy_reward_statuses},
            TASKS_MASTER_PATH,
        ))

    origin_entries = (origins_doc.get("tasks") or []) if isinstance(origins_doc, dict) else []
    catalog_rev = catalog_doc.get("revision") if isinstance(catalog_doc, dict) else None
    binding_ref_count = sum(
        len(sh.get("binding_refs") or [])
        for sh in ((catalog_doc.get("scope_heads") or []) if isinstance(catalog_doc, dict) else [])
        if isinstance(sh, dict)
    )

    downstream_mode = "pre_3c_zero_change_tasks"
    if strict_pre_3c:
        if (
            len(post_legacy_tasks) != 0
            or len(back_rows) != LEGACY_BACK_TASK_COUNT
            or len(gameplay_rows) != LEGACY_GAMEPLAY_TASK_COUNT
            or len(origin_entries) != 0
            or catalog_rev != 1
            or binding_ref_count != 0
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                ORIGINS_PATH,
                "strict pre-3C state (133/89/124 triplet, task_origins.tasks==[], catalog.revision==1, binding_refs==[])",
                {"post_legacy_task_count": len(post_legacy_tasks), "back_count": len(back_rows),
                 "gameplay_count": len(gameplay_rows), "origin_task_count": len(origin_entries),
                 "catalog_revision": catalog_rev, "binding_ref_count": binding_ref_count},
                ORIGINS_PATH,
            ))
    else:
        if post_legacy_tasks or origin_entries or (isinstance(catalog_rev, int) and catalog_rev > 1):
            downstream_mode = "post_adoption_governed_3c"
            governed_b_by_id: dict[int, dict[str, Any]] = {}
            for row in origin_entries:
                if not isinstance(row, dict):
                    continue
                tid = row.get("task_id")
                if (
                    type(tid) is int
                    and row.get("origin") in (None, "B")
                    and isinstance(row.get("plan_refs"), list)
                    and bool(row.get("plan_refs"))
                ):
                    governed_b_by_id[tid] = row
            ungoverned = []
            for t in post_legacy_tasks:
                tid = t["id"]
                orow = governed_b_by_id.get(tid)
                plan_refs_match = False
                if isinstance(orow, dict):
                    if orow.get("plan_id") == plan_id:
                        plan_refs_match = True
                    for pref in orow.get("plan_refs") or []:
                        if isinstance(pref, dict) and pref.get("entity_id") == plan_id:
                            plan_refs_match = True
                if not orow or not plan_refs_match:
                    ungoverned.append(tid)
            if ungoverned or (post_legacy_tasks and (not isinstance(catalog_rev, int) or catalog_rev <= 1)):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    ORIGINS_PATH,
                    f"all id>{LEGACY_MASTER_TASK_COUNT} tasks governed as origin='B' under {plan_id} with catalog.revision>1",
                    {"ungoverned_task_ids": ungoverned, "catalog_revision": catalog_rev},
                    ORIGINS_PATH,
                ))

    summary = {
        "ok": len(diagnostics) == start_len,
        "operation_id": operation_id,
        "read_target_operation_id": read_target_op_id,
        "plan_id": plan_id,
        "strict_pre_3c": bool(strict_pre_3c),
        "downstream_mode": downstream_mode,
        "record_digests": {
            CATALOG_PATH: catalog_dg,
            POLICY_PATH: policy_dg,
            ORIGINS_PATH: origins_dg,
            plan_rel: plan_dg,
            commit_rel: commit_dg,
        },
        "schema_checks": schema_checks,
        "catalog_revision": catalog_rev,
        "policy_revision": policy_revision,
        "scope_head_count": len(catalog_doc.get("scope_heads") or []) if isinstance(catalog_doc, dict) else 0,
        "binding_ref_count": binding_ref_count,
        "policy_default_route": policy_default_route,
        "a_write_allowed": a_write_allowed,
        "pre_task_temporal_proof": pre_task_temporal_proof,
        "gameplay_baseline_verified": gameplay_baseline_verified,
        "mvg_baselines_preserved": mvg_checks,
        "legacy_taskmaster_preserved": legacy_preserved,
        "master_task_count": len(master_tasks),
        "back_task_count": len(back_rows),
        "gameplay_task_count": len(gameplay_rows),
        "post_legacy_task_count": len(post_legacy_tasks),
        "read_context_status": (read_out or {}).get("status"),
        "read_context_formal_adoption": (read_out or {}).get("formal_adoption"),
        "read_context_input_set_digest": (read_out or {}).get("input_set_digest"),
        "read_context_resume_ref": ((read_out or {}).get("context") or {}).get("resume_ref"),
        "live_read_rc": read_rc,
        "live_read_bytes_unchanged": live_read_bytes_unchanged,
    }
    return summary, plan_doc, commit_doc, read_out


# ---------------------------------------------------------------------------
# AC-4: Cross-Session Replay, Explicit Replan Lineage & Tamper/Drift Probes
# ---------------------------------------------------------------------------

def _collect_log_refs_recursive(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for val in obj.values():
            _collect_log_refs_recursive(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_log_refs_recursive(item, out)
    elif type(obj) is str and obj.startswith("logs/"):
        out.add(obj.partition("#")[0])


def _seed_isolated_formal_repo(
    source_root: Path,
    temp_root: Path,
    plan_id: str,
    operation_id: str,
    read_target_op_id: str,
    commit_doc: dict[str, Any] | None,
) -> None:
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    for rel in _formal_paths_for(plan_id, operation_id):
        _write_temp_file(temp_root, rel, _safe_read_bytes(source_root, rel, allow_logs=False))

    extra_rels: set[str] = {
        CUMULATIVE_SOURCE_SET_PATH,
        REWARD_SOURCE_SET_PATH,
        INCREMENTAL_GDD_PATH,
        BASELINE_GDD_PATH,
    }
    if isinstance(commit_doc, dict):
        for entry in commit_doc.get("authority") or []:
            if isinstance(entry, dict) and type(entry.get("path")) is str and not entry["path"].startswith("logs/"):
                extra_rels.add(entry["path"])
    for rel in sorted(extra_rels):
        try:
            raw = _safe_read_bytes(source_root, rel, allow_logs=False)
            _write_temp_file(temp_root, rel, raw)
        except (OSError, ValueError):
            pass

    if read_target_op_id != operation_id:
        for sub_dir in ("docs/planning/b-route/plans", "docs/planning/b-route/bindings", "docs/planning/b-route/commits"):
            for jpath in _scan_bounded_json_paths(source_root, sub_dir, allow_logs=False):
                raw_j = _safe_read_bytes(source_root, jpath, allow_logs=False)
                _write_temp_file(temp_root, jpath, raw_j)
                if jpath.startswith("docs/planning/b-route/commits/"):
                    try:
                        c_obj = codec.strict_json_loads(raw_j)
                        for a_row in (c_obj.get("authority") or []) if isinstance(c_obj, dict) else []:
                            ap = a_row.get("path") if isinstance(a_row, dict) else None
                            if type(ap) is str and not ap.startswith("logs/"):
                                _write_temp_file(temp_root, ap, _safe_read_bytes(source_root, ap, allow_logs=False))
                        for t_row in (c_obj.get("targets") or []) if isinstance(c_obj, dict) else []:
                            tp = t_row.get("path") if isinstance(t_row, dict) else None
                            if type(tp) is str and not tp.startswith("logs/"):
                                _write_temp_file(temp_root, tp, _safe_read_bytes(source_root, tp, allow_logs=False))
                    except (OSError, ValueError, codec.CodecError):
                        pass
        for trel in (TASKS_MASTER_PATH, TASKS_BACK_PATH, TASKS_GAMEPLAY_PATH):
            try:
                _write_temp_file(temp_root, trel, _safe_read_bytes(source_root, trel, allow_logs=False))
            except (OSError, ValueError):
                pass
    elif isinstance(commit_doc, dict) and len(commit_doc.get("authority") or []) > 50:
        # Trim unreferenced mailbox/archive log pins inside the private temp probe so isolated contract probes run in <0.5s
        referenced_logs: set[str] = set()
        for f_rel in (plan_rel, POLICY_PATH, ORIGINS_PATH):
            try:
                _collect_log_refs_recursive(codec.strict_json_loads(_safe_read_bytes(temp_root, f_rel)), referenced_logs)
            except (OSError, ValueError, codec.CodecError):
                pass
        compact_rcpt = copy.deepcopy(commit_doc)
        compact_rcpt["authority"] = [
            pin for pin in (commit_doc.get("authority") or [])
            if isinstance(pin, dict)
            and (
                not str(pin.get("path") or "").startswith("logs/")
                or str(pin.get("path") or "") in referenced_logs
            )
        ]
        rcpt_raw = _encode_json_bytes(compact_rcpt)
        rcpt_dg = codec.raw_digest(rcpt_raw)
        _write_temp_file(temp_root, commit_rel, rcpt_raw)
        cat_compact = codec.strict_json_loads(_safe_read_bytes(temp_root, CATALOG_PATH))
        for sh in cat_compact.get("scope_heads") or []:
            if isinstance(sh, dict) and isinstance(sh.get("receipt_ref"), dict):
                if sh["receipt_ref"].get("entity_id") == operation_id:
                    sh["receipt_ref"]["digest"] = rcpt_dg
        _write_temp_file(temp_root, CATALOG_PATH, _encode_json_bytes(cat_compact))


def _verify_ac4_cross_session_replay_replan_and_drift(
    root: Path,
    operation_id: str,
    read_target_op_id: str,
    plan_id: str,
    plan_doc: dict[str, Any] | None,
    commit_doc: dict[str, Any] | None,
    include_contract_probes: bool,
    diagnostics: list[dict[str, Any]],
    *,
    preverified_live_read: tuple[int, bool] | None = None,
) -> dict[str, Any]:
    start_len = len(diagnostics)
    formal_paths = _formal_paths_for(plan_id, operation_id)

    before_digests = _snapshot_raw_digests(root, formal_paths)
    if preverified_live_read is not None:
        rc1, read_bytes_unchanged = preverified_live_read
    else:
        rc1, _out1, _ = _run_adoption_cli(
            root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
        )
        after_read_digests = _snapshot_raw_digests(root, formal_paths)
        read_bytes_unchanged = before_digests == after_read_digests
    live_read_unchanged = bool(rc1 == 0 and read_bytes_unchanged)
    if not live_read_unchanged:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            read_target_op_id,
            "live cross-session read --context exits 0 with formal file bytes unchanged",
            {"rc": rc1, "unchanged": read_bytes_unchanged},
            formal_paths[-1],
        ))

    recover_inspect_summary: dict[str, Any] = {"present": False}
    op_record = _safe_path(root, adoption_svc.operation_ref(operation_id), allow_logs=True)
    if op_record.is_file() and read_target_op_id == operation_id:
        rc_ri, out_ri, _ = _run_adoption_cli(
            root, ["--stage", "recover-inspect", "--operation-id", operation_id]
        )
        after_ri_digests = _snapshot_raw_digests(root, formal_paths)
        ri_ok = (
            rc_ri == 0
            and isinstance(out_ri, dict)
            and out_ri.get("status") == "inspected"
            and out_ri.get("state") == "complete"
            and out_ri.get("physical_state") == "committed_noop"
            and out_ri.get("next_stage") is None
            and before_digests == after_ri_digests
        )
        recover_inspect_summary = {
            "present": True,
            "ok": ri_ok,
            "state": (out_ri or {}).get("state"),
            "physical_state": (out_ri or {}).get("physical_state"),
            "next_stage": (out_ri or {}).get("next_stage"),
        }
        if not ri_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                operation_id,
                "recover-inspect reports complete/committed_noop without mutating formal files",
                recover_inspect_summary,
                RETAINED_OPS_DIR,
            ))

    probes: dict[str, Any] = {"executed": bool(include_contract_probes)}
    if not include_contract_probes:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "contract_probes",
            "isolated AC-4 replay/replan/tamper probes executed (fail-closed on --skip-contract-probes)",
            "skipped",
            None,
        ))
        return {
            "ok": False,
            "live_read_unchanged": live_read_unchanged,
            "recover_inspect": recover_inspect_summary,
            "probes": probes,
        }

    if not isinstance(plan_doc, dict) or not isinstance(commit_doc, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            operation_id,
            "valid committed plan and receipt for isolated AC-4 probes",
            "missing_plan_or_receipt",
            None,
        ))
        return {
            "ok": False,
            "live_read_unchanged": live_read_unchanged,
            "recover_inspect": recover_inspect_summary,
            "probes": probes,
        }

    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac4_") as tmpdir:
        tmp_root = Path(tmpdir).resolve()
        _seed_isolated_formal_repo(root, tmp_root, plan_id, operation_id, read_target_op_id, commit_doc)

        # Probe 1: Clean-clone logless read --context (rc=0) vs inspect --context (rc=2) & recover-inspect fail-closed
        p1_before = _snapshot_raw_digests(tmp_root, formal_paths)
        p1_read_rc, p1_read_out, _ = _run_adoption_cli(
            tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
        )
        p1_insp_rc, p1_insp_out, _ = _run_adoption_cli(
            tmp_root, ["--stage", "inspect", "--operation-id", read_target_op_id, "--context"]
        )
        p1_rec_rc, p1_rec_out, _ = _run_adoption_cli(
            tmp_root, ["--stage", "recover-inspect", "--operation-id", read_target_op_id]
        )
        p1_after = _snapshot_raw_digests(tmp_root, formal_paths)
        rec_logless_blocked = (
            (p1_rec_rc != 0 or (p1_rec_out or {}).get("state") != "complete")
            and (p1_rec_out or {}).get("formal_adoption") is False
        )
        p1_ok = (
            p1_read_rc == 0
            and isinstance(p1_read_out, dict)
            and p1_read_out.get("formal_adoption") is True
            and p1_insp_rc == 2
            and isinstance(p1_insp_out, dict)
            and p1_insp_out.get("formal_adoption") is False
            and rec_logless_blocked
            and p1_before == p1_after
        )
        probes["clean_clone_logless_read_vs_inspect"] = {
            "ok": p1_ok,
            "read_rc": p1_read_rc,
            "read_formal_adoption": (p1_read_out or {}).get("formal_adoption"),
            "inspect_rc": p1_insp_rc,
            "inspect_formal_adoption": (p1_insp_out or {}).get("formal_adoption"),
            "recover_inspect_logless_rc": p1_rec_rc,
            "recover_inspect_logless_blocked": rec_logless_blocked,
            "bytes_unchanged": p1_before == p1_after,
        }
        if not p1_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "ac4_probe_clean_clone",
                "logless read rc=0 formal_adoption=true and inspect/recover-inspect fail closed with formal_adoption=false",
                probes["clean_clone_logless_read_vs_inspect"],
                None,
            ))

        # Probe 2: Idempotent repeat read no-op preserving IDs, digests, and original proof
        p2_rc, p2_out, _ = _run_adoption_cli(
            tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
        )
        p2_after = _snapshot_raw_digests(tmp_root, formal_paths)
        p2_ok = (
            p2_rc == 0
            and isinstance(p2_out, dict)
            and p2_out.get("catalog_raw_digest") == (p1_read_out or {}).get("catalog_raw_digest")
            and p2_out.get("input_set_digest") == (p1_read_out or {}).get("input_set_digest")
            and p2_out.get("scope_ids") == (p1_read_out or {}).get("scope_ids")
            and p1_before == p2_after
        )
        probes["idempotent_repeat_read_noop"] = {
            "ok": p2_ok,
            "digests_identical": p2_out is not None and p2_out.get("input_set_digest") == (p1_read_out or {}).get("input_set_digest"),
            "bytes_unchanged": p1_before == p2_after,
        }
        if not p2_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "ac4_probe_idempotent_repeat",
                "identical digests and scope_ids on repeat read without mutation",
                probes["idempotent_repeat_read_noop"],
                None,
            ))

        # Probe 3: Explicit replan revision 2 positive & negative lineage validation
        rev2_path = f"docs/planning/b-route/plans/{plan_id}/2.json"
        flow_id = plan_doc["definitions"]["flows"][0]["id"]
        flow_rationale = "Retain combat-reward-return stable Flow identity on explicit revision 2 replan."
        identity_rows = [
            {"kind": "flow", "previous_id": flow_id, "current_id": flow_id, "rationale": flow_rationale},
            *[
                {"kind": "command", "previous_id": c["id"], "current_id": c["id"],
                 "rationale": f"Retain command {c['id']} identity."}
                for c in plan_doc["definitions"]["commands"]
            ],
            *[
                {"kind": "state", "previous_id": s["id"], "current_id": s["id"],
                 "rationale": f"Retain state {s['id']} identity."}
                for s in plan_doc["definitions"]["states"]
            ],
        ]
        rev2_valid = copy.deepcopy(plan_doc)
        rev2_valid["revision"] = 2
        rev2_valid["lineage"] = {
            "previous_plan_ref": {
                "path": plan_rel,
                "schema_version": "newrouge.b-route-plan.v1",
                "entity_id": plan_id,
                "revision": 1,
                "digest": codec.canonical_digest(plan_doc),
                "verification_mode": "canonical",
                "codec_version": codec.CODEC_VERSION,
            },
            "change_summary": "Explicit revision 2 replan preserving combat-reward-return Flow and command/state identities.",
            "identity_alignment": identity_rows,
        }

        def _bump_owner_rev(node: Any) -> None:
            if isinstance(node, dict):
                if node.get("owner_plan_id") == plan_id and node.get("owner_revision") == 1:
                    node["owner_revision"] = 2
                for val in node.values():
                    _bump_owner_rev(val)
            elif isinstance(node, list):
                for item in node:
                    _bump_owner_rev(item)

        _bump_owner_rev(rev2_valid["definitions"])
        rev2_schema_check = records.validate_record(_encode_json_bytes(rev2_valid), path=rev2_path)
        alignment_spec = {
            "flows": [{"candidate_id": EXPECTED_LOGICAL_FLOW_KEY, "mode": "reuse",
                       "stable_id": flow_id, "rationale": flow_rationale}]
        }
        allocs_spec = {"flows": {EXPECTED_LOGICAL_FLOW_KEY: flow_id}}
        rev2_lineage_ok = False
        try:
            adoption_svc.validate_lineage(rev2_valid, alignment_spec, allocs_spec, plan_doc)
            rev2_lineage_ok = True
        except codec.CodecError:
            rev2_lineage_ok = False

        rev2_missing_ref = copy.deepcopy(rev2_valid)
        rev2_missing_ref["lineage"]["previous_plan_ref"] = None
        rev2_missing_ref["lineage"]["identity_alignment"] = []
        neg_a_schema = records.validate_record(_encode_json_bytes(rev2_missing_ref), path=rev2_path)
        neg_a_lineage_blocked = False
        try:
            adoption_svc.validate_lineage(rev2_missing_ref, alignment_spec, allocs_spec, plan_doc)
        except codec.CodecError:
            neg_a_lineage_blocked = True

        rev2_unaligned = copy.deepcopy(rev2_valid)
        rev2_unaligned["lineage"]["identity_alignment"] = [
            row for row in identity_rows if row["kind"] != "flow"
        ]
        neg_b_lineage_blocked = False
        try:
            adoption_svc.validate_lineage(rev2_unaligned, alignment_spec, allocs_spec, plan_doc)
        except codec.CodecError:
            neg_b_lineage_blocked = True

        p3_ok = bool(
            rev2_schema_check.ok
            and rev2_lineage_ok
            and (not neg_a_schema.ok or neg_a_lineage_blocked)
            and neg_b_lineage_blocked
        )
        probes["explicit_replan_lineage"] = {
            "ok": p3_ok,
            "valid_rev2_schema_ok": bool(rev2_schema_check.ok),
            "valid_rev2_lineage_ok": rev2_lineage_ok,
            "missing_previous_ref_blocked": bool(not neg_a_schema.ok or neg_a_lineage_blocked),
            "unaligned_flow_lineage_blocked": neg_b_lineage_blocked,
        }
        if not p3_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac4_probe_replan_lineage",
                "valid rev2 passes and missing/unaligned replan lineage is rejected",
                probes["explicit_replan_lineage"],
                None,
            ))

        # Probe 4: Tampering 1.json, policy.v1.json, and source drift fail closed without altering receipt, budget, or proof
        dummy_budget_rel = "logs/ci/mvg-planning/probe-run/run.json"
        dummy_proof_rel = "logs/ci/mvg-planning/probe-run/accepted-chain/admission-review.json"
        dummy_budget_bytes = _encode_json_bytes({"run_id": "probe-run", "request_budget": 96, "logical_reserved_calls": 61})
        dummy_proof_bytes = _encode_json_bytes({"schema_version": "newrouge.b-route-admission-chain.v1", "input_identity": EXPECTED_INPUT_IDENTITY_3B})
        _write_temp_file(tmp_root, dummy_budget_rel, dummy_budget_bytes)
        _write_temp_file(tmp_root, dummy_proof_rel, dummy_proof_bytes)
        orig_budget_dg = codec.raw_digest(dummy_budget_bytes)
        orig_proof_dg = codec.raw_digest(dummy_proof_bytes)

        orig_plan_bytes = _safe_read_bytes(tmp_root, plan_rel)
        tampered_plan = copy.deepcopy(plan_doc)
        tampered_plan["lineage"]["change_summary"] = "tampered post-edit"
        _write_temp_file(tmp_root, plan_rel, _encode_json_bytes(tampered_plan))
        t_plan_rc, t_plan_out, _ = _run_adoption_cli(
            tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
        )
        _write_temp_file(tmp_root, plan_rel, orig_plan_bytes)

        orig_policy_bytes = _safe_read_bytes(tmp_root, POLICY_PATH)
        tampered_policy = codec.strict_json_loads(orig_policy_bytes)
        cur_route = tampered_policy["switch_boundary"].get("default_route")
        tampered_policy["switch_boundary"]["default_route"] = "B" if cur_route == "A" else "A"
        _write_temp_file(tmp_root, POLICY_PATH, _encode_json_bytes(tampered_policy))
        t_pol_rc, t_pol_out, _ = _run_adoption_cli(
            tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
        )
        _write_temp_file(tmp_root, POLICY_PATH, orig_policy_bytes)

        orig_receipt_bytes = _safe_read_bytes(tmp_root, f"docs/planning/b-route/commits/{operation_id}.json")
        orig_gdd_bytes = _safe_read_bytes(tmp_root, INCREMENTAL_GDD_PATH)
        _write_temp_file(tmp_root, INCREMENTAL_GDD_PATH, orig_gdd_bytes + b"\n<!-- drifted -->\n")
        drift_diags: list[dict[str, Any]] = []
        _verify_ac1_source_accounting_and_audit(tmp_root, plan_doc, commit_doc, plan_id, False, drift_diags)
        drift_blocked = any(d.get("reason_code") == codec.ReasonCode.DIGEST_MISMATCH.value for d in drift_diags)
        receipt_untouched = _safe_read_bytes(tmp_root, f"docs/planning/b-route/commits/{operation_id}.json") == orig_receipt_bytes
        budget_untouched = codec.raw_digest(_safe_read_bytes(tmp_root, dummy_budget_rel, allow_logs=True)) == orig_budget_dg
        proof_untouched = codec.raw_digest(_safe_read_bytes(tmp_root, dummy_proof_rel, allow_logs=True)) == orig_proof_dg

        p4_ok = (
            t_plan_rc == 2
            and (t_plan_out or {}).get("formal_adoption") is False
            and t_pol_rc == 2
            and (t_pol_out or {}).get("formal_adoption") is False
            and drift_blocked
            and receipt_untouched
            and budget_untouched
            and proof_untouched
        )
        probes["tamper_and_source_drift_fail_closed"] = {
            "ok": p4_ok,
            "plan_tamper_rc": t_plan_rc,
            "policy_tamper_rc": t_pol_rc,
            "source_drift_blocked": drift_blocked,
            "original_receipt_untouched": receipt_untouched,
            "original_budget_untouched": budget_untouched,
            "original_proof_untouched": proof_untouched,
        }
        if not p4_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "ac4_probe_tamper_drift",
                "tampering plan/policy or drifting source fails closed while preserving receipt, budget, and proof",
                probes["tamper_and_source_drift_fail_closed"],
                None,
            ))

    return {
        "ok": len(diagnostics) == start_len,
        "live_read_unchanged": live_read_unchanged,
        "recover_inspect": recover_inspect_summary,
        "probes": probes,
    }


# ---------------------------------------------------------------------------
# AC-5: CLI / Planning Page / Knowledge Projection / Observability Parity
# ---------------------------------------------------------------------------

def _run_isolated_observability_probe() -> dict[str, Any]:
    """Verify observability active elapsed, dispatch correlation, reuse breakdown, and unknown billing in temp dir."""
    with tempfile.TemporaryDirectory(prefix="b_route_s52_obs_") as td:
        o_root = Path(td).resolve()
        _write_temp_file(
            o_root,
            "logs/ci/2026-11-26/b-route-source-audit/probe-3a/audit-01/report.json",
            _encode_json_bytes({
                "schema_version": "newrouge.b-route-sources-report.v1",
                "run_id": "probe-3a",
                "scope_id": EXPECTED_LOGICAL_FLOW_KEY,
                "stage": "audit",
                "attempt_id": "audit-01",
                "status": "ok",
                "planning_eligible": True,
                "active_elapsed_seconds": 14.5,
                "runner": "gemini-isolated",
                "reuse_reason": "prior_verified_extraction",
            }),
        )
        _write_temp_file(
            o_root,
            "logs/ci/mvg-planning/probe-3b/run.json",
            _encode_json_bytes({
                "run_id": "probe-3b",
                "scope_id": EXPECTED_LOGICAL_FLOW_KEY,
                "selection_status": "completed",
                "request_budget": 96,
                "logical_reserved_calls": 2,
                "reservations": [
                    {"number": 1, "request_identity": "req-52-001"},
                    {"number": 2, "request_identity": "req-52-002"},
                ],
                "started_at": "2026-11-26T00:00:00+00:00",
                "finished_at": "2026-11-26T00:10:00+00:00",
            }),
        )
        _write_temp_file(
            o_root,
            "logs/ci/mvg-planning/probe-3b/candidates/candidate-1/projection.json",
            _encode_json_bytes({"number": 1, "request_identity": "req-52-001", "candidate_id": "candidate-1"}),
        )
        _write_temp_file(
            o_root,
            "logs/ci/mvg-planning/probe-3b/dispatch-receipts/dispatch-1.json",
            _encode_json_bytes({
                "number": 1,
                "request_identity": "req-52-001",
                "status": "ok",
                "runner": "gemini-isolated",
                "active_elapsed_seconds": 21.0,
            }),
        )
        rep = observability.build_b_route_observability_report(o_root, scope_id=EXPECTED_LOGICAL_FLOW_KEY)
        tc = rep.get("timing_and_cost_summary") or {}
        gov = rep.get("governance_thresholds") or {}
        reuse_counts = (rep.get("reuse_breakdown") or {}).get("counts") or {}
        ok = (
            rep.get("ok") is True
            and float(tc.get("observed_active_elapsed_seconds") or 0.0) >= 35.5
            and tc.get("observed_actual_dispatches") == 1
            and tc.get("reserved_only_not_dispatched") == 1
            and tc.get("coordinator_reservation_plus_worker_plus_dispatch_deduplicated") is True
            and tc.get("billed_cost") == "unknown"
            and tc.get("budget_is_billing", False) is False
            and gov.get("speed_is_gate", False) is False
            and gov.get("cost_is_gate", False) is False
            and isinstance(reuse_counts, dict)
        )
        return {
            "ok": ok,
            "observed_active_elapsed_seconds": tc.get("observed_active_elapsed_seconds"),
            "observed_actual_dispatches": tc.get("observed_actual_dispatches"),
            "reserved_only_not_dispatched": tc.get("reserved_only_not_dispatched"),
            "dispatch_deduplicated": tc.get("coordinator_reservation_plus_worker_plus_dispatch_deduplicated"),
            "reuse_counts": reuse_counts,
            "billed_cost": tc.get("billed_cost"),
            "budget_is_billing": False,
        }


def _verify_ac5_cli_page_observability_parity(
    root: Path,
    operation_id: str,
    read_target_op_id: str,
    plan_id: str,
    read_out: dict[str, Any] | None,
    strict_pre_3c: bool,
    binding_ref_count: int,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    pointers_before = planning_page.snapshot_pointers(root)
    proj = projection.build_b_route_knowledge_projection(
        root, mode="workspace_preview", flow_id=EXPECTED_FLOW_ID, compute_impact=False
    )
    has_3b_handoff = _safe_path(root, RETAINED_3B_HANDOFF, allow_logs=True).is_file()
    page_state = planning_page.inspect_planning_page_state(
        root,
        mode="workspace_preview",
        flow_id=EXPECTED_FLOW_ID,
        run_id=RETAINED_3B_RUN_ID if has_3b_handoff else None,
        operation_id=read_target_op_id,
        _projection=proj,
    )
    op_obs = observability.build_b_route_observability_report(root, operation_id=operation_id)

    retained_3b_obs = None
    retained_3a_obs = None
    if has_3b_handoff:
        retained_3b_obs = observability.build_b_route_observability_report(root, run_id=RETAINED_3B_RUN_ID)
    if _safe_path(root, RETAINED_3A_AUDIT_REPORT, allow_logs=True).is_file():
        retained_3a_obs = observability.build_b_route_observability_report(root, run_id=RETAINED_3A_AUDIT_RUN_ID)

    pointers_after = planning_page.snapshot_pointers(root)
    canonical_pointers_untouched = pointers_before == pointers_after
    if not canonical_pointers_untouched:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.TARGET,
            "knowledge_canonical_pointers",
            pointers_before,
            pointers_after,
            None,
        ))

    # Knowledge Projection parity & logs exclusion boundary
    kb = proj.get("knowledge_boundary") or {}
    logs_excluded = kb.get("logs_excluded_from_global_search") is True
    if not logs_excluded:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "knowledge_boundary",
            "logs_excluded_from_global_search == True",
            kb,
            "knowledge/policies/source-exclusions.v1.json",
        ))

    flow_nodes = [
        n for n in ((proj.get("layers") or {}).get("flows") or [])
        if isinstance(n, dict) and n.get("id") == EXPECTED_FLOW_ID
    ]
    flow_node = flow_nodes[0] if flow_nodes else None
    actual_fstate = (flow_node or {}).get("planning_state")
    if strict_pre_3c or binding_ref_count == 0:
        fstate_ok = actual_fstate == "3b_adopted_awaiting_3c"
    else:
        fstate_ok = actual_fstate in _GOVERNED_DOWNSTREAM_FLOW_STATES

    proj_ok = (
        proj.get("ok") is True
        and proj.get("target_found") is True
        and (proj.get("catalog") or {}).get("status") == "valid"
        and proj.get("runtime_verified") is False
        and (not strict_pre_3c or proj.get("default_b_enabled") is False)
        and logs_excluded
        and flow_node is not None
        and flow_node.get("plan_id") == plan_id
        and fstate_ok
    )
    if not proj_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "knowledge_projection",
            f"ok=True, valid catalog, logs excluded, flow {EXPECTED_FLOW_ID} under {plan_id} in valid governed state",
            {"ok": proj.get("ok"), "status": proj.get("status"), "target_found": proj.get("target_found"),
             "catalog_status": (proj.get("catalog") or {}).get("status"),
             "logs_excluded_from_global_search": logs_excluded,
             "flow_planning_state": actual_fstate,
             "issues_count": len(proj.get("issues") or [])},
            CATALOG_PATH,
        ))

    # Planning Page parity
    gates = page_state.get("stage_gates") or {}
    g3a = gates.get("stage_3a_sources") or {}
    g3b = gates.get("stage_3b_planning") or {}
    g3c = gates.get("stage_3c_tasks") or {}
    has_retained_3a = _safe_path(root, RETAINED_3A_AUDIT_REPORT, allow_logs=True).is_file()
    page_ok = (
        page_state.get("ok") is True
        and page_state.get("recommendation_only") is True
        and page_state.get("ui_contract_only_not_godot_gameplay") is True
        and page_state.get("runtime_verified") is False
        and (not strict_pre_3c or page_state.get("default_b_enabled") is False)
        and g3a.get("allowed") is True
        and g3b.get("requires_tasks") is False
        and g3b.get("requires_chapter5_readiness") is False
        and g3b.get("allow_unready_permitted") is False
        and g3b.get("draft_permitted") is False
        and (not has_retained_3a or g3b.get("allowed") is True)
        and g3c.get("allowed") is True
    )
    if not page_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "planning_page",
            "ok=True, stage_3a/3c allowed, stage_3b requires_tasks=False & no draft/allow_unready, runtime_verified=False",
            {"ok": page_state.get("ok"), "status": page_state.get("status"),
             "g3a": g3a.get("allowed"), "g3b": g3b.get("allowed"), "g3c": g3c.get("allowed")},
            CATALOG_PATH,
        ))

    # Observability parity + isolated synthetic observability probe (covers clean-clone CI without logs/)
    op_timing = op_obs.get("timing_and_cost_summary") or {}
    gov_thresh = op_obs.get("governance_thresholds") or {}
    isolated_obs_probe = _run_isolated_observability_probe()
    obs_ok = (
        op_obs.get("ok") is True
        and op_timing.get("billed_cost") == "unknown"
        and op_obs.get("runtime_verified") is False
        and op_obs.get("default_b_enabled") is False
        and gov_thresh.get("speed_is_gate", False) is False
        and gov_thresh.get("cost_is_gate", False) is False
        and isolated_obs_probe["ok"] is True
    )
    if retained_3b_obs is not None:
        t3b = retained_3b_obs.get("timing_and_cost_summary") or {}
        obs_ok = obs_ok and retained_3b_obs.get("ok") is True and t3b.get("billed_cost") == "unknown"
    if retained_3a_obs is not None:
        t3a = retained_3a_obs.get("timing_and_cost_summary") or {}
        obs_ok = obs_ok and retained_3a_obs.get("ok") is True and t3a.get("billed_cost") == "unknown"

    if not obs_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "observability",
            "ok=True, active elapsed/dispatch correlation/reuse verified, billed_cost='unknown', zero speed/cost gate",
            {"op_ok": op_obs.get("ok"), "billed_cost": op_timing.get("billed_cost"),
             "isolated_probe": isolated_obs_probe},
            None,
        ))

    # Cross-surface identity, resume_ref & follow-up responsibility agreement (CLI vs Page vs Projection)
    cli_ctx = (read_out or {}).get("context") or {}
    cli_plan_ids = [
        ref.get("entity_id") for ref in (cli_ctx.get("plan_refs") or [])
        if isinstance(ref, dict) and type(ref.get("entity_id")) is str
    ]
    page_plan_ids = [
        row.get("entity_id") for row in ((g3c.get("evidence") or {}).get("valid_plans") or [])
        if isinstance(row, dict) and type(row.get("entity_id")) is str
    ]
    cli_resume_ref = cli_ctx.get("resume_ref")
    expected_resume_ref = f"docs/planning/b-route/commits/{read_target_op_id}.json"
    page_scope_receipts = {
        sc.get("receipt") for sc in ((page_state.get("catalog") or {}).get("scopes") or [])
        if isinstance(sc, dict) and plan_id in (sc.get("plan_ids") or [])
    }
    follow_up_aligned = (
        cli_resume_ref == expected_resume_ref
        and expected_resume_ref in page_scope_receipts
        and g3c.get("allowed") is True
        and (flow_node or {}).get("verification_destination") is not None
    )
    surfaces_agree = (
        plan_id in cli_plan_ids
        and plan_id in page_plan_ids
        and flow_node is not None
        and flow_node.get("plan_id") == plan_id
        and cli_ctx.get("operation_id") == read_target_op_id
        and follow_up_aligned
    )
    if not surfaces_agree:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "three_surface_parity",
            {"plan_id": plan_id, "operation_id": read_target_op_id, "resume_ref": expected_resume_ref},
            {"cli_plan_ids": cli_plan_ids, "page_plan_ids": page_plan_ids,
             "proj_flow_plan_id": (flow_node or {}).get("plan_id"),
             "cli_operation_id": cli_ctx.get("operation_id"),
             "cli_resume_ref": cli_resume_ref,
             "page_scope_receipts": sorted(r for r in page_scope_receipts if r)},
            None,
        ))

    locatable_evidence: dict[str, bool] = {}
    for rel in (
        *_formal_paths_for(plan_id, operation_id),
        INCREMENTAL_GDD_PATH,
        REWARD_SOURCE_SET_PATH,
    ):
        locatable_evidence[rel] = _safe_path(root, rel, allow_logs=False).is_file()
    if not all(locatable_evidence.values()):
        diagnostics.append(_diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.REFERENCE,
            "committed_evidence_refs",
            "all committed formal/source evidence refs locatable",
            locatable_evidence,
            None,
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "canonical_pointers_untouched": canonical_pointers_untouched,
        "logs_excluded_from_global_search": logs_excluded,
        "surfaces_agree": surfaces_agree,
        "follow_up_and_resume_ref_aligned": follow_up_aligned,
        "cli": {
            "operation_id": cli_ctx.get("operation_id"),
            "plan_ids": cli_plan_ids,
            "resume_ref": cli_resume_ref,
            "formal_adoption": (read_out or {}).get("formal_adoption"),
            "readiness": (read_out or {}).get("readiness"),
            "runtime_verified": (read_out or {}).get("runtime_verified"),
        },
        "planning_page": {
            "ok": page_state.get("ok"),
            "status": page_state.get("status"),
            "mode": page_state.get("mode"),
            "stage_3a_allowed": g3a.get("allowed"),
            "stage_3b_allowed": g3b.get("allowed"),
            "stage_3b_requires_tasks": g3b.get("requires_tasks"),
            "stage_3c_allowed": g3c.get("allowed"),
            "valid_plan_ids": page_plan_ids,
            "scope_receipts": sorted(r for r in page_scope_receipts if r),
            "ui_contract_only_not_godot_gameplay": page_state.get("ui_contract_only_not_godot_gameplay"),
            "runtime_verified": page_state.get("runtime_verified"),
        },
        "knowledge_projection": {
            "ok": proj.get("ok"),
            "status": proj.get("status"),
            "mode": proj.get("mode"),
            "flow_id": EXPECTED_FLOW_ID,
            "flow_planning_state": actual_fstate,
            "flow_implementation_state": (flow_node or {}).get("implementation_state"),
            "flow_runtime_state": (flow_node or {}).get("runtime_state"),
            "verification_destination": (flow_node or {}).get("verification_destination"),
            "original_locator": (flow_node or {}).get("original_locator"),
            "logs_excluded_from_global_search": logs_excluded,
        },
        "observability": {
            "operation_events": op_obs.get("event_count"),
            "operation_reuse_counts": (op_obs.get("reuse_breakdown") or {}).get("counts"),
            "billed_cost": op_timing.get("billed_cost"),
            "budget_is_billing": False,
            "speed_or_cost_gate_used": False,
            "isolated_stage_probe": isolated_obs_probe,
            "retained_3a_audit": (
                {
                    "run_id": RETAINED_3A_AUDIT_RUN_ID,
                    "events": retained_3a_obs.get("event_count"),
                    "observed_active_elapsed_seconds": (retained_3a_obs.get("timing_and_cost_summary") or {}).get("observed_active_elapsed_seconds"),
                    "observed_actual_dispatches": (retained_3a_obs.get("timing_and_cost_summary") or {}).get("observed_actual_dispatches"),
                    "billed_cost": (retained_3a_obs.get("timing_and_cost_summary") or {}).get("billed_cost"),
                }
                if retained_3a_obs is not None else None
            ),
            "retained_3b_mvg": (
                {
                    "run_id": RETAINED_3B_RUN_ID,
                    "events": retained_3b_obs.get("event_count"),
                    "observed_active_elapsed_seconds": (retained_3b_obs.get("timing_and_cost_summary") or {}).get("observed_active_elapsed_seconds"),
                    "observed_actual_dispatches": (retained_3b_obs.get("timing_and_cost_summary") or {}).get("observed_actual_dispatches"),
                    "billed_cost": (retained_3b_obs.get("timing_and_cost_summary") or {}).get("billed_cost"),
                }
                if retained_3b_obs is not None else None
            ),
        },
        "locatable_committed_evidence": locatable_evidence,
    }


# ---------------------------------------------------------------------------
# AC-6: Stage-3B Required Input Closure & Positive/Negative Gate Matrix
# ---------------------------------------------------------------------------

def _verify_ac6_stage_3b_closure_and_gate_matrix(
    root: Path,
    operation_id: str,
    plan_id: str,
    plan_doc: dict[str, Any] | None,
    commit_doc: dict[str, Any] | None,
    include_contract_probes: bool,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    closure = {
        "input_stage": "3b",
        "target_flow_key": EXPECTED_LOGICAL_FLOW_KEY,
        "adopted_flow_id": EXPECTED_FLOW_ID,
        "input_identity": EXPECTED_INPUT_IDENTITY_3B,
        "source_manifest_digest": EXPECTED_SOURCE_MANIFEST_DIGEST,
        "required_inputs": [
            INCREMENTAL_GDD_PATH,
            REWARD_SOURCE_SET_PATH,
            RETAINED_3A_ACCOUNT_REPORT,
            RETAINED_3A_AUDIT_REPORT,
            RETAINED_3B_CONTRACT,
        ],
        "optional_legacy_context": {
            "role": "optional_reuse_context_only",
            "legacy_task_ids": list(LEGACY_REWARD_TASK_IDS),
            "required_for_3b": False,
        },
        "change_scope_task_required": False,
        "change_scope_readiness_required": False,
        "real_taskmaster_emptied": False,
        "governance_files_deleted": False,
        "contract_samples_substitute_for_real_adoption": False,
    }

    # Verify retained prepared.json, admission-review.json, and commit_doc.authority bind exact same 760b00ef... prepared.json
    prep_doc, prep_dg, _ = _safe_read_json(
        root, RETAINED_3B_PREPARED, diagnostics, allow_logs=True, optional=True
    )
    admit_doc, _, _ = _safe_read_json(
        root, RETAINED_3B_ADMISSION, diagnostics, allow_logs=True, optional=True
    )
    if prep_doc is not None:
        if not isinstance(prep_doc, dict) or prep_doc.get("input_identity") != EXPECTED_INPUT_IDENTITY_3B:
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                RETAINED_3B_PREPARED,
                EXPECTED_INPUT_IDENTITY_3B,
                (prep_doc or {}).get("input_identity") if isinstance(prep_doc, dict) else type(prep_doc).__name__,
                RETAINED_3B_PREPARED,
            ))
        if isinstance(commit_doc, dict):
            auth_prep_dgs = [
                row.get("after_digest")
                for row in (commit_doc.get("authority") or [])
                if isinstance(row, dict) and row.get("path") == RETAINED_3B_PREPARED
            ]
            if auth_prep_dgs != [prep_dg]:
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.REFERENCE,
                    RETAINED_3B_PREPARED,
                    prep_dg,
                    auth_prep_dgs,
                    f"docs/planning/b-route/commits/{operation_id}.json",
                ))
    if isinstance(admit_doc, dict):
        seed_id = (admit_doc.get("seed") or {}).get("input_identity") if isinstance(admit_doc.get("seed"), dict) else None
        if admit_doc.get("analysis_identity_sha256") != EXPECTED_INPUT_IDENTITY_3B or seed_id != EXPECTED_INPUT_IDENTITY_3B:
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                RETAINED_3B_ADMISSION,
                EXPECTED_INPUT_IDENTITY_3B,
                {"analysis_identity_sha256": admit_doc.get("analysis_identity_sha256"), "seed_input_identity": seed_id},
                RETAINED_3B_ADMISSION,
            ))

    controls: dict[str, Any] = {"executed": bool(include_contract_probes)}
    if not include_contract_probes:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "stage_3b_gate_matrix",
            "isolated AC-6 Stage-3B positive/negative gate controls executed (fail-closed on --skip-contract-probes)",
            "skipped",
            None,
        ))
        return {"ok": False, "closure": closure, "controls": controls}

    def _make_sample_3b_repo(base: Path) -> None:
        _write_temp_file(base, INCREMENTAL_GDD_PATH, b"# Reward Adapter Delta\nControlled production command.\n")
        _write_temp_file(base, CUMULATIVE_SOURCE_SET_PATH, _encode_json_bytes({
            "schema_version": "chapter3.source-set.v1",
            "active_sources": [INCREMENTAL_GDD_PATH],
            "active_patterns": [INCREMENTAL_GDD_PATH],
            "retirements": [],
        }))
        _write_temp_file(
            base,
            "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json",
            _encode_json_bytes({
                "schema_version": "newrouge.b-route-source-audit.v1",
                "execution_complete": True,
                "independent_audit": True,
                "planning_eligible": True,
                "formal_adoption": False,
                "semantic_blockers": [],
                "evidence_class": "real_model",
                "input_identity": EXPECTED_INPUT_IDENTITY_3B,
            }),
        )
        _write_temp_file(
            base,
            "logs/ci/sample-contract.json",
            _encode_json_bytes({
                "schema_version": "newrouge.b-route-planning-contract.v1",
                "input_stage": "3b",
                "audit_ref": "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json",
                "scope": {"scope_id": "combat-reward-return", "kind": "flow", "ids": ["combat-reward-return"]},
                "constraints": [{"path": INCREMENTAL_GDD_PATH, "format": "text"}],
                "contexts": [],
                "limits": {"max_bytes": 1048576, "max_input_tokens": 96000, "reserved_tokens": 2000},
            }),
        )

    # Positive Control: missing change Task & missing Chapter 5 readiness with valid sources, 3A audit, and 3B governance -> ALLOWED
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_pos_") as td:
        p_root = Path(td).resolve()
        _make_sample_3b_repo(p_root)
        g3a = planning_page.gate_3a_sources(p_root, mode="workspace_preview")
        g3b = planning_page.gate_3b_planning(p_root, g3a)
        contract_valid = False
        try:
            obs = route_sources.Observations(p_root)
            parsed_c = planning_input.read_contract(obs, "logs/ci/sample-contract.json")
            contract_valid = parsed_c.get("input_stage") == "3b" and parsed_c.get("contexts") == []
        except (codec.CodecError, ValueError, OSError):
            contract_valid = False
        pos_ok = bool(
            g3a.get("allowed") is True
            and g3b.get("allowed") is True
            and g3b.get("requires_tasks") is False
            and g3b.get("requires_chapter5_readiness") is False
            and contract_valid
        )
        controls["positive_missing_change_task_and_readiness"] = {
            "ok": pos_ok,
            "gate_3a_allowed": g3a.get("allowed"),
            "gate_3b_allowed": g3b.get("allowed"),
            "contract_3b_valid": contract_valid,
        }
        if not pos_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac6_positive_control",
                "3B allowed without change Task or Chapter 5 readiness when required 3B inputs are valid",
                controls["positive_missing_change_task_and_readiness"],
                None,
            ))

    # Negative Control 1: missing source file / source-set -> BLOCKED
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg1_") as td:
        n1_root = Path(td).resolve()
        _make_sample_3b_repo(n1_root)
        (n1_root / CUMULATIVE_SOURCE_SET_PATH).unlink()
        g3a_n1 = planning_page.gate_3a_sources(n1_root, mode="workspace_preview")
        g3b_n1 = planning_page.gate_3b_planning(n1_root, g3a_n1)
        (n1_root / INCREMENTAL_GDD_PATH).unlink()
        doc_missing_blocked = False
        try:
            obs = route_sources.Observations(n1_root)
            planning_input.document(obs, {"path": INCREMENTAL_GDD_PATH, "format": "text"}, constraint=True)
        except (codec.CodecError, ValueError, OSError):
            doc_missing_blocked = True
        n1_ok = (g3a_n1.get("allowed") is False and g3b_n1.get("allowed") is False and doc_missing_blocked)
        controls["negative_missing_source_file"] = {
            "ok": n1_ok,
            "gate_3a_allowed": g3a_n1.get("allowed"),
            "gate_3b_allowed": g3b_n1.get("allowed"),
            "missing_constraint_blocked": doc_missing_blocked,
        }
        if not n1_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac6_negative_missing_source",
                "missing source-set and source file blocked",
                controls["negative_missing_source_file"],
                None,
            ))

    # Negative Control 2: missing or planning_eligible=False 3A independent audit -> BLOCKED
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg2_") as td:
        n2_root = Path(td).resolve()
        _make_sample_3b_repo(n2_root)
        audit_rel = "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json"
        _write_temp_file(n2_root, audit_rel, _encode_json_bytes({
            "schema_version": "newrouge.b-route-source-audit.v1",
            "execution_complete": True,
            "independent_audit": True,
            "planning_eligible": False,
            "formal_adoption": False,
            "semantic_blockers": ["unresolved_source_block"],
            "evidence_class": "real_model",
        }))
        g3a_n2 = planning_page.gate_3a_sources(n2_root, mode="workspace_preview")
        g3b_inelig = planning_page.gate_3b_planning(n2_root, g3a_n2)
        (n2_root / audit_rel).unlink()
        g3b_missing = planning_page.gate_3b_planning(n2_root, g3a_n2)
        n2_ok = (g3b_inelig.get("allowed") is False and g3b_missing.get("allowed") is False)
        controls["negative_missing_or_ineligible_3a_audit"] = {
            "ok": n2_ok,
            "ineligible_audit_allowed": g3b_inelig.get("allowed"),
            "missing_audit_allowed": g3b_missing.get("allowed"),
        }
        if not n2_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac6_negative_3a_audit",
                "missing or planning_eligible=False 3A audit blocked",
                controls["negative_missing_or_ineligible_3a_audit"],
                None,
            ))

    # Negative Control 3: draft/allow_unready bypass, bad 3B contract governance, or injected task_id in 3B plan -> BLOCKED
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg3_") as td:
        n3_root = Path(td).resolve()
        _make_sample_3b_repo(n3_root)
        draft_blocked = False
        allow_unready_blocked = False
        try:
            planning_page.validate_request(n3_root, {"action": "3b_mvg", "draft": True})
        except codec.CodecError:
            draft_blocked = True
        try:
            planning_page.validate_request(n3_root, {"action": "3b_mvg", "allow_unready": True})
        except codec.CodecError:
            allow_unready_blocked = True

        _write_temp_file(n3_root, "logs/ci/bad-contract.json", _encode_json_bytes({
            "schema_version": "newrouge.b-route-planning-contract.v1",
            "input_stage": "allow_unready_draft",
            "audit_ref": "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json",
            "scope": {"scope_id": "combat-reward-return", "kind": "flow", "ids": ["combat-reward-return"]},
            "constraints": [{"path": INCREMENTAL_GDD_PATH, "format": "text"}],
            "contexts": [],
            "limits": {"max_bytes": 1048576, "max_input_tokens": 96000, "reserved_tokens": 2000},
        }))
        bad_stage_blocked = False
        try:
            obs = route_sources.Observations(n3_root)
            planning_input.read_contract(obs, "logs/ci/bad-contract.json")
        except (codec.CodecError, ValueError, OSError):
            bad_stage_blocked = True

        injected_task_blocked = False
        if isinstance(plan_doc, dict):
            bad_plan = copy.deepcopy(plan_doc)
            bad_plan["task_id"] = 999
            chk = records.validate_record(
                _encode_json_bytes(bad_plan), path=f"docs/planning/b-route/plans/{plan_id}/1.json"
            )
            injected_task_blocked = not chk.ok

        n3_ok = bool(draft_blocked and allow_unready_blocked and bad_stage_blocked and injected_task_blocked)
        controls["negative_governance_draft_bypass_or_injected_task_id"] = {
            "ok": n3_ok,
            "draft_blocked": draft_blocked,
            "allow_unready_blocked": allow_unready_blocked,
            "bad_input_stage_blocked": bad_stage_blocked,
            "injected_task_id_blocked": injected_task_blocked,
        }
        if not n3_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac6_negative_draft_or_task_id",
                "draft/allow_unready bypass and injected task_id in 3B blocked",
                controls["negative_governance_draft_bypass_or_injected_task_id"],
                None,
            ))

    # Negative Control 4: stolen/cross-input historical proof rejected by REAL Stage-3B gate (_b_route_planning_input / _b_route_source_audit)
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg4_") as td:
        n4_root = Path(td).resolve()
        _make_sample_3b_repo(n4_root)
        # Write incomplete/stolen cross-input audit event in temp workspace and invoke real planning_input.assemble / verify_current_proof
        audit_dir = "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01"
        stolen_rep_raw = _safe_read_bytes(n4_root, f"{audit_dir}/report.json", allow_logs=True)
        _write_temp_file(n4_root, f"{audit_dir}/event.json", _encode_json_bytes({
            "run_id": "sample-audit",
            "scope_id": "other-unrelated-scope",
            "stage": "audit",
            "attempt_id": "audit-01",
            "event_key": ["sample-audit", "other-unrelated-scope", "audit", "audit-01"],
            "artifacts": {"report.json": codec.raw_digest(stolen_rep_raw)},
        }))
        real_assemble_blocked = False
        try:
            obs_n4 = route_sources.Observations(n4_root)
            planning_input.assemble(obs_n4, "logs/ci/sample-contract.json")
        except (codec.CodecError, ValueError, OSError, KeyError):
            real_assemble_blocked = True

        real_audit_verify_blocked = False
        try:
            obs_n4b = route_sources.Observations(n4_root)
            source_audit.verify_current_proof(
                obs_n4b, f"{audit_dir}/report.json", scope_id="combat-reward-return"
            )
        except (codec.CodecError, ValueError, OSError, KeyError):
            real_audit_verify_blocked = True

        frozen_identity_mismatch_blocked = False
        try:
            planning_input.validate_frozen({
                "schema_version": planning_input.PREPARED,
                "input_stage": "3b",
                "input_identity": "sha256:" + ("f" * 64),
                "inputs": {"schema_version": planning_input.PREPARED, "evidence": []},
                "transport": {"batches": []},
            })
        except (codec.CodecError, ValueError, KeyError):
            frozen_identity_mismatch_blocked = True

        n4_ok = bool(real_assemble_blocked and real_audit_verify_blocked and frozen_identity_mismatch_blocked)
        controls["negative_stolen_cross_input_proof"] = {
            "ok": n4_ok,
            "real_planning_input_assemble_blocked": real_assemble_blocked,
            "real_source_audit_verify_blocked": real_audit_verify_blocked,
            "frozen_input_identity_mismatch_blocked": frozen_identity_mismatch_blocked,
        }
        if not n4_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac6_negative_stolen_proof",
                "real Stage-3B planning_input/source_audit gates reject stolen/cross-input historical proofs fail-closed",
                controls["negative_stolen_cross_input_proof"],
                None,
            ))

    # Negative Control 5: emptying real Taskmaster or deleting policy/catalog/origins to fake zero-Task -> BLOCKED
    with tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg5_") as td:
        n5_root = Path(td).resolve()
        if isinstance(commit_doc, dict):
            _seed_isolated_formal_repo(root, n5_root, plan_id, operation_id, operation_id, commit_doc)
        _write_temp_file(n5_root, TASKS_MASTER_PATH, _encode_json_bytes({"master": {"tasks": []}}))
        _write_temp_file(n5_root, TASKS_BACK_PATH, _encode_json_bytes([]))
        _write_temp_file(n5_root, TASKS_GAMEPLAY_PATH, _encode_json_bytes([]))
        for mpath in (MVG_CRITICAL_PATH, MVG_FULL_PATH, MVG_PILOT_PATH):
            _write_temp_file(n5_root, mpath, _safe_read_bytes(root, mpath))
        empty_tm_diags: list[dict[str, Any]] = []
        _verify_ac3_shared_publication_and_identity(
            n5_root, operation_id, plan_id, strict_pre_3c=False, diagnostics=empty_tm_diags
        )
        emptied_taskmaster_blocked = any(
            d.get("entity_id") == TASKS_MASTER_PATH for d in empty_tm_diags
        )
        (n5_root / TASKS_MASTER_PATH).unlink()

        deleted_gov_blocked = True
        for gov_path in (POLICY_PATH, CATALOG_PATH, ORIGINS_PATH):
            orig_b = _safe_read_bytes(n5_root, gov_path)
            (n5_root / gov_path).unlink()
            rc_del, out_del, _ = _run_adoption_cli(
                n5_root, ["--stage", "read", "--operation-id", operation_id, "--context"]
            )
            _write_temp_file(n5_root, gov_path, orig_b)
            if rc_del != 2 or (out_del or {}).get("formal_adoption") is not False:
                deleted_gov_blocked = False
        n5_ok = bool(emptied_taskmaster_blocked and deleted_gov_blocked)
        controls["negative_emptied_taskmaster_or_deleted_governance"] = {
            "ok": n5_ok,
            "emptied_taskmaster_blocked": emptied_taskmaster_blocked,
            "deleted_governance_files_blocked": deleted_gov_blocked,
        }
        if not n5_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "ac6_negative_fake_zero_task",
                "emptied Taskmaster or deleted policy/catalog/origins blocked",
                controls["negative_emptied_taskmaster_or_deleted_governance"],
                None,
            ))

    return {
        "ok": len(diagnostics) == start_len,
        "closure": closure,
        "controls": controls,
    }


# ---------------------------------------------------------------------------
# Public Entrypoints & Exclusive Report Helpers
# ---------------------------------------------------------------------------

def validate_adoption_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return alignment.validate_alignment_report_path(root, report_rel)


def write_adoption_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return alignment.write_alignment_report(root, report_rel, payload)


def verify_reward_no_task_adoption(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    plan_id: str = DEFAULT_PLAN_ID,
    strict_pre_3c: bool = False,
    include_contract_probes: bool = True,
) -> dict[str, Any]:
    """Execute read-only Story 5.2 verification covering AC-1 through AC-6."""
    root_resolved = observability._validate_root(root)
    op_id = validate_id_arg(operation_id, "operation_id")
    pl_id = validate_id_arg(plan_id, "plan_id")

    diagnostics: list[dict[str, Any]] = []

    ac3, plan_doc, commit_doc, read_out = _verify_ac3_shared_publication_and_identity(
        root_resolved, op_id, pl_id, strict_pre_3c, diagnostics
    )
    read_target_op_id = ac3["read_target_operation_id"]
    ac1 = _verify_ac1_source_accounting_and_audit(
        root_resolved, plan_doc, commit_doc, pl_id, strict_pre_3c, diagnostics
    )
    ac2 = _verify_ac2_native_3b_semantic_admission(
        root_resolved, plan_doc, pl_id, diagnostics
    )
    ac4 = _verify_ac4_cross_session_replay_replan_and_drift(
        root_resolved,
        op_id,
        read_target_op_id,
        pl_id,
        plan_doc,
        commit_doc,
        include_contract_probes,
        diagnostics,
        preverified_live_read=(ac3["live_read_rc"], ac3["live_read_bytes_unchanged"]),
    )
    ac5 = _verify_ac5_cli_page_observability_parity(
        root_resolved,
        op_id,
        read_target_op_id,
        pl_id,
        read_out,
        strict_pre_3c,
        ac3["binding_ref_count"],
        diagnostics,
    )
    ac6 = _verify_ac6_stage_3b_closure_and_gate_matrix(
        root_resolved, op_id, pl_id, plan_doc, commit_doc, include_contract_probes, diagnostics
    )

    ok = len(diagnostics) == 0
    invariants_out = {"formal_adoption": bool(ok), **INVARIANTS}
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "operation_id": op_id,
        "plan_id": pl_id,
        "strict_pre_3c": bool(strict_pre_3c),
        "include_contract_probes": bool(include_contract_probes),
        "ac1_source_accounting_and_audit": ac1,
        "ac2_native_3b_semantic_admission": ac2,
        "ac3_shared_publication_and_identity": ac3,
        "ac4_cross_session_replay_replan_and_drift": ac4,
        "ac5_cli_page_observability_parity": ac5,
        "ac6_stage_3b_closure_and_gate_matrix": ac6,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
