"""Read-only Story 5.11 compensation counterexamples, selective invalidation, and honest migration closeout service.

Exercises governed compensation counterexamples in isolated temporary workspaces without
ever mutating live repository authority files, Taskmaster triplets, policy/catalog/origins,
or Knowledge publish pointers:
- AC-1: Policy-switch rollback (`default_route: "B"` -> `"A"`) and plan/binding compensation
  preserve legitimate post-edits, live Task status advances, operation history, and B-origin
  identities; strictly reject stale historical `before` overwrites and prevent downgrading
  bound B tasks back to legacy A (blocking when B governance is insufficient).
- AC-2: Compensation enforces identical journal/receipt/catalog/authority guards as forward
  commits: identical replay is `noop=True`; lock contention (`msvcrt`), mid-commit
  interruption, corrupt receipt/operation bytes, or same `operation_id` with different
  content halt fail-closed while retaining 100% of prior audit logs, candidate budgets,
  epochs, and reopen counters.
- AC-3: Binding/plan compensation triggers selective contract-scoped invalidation on
  Task InputSet, Chapter 5 readiness, Flow/milestone VerificationScope & CompletionVerdict,
  and Knowledge/Planning-page projections while preserving unaffected valid Flows/evidence
  on the same snapshot and rejecting cross-snapshot splicing or single-Flow full-MVG claims.
- AC-4 & AC-5: Honest live migration closeout across Stories 4.9, 4.10, and 5.1-5.10,
  generating deterministic `docs/planning/b-route/migration-closeout.v1.json` while keeping
  `story_5_10_status="blocked"`, `a_write_revoked=False`, `legacy_write_code_cleaned=False`,
  `reward_flow_completed=False`, `cumulative_full_mvg_completed=False`, and
  `epic_5_overall_completed=False` (`epic_5_sprint_status_required="in-progress"`).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Any
from unittest.mock import patch

import _b_route_a_exit_gate as a_exit_gate
import _b_route_a_revocation as a_revocation
import _b_route_adoption as adoption
import _b_route_adoption_projection as adoption_projection
import _b_route_adoption_review as adoption_review
import _b_route_chapter4_binding as ch4_binding
import _b_route_chapter5_readiness as ch5_readiness
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_compensation as compensation
import _b_route_completion_verdict as completion_verdict
import _b_route_consumer_alignment as alignment
import _b_route_default_switch as default_switch
import _b_route_e2e_fault_matrix as e2e_matrix
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_reward_dual_path_evidence as dual_path
import _b_route_stage5_obligations as s5_obligations
import _b_route_task_resolver as task_resolver
import _b_route_verification_scope as verification_scope
import _codex_app_server as codex_transport
import _planning_apply_journal as journal


SCHEMA_VERSION = "newrouge.b-route-migration-closeout.v1"
SUMMARY_SCHEMA_VERSION = "newrouge.b-route-migration-closeout-summary.v1"
STORY_KEY = "5-11-以补偿回退反例收口迁移与完成声明"
STORY_5_10_KEY = "5-10-在条件成熟后实际撤权并清理a写入兼容"

CLOSEOUT_SUMMARY_PATH = "docs/planning/b-route/migration-closeout.v1.json"
DEFAULT_CLOSEOUT_REPORT_PATH = "logs/ci/2026-12-01/story-5-11/migration-closeout-report.json"
OWNING_DOC_PATH = "docs/workflows/b-route-migration-closeout.md"

POLICY_PATH = default_switch.POLICY_PATH
ORIGINS_PATH = default_switch.ORIGINS_PATH
CATALOG_PATH = default_switch.CATALOG_PATH
SWITCH_RECORD_PATH = default_switch.SWITCH_RECORD_PATH
SWITCH_COMMIT_PATH = default_switch.SWITCH_COMMIT_PATH
REWARD_EVIDENCE_PATH = dual_path.EXPECTED_EVIDENCE_PATH
REWARD_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
ADR_0040_PATH = a_exit_gate.ADR_0040_PATH
SPRINT_STATUS_PATH = a_revocation.SPRINT_STATUS_PATH
SNAPSHOT_REL = "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json"
PLAN_1_REL = f"docs/planning/b-route/plans/{dual_path.DEFAULT_PLAN_ID}/1.json"
BINDING_5_REL = f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}/5.json"
BINDING_6_REL = f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}/6.json"
M1_CRITICAL_REL = "docs/testing/mvg/m1-critical.json"
M1_FULL_REL = "docs/testing/mvg/m1-full.json"

EXPECTED_B_TASK_IDS: tuple[int, ...] = (134, 135)
PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = a_exit_gate.PROTECTED_KNOWLEDGE_POINTERS

COPYTREE_IGNORE = shutil.ignore_patterns(
    ".godot",
    ".mono",
    "TestResults",
    ".vs",
    "logs",
    ".git",
    "bin",
    "obj",
    "__pycache__",
)

CLOSEOUT_RESERVED_PREFIXES: tuple[str, ...] = (
    "logs/b-route/",
    "logs/ci/b-route-protection/",
    "logs/ci/capability-planning/",
)

STATIC_INVARIANTS: dict[str, bool] = {
    "read_only_live_verification": True,
    "live_authority_mutated": False,
    "publish_pointer_mutated": False,
    "workflow_md_mutated": False,
    "formal_schemas_untouched": True,
    "a_write_compatibility_retired": False,
    "speedup_or_cost_gate_enforced": False,
    "second_state_machine_created": False,
    "whole_game_accepted": False,
    "epic_5_overall_completed": False,
}

FLAGS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _fail(
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    raise codec.CodecError(codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ))


def _read_bytes(root: Path, relative: str, *, optional: bool = False) -> bytes | None:
    path = journal._operation_path(root, relative)
    if optional and not os.path.lexists(path):
        return None
    return codec.read_reference_bytes(root, relative)


def _read_json(root: Path, relative: str, *, optional: bool = False) -> tuple[bytes | None, Any]:
    raw = _read_bytes(root, relative, optional=optional)
    if raw is None:
        return None, None
    return raw, codec.strict_json_loads(raw)


def _protected_live_snapshot(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (
        POLICY_PATH,
        ORIGINS_PATH,
        CATALOG_PATH,
        SWITCH_RECORD_PATH,
        REWARD_EVIDENCE_PATH,
        CLOSEOUT_SUMMARY_PATH,
        SPRINT_STATUS_PATH,
        "workflow.md",
        *a_exit_gate.TRIPLET.values(),
        *PROTECTED_KNOWLEDGE_POINTERS,
    ):
        raw = _read_bytes(root, rel, optional=True)
        snap[rel] = codec.raw_digest(raw) if raw is not None else None
    return snap


def _is_closeout_reserved_report_path(cleaned: str) -> bool:
    folded = cleaned.replace("\\", "/").casefold()
    if a_exit_gate._is_gate_reserved_report_path(cleaned):
        return True
    for pref in CLOSEOUT_RESERVED_PREFIXES:
        p = pref.rstrip("/").casefold()
        if folded == p or folded.startswith(p + "/"):
            return True
    if folded.startswith("logs/ci/b-route-source") or "/b-route-source" in folded:
        return True
    parts = folded.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci":
        sub = parts[3]
        if sub == "b-route-protection" or sub.startswith("b-route-source"):
            return True
    return False


def validate_closeout_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    target, cleaned, root_path = observability.validate_reserved_log_write_path(
        root, report_rel, suffix=".json", field="report",
    )
    if _is_closeout_reserved_report_path(cleaned):
        _fail(
            codec.ReasonCode.UNSAFE_PATH,
            "path outside reserved operational and producer log directories",
            cleaned,
            entity_id="report",
            resume_ref=cleaned,
            stage=codec.Stage.PATH,
        )
    if os.path.lexists(target):
        _fail(
            codec.ReasonCode.CONFLICT,
            "non-existing report path (no overwrite)",
            cleaned,
            entity_id="report",
            resume_ref=cleaned,
            stage=codec.Stage.TARGET,
        )
    return target, cleaned, root_path


def write_closeout_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    target, cleaned, root_path = validate_closeout_report_path(root, report_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        observability._check_ancestors_no_reparse(root_path, target)
        inventory.no_reparse(target)
    except ValueError as exc:
        _fail(
            codec.ReasonCode.UNSAFE_PATH,
            "report parent and target without symlink or reparse point",
            str(exc)[:200],
            entity_id="report",
            resume_ref=cleaned,
            stage=codec.Stage.PATH,
        )
    out = deepcopy(payload)
    out["report_path"] = cleaned
    data = (json.dumps(out, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    try:
        with open(target, "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.CONFLICT,
            codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        )) from exc
    except OSError as exc:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.READ_ERROR,
            codec.Stage.TARGET,
            "report",
            "writable non-reserved report path",
            str(exc)[:200],
            cleaned,
        )) from exc
    return target


def _copy_entry(src_root: Path, dst_root: Path, rel: str) -> None:
    src = src_root / rel
    if not os.path.lexists(src):
        return
    dst = dst_root / rel
    if src.is_dir():
        shutil.copytree(src, dst, ignore=COPYTREE_IGNORE, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def _materialize_isolated_closeout_workspace(src_root: Path, dst_root: Path) -> None:
    """Copy minimal governance + non-log OwnedRef targets + triplet + single snapshot.json (zero raw/*.bin)."""
    for rel in (
        "AGENTS.md",
        "geminiuse.md",
        "workflow.md",
        "NewRouge.csproj",
        "docs/planning/b-route",
        "docs/adr",
        "docs/architecture",
        "docs/workflows",
        "docs/testing/mvg",
        "docs/gdd",
        "docs/prd",
        "docs/technical-debt.md",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
        "Game.Core",
        "Game.Core.Tests",
        "Game.Godot/Scenes",
        "Game.Godot/Scripts",
        "Game.Godot/Translations",
        "Tests.Godot/tests",
        "scripts/sc",
        "scripts/ci",
        "_bmad-output/gdd.md",
        "_bmad-output/planning-artifacts",
        "_bmad-output/implementation-artifacts/b-route/sprint-status.yaml",
        "knowledge/policies",
        "knowledge/indexes",
    ):
        _copy_entry(src_root, dst_root, rel)

    src_py = src_root / "scripts/python"
    if src_py.is_dir():
        dst_py = dst_root / "scripts/python"
        dst_py.mkdir(parents=True, exist_ok=True)
        for py_item in src_py.iterdir():
            if py_item.is_file() and py_item.suffix == ".py":
                shutil.copyfile(py_item, dst_py / py_item.name)

    b_route_dir = src_root / "docs/planning/b-route"
    if b_route_dir.is_dir():
        for json_file in sorted(b_route_dir.rglob("*.json")):
            if "schemas" in json_file.parts:
                continue
            try:
                doc = codec.strict_json_loads(json_file.read_bytes())
            except codec.CodecError:
                continue
            for node in records._walk(doc):
                for key in ("path", "ref"):
                    val = node.get(key)
                    if type(val) is str and val:
                        ref_path = val.partition("#")[0]
                        if (
                            ref_path
                            and not ref_path.startswith(("http://", "https://", "logs/"))
                            and "/" in ref_path
                        ):
                            _copy_entry(src_root, dst_root, ref_path)

    # Copy ONLY small JSON log artifacts (NEVER reward-52-prot/raw/*.bin!).
    for opt_log in (
        SNAPSHOT_REL,
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare",
        "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json",
        "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json",
        "logs/ci/mvg-planning/reward-52-mvg-r9/run.json",
    ):
        _copy_entry(src_root, dst_root, opt_log)

    if not (src_root / SNAPSHOT_REL).is_file():
        _compact_clean_clone_commits_in_isolated_ws(dst_root)


def _collect_plan_block_ids(node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "source_block_ids" and isinstance(v, list):
                out.update(s for s in v if type(s) is str)
            else:
                _collect_plan_block_ids(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_plan_block_ids(item, out)


def _refresh_log_owned_refs(node: Any, dst_root: Path) -> None:
    if isinstance(node, dict):
        if set(node) == {"owner", "ref", "files"} and isinstance(node["files"], list):
            for fitem in node["files"]:
                if isinstance(fitem, dict) and type(fitem.get("path")) is str:
                    norm = fitem["path"].replace("\\", "/").strip("/")
                    if norm.startswith("logs/") and (dst_root / norm).is_file():
                        fitem["raw_digest"] = codec.raw_digest((dst_root / norm).read_bytes())
        else:
            for v in node.values():
                _refresh_log_owned_refs(v, dst_root)
    elif isinstance(node, list):
        for item in node:
            _refresh_log_owned_refs(item, dst_root)


def _compact_clean_clone_commits_in_isolated_ws(dst_root: Path) -> None:
    """Seed minimal synthetic logs/ and reseal isolated dst_root bundle when src_root has no logs/."""
    plan_fp = dst_root / PLAN_1_REL
    if not plan_fp.is_file():
        return
    plan_doc = codec.strict_json_loads(plan_fp.read_bytes())
    block_ids: set[str] = set()
    _collect_plan_block_ids(plan_doc, block_ids)
    src_rev = plan_doc["source_identity"]["source_revision"]
    src_dg = plan_doc["source_identity"]["source_manifest_digest"]
    gdd_rel = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
    seeds = {
        SNAPSHOT_REL: {
            "schema_version": "newrouge.b-route-protection-snapshot.v1",
            "tasks": [],
            "frozen_a": {"candidates": []},
        },
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare/source-manifest.json": {
            "schema_version": "chapter3.source-manifest.v1",
            "source_revision": src_rev,
            "manifest_sha256": src_dg,
            "sources": [{"path": gdd_rel, "source_type": "markdown"}],
        },
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare/source-blocks.json": {
            "schema_version": "newrouge.source-blocks.v1",
            "source_revision": src_rev,
            "source_manifest_sha256": src_dg,
            "blocks": [{"block_id": bid, "source_path": gdd_rel} for bid in sorted(block_ids)],
        },
        "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json": {
            "schema_version": "newrouge.b-route-admission-chain.v1",
            "verdict": "approved",
            "final_machine_status": "admitted",
            "findings": [],
        },
        "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json": {
            "schema_version": "synthetic.handoff.v1",
            "proposal": {"content": {"source_identity": plan_doc["source_identity"], "requirements": plan_doc["requirements"]}},
        },
    }
    for rel, doc in seeds.items():
        p = dst_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(projection.serialized(doc))

    _refresh_log_owned_refs(plan_doc, dst_root)
    p1_raw = projection.serialized(plan_doc)
    plan_fp.write_bytes(p1_raw)
    p1_ref = projection.reference(PLAN_1_REL, p1_raw)
    raw_map: dict[str, str] = {rel: codec.raw_digest((dst_root / rel).read_bytes()) for rel in seeds}
    raw_map[PLAN_1_REL] = codec.raw_digest(p1_raw)

    b_refs: dict[str, dict[str, Any]] = {}
    bind_dir = dst_root / f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}"
    if bind_dir.is_dir():
        for bf in sorted(bind_dir.glob("*.json")):
            brel = f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}/{bf.name}"
            bdoc = codec.strict_json_loads(bf.read_bytes())
            bdoc["plan_ref"] = deepcopy(p1_ref)
            _refresh_log_owned_refs(bdoc, dst_root)
            braw = projection.serialized(bdoc)
            bf.write_bytes(braw)
            b_refs[brel] = projection.reference(brel, braw)
            raw_map[brel] = codec.raw_digest(braw)

    pol_doc = codec.strict_json_loads((dst_root / POLICY_PATH).read_bytes())
    _refresh_log_owned_refs(pol_doc, dst_root)
    pol_raw = projection.serialized(pol_doc)
    (dst_root / POLICY_PATH).write_bytes(pol_raw)
    pol_ref = projection.reference(POLICY_PATH, pol_raw)
    raw_map[POLICY_PATH] = codec.raw_digest(pol_raw)

    orig_doc = codec.strict_json_loads((dst_root / ORIGINS_PATH).read_bytes())
    _refresh_log_owned_refs(orig_doc, dst_root)
    for trow in orig_doc.get("tasks") or []:
        trow["plan_refs"] = [deepcopy(p1_ref)]
        if BINDING_5_REL in b_refs:
            trow["binding_refs"] = [deepcopy(b_refs[BINDING_5_REL])]
    orig_raw = projection.serialized(orig_doc)
    (dst_root / ORIGINS_PATH).write_bytes(orig_raw)
    orig_ref = projection.reference(ORIGINS_PATH, orig_raw)
    raw_map[ORIGINS_PATH] = codec.raw_digest(orig_raw)

    commits_dir = dst_root / "docs/planning/b-route/commits"
    commit_docs: dict[str, dict[str, Any]] = {}
    for cp in sorted(commits_dir.glob("*.json")):
        crel = f"docs/planning/b-route/commits/{cp.name}"
        cdoc = codec.strict_json_loads(cp.read_bytes())
        if isinstance(cdoc, dict) and cdoc.get("schema_version") == "newrouge.b-route-commit.v1":
            commit_docs[crel] = cdoc
            raw_map[crel] = codec.raw_digest(cp.read_bytes())

    for _ in range(len(commit_docs) + 1):
        for crel, cdoc in commit_docs.items():
            cdoc["plan_refs"] = [deepcopy(p1_ref) if r.get("path") == PLAN_1_REL else r for r in cdoc.get("plan_refs", [])]
            cdoc["binding_refs"] = [deepcopy(b_refs[r["path"]]) if r.get("path") in b_refs else r for r in cdoc.get("binding_refs", [])]
            for rd in cdoc.get("resolved_definitions") or []:
                if isinstance(rd.get("plan_ref"), dict) and rd["plan_ref"].get("path") == PLAN_1_REL:
                    rd["plan_ref"] = deepcopy(p1_ref)
            for tgt in cdoc.get("targets") or []:
                tp = tgt.get("path")
                if tp in raw_map and tgt.get("verification_mode") == "immutable_bytes":
                    tgt["after_digest"] = raw_map[tp]
                    tgt["projection_digest"] = raw_map[tp]
            kept_auth = []
            for pin in cdoc.get("authority") or []:
                pnorm = pin["path"].replace("\\", "/").strip("/")
                if pnorm.startswith("logs/") and not (dst_root / pnorm).is_file():
                    continue
                pc = dict(pin)
                if pnorm in raw_map:
                    if pc.get("before_digest") is not None:
                        pc["before_digest"] = raw_map[pnorm]
                    if pc.get("after_digest") is not None:
                        pc["after_digest"] = raw_map[pnorm]
                kept_auth.append(pc)
            cdoc["authority"] = kept_auth
            raw_map[crel] = codec.raw_digest(projection.serialized(cdoc))

    for crel, cdoc in commit_docs.items():
        (dst_root / crel).write_bytes(projection.serialized(cdoc))

    cat_path = dst_root / CATALOG_PATH
    cat_doc = codec.strict_json_loads(cat_path.read_bytes())
    cat_doc["policy_ref"] = deepcopy(pol_ref)
    cat_doc["origins_ref"] = deepcopy(orig_ref)
    for sh in cat_doc.get("scope_heads") or []:
        sh["plan_refs"] = [deepcopy(p1_ref) if r.get("path") == PLAN_1_REL else r for r in sh.get("plan_refs", [])]
        sh["binding_refs"] = [deepcopy(b_refs[r["path"]]) if r.get("path") in b_refs else r for r in sh.get("binding_refs", [])]
        rref = sh.get("receipt_ref")
        if isinstance(rref, dict) and rref.get("path") in raw_map:
            rref["digest"] = raw_map[rref["path"]]
    for do in cat_doc.get("definition_owners") or []:
        if isinstance(do.get("plan_ref"), dict) and do["plan_ref"].get("path") == PLAN_1_REL:
            do["plan_ref"] = deepcopy(p1_ref)
    for ti in cat_doc.get("task_index") or []:
        ti["plan_refs"] = [deepcopy(p1_ref) if r.get("path") == PLAN_1_REL else r for r in ti.get("plan_refs", [])]
        ti["binding_refs"] = [deepcopy(b_refs[r["path"]]) if r.get("path") in b_refs else r for r in ti.get("binding_refs", [])]
    cat_path.write_bytes(projection.serialized(cat_doc))


def _restore_mutable_dirs(template_root: Path, work_root: Path) -> None:
    """Fast per-probe restoration of mutable directories (seeds work_root from template_root on first use)."""
    if not (work_root / "AGENTS.md").is_file():
        shutil.copytree(template_root, work_root, dirs_exist_ok=True)
        return
    (work_root / "docs/workflows/story-5-11-post-edit-marker.md").unlink(missing_ok=True)
    for rel in (
        "docs/planning/b-route",
        ".taskmaster/tasks",
        "logs",
        "_bmad-output/implementation-artifacts/b-route",
    ):
        dst = work_root / rel
        if dst.exists():
            shutil.rmtree(dst)
        src = template_root / rel
        if src.exists():
            shutil.copytree(src, dst)


def _switch_compensates_relation(iso: Path, prior_op_id: str) -> dict[str, Any]:
    """Derive exact compensates relation from journal envelope or committed formal receipt."""
    op_rel = journal._operation_ref(prior_op_id)
    if (iso / op_rel).is_file():
        prior_op = journal.read_operation(iso, operation_id=prior_op_id)
        return default_switch._relation_for(prior_op)
    commit_rel = f"docs/planning/b-route/commits/{prior_op_id}.json"
    commit_raw, commit_doc = _read_json(iso, commit_rel)
    assert commit_raw is not None and isinstance(commit_doc, dict)
    return {
        "operation_id": prior_op_id,
        "frozen_digest": commit_doc["operation_digest"],
        "request_raw_digest": codec.raw_digest(commit_raw),
        "effects_digest": codec.canonical_digest(commit_doc["targets"]),
    }


def _publish_binding_compensation_rev6(
    iso: Path,
    *,
    operation_id: str,
    rationale_note: str,
    target_stage: str = "5",
) -> dict[str, Any]:
    """Publish a governed Stage-5 or Stage-4 binding revision (5.json -> 6.json) via journal + commit.execute."""
    _, plan_doc = _read_json(iso, PLAN_1_REL)
    b5_raw, b5_doc = _read_json(iso, BINDING_5_REL)
    assert isinstance(plan_doc, dict) and b5_raw is not None and isinstance(b5_doc, dict)
    b5_dg = codec.raw_digest(b5_raw)
    req_rel = f"logs/ci/2026-12-01/story-5-11-probe/{operation_id}.request.json"
    req_path = iso / req_rel
    req_path.parent.mkdir(parents=True, exist_ok=True)

    if target_stage == "5":
        obl_specs: list[dict[str, Any]] = []
        for idx, obl in enumerate(b5_doc.get("obligations") or []):
            plain_resp, meta = s5_obligations._parse_stage5_obl_meta(obl["responsibility"])
            resp = f"{plain_resp} [{rationale_note}]" if idx == 0 else plain_resp
            eff_flows = sorted(set(obl["flow_ids"]) | set(meta.get("manifest_flow_ids") or []))
            spec: dict[str, Any] = {
                "id": obl["id"],
                "task_ids": list(meta.get("task_ids") or []),
                "requirement_ids": list(obl["requirement_ids"]),
                "flow_ids": eff_flows,
                "test_ids": list(obl["test_ids"]),
                "category": str(meta.get("category") or "current_new"),
                "responsibility": resp,
                "verification_refs": deepcopy(obl["verification_refs"]),
            }
            if meta.get("exemption_basis") is not None:
                spec["exemption_basis"] = meta["exemption_basis"]
            if meta.get("exemption_rationale") is not None:
                spec["exemption_rationale"] = meta["exemption_rationale"]
            obl_specs.append(spec)
        s5_req = {
            "schema_version": s5_obligations.REQUEST_SCHEMA,
            "producer": s5_obligations.PRODUCER,
            "operation_id": operation_id,
            "plan_id": dual_path.DEFAULT_PLAN_ID,
            "scope_id": "combat-reward-return",
            "manifest_refs": deepcopy(b5_doc.get("manifest_refs", [])),
            "other_verification_refs": deepcopy(b5_doc.get("other_verification_refs", [])),
            "obligations": obl_specs,
        }
        req_path.write_bytes(projection.serialized(s5_req))
        s5_obligations.prepare(iso, operation_id=operation_id, request_ref=req_rel)
        s5_obligations.reserve(iso, operation_id=operation_id)
    elif target_stage == "4":
        s4_sem = ch4_binding.extract_stage4_semantics(plan_doc, b5_doc)
        ui = s4_sem["ui_slice"]
        ch4_obls: list[dict[str, Any]] = []
        for obl in b5_doc.get("obligations") or []:
            plain_resp, meta = s5_obligations._parse_stage5_obl_meta(obl["responsibility"])
            ch4_obls.append({
                "id": obl["id"],
                "requirement_ids": list(obl["requirement_ids"]),
                "flow_ids": list(obl["flow_ids"]),
                "test_ids": list(obl["test_ids"]),
                "responsibility": plain_resp,
                "task_ids": list(meta.get("task_ids") or [134, 135]),
                "verification_refs": deepcopy(obl["verification_refs"]),
            })
        ch4_req = {
            "schema_version": ch4_binding.REQUEST_SCHEMA,
            "producer": ch4_binding.PRODUCER,
            "operation_id": operation_id,
            "plan_id": dual_path.DEFAULT_PLAN_ID,
            "scope_id": "combat-reward-return",
            "reason": rationale_note,
            "commands": [{k: v for k, v in c.items() if k != "kind"} for c in s4_sem["commands"]],
            "read_only_states": [{k: v for k, v in s.items() if k != "kind"} for s in s4_sem["read_only_states"]],
            "adapters": [
                {
                    "id": a["id"],
                    "dependencies": list(a["dependencies"]),
                    "lifecycle": a["lifecycle_spec"],
                    "arbitrates_domain_rules": False,
                    "direct_state_mutation": False,
                    "responsible_task_ids": list(a["responsible_task_ids"]),
                    "availability": a["availability"],
                    "expected_type": a["expected_type"],
                    "target_ref": deepcopy(a["target_ref"]),
                    "later_checks": list(a["later_checks"]),
                    "handoff": a["handoff"] or f"adapter:{a['id']}",
                }
                for a in s4_sem["adapters"]
            ],
            "bindings": [
                {
                    "id": b["id"],
                    "control_to_target": deepcopy(b["control_to_target"]),
                    "responsible_task_ids": list(b["responsible_task_ids"]),
                    "availability": b["availability"],
                    "expected_type": b["expected_type"],
                    "target_ref": deepcopy(b["target_ref"]),
                    "later_checks": list(b["later_checks"]),
                    "handoff": b["handoff"] or f"binding:{b['id']}",
                }
                for b in s4_sem["bindings"]
            ],
            "scenes_and_resources": [
                {
                    "id": sr["id"],
                    "kind": sr["kind"],
                    "scene_entry": list(sr["scene_entry"]),
                    "scene_return": list(sr["scene_return"]),
                    "responsible_task_ids": list(sr["responsible_task_ids"]),
                    "availability": sr["availability"],
                    "expected_type": sr["expected_type"],
                    "target_ref": deepcopy(sr["target_ref"]),
                    "later_checks": list(sr["later_checks"]),
                    "handoff": sr["handoff"] or f"{sr['kind']}:{sr['id']}",
                }
                for sr in s4_sem["scenes_and_resources"]
            ],
            "obligations": ch4_obls,
            "other_verification_refs": deepcopy(b5_doc.get("other_verification_refs", [])),
            "ui_slice": {
                "applicable": bool(ui["applicable"]),
                "rationale": f"{ui['rationale']} [{rationale_note}]",
                "inputs": list(ui["inputs"]),
                "methods": list(ui["methods"]),
                "wiring": list(ui["wiring"]),
                "human_zones": list(ui["human_zones"]),
                "modified_zones": [],
                "direct_state_writes": [],
            },
        }
        req_path.write_bytes(projection.serialized(ch4_req))
        ch4_binding.prepare(iso, operation_id=operation_id, request_ref=req_rel)
        ch4_binding.reserve(iso, operation_id=operation_id)
    else:
        _fail(codec.ReasonCode.INVALID_ARGUMENT, "target_stage in ('4', '5')", target_stage, entity_id=operation_id)

    commit.execute(iso, operation_id=operation_id, stage="apply")
    commit.execute(iso, operation_id=operation_id, stage="verify")
    pub = commit.execute(iso, operation_id=operation_id, stage="publish")
    graph = journal.operation_state_graph(iso)
    assert pub.get("published") is True
    assert all(
        op["operation_id"] in graph["terminals"] or op["operation_id"] in graph["resolved_by"]
        for op in graph["operations"]
    )
    records.published_bundle(iso, task_join=commit._task_join(iso))
    b6_raw = _read_bytes(iso, BINDING_6_REL)
    cat_after_raw, cat_after = _read_json(iso, CATALOG_PATH)
    assert b6_raw is not None and cat_after_raw is not None and isinstance(cat_after, dict)
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    return {
        "operation_id": operation_id,
        "commit_path": commit_rel,
        "binding_path": BINDING_6_REL,
        "binding_digest": codec.raw_digest(b6_raw),
        "before_binding_digest": b5_dg,
        "catalog_revision": cat_after["revision"],
        "catalog_digest": codec.raw_digest(cat_after_raw),
        "updated_scopes": list(pub.get("scope_ids") or []),
    }


def _complete_synthetic_review_protocol(root: Path, operation_id: str, *, thread_id: str) -> None:
    """Write offline synthetic review protocol proof (never invokes any model or external process)."""
    root = root.resolve()
    subject = adoption_review.read_subject(root, operation_id)
    home = root / adoption_review.location(operation_id)
    workspace = home / "w"
    packet = adoption_review.model_packet(root, subject) if subject.get("producer") == "compensation" else None
    checks = [
        {"id": key, "verdict": "approved", "rationale": "Synthetic protocol fixture only: " + key}
        for key in adoption_review.obligations(subject)
    ]
    bindings = adoption_review.verdict_bindings(subject, root=root, packet=packet)
    schema = adoption_review.verdict_schema(subject, root=root, packet=packet)
    prompt = adoption_review.request_payload(subject, root=root, packet=packet)
    verdict_doc = {**bindings, "verdict": "approved", "findings": [], "checks": checks}
    output = json.dumps(verdict_doc, separators=(",", ":"))
    cfg = codex_transport.thread_config()
    cfg["model_reasoning_effort"] = "high"
    start = {
        "cwd": str(workspace), "ephemeral": True, "sandbox": "read-only", "approvalPolicy": "untrusted",
        "dynamicTools": [], "environments": [], "allowProviderModelFallback": False, "config": cfg,
    }
    turn = {"threadId": thread_id, "input": [{"type": "text", "text": prompt}], "outputSchema": schema}
    item = {"type": "agentMessage", "id": "answer", "text": output, "phase": "final_answer"}
    msgs = [
        ("client", {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "fixture", "version": "1.0"}}}),
        ("server", {"id": 1, "result": {"userAgent": "fixture"}}),
        ("client", {"method": "initialized"}),
        ("client", {"id": 0, "method": "mcpServerStatus/list", "params": {}}),
        ("server", {"id": 0, "result": {"data": [], "nextCursor": None}}),
        ("client", {"id": 2, "method": "thread/start", "params": start}),
        ("server", {"id": 2, "result": {"cwd": str(workspace), "model": "fixture-model", "modelProvider": "openai",
            "reasoningEffort": "high", "sandbox": {"type": "readOnly"},
            "thread": {"id": thread_id, "ephemeral": True, "turns": [], "cwd": str(workspace),
                       "model": "fixture-model", "modelProvider": "openai"}}}),
        ("client", {"id": 3, "method": "mcpServerStatus/list", "params": {"threadId": thread_id}}),
        ("server", {"id": 3, "result": {"data": [], "nextCursor": None}}),
        ("client", {"id": 4, "method": "turn/start", "params": turn}),
        ("server", {"id": 4, "result": {"turn": {"id": "fresh-turn", "status": "inProgress", "items": []}}}),
        ("server", {"method": "turn/started", "params": {"threadId": thread_id, "turn": {"id": "fresh-turn", "status": "inProgress"}}}),
        ("server", {"method": "item/completed", "params": {"threadId": thread_id, "turnId": "fresh-turn", "item": item}}),
        ("server", {"method": "turn/completed", "params": {"threadId": thread_id, "turn": {"id": "fresh-turn", "status": "completed", "items": [item], "error": None}}}),
    ]
    src_cat = json.dumps({"models": [{"slug": "fixture-model"}]}).encode("utf-8")
    cat_file = workspace / "fixture-catalog.json"
    launch = {"direction": "host", "message": {"event": "launch", "executable": "fixture",
        "command": codex_transport.command("fixture", cat_file), "catalog_path": str(cat_file),
        "source_catalog_base64": base64.b64encode(src_cat).decode("ascii"),
        "source_catalog_sha256": codex_transport.digest(src_cat),
        "restricted_catalog_sha256": codex_transport.digest(codex_transport.restricted_catalog(src_cat))}}
    raw_lines = ("\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                           for r in [launch, *[{"direction": d, "message": m} for d, m in msgs]]) + "\n").encode("utf-8")
    output_text, proof = codex_transport.replay(raw_lines)
    receipt = {
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": proof["model"], "model_provider": proof["model_provider"],
        "model_identity": "openai/" + proof["model"], "model_identity_source": codex_transport.SOURCE,
        "model_identity_scope": "runtime_configuration", "evidence_policy": codex_transport.POLICY,
        "runtime_identity_verified": True, "model_identity_verified": False, "provider_identity_verified": False,
        "provider_reported_model": None, "provider_dispatch_count": "unknown", "model_identity_evidence": [proof],
        "model_tools": [], "request_count_observable": True, "model_request_count": 1, "runner_invocations": 1,
        "workspace": workspace.as_posix(), "output_chars": len(output_text),
    }
    stdout = json.dumps(receipt) + "\n"
    execution = {
        "command": adoption_review.runner_command(root, operation_id), "status": "completed", "returncode": 0,
        "runner_dispatch_count": 1, "active_elapsed_seconds": 1.0, "stdout": stdout,
        "stdout_base64": base64.b64encode(stdout.encode("utf-8")).decode("ascii"),
    }
    (home / "synthetic-fixture-origin.txt").write_text("Offline constructed bytes; no provider/OS execution.\n", encoding="utf-8")
    (home / "execution.json").write_bytes(adoption_review.raw(execution))
    (workspace / "output.json").write_bytes(output_text.encode("utf-8"))


def _verify_real_compensation_producer() -> dict[str, Any]:
    """Exercise real _b_route_compensation.build + adoption review/prepare/reserve + commit.recover."""
    with tempfile.TemporaryDirectory(prefix="nr5-") as td:
        ws = Path(td).resolve()
        (ws / ".synthetic-story27-fixture").write_bytes(b"owned synthetic commit fixture\n")
        src_md = b"# Requirement\nPreserve the result.\n"
        src_bind = [{"path": "sources/input.md", "source_type": "markdown", "sha256": codec.raw_digest(src_md)}]
        native_dg = codec.canonical_digest(src_bind)
        src_rev = "source-set:" + native_dg[7:31]
        artifacts: dict[str, bytes] = {
            "sources/input.md": src_md,
            "sources/manifest.json": projection.serialized({
                "schema_version": "chapter3.source-manifest.v1", "source_revision": src_rev,
                "manifest_sha256": native_dg, "sources": src_bind,
            }),
            "sources/ledger.json": projection.serialized({
                "schema_version": "newrouge.source-blocks.v1", "source_revision": src_rev,
                "source_manifest_sha256": native_dg,
                "blocks": [{"block_id": "BLOCK-1", "source_path": "sources/input.md"}],
            }),
            "logs/proof/admission.json": projection.serialized({"schema_version": "synthetic.admission.v1"}),
            "logs/proof/protection.json": projection.serialized({"schema_version": "synthetic.protection.v1"}),
            "logs/ci/mvg-planning/a/run.json": projection.serialized({
                "schema_version": "synthetic.native-lock-fixture.v1", "run_id": "a",
                "recovery": {"store": str(ws / "logs/ci/mvg-recovery")},
            }),
        }
        (ws / "logs/ci/mvg-recovery").mkdir(parents=True, exist_ok=True)
        owned = lambda owner, ref: {"owner": owner, "ref": ref, "files": [{"path": ref, "raw_digest": codec.raw_digest(artifacts[ref])}]}
        verif = {"requirement_id": "REQ-one", "disposition": "source_gap", "flow_id": None,
                 "rationale": "The missing source remains explicit", "sink_id": None,
                 "verification_ref": None, "authority_ref": None, "evidence_ids": []}
        content = {
            "source_identity": {"manifest_ref": owned("source_manifest", "sources/manifest.json"),
                "ledger_ref": owned("source_ledger", "sources/ledger.json"),
                "source_revision": src_rev, "source_manifest_digest": native_dg},
            "requirements": [{"requirement_id": "REQ-one", "source_block_ids": ["BLOCK-1"],
                "acceptance_intent": "Preserve the result", "non_task_sinks": ["sink-1"], "prior_requirement_ids": []}],
            "definitions": {"flows": [], "commands": [], "states": []},
            "logical_references": [], "requirement_verification": [verif],
            "requirement_route_memberships": [], "requirement_evidence": [], "evidence_source_refs": [],
            "coverage_table": [{k: v for k, v in verif.items() if k != "evidence_ids"}],
            "applicability": [{"requirement_id": "REQ-one", "disposition": "source_gap",
                "rationale": verif["rationale"], "other_verification_refs": []}],
            "out_of_scope_requirement_ids": [], "selected_dependencies": [], "unresolved": [], "implementation_objects": [],
        }
        handoff_rel = "logs/proof/handoff-one.json"
        artifacts[handoff_rel] = projection.serialized({"schema_version": "synthetic.handoff.v1", "proposal": {"content": content}})
        for name, raw in artifacts.items():
            p = ws / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        for name, doc in (
            (".taskmaster/tasks/tasks.json", {"master": {"tasks": [{"id": 11, "status": "done", "title": "Existing task"}]}}),
            (".taskmaster/tasks/tasks_back.json", [{"id": "BACK-11", "taskmaster_id": 11, "status": "done"}]),
            (".taskmaster/tasks/tasks_gameplay.json", [{"id": "GAME-11", "taskmaster_id": 11, "status": "done"}]),
        ):
            p = ws / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(projection.serialized(doc))
        projected = adoption_projection.project_content(
            content, {"plan_id": "PLAN-TPL", "plan_revision": 123, "requirements": {"REQ-one": "RQ-TPL"}, "flows": {}}
        )
        tpl_plan = {
            "schema_version": adoption.PLAN, "plan_id": {"$allocation": "plan_id"}, "revision": {"$allocation": "plan_revision"},
            **{k: ([{"requirement_id": {"$allocation": "requirement:REQ-one"}, **{fk: fv for fk, fv in r.items() if fk != "requirement_id"}} for r in v]
                   if k in ("requirements", "requirement_verification", "coverage_table", "applicability") else v)
               for k, v in projected.items()},
            "adoption_proof_refs": [owned("planning_proof", "logs/proof/admission.json")],
            "lineage": {"previous_plan_ref": None, "change_summary": "Initial declaration", "identity_alignment": []},
            "native_candidate_ref": {"owner": "planning_proof", "ref": handoff_rel + "#/proposal/content",
                "files": [{"path": handoff_rel, "raw_digest": codec.raw_digest(artifacts[handoff_rel])}]},
        }
        pol = {"schema_version": "newrouge.b-route-policy.v1", "policy_id": "policy-1", "policy_revision": 1,
            "switch_boundary": {"default_route": "A", "a_write_allowed": True, "allowed_a_operations": ["resume-task"], "authority_refs": []},
            "frozen_a_refs": []}
        orig = {"schema_version": "newrouge.b-route-origins.v1", "origins_id": "task-origins", "revision": 1, "tasks": [], "frozen_legacy_refs": []}
        ref_meta = lambda r: {"path": r, "schema_version": codec.strict_json_loads(artifacts[r])["schema_version"], "raw_digest": codec.raw_digest(artifacts[r])}
        req1 = {
            "schema_version": "newrouge.b-route-adoption-request.v1", "operation_id": "OP-one",
            "material": {"planner": "mvg", "run_id": "a", "handoff_ref": ref_meta(handoff_rel),
                "protection_ref": ref_meta("logs/proof/protection.json"), "authority_refs": [], "lineage_refs": [],
                "identity_alignment": {"plan": {"mode": "new"}, "binding": {"mode": "none"},
                    "requirements": [{"candidate_id": "REQ-one", "mode": "allocate", "rationale": "Synthetic correspondence"}],
                    "flows": [], "tasks": []},
                "target_templates": [
                    {"path_template": "docs/planning/b-route/plans/{plan_id}/{plan_revision}.json",
                     "schema_version": adoption.PLAN, "before_raw_digest": None, "after_payload": tpl_plan, "verification_mode": "immutable_bytes"},
                    {"path_template": POLICY_PATH, "schema_version": pol["schema_version"], "before_raw_digest": None, "after_payload": pol, "verification_mode": "immutable_bytes"},
                    {"path_template": ORIGINS_PATH, "schema_version": orig["schema_version"], "before_raw_digest": None, "after_payload": orig, "verification_mode": "immutable_bytes"},
                ]},
            "review_ref": ref_meta("logs/proof/admission.json"),
        }
        @patch.object(adoption, "capture_completed")
        def _run_op1(mock_cap):
            from contextlib import contextmanager
            @contextmanager
            def _cap(r, mat, rref):
                snap = adoption.Snapshot(r)
                for n in artifacts:
                    snap.read(n)
                for rf in (mat["handoff_ref"], mat["protection_ref"], rref):
                    snap.ref(rf)
                snap.handoff = snap.ref(mat["handoff_ref"])
                snap.prepared = {"inputs": {"dependencies": {"files": {n: codec.raw_digest(b) for n, b in artifacts.items()}}}}
                snap.protection = {"tasks": []}
                snap.proof_paths = set(snap.files)
                adoption._committed(snap)
                yield snap
            mock_cap.side_effect = _cap
            r1_rel = "request-OP-one.json"
            (ws / r1_rel).write_bytes(projection.serialized(req1))
            adoption.prepare_review(ws, operation_id="OP-one", request_ref=r1_rel)
            _complete_synthetic_review_protocol(ws, "OP-one", thread_id="review-OP-one")
            req1["host_review_ref"] = adoption.complete_review(ws, operation_id="OP-one")["host_review_ref"]
            (ws / r1_rel).write_bytes(projection.serialized(req1))
            adoption.prepare(ws, operation_id="OP-one", request_ref=r1_rel)
            adoption.reserve(ws, operation_id="OP-one")
            commit.execute(ws, operation_id="OP-one", stage="apply")
            commit.execute(ws, operation_id="OP-one", stage="verify")
            return commit.execute(ws, operation_id="OP-one", stage="publish")
        _run_op1()
        return _finish_real_compensation_probe(ws, owned)


def _finish_real_compensation_probe(ws: Path, owned: Any) -> dict[str, Any]:
    original = journal.read_operation(ws, operation_id="OP-one")
    old_op_raw = (ws / journal._operation_ref("OP-one")).read_bytes()
    old_plan_path = original["frozen"]["targets"][0]["path"]
    p1_raw = (ws / old_plan_path).read_bytes()
    p2 = deepcopy(original["frozen"]["targets"][0]["after_payload"])
    p2["revision"] = 2
    p2["requirements"][0]["acceptance_intent"] += " Preserve later legitimate clarification."
    p2["lineage"] = {
        "previous_plan_ref": projection.reference(old_plan_path, p1_raw),
        "change_summary": "Later legitimate current formal clarification",
        "identity_alignment": [],
    }
    p2_path = records._managed_path(p2)
    p2_raw = projection.serialized(p2)
    (ws / p2_path).parent.mkdir(parents=True, exist_ok=True)
    (ws / p2_path).write_bytes(p2_raw)
    p2_ref = projection.reference(p2_path, p2_raw)

    rid = p2["requirements"][0]["requirement_id"]
    b1 = {
        "schema_version": "newrouge.b-route-binding.v1", "plan_id": p2["plan_id"],
        "binding_revision": 1, "plan_ref": p2_ref, "stage": "3C",
        "task_mappings": [{
            "task_id": 11,
            "view_refs": [{"view": "back", "business_id": "BACK-11"}, {"view": "gameplay", "business_id": "GAME-11"}],
            "requirement_ids": [rid], "flow_ids": [], "part_kinds": ["domain_rules"],
            "roles": ["integration_only_owner"], "obligation_ids": [],
        }],
        "parts": [{"kind": "domain_rules", "applicability": "applicable",
                   "rationale": "Declared responsibility", "responsibilities": ["Preserve documented boundary"]}],
        "implementation_objects": [], "obligations": [], "manifest_refs": [], "other_verification_refs": [],
    }
    b1_path = records._managed_path(b1)
    b1_raw = projection.serialized(b1)
    (ws / b1_path).parent.mkdir(parents=True, exist_ok=True)
    (ws / b1_path).write_bytes(b1_raw)
    b1_ref = projection.reference(b1_path, b1_raw)

    orig_before_dg = codec.raw_digest((ws / ORIGINS_PATH).read_bytes())
    orig2 = {
        "schema_version": "newrouge.b-route-origins.v1", "origins_id": "task-origins", "revision": 2,
        "tasks": [{"task_id": 11, "plan_refs": [p2_ref], "binding_refs": [b1_ref],
                   "source_refs": [owned("source_manifest", "sources/manifest.json")]}],
        "frozen_legacy_refs": [owned("source_manifest", "sources/manifest.json")],
    }
    orig2_raw = projection.serialized(orig2)
    (ws / ORIGINS_PATH).write_bytes(orig2_raw)
    orig2_ref = projection.reference(ORIGINS_PATH, orig2_raw)

    t_rows = sorted([
        {"path": p2_path, "before_digest": None, "after_digest": p2_ref["digest"],
         "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": p2_ref["digest"]},
        {"path": b1_path, "before_digest": None, "after_digest": b1_ref["digest"],
         "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": b1_ref["digest"]},
        {"path": ORIGINS_PATH, "before_digest": orig_before_dg, "after_digest": orig2_ref["digest"],
         "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": orig2_ref["digest"]},
    ], key=lambda r: r["path"])
    t_paths = [r["path"] for r in t_rows]
    base_auth = [
        pin for pin in deepcopy(commit.validate_local(ws, original)["receipt"]["authority"])
        if pin["path"] not in set(t_paths)
    ]
    rcpt2_path = "docs/planning/b-route/commits/existing-bound-chain.json"
    rcpt2 = {
        "schema_version": "newrouge.b-route-commit.v1", "operation_id": "existing-bound-chain",
        "revision": 1, "operation_digest": codec.raw_digest(b"existing-bound-chain"),
        "scopes": ["scope-main"], "authority": base_auth, "targets": t_rows,
        "plan_refs": [p2_ref], "binding_refs": [b1_ref], "resolved_definitions": [],
        "result": {"target_paths": t_paths, "scope_ids": ["scope-main"]},
    }
    rcpt2_raw = projection.serialized(rcpt2)
    (ws / rcpt2_path).write_bytes(rcpt2_raw)
    cat2 = {
        "schema_version": "newrouge.b-route-catalog.v1", "catalog_id": "catalog", "revision": 2,
        "policy_ref": projection.reference(POLICY_PATH, (ws / POLICY_PATH).read_bytes()),
        "origins_ref": orig2_ref,
        "scope_heads": [{"scope_id": "scope-main", "plan_refs": [p2_ref], "binding_refs": [b1_ref],
                         "receipt_ref": projection.reference(rcpt2_path, rcpt2_raw)}],
        "definition_owners": [], "task_index": [{"task_id": 11, "plan_refs": [p2_ref], "binding_refs": [b1_ref]}],
    }
    (ws / CATALOG_PATH).write_bytes(projection.serialized(cat2))
    records.published_bundle(ws, task_join=commit._task_join(ws))

    post_marker = ws / "docs/workflows/comp-post-edit.md"
    post_marker.parent.mkdir(parents=True, exist_ok=True)
    post_bytes = b"# Compensation Post-Edit\n"
    post_marker.write_bytes(post_bytes)
    triplet_before = {n: (ws / n).read_bytes() for n in adoption.TRIPLET.values()}

    stale_plan_code = None
    try:
        p1_doc = codec.strict_json_loads(p1_raw)
        compensation._preserve_plan(p2, p1_doc, p1_doc)
    except codec.CodecError as err:
        stale_plan_code = err.diagnostic.reason_code.value

    orphan_sel_code = None
    try:
        compensation.build(ws, {
            "schema_version": journal.COMPENSATION_REQUEST, "producer": "compensation",
            "operation_id": "COMP-stale", "compensates": compensation.relation_for(original),
            "selection": {"plan_ref": projection.reference(old_plan_path, p1_raw), "binding_ref": b1_ref},
            "reason": "Reject stale before plan selection",
        })
    except codec.CodecError as err:
        orphan_sel_code = err.diagnostic.reason_code.value

    comp_req = {
        "schema_version": journal.COMPENSATION_REQUEST, "producer": "compensation",
        "operation_id": "COMP-one", "compensates": compensation.relation_for(original),
        "selection": {"plan_ref": p2_ref, "binding_ref": b1_ref},
        "reason": "Retain current formally published meaning and done Task status",
    }
    _built_snap, built_frozen = compensation.build(ws, comp_req)
    creq_rel = "request-COMP-one.json"
    (ws / creq_rel).write_bytes(projection.serialized(comp_req))
    adoption.prepare_review(ws, operation_id="COMP-one", request_ref=creq_rel)
    _complete_synthetic_review_protocol(ws, "COMP-one", thread_id="compensation-independent-COMP-one")
    comp_req["host_review_ref"] = adoption.complete_review(ws, operation_id="COMP-one")["host_review_ref"]
    (ws / creq_rel).write_bytes(projection.serialized(comp_req))

    # Simulate post-review Task definition edit before prepare -> MUST reject with INPUT_STALE!
    stale_before_code = None
    m_doc = codec.strict_json_loads(triplet_before[adoption.TRIPLET["master"]])
    m_doc["master"]["tasks"][0]["acceptance"] = ["Later Task definition edit must not be overwritten"]
    (ws / adoption.TRIPLET["master"]).write_bytes(projection.serialized(m_doc))
    try:
        adoption.prepare(ws, operation_id="COMP-one", request_ref=creq_rel)
    except codec.CodecError as err:
        stale_before_code = err.diagnostic.reason_code.value
    (ws / adoption.TRIPLET["master"]).write_bytes(triplet_before[adoption.TRIPLET["master"]])

    adoption.prepare(ws, operation_id="COMP-one", request_ref=creq_rel)
    adoption.reserve(ws, operation_id="COMP-one")
    commit.execute(ws, operation_id="COMP-one", stage="apply")
    commit.execute(ws, operation_id="COMP-one", stage="verify")
    pub_res = commit.execute(ws, operation_id="COMP-one", stage="publish")
    rec_res = commit.recover(ws, operation_id="COMP-one")
    graph = journal.operation_state_graph(ws)
    return {
        "ok": (
            isinstance(built_frozen, dict)
            and built_frozen.get("producer") == "compensation"
            and stale_plan_code == codec.ReasonCode.INPUT_STALE.value
            and stale_before_code == codec.ReasonCode.INPUT_STALE.value
            and orphan_sel_code == codec.ReasonCode.CONFLICT.value
            and pub_res.get("published") is True
            and rec_res.get("noop") is True
            and graph["resolved_by"].get("OP-one") == "COMP-one"
            and {n: (ws / n).read_bytes() for n in adoption.TRIPLET.values()} == triplet_before
            and post_marker.read_bytes() == post_bytes
            and (ws / journal._operation_ref("OP-one")).read_bytes() == old_op_raw
        ),
        "stale_code": stale_plan_code,
        "stale_before_code": stale_before_code,
        "orphan_sel_code": orphan_sel_code,
        "published": pub_res.get("published"),
        "recover_noop": rec_res.get("noop"),
        "resolved_by": graph["resolved_by"].get("OP-one"),
    }


def verify_compensation_preservation_counterexamples(
    root: Path | str,
    *,
    _template_root: Path | None = None,
    _work_root: Path | None = None,
) -> dict[str, Any]:
    """AC-1: Verify policy-switch and plan/binding compensation preserve post-edits, Task status & B origins."""
    root_path = observability._validate_root(root)
    own_td = None
    try:
        if _template_root is not None and _work_root is not None:
            tpl, iso = _template_root, _work_root
            _restore_mutable_dirs(tpl, iso)
        else:
            own_td = tempfile.TemporaryDirectory(prefix="nr-s511-ac1-")
            tpl = Path(own_td.name) / "tpl"
            iso = Path(own_td.name) / "work"
            tpl.mkdir()
            iso.mkdir()
            _materialize_isolated_closeout_workspace(root_path, tpl)
            _restore_mutable_dirs(tpl, iso)

        # (1) Policy-switch rollback ("B" -> "A") with post-edits, Task status advance & B-origin tasks.
        tasks_path = iso / a_exit_gate.TRIPLET["master"]
        tasks_doc = codec.strict_json_loads(tasks_path.read_bytes())
        advanced_task_id = 59
        for row in tasks_doc["master"]["tasks"]:
            if row.get("id") == advanced_task_id:
                row["status"] = "done"
                break
        tasks_advanced_bytes = projection.serialized(tasks_doc)
        tasks_path.write_bytes(tasks_advanced_bytes)
        tasks_advanced_dg = codec.raw_digest(tasks_advanced_bytes)

        post_edit_rel = "docs/workflows/story-5-11-post-edit-marker.md"
        post_edit_path = iso / post_edit_rel
        post_edit_bytes = b"# Legitimate Post-Switch Edit\nMust never be overwritten by compensation.\n"
        post_edit_path.parent.mkdir(parents=True, exist_ok=True)
        post_edit_path.write_bytes(post_edit_bytes)
        post_edit_dg = codec.raw_digest(post_edit_bytes)

        _, pol_before = _read_json(iso, POLICY_PATH)
        prior_switch_raw = _read_bytes(iso, SWITCH_COMMIT_PATH)
        assert isinstance(pol_before, dict) and prior_switch_raw is not None
        prior_switch_dg = codec.raw_digest(prior_switch_raw)

        comp_op_id = "OP-comp-policy-switch-511-ac1"
        comp_cand = default_switch.build_candidate_policy(
            iso,
            current_policy_doc=pol_before,
            target_default_route="A",
            a_write_allowed=True,
        )
        comp_req = default_switch.build_switch_request(
            iso,
            operation_id=comp_op_id,
            action="compensate_policy_switch",
            candidate_policy=comp_cand,
            rehearsal_receipt_ref=None,
            rehearsal_receipt_digest=None,
            compensates=_switch_compensates_relation(iso, default_switch.DEFAULT_OPERATION_ID),
        )
        comp_res = default_switch._execute_commit_lifecycle(iso, comp_op_id, comp_req)
        _, pol_after = _read_json(iso, POLICY_PATH)
        _, orig_after = _read_json(iso, ORIGINS_PATH)
        assert isinstance(pol_after, dict) and isinstance(orig_after, dict)

        res_134 = task_resolver.resolve_task_origin(iso, 134)
        res_135 = task_resolver.resolve_task_origin(iso, 135)
        policy_switch_comp_ok = (
            comp_res["publish"]["published"] is True
            and pol_after["policy_revision"] == pol_before["policy_revision"] + 1
            and pol_after["switch_boundary"]["default_route"] == "A"
            and pol_after["switch_boundary"]["a_write_allowed"] is True
            and codec.raw_digest(_read_bytes(iso, SWITCH_COMMIT_PATH) or b"") == prior_switch_dg
            and (iso / f"docs/planning/b-route/commits/{comp_op_id}.json").is_file()
        )
        post_edit_preserved = (
            post_edit_path.is_file()
            and codec.raw_digest(post_edit_path.read_bytes()) == post_edit_dg
        )
        live_task_status_preserved = (
            codec.raw_digest(tasks_path.read_bytes()) == tasks_advanced_dg
            and next(
                r.get("status")
                for r in codec.strict_json_loads(tasks_path.read_bytes())["master"]["tasks"]
                if r.get("id") == advanced_task_id
            ) == "done"
        )
        preserved_b_ids = sorted(row["task_id"] for row in orig_after.get("tasks", []))
        b_origins_not_downgraded = (
            all(tid in preserved_b_ids for tid in EXPECTED_B_TASK_IDS)
            and res_134.get("ok") is True and res_134.get("route") == "B"
            and res_135.get("ok") is True and res_135.get("route") == "B"
        )

        # (2) Negative control: stale historical `before` overwrite MUST be rejected!
        stale_req = deepcopy(comp_req)
        stale_req["operation_id"] = "OP-stale-before-overwrite-511"
        stale_req["expected_before"]["policy_raw_digest"] = "sha256:" + "0" * 64
        stale_pol_before = (iso / POLICY_PATH).read_bytes()
        stale_before_rejected_code: str | None = None
        try:
            default_switch.prepare(iso, operation_id=stale_req["operation_id"], request=stale_req)
        except codec.CodecError as err:
            stale_before_rejected_code = err.diagnostic.reason_code.value
        stale_before_rejected = (
            stale_before_rejected_code in (codec.ReasonCode.INPUT_STALE.value, codec.ReasonCode.CONFLICT.value)
            and (iso / POLICY_PATH).read_bytes() == stale_pol_before
            and post_edit_path.read_bytes() == post_edit_bytes
        )

        # (3) Negative control: insufficient B governance after binding rollback blocks B tasks 134 & 135 (never routes to A!).
        _publish_binding_compensation_rev6(
            iso,
            operation_id="OP-bind-comp-stage4-block-511",
            rationale_note="Stage-4 rollback making Stage-5 governance insufficient",
            target_stage="4",
        )
        graph_s4 = journal.operation_state_graph(iso)
        all_ops_terminal = all(
            op["operation_id"] in graph_s4["terminals"] or op["operation_id"] in graph_s4["resolved_by"]
            for op in graph_s4["operations"]
        )
        gate_134 = ch6_gate.evaluate_chapter6_gate(iso, 134, operation="run-single-task-chapter6")
        gate_135 = ch6_gate.evaluate_chapter6_gate(iso, 135, operation="run-single-task-chapter6")
        origin_134_after_bind_comp = task_resolver.resolve_task_origin(iso, 134)
        origin_135_after_bind_comp = task_resolver.resolve_task_origin(iso, 135)
        insufficient_b_blocked_not_legacy_a = (
            all_ops_terminal
            and origin_134_after_bind_comp.get("ok") is True
            and origin_134_after_bind_comp.get("route") == "B"
            and origin_135_after_bind_comp.get("ok") is True
            and origin_135_after_bind_comp.get("route") == "B"
            and gate_134.get("ok") is False
            and gate_134.get("execution_allowed") is False
            and gate_134.get("route") == "B"
            and bool(gate_134.get("diagnostics"))
            and gate_135.get("ok") is False
            and gate_135.get("execution_allowed") is False
            and gate_135.get("route") == "B"
            and bool(gate_135.get("diagnostics"))
        )

        # (4) Real _b_route_compensation.build + governed Stage-5 binding compensation preserving post-edits, Task status & B origins.
        real_comp = _verify_real_compensation_producer()
        _restore_mutable_dirs(tpl, iso)
        tasks_path.write_bytes(tasks_advanced_bytes)
        post_edit_path.parent.mkdir(parents=True, exist_ok=True)
        post_edit_path.write_bytes(post_edit_bytes)

        plan_stale_overwrite_code = real_comp["stale_code"]
        plan_preserve_rejects_stale_overwrite = (
            plan_stale_overwrite_code == codec.ReasonCode.INPUT_STALE.value and real_comp["ok"] is True
        )

        bind_comp_meta = _publish_binding_compensation_rev6(
            iso,
            operation_id="OP-bind-comp-preserve-511",
            rationale_note="Reviewed Stage-5 binding compensation preserving post-edits and B origins",
            target_stage="5",
        )
        res_134_b6 = task_resolver.resolve_task_origin(iso, 134)
        res_135_b6 = task_resolver.resolve_task_origin(iso, 135)
        binding_comp_preserved = (
            real_comp["ok"] is True
            and bind_comp_meta["catalog_revision"] >= 8
            and (iso / "docs/planning/b-route/commits/OP-reward-57-s5-20261130.json").is_file()
            and (iso / bind_comp_meta["commit_path"]).is_file()
            and post_edit_path.read_bytes() == post_edit_bytes
            and tasks_path.read_bytes() == tasks_advanced_bytes
            and res_134_b6.get("ok") is True and res_134_b6.get("route") == "B"
            and res_135_b6.get("ok") is True and res_135_b6.get("route") == "B"
        )

        checks = {
            "policy_switch_compensation_committed": policy_switch_comp_ok,
            "post_edit_preserved": post_edit_preserved,
            "live_task_status_preserved": live_task_status_preserved,
            "b_origins_not_downgraded_to_a": b_origins_not_downgraded,
            "stale_before_overwrite_rejected": stale_before_rejected,
            "insufficient_b_governance_blocked_not_legacy_a": insufficient_b_blocked_not_legacy_a,
            "plan_preserve_rejects_stale_overwrite": plan_preserve_rejects_stale_overwrite,
            "binding_compensation_preserved_history_status_and_b_origins": binding_comp_preserved,
        }
        return {
            "ok": all(checks.values()),
            "checks": checks,
            "details": {
                "compensated_policy_revision": pol_after["policy_revision"],
                "compensated_default_route": pol_after["switch_boundary"]["default_route"],
                "preserved_b_task_ids": preserved_b_ids,
                "advanced_task_id": advanced_task_id,
                "stale_before_rejected_code": stale_before_rejected_code,
                "insufficient_b_gate_reason": gate_134.get("reason") or gate_134.get("reason_code"),
                "plan_stale_overwrite_code": plan_stale_overwrite_code,
                "binding_compensation_commit": bind_comp_meta["commit_path"],
            },
        }
    finally:
        if own_td is not None:
            own_td.cleanup()


ADOPT_COMMIT_REL = "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json"
ADMISSION_REVIEW_REL = "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json"
MVG_RUN_REL = "logs/ci/mvg-planning/reward-52-mvg-r9/run.json"
SOURCE_EPOCH_REL = "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare/prepared.json"
REOPEN_RECORD_REL = "logs/ci/b-route-reopen/task-134-reopen.json"


def _seed_prior_audit_and_budget_evidence(iso: Path) -> dict[str, str]:
    """Seed and pin real reader-consumed receipts, 3B admission/budget, source epoch, and Ch6 reopen records."""
    adm_path = iso / ADMISSION_REVIEW_REL
    if not adm_path.is_file():
        adm_path.parent.mkdir(parents=True, exist_ok=True)
        adm_path.write_bytes(projection.serialized({
            "schema_version": "newrouge.b-route-admission-chain.v1",
            "run_id": "reward-52-mvg-r9",
            "formal_adoption": False,
            "scopes": [{"capability_id": "combat-reward-return", "unit_kind": "governed_planning_closure"}],
        }))

    run_path = iso / MVG_RUN_REL
    run_path.parent.mkdir(parents=True, exist_ok=True)
    run_doc = codec.strict_json_loads(run_path.read_bytes()) if run_path.is_file() else {
        "schema_version": "newrouge.b-route-planning-run.v1",
        "run_id": "reward-52-mvg-r9",
        "input_stage": "3b",
        "phase": "generated",
        "selection_status": "selected",
        "planning_runtime": {"limits": {"request_limit": 192, "candidate_budget_sec": 2700}},
    }
    run_doc.setdefault("candidate_budget", {"candidate_budget_sec": 2700, "used_sec": 120, "remaining_sec": 2580})
    run_doc.setdefault("request_budget", {"limit": 192, "used": 12, "reserved": 0})
    run_path.write_bytes(projection.serialized(run_doc))

    src_ep_path = iso / SOURCE_EPOCH_REL
    if not src_ep_path.is_file():
        src_ep_path.parent.mkdir(parents=True, exist_ok=True)
        src_ep_path.write_bytes(projection.serialized({
            "schema_version": "newrouge.b-route-sources-prepared.v1",
            "run_id": "reward-52-src-r5",
            "scope_id": "combat-reward-return",
            "attempt_id": "prepare-01",
            "source_revision": "source-set:42831406a9d1d060ef00e1e1",
            "source_manifest_sha256": "sha256:42831406a9d1d060ef00e1e17264da8e3fd9bc8c564cdc7ca89b71865b4732e8",
        }))

    reopen_path = iso / REOPEN_RECORD_REL
    reopen_path.parent.mkdir(parents=True, exist_ok=True)
    reopen_path.write_bytes(projection.serialized({
        "schema_version": "newrouge.b-route-reopen-record.v1",
        "task_id": 134,
        "task_ids": [134],
        "plan_id": dual_path.DEFAULT_PLAN_ID,
        "scope_id": "combat-reward-return",
        "status": "reopened",
        "reopened": True,
        "epoch": 4,
        "reopen_count": 2,
        "stop_loss_count": 1,
    }))

    rels = (SWITCH_COMMIT_PATH, ADOPT_COMMIT_REL, ADMISSION_REVIEW_REL, MVG_RUN_REL, SOURCE_EPOCH_REL, REOPEN_RECORD_REL)
    digests = {rel: codec.raw_digest((iso / rel).read_bytes()) for rel in rels}
    assert _verify_prior_audit_and_budget_evidence(iso, digests)
    return digests


def _verify_prior_audit_and_budget_evidence(iso: Path, baseline_digests: dict[str, str]) -> bool:
    """Verify byte-for-byte preservation AND real B-route reader consumption across all 6 artifacts."""
    for rel, exp_dg in baseline_digests.items():
        fp = iso / rel
        if not fp.is_file() or codec.raw_digest(fp.read_bytes()) != exp_dg:
            return False
    for rcpt_rel in (SWITCH_COMMIT_PATH, ADOPT_COMMIT_REL):
        if not records.validate_record((iso / rcpt_rel).read_bytes(), path=rcpt_rel).ok:
            return False
    adm_doc = codec.strict_json_loads((iso / ADMISSION_REVIEW_REL).read_bytes())
    run_doc = codec.strict_json_loads((iso / MVG_RUN_REL).read_bytes())
    src_doc = codec.strict_json_loads((iso / SOURCE_EPOCH_REL).read_bytes())
    budget_view = planning_page._budget(run_doc)
    reopen_chk = ch6_recovery._check_epoch_and_reopen_revocations(iso, 134)
    return (
        isinstance(adm_doc, dict) and adm_doc.get("schema_version") == "newrouge.b-route-admission-chain.v1"
        and isinstance(run_doc, dict) and isinstance(run_doc.get("candidate_budget"), dict)
        and budget_view.get("request_limit") == 192 and budget_view.get("budget_exhausted") is False
        and isinstance(src_doc, dict) and src_doc.get("schema_version") == "newrouge.b-route-sources-prepared.v1"
        and bool(src_doc.get("source_revision"))
        and reopen_chk.get("ok") is False and reopen_chk.get("resume_ref") == REOPEN_RECORD_REL
    )


def _build_comp_request(iso: Path, operation_id: str) -> dict[str, Any]:
    _, pol_before = _read_json(iso, POLICY_PATH)
    assert isinstance(pol_before, dict)
    cand = default_switch.build_candidate_policy(
        iso,
        current_policy_doc=pol_before,
        target_default_route="A",
        a_write_allowed=True,
    )
    return default_switch.build_switch_request(
        iso,
        operation_id=operation_id,
        action="compensate_policy_switch",
        candidate_policy=cand,
        rehearsal_receipt_ref=None,
        rehearsal_receipt_digest=None,
        compensates=_switch_compensates_relation(iso, default_switch.DEFAULT_OPERATION_ID),
    )


def verify_compensation_fault_and_conflict_guards(
    root: Path | str,
    *,
    _template_root: Path | None = None,
    _work_root: Path | None = None,
) -> dict[str, Any]:
    """AC-2: Verify noop replay, msvcrt lock contention, mid-commit interruption, corrupt bytes, and same-ID conflict."""
    root_path = observability._validate_root(root)
    scripts_py = str(Path(__file__).resolve().parent)
    own_td = None
    try:
        if _template_root is not None and _work_root is not None:
            tpl, iso = _template_root, _work_root
            _restore_mutable_dirs(tpl, iso)
        else:
            own_td = tempfile.TemporaryDirectory(prefix="nr-s511-ac2-")
            tpl = Path(own_td.name) / "tpl"
            iso = Path(own_td.name) / "work"
            tpl.mkdir()
            iso.mkdir()
            _materialize_isolated_closeout_workspace(root_path, tpl)
            _restore_mutable_dirs(tpl, iso)

        # (1) Identical completed compensation replays as noop=True (+ corrupt bytes guard right after).
        audit_dgs = _seed_prior_audit_and_budget_evidence(iso)
        op_noop = "OP-comp-noop-511"
        req_noop = _build_comp_request(iso, op_noop)
        lc_noop = default_switch._execute_commit_lifecycle(iso, op_noop, req_noop)
        pol_after_noop = (iso / POLICY_PATH).read_bytes()
        cat_after_noop = (iso / CATALOG_PATH).read_bytes()
        replay_pub = commit.execute(iso, operation_id=op_noop, stage="publish")
        replay_noop_ok = (
            lc_noop["publish"]["published"] is True
            and replay_pub.get("published") is True
            and replay_pub.get("noop") is True
            and replay_pub.get("runtime_verified") is False
            and (iso / POLICY_PATH).read_bytes() == pol_after_noop
            and (iso / CATALOG_PATH).read_bytes() == cat_after_noop
            and _verify_prior_audit_and_budget_evidence(iso, audit_dgs)
        )

        # (4) Corrupt operation envelope AND corrupt commit receipt bytes halt fail-closed preserving audit/budget.
        env_path = iso / journal._operation_ref(op_noop)
        env_path.write_bytes(b"{corrupt-compensation-envelope")
        corrupt_env_code: str | None = None
        try:
            journal.read_operation(iso, operation_id=op_noop)
        except codec.CodecError as err:
            corrupt_env_code = err.diagnostic.reason_code.value
        rcpt_path = iso / f"docs/planning/b-route/commits/{op_noop}.json"
        rcpt_path.write_bytes(b"{corrupt-commit-receipt")
        corrupt_rcpt_code: str | None = None
        try:
            records.published_bundle(iso, task_join=commit._task_join(iso))
        except codec.CodecError as err:
            corrupt_rcpt_code = err.diagnostic.reason_code.value
        corrupt_evidence_halted_ok = (
            corrupt_env_code is not None
            and corrupt_rcpt_code is not None
            and _verify_prior_audit_and_budget_evidence(iso, audit_dgs)
        )

        # (2) Real Windows msvcrt lock contention blocks compensation fail-closed with zero writes.
        _restore_mutable_dirs(tpl, iso)
        audit_dgs = _seed_prior_audit_and_budget_evidence(iso)
        pol_before_lock = (iso / POLICY_PATH).read_bytes()
        cat_before_lock = (iso / CATALOG_PATH).read_bytes()
        lock_code: str | None = None
        with tempfile.TemporaryDirectory(prefix="nr-s511-lock-") as lock_td:
            ready_file = Path(lock_td) / "ready.txt"
            release_file = Path(lock_td) / "release.txt"
            child_code = (
                "import pathlib, sys, time\n"
                f"sys.path.insert(0, {scripts_py!r})\n"
                "import _b_route_operation_scope as op_scope\n"
                f"iso = pathlib.Path({str(iso)!r})\n"
                f"ready = pathlib.Path({str(ready_file)!r})\n"
                f"release = pathlib.Path({str(release_file)!r})\n"
                "with op_scope.business_guard(iso, ('policy:default',), review_only=True):\n"
                "    ready.write_text('LOCKED', encoding='utf-8')\n"
                "    deadline = time.monotonic() + 30.0\n"
                "    while not release.exists() and time.monotonic() < deadline:\n"
                "        time.sleep(0.05)\n"
            )
            proc = subprocess.Popen(
                [sys.executable, "-B", "-c", child_code],
                cwd=str(iso),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                deadline = time.monotonic() + 15.0
                while not ready_file.exists() and time.monotonic() < deadline:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
                if ready_file.exists():
                    op_lock = "OP-comp-lock-511"
                    req_lock = _build_comp_request(iso, op_lock)
                    try:
                        default_switch.prepare(iso, operation_id=op_lock, request=req_lock)
                    except codec.CodecError as err:
                        lock_code = err.diagnostic.reason_code.value
            finally:
                release_file.write_text("GO", encoding="utf-8")
                try:
                    proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate(timeout=5)
        lock_contention_ok = (
            lock_code == codec.ReasonCode.CONFLICT.value
            and (iso / POLICY_PATH).read_bytes() == pol_before_lock
            and (iso / CATALOG_PATH).read_bytes() == cat_before_lock
            and _verify_prior_audit_and_budget_evidence(iso, audit_dgs)
        )

        # (3) Mid-commit interruption: clean recovery AND unknown post-edit halt both preserve audit/budget/epoch.
        _restore_mutable_dirs(tpl, iso)
        audit_dgs = _seed_prior_audit_and_budget_evidence(iso)
        op_int = "OP-comp-interrupt-511"
        req_int = _build_comp_request(iso, op_int)
        default_switch.prepare(iso, operation_id=op_int, request=req_int)
        default_switch.reserve(iso, operation_id=op_int)
        mid_app = commit.execute(iso, operation_id=op_int, stage="apply")
        with tempfile.TemporaryDirectory(prefix="nr-s511-mid-") as mid_td:
            mid_snap = Path(mid_td)
            shutil.copytree(iso / "docs/planning/b-route", mid_snap / "b-route")
            shutil.copytree(iso / "logs", mid_snap / "logs")
            rec_ver = commit.execute(iso, operation_id=op_int, stage="verify")
            rec_pub = commit.execute(iso, operation_id=op_int, stage="publish")
            interrupted_recovery_ok = (
                mid_app.get("published") is False
                and rec_ver.get("published") is False
                and rec_pub.get("published") is True
                and rec_pub.get("runtime_verified") is False
                and _verify_prior_audit_and_budget_evidence(iso, audit_dgs)
            )
            shutil.rmtree(iso / "docs/planning/b-route")
            shutil.rmtree(iso / "logs")
            shutil.copytree(mid_snap / "b-route", iso / "docs/planning/b-route")
            shutil.copytree(mid_snap / "logs", iso / "logs")

        pol_p = iso / POLICY_PATH
        tampered_pol = codec.strict_json_loads(pol_p.read_bytes())
        tampered_pol["policy_revision"] = 99
        tampered_pol_bytes = projection.serialized(tampered_pol)
        pol_p.write_bytes(tampered_pol_bytes)
        interrupt_postedit_code: str | None = None
        try:
            commit.execute(iso, operation_id=op_int, stage="publish")
        except codec.CodecError as err:
            interrupt_postedit_code = err.diagnostic.reason_code.value
        interrupted_postedit_halt_ok = (
            interrupt_postedit_code in (codec.ReasonCode.INPUT_STALE.value, codec.ReasonCode.CONFLICT.value)
            and pol_p.read_bytes() == tampered_pol_bytes
            and _verify_prior_audit_and_budget_evidence(iso, audit_dgs)
        )

        # (5) Same operation_id with different request content halts with CONFLICT preserving original envelope & audit.
        _restore_mutable_dirs(tpl, iso)
        audit_dgs = _seed_prior_audit_and_budget_evidence(iso)
        op_same = "OP-comp-same-id-diff-511"
        req_a = _build_comp_request(iso, op_same)
        default_switch.prepare(iso, operation_id=op_same, request=req_a)
        orig_env_bytes = (iso / journal._operation_ref(op_same)).read_bytes()
        req_b = deepcopy(req_a)
        req_b["candidate_policy"]["policy_revision"] = int(req_b["candidate_policy"]["policy_revision"]) + 7
        req_b["candidate_policy_digest"] = codec.canonical_digest(req_b["candidate_policy"])
        same_id_diff_code: str | None = None
        try:
            default_switch.prepare(iso, operation_id=op_same, request=req_b)
        except codec.CodecError as err:
            same_id_diff_code = err.diagnostic.reason_code.value
        same_id_diff_content_ok = (
            same_id_diff_code == codec.ReasonCode.CONFLICT.value
            and (iso / journal._operation_ref(op_same)).read_bytes() == orig_env_bytes
            and _verify_prior_audit_and_budget_evidence(iso, audit_dgs)
        )

        checks = {
            "identical_compensation_replay_noop": replay_noop_ok,
            "msvcrt_lock_contention_fail_closed": lock_contention_ok,
            "interrupted_compensation_recovery_preserves_audit_and_budgets": interrupted_recovery_ok,
            "interrupted_compensation_post_edit_halts_without_overwrite": interrupted_postedit_halt_ok,
            "corrupt_envelope_and_receipt_halt_fail_closed": corrupt_evidence_halted_ok,
            "same_operation_id_different_content_conflict": same_id_diff_content_ok,
            "zero_budget_epoch_reopen_reset_or_fake_runtime_pass": (
                replay_noop_ok
                and lock_contention_ok
                and interrupted_recovery_ok
                and interrupted_postedit_halt_ok
                and corrupt_evidence_halted_ok
                and same_id_diff_content_ok
            ),
        }
        return {
            "ok": all(checks.values()),
            "checks": checks,
            "details": {
                "lock_contention_code": lock_code,
                "interrupted_postedit_code": interrupt_postedit_code,
                "corrupt_envelope_code": corrupt_env_code,
                "corrupt_receipt_code": corrupt_rcpt_code,
                "same_id_different_content_code": same_id_diff_code,
                "runtime_verified": False,
                "fake_model_admission": False,
            },
        }
    finally:
        if own_td is not None:
            own_td.cleanup()


def verify_selective_invalidation_and_reuse(
    root: Path | str,
    *,
    _template_root: Path | None = None,
    _work_root: Path | None = None,
) -> dict[str, Any]:
    """AC-3: Verify contract-scoped invalidation, unaffected reuse, page identity alignment, and anti-splicing."""
    root_path = observability._validate_root(root)
    own_td = None
    try:
        if _template_root is not None and _work_root is not None:
            tpl, iso = _template_root, _work_root
            _restore_mutable_dirs(tpl, iso)
        else:
            own_td = tempfile.TemporaryDirectory(prefix="nr-s511-ac3-")
            tpl = Path(own_td.name) / "tpl"
            iso = Path(own_td.name) / "work"
            tpl.mkdir()
            iso.mkdir()
            _materialize_isolated_closeout_workspace(root_path, tpl)
            _restore_mutable_dirs(tpl, iso)

        ptrs_before = {
            rel: (codec.raw_digest(raw) if (raw := _read_bytes(iso, rel, optional=True)) is not None else None)
            for rel in PROTECTED_KNOWLEDGE_POINTERS
        }

        # (1) Baseline before binding compensation (binding rev 5.json) on real Reward workspace.
        base_is_134 = input_set.resolve_input_set(iso, 134)

        # Seed a baseline Chapter 5 readiness + reconciliation record pinned to pre-compensation InputSet.
        rec_rel = "logs/ci/chapter5/reconciliation/task-134.json"
        rec_doc = {
            "schema_version": "newrouge.b-route-chapter5-reconciliation.v1",
            "route": "B",
            "task_id": "134",
            "input_set_digest": base_is_134["input_set_digest"],
            "applicable_set_digest": base_is_134["applicable_set_digest"],
            "readiness": "READY",
            "blocking_findings": [],
            "concerns": [],
        }
        rec_raw = projection.serialized(rec_doc)
        rec_path = iso / rec_rel
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        rec_path.write_bytes(rec_raw)
        rdy_doc = {
            "schema_version": "newrouge.chapter5-readiness.v1",
            "b_route_schema_version": "newrouge.b-route-chapter5-readiness.v1",
            "route": "B",
            "task_id": "134",
            "reconciliation_path": rec_rel,
            "reconciliation_sha256": codec.raw_digest(rec_raw),
            "input_fingerprint": base_is_134["input_set_digest"],
            "input_set_digest": base_is_134["input_set_digest"],
            "applicable_set_digest": base_is_134["applicable_set_digest"],
            "cache_key": {
                "route": "B",
                "task_id": "134",
                "input_set_digest": base_is_134["input_set_digest"],
                "applicable_set_digest": base_is_134["applicable_set_digest"],
            },
            "readiness": "READY",
            "closure_allowed": True,
            "blocking_findings": [],
            "concerns": [],
            "runtime_verified": False,
            "default_b_enabled": False,
        }

        proj_before = knowledge_projection.build_b_route_knowledge_projection(
            iso, mode="workspace_preview", compute_impact=False,
        )
        page_before = planning_page.inspect_planning_page_state(
            iso, mode="workspace_preview", _projection=proj_before,
        )

        # (2) Apply governed binding compensation (5.json -> 6.json) ONLY on combat-reward-return.
        bind_comp = _publish_binding_compensation_rev6(
            iso,
            operation_id="OP-bind-comp-selective-511",
            rationale_note="Selective compensation invalidating reward scope while preserving unaffected scope",
            target_stage="5",
        )

        # (3) Re-read Task InputSet & Chapter 5 readiness: affected Task 134 MUST invalidate!
        post_is_134 = input_set.resolve_input_set(iso, 134, baseline=base_is_134)
        freshness_134 = post_is_134.get("freshness") or {}
        task_input_set_invalidated = (
            base_is_134.get("ok") is True
            and post_is_134.get("valid_input_set") is True
            and freshness_134.get("fresh") is False
            and post_is_134.get("input_set_digest") != base_is_134.get("input_set_digest")
        )

        rdy_fresh_ok, rdy_fresh_reason = ch5_readiness.validate_b_route_readiness_freshness(
            iso,
            task_id="134",
            reconciliation=rec_doc,
            readiness=rdy_doc,
        )
        ch5_readiness_invalidated = (rdy_fresh_ok is False) and bool(rdy_fresh_reason)

        # (4) Two-Flow B-route workspace: reward binding compensation invalidates reward while retaining unaffected map flow!
        with tempfile.TemporaryDirectory(prefix="nr-s511-ab-") as ab_td:
            ab_ws = Path(ab_td) / "ab"
            ab_ws.mkdir()
            meta = e2e_matrix._seed_flow_ab_git_repo(ab_ws, root_path, flow_b_implemented=True)
            flow_a, flow_c = meta["flow_a"], meta["flow_c"]
            manifest_rel = meta["manifest_rel"]
            base_scope_rel = "logs/ci/2026-12-01/story-5-11-probe/base-scope.json"
            base_scope = verification_scope.build_verification_scope(
                ab_ws,
                change_roots=[{"kind": "contract", "id": meta["contract_a"]}, {"kind": "contract", "id": "Game.Core/Contracts/MapRouteContract.cs"}],
                in_scope_flow_ids=[flow_a, flow_c],
                manifest_paths=[manifest_rel],
                report_path=base_scope_rel,
            )
            trx_stale = e2e_matrix._write_raw_trx(ab_ws, "logs/ci/mvg-acceptance/stale-reward", "reward-core", "RewardTests")
            stale_reward_rcpt = e2e_matrix._write_synthetic_real_receipt(
                ab_ws,
                "stale-reward",
                scope=base_scope,
                manifest_rel=manifest_rel,
                snapshot_digest="sha256:" + "1" * 64,
                source_revision=meta["rev"],
                executed_tests=[{
                    "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
                    "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                    "flows": [flow_a], "report_paths": [trx_stale], "raw_report": trx_stale,
                    "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                    "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                    "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                    "executed_at": "2026-12-01T00:00:00Z",
                }],
            )

            # Compensate ONLY P1 binding (flow_a) via immutable v2 + commit receipt -> P2 / flow_c stays untouched!
            p1_plan_rel = "docs/planning/b-route/plans/P1.plan.v1.json"
            p1_bind_v1_rel = "docs/planning/b-route/bindings/P1.binding.v1.json"
            p1_bind_v2_rel = "docs/planning/b-route/bindings/P1.binding.v2.json"
            p1_v1_raw = (ab_ws / p1_bind_v1_rel).read_bytes()
            p1_plan_raw = (ab_ws / p1_plan_rel).read_bytes()
            p1_bdoc = codec.strict_json_loads(p1_v1_raw)
            p1_bdoc["binding_revision"] = 2
            p1_bdoc["obligations"] = [{
                "id": "OB-REWARD-COMP-511",
                "flow_ids": [flow_a],
                "requirement_ids": ["FR-1"],
                "task_ids": [84],
                "test_ids": ["reward-core"],
                "responsibility": "Compensated reward binding verification.",
                "verification_refs": [],
            }]
            p1_v2_raw = projection.serialized(p1_bdoc)
            (ab_ws / p1_bind_v2_rel).write_bytes(p1_v2_raw)
            assert (ab_ws / p1_bind_v1_rel).read_bytes() == p1_v1_raw
            p1_plan_ref = e2e_matrix._canonical_ref(ab_ws, "newrouge.b-route-plan.v1", p1_plan_rel, "P1", revision=1)
            b1_v2_ref = e2e_matrix._canonical_ref(ab_ws, "newrouge.b-route-binding.v1", p1_bind_v2_rel, "P1", revision=2)
            ab_rcpt_rel = "docs/planning/b-route/commits/OP-ab-p1-comp-511.json"
            ab_rcpt_doc = {
                "schema_version": "newrouge.b-route-commit.v1",
                "operation_id": "OP-ab-p1-comp-511",
                "revision": 1,
                "operation_digest": codec.canonical_digest({"operation_id": "OP-ab-p1-comp-511", "after": codec.raw_digest(p1_v2_raw)}),
                "scopes": ["S1"],
                "authority": [
                    {"path": p1_bind_v1_rel, "before_digest": codec.raw_digest(p1_v1_raw), "after_digest": codec.raw_digest(p1_v1_raw)},
                    {"path": p1_plan_rel, "before_digest": codec.raw_digest(p1_plan_raw), "after_digest": codec.raw_digest(p1_plan_raw)},
                ],
                "targets": [{
                    "path": p1_bind_v2_rel,
                    "before_digest": None,
                    "after_digest": codec.raw_digest(p1_v2_raw),
                    "verification_mode": "immutable_bytes",
                    "codec_version": None,
                    "projection_digest": codec.raw_digest(p1_v2_raw),
                }],
                "plan_refs": [p1_plan_ref],
                "binding_refs": [b1_v2_ref],
                "resolved_definitions": [],
                "result": {"target_paths": [p1_bind_v2_rel], "scope_ids": ["S1"]},
            }
            ab_rcpt_raw = projection.serialized(ab_rcpt_doc)
            checked_ab_rcpt = records.validate_record(ab_rcpt_raw, path=ab_rcpt_rel)
            if not checked_ab_rcpt.ok:
                raise codec.CodecError(checked_ab_rcpt.diagnostic)
            (ab_ws / ab_rcpt_rel).parent.mkdir(parents=True, exist_ok=True)
            (ab_ws / ab_rcpt_rel).write_bytes(ab_rcpt_raw)
            ab_rcpt_ref = projection.reference(ab_rcpt_rel, ab_rcpt_raw)
            ab_cat = codec.strict_json_loads((ab_ws / CATALOG_PATH).read_bytes())
            ab_cat["revision"] = 2
            for sh in ab_cat["scope_heads"]:
                if sh["scope_id"] == "S1":
                    sh["binding_refs"] = [b1_v2_ref]
                    sh["receipt_ref"] = ab_rcpt_ref
            for ti in ab_cat["task_index"]:
                if ti["task_id"] in (84, 114, 200):
                    ti["binding_refs"] = [
                        b1_v2_ref if r.get("entity_id") == "P1" else r for r in ti["binding_refs"]
                    ]
            (ab_ws / CATALOG_PATH).write_bytes(projection.serialized(ab_cat))

            reval = verification_scope.revalidate_verification_scope(
                ab_ws,
                base_scope_rel,
                prior_conclusions=[
                    {"conclusion_id": "conc-reward", "flow_ids": [flow_a], "task_ids": [84]},
                    {"conclusion_id": "conc-continue", "flow_ids": [flow_c], "task_ids": [60]},
                ],
            )
            post_scope = reval.get("replacement_scope") or {}
            post_scope_rel = "logs/ci/2026-12-01/story-5-11-probe/post-scope.json"
            (ab_ws / post_scope_rel).parent.mkdir(parents=True, exist_ok=True)
            (ab_ws / post_scope_rel).write_bytes(projection.serialized(post_scope))

            affected_scope_invalidated = (
                base_scope.get("ok") is True
                and reval.get("ok") is True
                and reval.get("stale") is True
                and reval.get("replacement_scope_id") != reval.get("old_scope_id")
                and "conc-reward" in (reval.get("invalidated_prior_conclusions") or [])
            )
            unaffected_flow_reusable = (
                reval.get("ok") is True
                and "conc-continue" in (reval.get("retained_prior_conclusions") or [])
                and flow_c not in (reval.get("invalidated_flows") or [])
            )

            # (5) CompletionVerdict: stale reward receipt blocked; cross-snapshot splicing & partial-as-full-MVG rejected!
            trx_a = e2e_matrix._write_raw_trx(ab_ws, "logs/ci/mvg-acceptance/snap-a", "map-core", "MapRouteTests")
            trx_b = e2e_matrix._write_raw_trx(ab_ws, "logs/ci/mvg-acceptance/snap-b", "map-core", "MapRouteTests")
            rcpt_snap_a = e2e_matrix._write_synthetic_real_receipt(
                ab_ws,
                "snap-a",
                scope=post_scope,
                manifest_rel=manifest_rel,
                snapshot_digest="sha256:" + "a" * 64,
                source_revision=meta["rev"],
                executed_tests=[{
                    "id": "map-core", "kind": "dotnet", "selector": "MapRouteTests", "status": "passed",
                    "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                    "flows": [flow_c], "report_paths": [trx_a], "raw_report": trx_a,
                    "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                    "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                    "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                    "executed_at": "2026-12-01T00:01:00Z",
                }],
            )
            rcpt_snap_b = e2e_matrix._write_synthetic_real_receipt(
                ab_ws,
                "snap-b",
                scope=post_scope,
                manifest_rel=manifest_rel,
                snapshot_digest="sha256:" + "b" * 64,
                source_revision="2" * 40,
                executed_tests=[{
                    "id": "map-core", "kind": "dotnet", "selector": "MapRouteTests", "status": "passed",
                    "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                    "flows": [flow_c], "report_paths": [trx_b], "raw_report": trx_b,
                    "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                    "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                    "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                    "executed_at": "2026-12-01T00:02:00Z",
                }],
            )
            verdict_stale_reward = completion_verdict.evaluate_completion_verdict(
                ab_ws,
                level="flow",
                flow_id=flow_a,
                manifest_path=manifest_rel,
                verification_scope_path=base_scope_rel,
                receipt_paths=[stale_reward_rcpt],
            )
            verdict_cross_snap = completion_verdict.evaluate_completion_verdict(
                ab_ws,
                level="milestone",
                manifest_path=manifest_rel,
                verification_scope_path=post_scope_rel,
                receipt_paths=[rcpt_snap_a, rcpt_snap_b],
            )
            verdict_partial_full = completion_verdict.evaluate_completion_verdict(
                ab_ws,
                level="milestone",
                manifest_path=manifest_rel,
                verification_scope_path=post_scope_rel,
                receipt_paths=[rcpt_snap_a],
            )
            stale_reward_verdict_blocked = (
                verdict_stale_reward.get("flow_completed") is False
                and verdict_stale_reward.get("ok") is False
            )
            cross_snapshot_splicing_rejected = (
                verdict_cross_snap.get("ok") is False
                and verdict_cross_snap.get("cumulative_full_mvg_completed") is False
                and verdict_cross_snap.get("milestone_completed") is False
                and verdict_cross_snap.get("cross_snapshot_splicing_detected") is True
            )
            partial_cannot_claim_full_mvg = (
                verdict_partial_full.get("ok") is False
                and verdict_partial_full.get("cumulative_full_mvg_completed") is False
                and verdict_partial_full.get("milestone_completed") is False
            )

        # (6) Knowledge projection & Planning Page stay aligned with canonical catalog.v1.json (zero pointer writes!).
        proj_after = knowledge_projection.build_b_route_knowledge_projection(
            iso, mode="workspace_preview", compute_impact=False,
        )
        page_after = planning_page.inspect_planning_page_state(
            iso, mode="workspace_preview", _projection=proj_after,
        )
        ptrs_after = {
            rel: (codec.raw_digest(raw) if (raw := _read_bytes(iso, rel, optional=True)) is not None else None)
            for rel in PROTECTED_KNOWLEDGE_POINTERS
        }
        cat_rec_after = next(
            (r for r in (proj_after.get("records") or []) if isinstance(r, dict) and r.get("path") == CATALOG_PATH),
            {},
        )
        cat_hex_expected = bind_comp["catalog_digest"].removeprefix("sha256:")
        page_canonical_aligned = (
            proj_after.get("ok") is True
            and page_after.get("ok") is True
            and page_before.get("ok") is True
            and (proj_after.get("catalog") or {}).get("revision") == bind_comp["catalog_revision"]
            and (page_after.get("catalog") or {}).get("revision") == bind_comp["catalog_revision"]
            and (proj_after.get("catalog") or {}).get("revision") != (proj_before.get("catalog") or {}).get("revision")
            and cat_hex_expected in str(cat_rec_after.get("digest", ""))
            and (proj_after.get("invariants") or {}).get("pointers_advanced") is False
            and ptrs_before == ptrs_after
        )

        checks = {
            "affected_task_input_set_invalidated": task_input_set_invalidated,
            "affected_chapter5_readiness_invalidated": ch5_readiness_invalidated,
            "affected_flow_scope_invalidated": affected_scope_invalidated,
            "unaffected_flow_same_snapshot_reusable": unaffected_flow_reusable,
            "stale_reward_runtime_verdict_blocked": stale_reward_verdict_blocked,
            "cross_snapshot_splicing_rejected": cross_snapshot_splicing_rejected,
            "partial_or_single_flow_cannot_claim_full_mvg": partial_cannot_claim_full_mvg,
            "knowledge_and_planning_page_aligned_to_canonical_catalog": page_canonical_aligned,
        }
        return {
            "ok": all(checks.values()),
            "checks": checks,
            "details": {
                "before_task_134_input_set_digest": base_is_134.get("input_set_digest"),
                "after_task_134_input_set_digest": post_is_134.get("input_set_digest"),
                "chapter5_readiness_invalidation_reason": rdy_fresh_reason,
                "before_reward_scope_id": reval.get("old_scope_id"),
                "after_reward_scope_id": reval.get("replacement_scope_id"),
                "retained_prior_conclusions": reval.get("retained_prior_conclusions"),
                "invalidated_prior_conclusions": reval.get("invalidated_prior_conclusions"),
                "cross_snapshot_verdict_reason": verdict_cross_snap.get("reason"),
                "partial_full_mvg_verdict_reason": verdict_partial_full.get("reason"),
                "canonical_catalog_digest_after_comp": bind_comp["catalog_digest"],
                "publish_pointers_unchanged": ptrs_before == ptrs_after,
            },
        }
    finally:
        if own_td is not None:
            own_td.cleanup()


def _parse_sprint_status(root: Path) -> dict[str, Any]:
    """Parse _bmad-output/implementation-artifacts/b-route/sprint-status.yaml development_status deterministically."""
    raw = _read_bytes(root, SPRINT_STATUS_PATH, optional=True)
    if raw is None:
        return {
            "present": False,
            "raw_digest": None,
            "statuses": {},
        }
    text = raw.decode("utf-8-sig")
    statuses: dict[str, str] = {}
    in_dev = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "development_status:":
            in_dev = True
            continue
        if in_dev:
            if not line.startswith((" ", "\t")):
                in_dev = False
                continue
            if ":" in stripped:
                key, val = stripped.split(":", 1)
                statuses[key.strip()] = val.strip().strip("'\"")
    return {
        "present": True,
        "raw_digest": codec.raw_digest(raw),
        "statuses": statuses,
    }


def _check_godot_dotnet_sdk_target(root: Path) -> dict[str, Any]:
    """Inspect NewRouge.csproj (or GodotGame.csproj / Game.Godot/GodotGame.csproj) for Godot.NET.Sdk/4.5.1."""
    csproj_rel = "NewRouge.csproj"
    raw = _read_bytes(root, csproj_rel, optional=True)
    if raw is None:
        for cand in ("GodotGame.csproj", "Game.Godot/GodotGame.csproj"):
            raw = _read_bytes(root, cand, optional=True)
            if raw is not None:
                csproj_rel = cand
                break
    if raw is None:
        return {
            "csproj_path": None,
            "sdk_4_5_1_declared": False,
            "raw_digest": None,
        }
    text = raw.decode("utf-8-sig", errors="replace")
    return {
        "csproj_path": csproj_rel,
        "sdk_4_5_1_declared": "Godot.NET.Sdk/4.5.1" in text,
        "raw_digest": codec.raw_digest(raw),
    }


def _extract_ac_br_locators(evidence_doc: dict[str, Any]) -> tuple[list[str], dict[str, dict[str, Any]], list[str]]:
    """Verify all 23 AC-BR-01..23 entries exist with non-empty source and positive/negative locators."""
    expected_ids = [f"AC-BR-{idx:02d}" for idx in range(1, 24)]
    by_id: dict[str, dict[str, Any]] = {}
    issues: list[str] = []
    entries = evidence_doc.get("ac_br_audit")
    if not isinstance(entries, list):
        return expected_ids, {}, ["ac_br_audit_not_list"]
    for item in entries:
        if not isinstance(item, dict):
            continue
        ac_id = item.get("ac_id")
        if type(ac_id) is str:
            by_id[ac_id] = item

    locators: dict[str, dict[str, Any]] = {}
    for ac_id in expected_ids:
        item = by_id.get(ac_id)
        if item is None:
            issues.append(f"missing:{ac_id}")
            continue
        src_ref = item.get("source_ref")
        pos_refs = item.get("positive_evidence_refs")
        neg_refs = item.get("negative_or_boundary_evidence_refs")
        if type(src_ref) is not str or not src_ref.strip():
            issues.append(f"empty_source_ref:{ac_id}")
        if not isinstance(pos_refs, list) or not pos_refs:
            issues.append(f"empty_positive_refs:{ac_id}")
        if not isinstance(neg_refs, list) or not neg_refs:
            issues.append(f"empty_negative_refs:{ac_id}")
        locators[ac_id] = {
            "source_ref": src_ref,
            "applicability": item.get("applicability"),
            "positive_count": len(pos_refs) if isinstance(pos_refs, list) else 0,
            "negative_count": len(neg_refs) if isinstance(neg_refs, list) else 0,
            "primary_positive_ref": pos_refs[0] if isinstance(pos_refs, list) and pos_refs else None,
        }
    return expected_ids, locators, issues


def _story_evidence_refs() -> dict[str, list[str]]:
    return {
        "4.9": [
            "docs/workflows/b-route-consumer-alignment.md",
            "scripts/python/_b_route_consumer_alignment.py",
            "scripts/python/audit_b_route_consumer_alignment.py",
        ],
        "4.10": [
            "docs/workflows/b-route-e2e-fault-matrix.md",
            "scripts/python/_b_route_e2e_fault_matrix.py",
            "scripts/python/verify_b_route_e2e_fault_matrix.py",
        ],
        "5.1": [
            "docs/workflows/b-route-reward-scope-inventory.md",
            "docs/planning/b-route/reward-scope-baseline.v1.json",
            "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md",
        ],
        "5.2": [
            "docs/workflows/b-route-reward-no-task-adoption.md",
            "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json",
            PLAN_1_REL,
        ],
        "5.3": [
            "docs/workflows/b-route-reward-incremental-binding.md",
            "docs/planning/b-route/commits/OP-reward-53-3c-20261128.json",
            "docs/planning/b-route/commits/OP-reward-53-ch4-20261128.json",
            "docs/planning/b-route/commits/OP-reward-53-s5-20261128.json",
        ],
        "5.4": [
            "docs/workflows/b-route-reward-core-commands.md",
            "Game.Core/Services/Reward/RewardProductionStateOwner.cs",
            "Game.Core/Services/Reward/RewardPresentationSnapshot.cs",
            "Game.Core/Services/Reward/RewardProductionCommandService.cs",
        ],
        "5.5": [
            "docs/workflows/b-route-reward-thin-adapter.md",
            "Game.Godot/Scenes/Reward.tscn",
            "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs",
            "Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs",
        ],
        "5.6": [
            "docs/workflows/b-route-reward-continue-recovery.md",
            "Game.Core.Tests/Services/Reward/RewardContinueBoundaryRecoveryTests.cs",
            "Tests.Godot/tests/Scenes/Reward/test_reward_continue_and_reentry_boundary.gd",
        ],
        "5.7": [
            "docs/workflows/b-route-reward-dual-path-evidence.md",
            REWARD_EVIDENCE_PATH,
            BINDING_5_REL,
        ],
        "5.8": [
            "docs/workflows/b-route-default-switch.md",
            SWITCH_RECORD_PATH,
            SWITCH_COMMIT_PATH,
            POLICY_PATH,
        ],
        "5.9": [
            "docs/workflows/b-route-a-exit-gate.md",
            "scripts/python/_b_route_a_exit_gate.py",
            "scripts/python/check_b_route_a_exit_gate.py",
        ],
        "5.10": [
            "docs/workflows/b-route-a-revocation.md",
            "scripts/python/_b_route_a_revocation.py",
            "scripts/python/revoke_b_route_a_compatibility.py",
        ],
        "5.11": [
            OWNING_DOC_PATH,
            CLOSEOUT_SUMMARY_PATH,
            "scripts/python/_b_route_migration_closeout.py",
            "scripts/python/verify_b_route_migration_closeout.py",
        ],
    }


_SW_VERIFY_CACHE: dict[str, dict[str, Any]] = {}


def _collect_live_closeout_state(root_path: Path) -> dict[str, Any]:
    """Read live governance, Story 5.7-5.10 records, observability invariants, and sprint status."""
    pol_raw, pol_doc = _read_json(root_path, POLICY_PATH, optional=True)
    orig_raw, orig_doc = _read_json(root_path, ORIGINS_PATH, optional=True)
    cat_raw, cat_doc = _read_json(root_path, CATALOG_PATH, optional=True)
    sw_rec_raw, sw_rec_doc = _read_json(root_path, SWITCH_RECORD_PATH, optional=True)
    sw_com_raw, sw_com_doc = _read_json(root_path, SWITCH_COMMIT_PATH, optional=True)
    ev_raw, ev_doc = _read_json(root_path, REWARD_EVIDENCE_PATH, optional=True)
    base_raw, base_doc = _read_json(root_path, REWARD_BASELINE_PATH, optional=True)
    adr_raw = _read_bytes(root_path, ADR_0040_PATH, optional=True)
    master_raw, master_doc = _read_json(root_path, a_exit_gate.TRIPLET["master"], optional=True)
    back_raw = _read_bytes(root_path, a_exit_gate.TRIPLET["back"], optional=True)
    gp_raw = _read_bytes(root_path, a_exit_gate.TRIPLET["gameplay"], optional=True)
    snap_raw = _read_bytes(root_path, SNAPSHOT_REL, optional=True)
    snapshot_present = snap_raw is not None

    eg = a_exit_gate.evaluate_a_exit_eligibility(root_path)
    s510 = a_revocation.evaluate_story_5_10_completion(root_path)
    obs = observability.build_b_route_observability_report(root_path)
    sprint = _parse_sprint_status(root_path)
    sdk_info = _check_godot_dotnet_sdk_target(root_path)

    sub_diags: list[dict[str, Any]] = []
    try:
        records.published_bundle(root_path, task_join=commit._task_join(root_path))
        bundle_res: dict[str, Any] = {"ok": True}
    except codec.CodecError as err:
        d = err.diagnostic.to_dict()
        sub_diags.append(d)
        bundle_res = {"ok": False, "diagnostics": [d]}

    def _safe_subcall(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            res = fn(*args, **kwargs)
            if not res.get("ok"):
                sub_diags.extend(res.get("diagnostics") or [])
            return res
        except codec.CodecError as err:
            d = err.diagnostic.to_dict()
            sub_diags.append(d)
            return {"ok": False, "diagnostics": [d]}

    dp_ver = _safe_subcall(dual_path.verify_reward_dual_path_evidence, root_path)
    ca_ver = _safe_subcall(alignment.audit_b_route_consumer_alignment, root_path)
    sw_key = codec.canonical_digest([
        *(None if b is None else codec.raw_digest(b) for b in (
            pol_raw, orig_raw, cat_raw, sw_rec_raw, sw_com_raw, ev_raw,
            base_raw, adr_raw, master_raw, back_raw, gp_raw, snap_raw,
        )),
        bool(bundle_res.get("ok")),
        bool(dp_ver.get("ok")),
        bool(ca_ver.get("ok")),
    ])
    if sw_key in _SW_VERIFY_CACHE:
        sw_ver = deepcopy(_SW_VERIFY_CACHE[sw_key])
        if not sw_ver.get("ok"):
            sub_diags.extend(sw_ver.get("diagnostics") or [])
    else:
        sw_ver = _safe_subcall(default_switch.verify_default_switch, root_path, run_isolated_probes=False)
        _SW_VERIFY_CACHE[sw_key] = deepcopy(sw_ver)
    a_exit_delivered = bool(
        (root_path / "scripts/python/_b_route_a_exit_gate.py").is_file()
        and (root_path / "scripts/python/check_b_route_a_exit_gate.py").is_file()
        and eg.get("ok") is True
    )

    return {
        "pol_raw": pol_raw,
        "pol_doc": pol_doc,
        "orig_raw": orig_raw,
        "orig_doc": orig_doc,
        "cat_raw": cat_raw,
        "cat_doc": cat_doc,
        "sw_rec_raw": sw_rec_raw,
        "sw_rec_doc": sw_rec_doc,
        "sw_com_raw": sw_com_raw,
        "sw_com_doc": sw_com_doc,
        "ev_raw": ev_raw,
        "ev_doc": ev_doc,
        "base_raw": base_raw,
        "base_doc": base_doc,
        "adr_raw": adr_raw,
        "master_raw": master_raw,
        "master_doc": master_doc,
        "snapshot_present": snapshot_present,
        "eg": eg,
        "s510": s510,
        "obs": obs,
        "sprint": sprint,
        "sdk_info": sdk_info,
        "bundle_res": bundle_res,
        "sw_ver": sw_ver,
        "dp_ver": dp_ver,
        "ca_ver": ca_ver,
        "sub_diags": sub_diags,
        "a_exit_gate_delivered": a_exit_delivered,
    }


def _build_summary_from_state(state: dict[str, Any]) -> dict[str, Any]:
    """Construct 100% deterministic migration closeout summary (zero volatile timestamps or run floats)."""
    pol_raw = state["pol_raw"]
    pol_doc = state["pol_doc"] if isinstance(state["pol_doc"], dict) else {}
    orig_raw = state["orig_raw"]
    orig_doc = state["orig_doc"] if isinstance(state["orig_doc"], dict) else {}
    cat_raw = state["cat_raw"]
    cat_doc = state["cat_doc"] if isinstance(state["cat_doc"], dict) else {}
    sw_rec_raw = state["sw_rec_raw"]
    sw_rec_doc = state["sw_rec_doc"] if isinstance(state["sw_rec_doc"], dict) else {}
    sw_com_raw = state["sw_com_raw"]
    ev_raw = state["ev_raw"]
    ev_doc = state["ev_doc"] if isinstance(state["ev_doc"], dict) else {}
    base_raw = state["base_raw"]
    adr_raw = state["adr_raw"]
    master_doc = state["master_doc"] if isinstance(state["master_doc"], dict) else {}
    eg = state["eg"]
    s510 = state["s510"]
    obs = state["obs"]
    sprint = state["sprint"]
    sdk_info = state["sdk_info"]

    sb = pol_doc.get("switch_boundary") if isinstance(pol_doc.get("switch_boundary"), dict) else {}
    frozen_refs = pol_doc.get("frozen_a_refs") if isinstance(pol_doc.get("frozen_a_refs"), list) else []
    frozen_snap_path = None
    frozen_snap_digest = None
    if frozen_refs and isinstance(frozen_refs[0], dict):
        files = frozen_refs[0].get("files")
        if isinstance(files, list) and files and isinstance(files[0], dict):
            frozen_snap_path = files[0].get("path")
            frozen_snap_digest = files[0].get("raw_digest")

    master_tasks = ((master_doc.get("master") or {}).get("tasks") or []) if isinstance(master_doc, dict) else []
    b_task_ids = sorted(
        row["task_id"]
        for row in (orig_doc.get("tasks") or [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    )
    total_tasks = len(master_tasks)
    legacy_a_count = sum(
        1 for row in master_tasks
        if isinstance(row, dict) and type(row.get("id")) is int and row["id"] not in set(b_task_ids)
    )

    ev_env = ev_doc.get("environment_and_snapshot") if isinstance(ev_doc.get("environment_and_snapshot"), dict) else {}
    ev_lineage = ev_doc.get("dual_path_lineage") if isinstance(ev_doc.get("dual_path_lineage"), dict) else {}
    ev_pre = ev_doc.get("pre_switch_review_summary") if isinstance(ev_doc.get("pre_switch_review_summary"), dict) else {}
    ev_timing = ev_pre.get("timing_and_dispatches") if isinstance(ev_pre.get("timing_and_dispatches"), dict) else {}
    ev_quality = ev_pre.get("quality_and_verdict_gates") if isinstance(ev_pre.get("quality_and_verdict_gates"), dict) else {}
    ev_rem = ev_pre.get("remaining_obligations_before_flow_or_milestone_completion")
    ev_rem_ids = [
        item.get("id")
        for item in (ev_rem if isinstance(ev_rem, list) else [])
        if isinstance(item, dict) and type(item.get("id")) is str
    ]
    expected_ac_ids, ac_locators, _ac_issues = _extract_ac_br_locators(ev_doc)

    eg_counts = eg.get("counts") if isinstance(eg.get("counts"), dict) else {}
    s510_reqs = s510.get("requirements") if isinstance(s510.get("requirements"), dict) else {}
    req1_sat = bool((s510_reqs.get("policy_revocation_committed") or {}).get("satisfied"))
    req2_sat = bool((s510_reqs.get("legacy_write_code_cleanup_verified") or {}).get("satisfied"))
    req3_sat = bool((s510_reqs.get("historical_read_access_verified") or {}).get("satisfied"))

    obs_timing = obs.get("timing_and_cost_summary") if isinstance(obs.get("timing_and_cost_summary"), dict) else {}
    obs_inv = obs.get("invariants") if isinstance(obs.get("invariants"), dict) else {}
    obs_qf = obs.get("quality_floor") if isinstance(obs.get("quality_floor"), dict) else {}

    statuses = sprint.get("statuses") if isinstance(sprint.get("statuses"), dict) else {}
    s510_sprint = statuses.get(STORY_5_10_KEY)
    epic5_sprint = statuses.get("epic-5")
    tracked_story_keys = (
        "4-9-对齐全部生产者消费者与治理文档",
        "4-10-在windows故障与共享变更下核对端到端结论",
        "5-1-固定奖励真实变更与存量复用边界",
        "5-2-在无变更task时正式采纳奖励规划",
        "5-3-以存量增量路径承接真实任务和实施绑定",
        "5-4-实现奖励受控生产命令与只读状态边界",
        "5-5-将原生reward场景接入必要c-薄适配",
        "5-6-使奖励重入与continue沿既有存档边界恢复",
        "5-7-以windows真实输入完成奖励双路径取证",
        "5-8-在证据齐备后切换新增需求默认入口为b",
        "5-9-核对a退出资格并交付统一门禁能力",
    )

    default_b_switched = bool(
        sb.get("default_route") == "B"
        and pol_doc.get("policy_revision") == 2
        and sw_rec_doc.get("operation_id") == default_switch.DEFAULT_OPERATION_ID
    )
    reward_runtime_verified = bool(
        ev_env.get("run1_runtime_verified") is True
        and ev_env.get("run2_runtime_verified") is True
        and ev_env.get("godot_genuine") is True
        and ev_env.get("dotnet_genuine") is True
        and ev_env.get("protocol_fixture_only") is False
        and ev_env.get("windows_os_proves_os_mouse_input") is False
    )
    reward_manual_pending = bool(
        ev_quality.get("manual_pending") is True
        and "manual:reward-visual-and-feel-signoff" in ev_rem_ids
    )
    reward_flow_completed = bool(ev_quality.get("flow_completed"))
    cumulative_full_mvg_completed = bool(ev_quality.get("cumulative_full_mvg_completed"))
    story_5_10_completed = bool(s510.get("story_5_10_completed"))
    epic_5_overall_completed = bool(
        default_b_switched
        and story_5_10_completed
        and reward_flow_completed
        and cumulative_full_mvg_completed
    )

    a_exit_delivered = bool(state.get("a_exit_gate_delivered"))
    live_a_exit_status = eg.get("eligibility_status")
    return {
        "schema_version": SUMMARY_SCHEMA_VERSION,
        "story_key": STORY_KEY,
        "default_b_for_new_work_switched": default_b_switched,
        "a_exit_gate_delivered": a_exit_delivered,
        "live_a_exit_eligibility": live_a_exit_status,
        "a_write_revoked": req1_sat,
        "legacy_write_code_cleaned": req2_sat,
        "story_5_10_status": s510.get("story_5_10_status", "blocked"),
        "historical_read_access_valid": req3_sat,
        "reward_dual_path_runtime_verified": reward_runtime_verified,
        "reward_manual_visual_feel_pending": reward_manual_pending,
        "reward_flow_completed": reward_flow_completed,
        "cumulative_full_mvg_completed": cumulative_full_mvg_completed,
        "epic_5_overall_completed": epic_5_overall_completed,
        "epic_5_sprint_status_required": "in-progress" if not epic_5_overall_completed else "done",
        "policy_switch_handoff": {
            "operation_id": sw_rec_doc.get("operation_id"),
            "policy_revision": pol_doc.get("policy_revision"),
            "default_route": sb.get("default_route"),
            "a_write_allowed": sb.get("a_write_allowed"),
            "allowed_a_operations": list(sb.get("allowed_a_operations") or []),
            "policy_raw_digest": codec.raw_digest(pol_raw) if pol_raw is not None else None,
            "catalog_revision": cat_doc.get("revision"),
            "catalog_raw_digest": codec.raw_digest(cat_raw) if cat_raw is not None else None,
            "origins_revision": orig_doc.get("revision"),
            "origins_raw_digest": codec.raw_digest(orig_raw) if orig_raw is not None else None,
            "switch_record_raw_digest": codec.raw_digest(sw_rec_raw) if sw_rec_raw is not None else None,
            "switch_commit_raw_digest": codec.raw_digest(sw_com_raw) if sw_com_raw is not None else None,
            "adr_0040_raw_digest": codec.raw_digest(adr_raw) if adr_raw is not None else None,
            "preserved_b_task_ids": b_task_ids,
        },
        "a_exit_and_revocation_handoff": {
            "a_exit_gate_delivered": a_exit_delivered,
            "live_a_exit_eligibility": live_a_exit_status,
            "a_exit_allowed": bool(eg.get("allowed")),
            "snapshot_present_in_workspace": bool(state["snapshot_present"]),
            "total_taskmaster_tasks": total_tasks,
            "b_origin_task_count": len(b_task_ids),
            "total_legacy_a_count": legacy_a_count,
            "expected_frozen_a_count": eg_counts.get("expected_frozen_a_count"),
            "active_a_count": eg_counts.get("active_a_count"),
            "historical_evidence_not_proven_count": eg_counts.get("historical_evidence_not_proven_count"),
            "frozen_a_snapshot_ref": frozen_snap_path,
            "frozen_a_snapshot_raw_digest": frozen_snap_digest,
            "story_5_10_completed": story_5_10_completed,
            "story_5_10_status": s510.get("story_5_10_status", "blocked"),
            "story_5_10_incomplete_requirements": list(s510.get("incomplete_requirements") or []),
            "a_write_revoked": req1_sat,
            "legacy_write_code_cleaned": req2_sat,
            "historical_read_access_valid": req3_sat,
            "gate_5_9_pass_substitutes_for_5_10": False,
            "story_5_11_waives_story_5_10": False,
        },
        "reward_dual_path_handoff": {
            "evidence_path": REWARD_EVIDENCE_PATH,
            "evidence_raw_digest": codec.raw_digest(ev_raw) if ev_raw is not None else None,
            "baseline_path": REWARD_BASELINE_PATH,
            "baseline_raw_digest": codec.raw_digest(base_raw) if base_raw is not None else None,
            "plan_id": ev_lineage.get("plan_id"),
            "single_flow_id": ev_lineage.get("single_flow_id"),
            "logical_flow_key": ev_lineage.get("logical_flow_key"),
            "environment": {
                "os_platform": ev_env.get("os_platform"),
                "godot_version": ev_env.get("godot_version"),
                "godot_genuine": bool(ev_env.get("godot_genuine")),
                "dotnet_version": ev_env.get("dotnet_version"),
                "dotnet_genuine": bool(ev_env.get("dotnet_genuine")),
                "csproj_path": sdk_info.get("csproj_path"),
                "godot_net_sdk_4_5_1_declared": bool(sdk_info.get("sdk_4_5_1_declared")),
                "protocol_fixture_only": bool(ev_env.get("protocol_fixture_only")),
                "windows_os_proves_os_mouse_input": bool(ev_env.get("windows_os_proves_os_mouse_input")),
            },
            "ac_br_count": len(ac_locators),
            "ac_br_ids": expected_ac_ids,
            "ac_br_locators": ac_locators,
            "manual_pending_obligation_id": "manual:reward-visual-and-feel-signoff",
            "reward_dual_path_runtime_verified": reward_runtime_verified,
            "reward_manual_visual_feel_pending": reward_manual_pending,
            "reward_flow_completed": reward_flow_completed,
            "cumulative_full_mvg_completed": cumulative_full_mvg_completed,
        },
        "observability_handoff": {
            "billed_cost": obs_timing.get("billed_cost", "unknown"),
            "speedup_or_cost_gate_enforced": bool(
                obs_inv.get("speedup_gate_enforced") or obs_inv.get("cost_reduction_gate_enforced")
            ),
            "second_state_machine_created": bool(obs_inv.get("second_state_machine")),
            "process_metrics_can_offset_quality_floor": bool(obs_qf.get("process_metrics_can_offset")),
            "reward_run1_elapsed_seconds": ev_timing.get("run1_elapsed_seconds"),
            "reward_run1_observed_dispatches": ev_timing.get("run1_observed_dispatches"),
            "reward_run2_elapsed_seconds": ev_timing.get("run2_elapsed_seconds"),
            "reward_run2_observed_dispatches": ev_timing.get("run2_observed_dispatches"),
            "reward_run2_reused_test_count": ev_timing.get("run2_reused_test_count"),
            "reward_run2_build_reuse_count": ev_timing.get("run2_build_reuse_count"),
            "rework_returns_count": ev_timing.get("rework_returns_count"),
        },
        "sprint_status_truth": {
            "path": SPRINT_STATUS_PATH,
            "present": bool(sprint.get("present")),
            "story_statuses": {k: statuses.get(k) for k in tracked_story_keys},
            "story_5_10_status": s510_sprint,
            "epic_5_status": epic5_sprint,
            "epic_5_sprint_status_required": "in-progress",
        },
        "remaining_responsibilities": [
            {
                "id": "story-5-10:a-exit-and-legacy-write-cleanup",
                "owner": "story_5_10",
                "status": "blocked",
                "blocks": ["a_write_revoked", "legacy_write_code_cleaned", "epic_5_overall_completed"],
                "description": "133 frozen legacy-A tasks (46 active A + 87 historical_evidence_not_proven) must be resolved before Story 5.10 policy revocation and normal code cleanup.",
            },
            {
                "id": "manual:reward-visual-and-feel-signoff",
                "owner": "human_reviewer",
                "status": "pending",
                "blocks": ["reward_flow_completed", "cumulative_full_mvg_completed"],
                "description": "Independent human visual, localization, and feel signoff on native Game.Godot/Scenes/Reward.tscn.",
            },
            {
                "id": "m1-full:cumulative-flows-and-non-done-tasks",
                "owner": "cumulative_milestone_owner",
                "status": "pending",
                "blocks": ["cumulative_full_mvg_completed", "whole_game_accepted"],
                "description": "Full cumulative MVG verification across all m1-full Flows on clean committed HEAD.",
            },
        ],
        "story_evidence_refs": _story_evidence_refs(),
        "invariants": {
            **STATIC_INVARIANTS,
            "default_b_for_new_work_switched": default_b_switched,
            "a_exit_gate_delivered": a_exit_delivered,
            "a_write_revoked": req1_sat,
            "legacy_write_code_cleaned": req2_sat,
            "historical_read_access_valid": req3_sat,
            "reward_dual_path_runtime_verified": reward_runtime_verified,
            "reward_manual_visual_feel_pending": reward_manual_pending,
            "reward_flow_completed": reward_flow_completed,
            "cumulative_full_mvg_completed": cumulative_full_mvg_completed,
            "story_5_10_hidden_or_waived": False,
        },
    }


def build_migration_closeout_summary(root: Path | str) -> dict[str, Any]:
    """Build deterministic Story 5.11 migration closeout summary for docs/planning/b-route/migration-closeout.v1.json."""
    root_path = observability._validate_root(root)
    state = _collect_live_closeout_state(root_path)
    return _build_summary_from_state(state)


def write_migration_closeout_summary(root: Path | str) -> tuple[Path, dict[str, Any]]:
    """Explicitly write deterministic docs/planning/b-route/migration-closeout.v1.json (only under --write-summary)."""
    root_path = observability._validate_root(root)
    state = _collect_live_closeout_state(root_path)
    if not state["snapshot_present"]:
        _fail(
            codec.ReasonCode.FILE_NOT_FOUND,
            "existing frozen-A protection snapshot before --write-summary",
            SNAPSHOT_REL,
            entity_id=SNAPSHOT_REL,
            resume_ref=SNAPSHOT_REL,
            stage=codec.Stage.PATH,
        )
    summary = _build_summary_from_state(state)
    live_checks, diags, _ = _verify_live_reconciliation(
        root_path, state, summary, verify_committed_summary=False,
    )
    if not all(live_checks.values()):
        if diags:
            first = diags[0]
            raise codec.CodecError(codec.Diagnostic(
                codec.ReasonCode(first["reason_code"]),
                codec.Stage(first["stage"]),
                first.get("entity_id"),
                first.get("expected"),
                first.get("actual"),
                first.get("resume_ref"),
            ))
        _fail(codec.ReasonCode.CONFLICT, "all live reconciliation checks passing before --write-summary", live_checks)
    target = journal._operation_path(root_path, CLOSEOUT_SUMMARY_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        observability._check_ancestors_no_reparse(root_path, target)
        tmp = target.with_name(target.name + ".tmp")
        inventory.no_reparse(tmp)
    except ValueError as exc:
        _fail(
            codec.ReasonCode.UNSAFE_PATH,
            "non-reparse summary target path",
            str(exc)[:200],
            entity_id=CLOSEOUT_SUMMARY_PATH,
            resume_ref=CLOSEOUT_SUMMARY_PATH,
            stage=codec.Stage.PATH,
        )
    data = (json.dumps(summary, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    with open(tmp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, target)
    return target, summary


def _strip_snapshot_only_fields(summary_doc: dict[str, Any]) -> dict[str, Any]:
    """Strip only the gitignored snapshot.json-dependent runtime fields for clean-clone tracked comparison."""
    cleaned = deepcopy(summary_doc)
    cleaned.pop("live_a_exit_eligibility", None)
    handoff = cleaned.get("a_exit_and_revocation_handoff")
    if isinstance(handoff, dict):
        for key in (
            "live_a_exit_eligibility",
            "snapshot_present_in_workspace",
            "expected_frozen_a_count",
            "active_a_count",
            "historical_evidence_not_proven_count",
        ):
            handoff.pop(key, None)
    return cleaned


def _verify_live_reconciliation(
    root_path: Path,
    state: dict[str, Any],
    fresh_summary: dict[str, Any],
    *,
    verify_committed_summary: bool,
) -> tuple[dict[str, bool], list[dict[str, Any]], dict[str, Any]]:
    """AC-4 & AC-5: Honest live migration closeout reconciliation and committed summary check."""
    diagnostics: list[dict[str, Any]] = list(state.get("sub_diags") or [])
    pol_raw, pol_doc = state["pol_raw"], state["pol_doc"]
    orig_raw, orig_doc = state["orig_raw"], state["orig_doc"]
    cat_raw, cat_doc = state["cat_raw"], state["cat_doc"]
    sw_rec_doc = state["sw_rec_doc"]
    ev_doc = state["ev_doc"]
    eg = state["eg"]
    s510 = state["s510"]
    obs = state["obs"]
    sprint = state["sprint"]
    sdk_info = state["sdk_info"]

    # 1. Formal records + Story 5.8 default-B switch truth.
    formal_ok = False
    if (
        pol_raw is not None
        and orig_raw is not None
        and cat_raw is not None
        and isinstance(pol_doc, dict)
        and isinstance(orig_doc, dict)
        and isinstance(cat_doc, dict)
        and isinstance(sw_rec_doc, dict)
    ):
        pol_vr = records.validate_record(pol_raw, path=POLICY_PATH)
        orig_vr = records.validate_record(orig_raw, path=ORIGINS_PATH)
        cat_vr = records.validate_record(cat_raw, path=CATALOG_PATH)
        sb = pol_doc.get("switch_boundary") or {}
        pref = cat_doc.get("policy_ref") or {}
        formal_ok = bool(
            state["bundle_res"].get("ok") is True
            and state["sw_ver"].get("ok") is True
            and pol_vr.ok
            and orig_vr.ok
            and cat_vr.ok
            and pol_doc.get("policy_revision") == 2
            and sb.get("default_route") == "B"
            and sb.get("a_write_allowed") is True
            and pref.get("digest") == codec.raw_digest(pol_raw)
            and sw_rec_doc.get("operation_id") == default_switch.DEFAULT_OPERATION_ID
            and (sw_rec_doc.get("policy") or {}).get("raw_digest") == codec.raw_digest(pol_raw)
        )
    if not formal_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            POLICY_PATH,
            "valid Story 5.8 OP-b-route-default-switch-58 policy_revision=2 default_route=B a_write_allowed=true",
            fresh_summary.get("policy_switch_handoff"),
            POLICY_PATH,
        ))

    # 2. Story 5.7 Reward dual-path evidence + Windows + Godot.NET.Sdk 4.5.1 + C# + all 23 AC-BR-01..23 locators.
    ac_ids, ac_locators, ac_issues = _extract_ac_br_locators(ev_doc if isinstance(ev_doc, dict) else {})
    ev_env = (ev_doc.get("environment_and_snapshot") or {}) if isinstance(ev_doc, dict) else {}
    ev_pre = (ev_doc.get("pre_switch_review_summary") or {}) if isinstance(ev_doc, dict) else {}
    ev_q = ev_pre.get("quality_and_verdict_gates") or {}
    ev_rem = ev_pre.get("remaining_obligations_before_flow_or_milestone_completion") or []
    ev_rem_ids = [r.get("id") for r in ev_rem if isinstance(r, dict)]
    reward_ok = bool(
        state["dp_ver"].get("ok") is True
        and isinstance(ev_doc, dict)
        and ev_doc.get("schema_version") == dual_path.EVIDENCE_SCHEMA_VERSION
        and "Windows" in str(ev_env.get("os_platform", ""))
        and "4.5.1" in str(ev_env.get("godot_version", ""))
        and ev_env.get("godot_genuine") is True
        and ev_env.get("dotnet_genuine") is True
        and sdk_info.get("sdk_4_5_1_declared") is True
        and ev_env.get("protocol_fixture_only") is False
        and ev_env.get("windows_os_proves_os_mouse_input") is False
        and ev_env.get("run1_runtime_verified") is True
        and ev_env.get("run2_runtime_verified") is True
        and ev_q.get("manual_pending") is True
        and ev_q.get("flow_completed") is False
        and ev_q.get("cumulative_full_mvg_completed") is False
        and "manual:reward-visual-and-feel-signoff" in ev_rem_ids
        and len(ac_locators) == 23
        and not ac_issues
    )
    if not reward_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            REWARD_EVIDENCE_PATH,
            "valid Windows + Godot.NET.Sdk 4.5.1 + C# + 23 AC-BR-01..23 evidence with manual pending and flow_completed=false",
            {"ac_count": len(ac_locators), "ac_issues": ac_issues, "sdk_info": sdk_info},
            REWARD_EVIDENCE_PATH,
        ))

    # 3. Story 5.9 A-exit gate + Story 5.10 bounded block & 3-requirement completion truth.
    eg_counts = eg.get("counts") or {}
    if state["snapshot_present"]:
        gate_59_ok = bool(
            state["a_exit_gate_delivered"] is True
            and eg.get("ok") is True
            and eg.get("allowed") is False
            and eg.get("eligibility_status") == "blocked"
            and eg_counts.get("active_a_count") == 46
            and eg_counts.get("historical_evidence_not_proven_count") == 87
            and eg_counts.get("total_legacy_a_count") == 133
            and eg_counts.get("b_origin_task_count") == 2
        )
    else:
        gate_59_ok = bool(
            state["a_exit_gate_delivered"] is True
            and eg.get("ok") is True
            and eg.get("allowed") is False
            and eg.get("eligibility_status") in ("blocked", "unknown")
        )
    if not gate_59_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "story_5_9_a_exit_gate",
            "live A-exit gate blocked (46 active A + 87 historical_evidence_not_proven) or fail-closed unknown in clean clone",
            {"eligibility_status": eg.get("eligibility_status"), "allowed": eg.get("allowed"), "counts": eg_counts},
            POLICY_PATH,
        ))

    s510_reqs = s510.get("requirements") or {}
    story_510_ok = bool(
        s510.get("ok") is True
        and s510.get("story_5_10_completed") is False
        and s510.get("story_5_10_status") == "blocked"
        and s510.get("a_write_compatibility_retired") is False
        and (s510_reqs.get("policy_revocation_committed") or {}).get("satisfied") is False
        and (s510_reqs.get("legacy_write_code_cleanup_verified") or {}).get("satisfied") is False
        and (s510_reqs.get("historical_read_access_verified") or {}).get("satisfied") is True
    )
    if not story_510_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            STORY_5_10_KEY,
            "Story 5.10 honestly blocked (a_write_revoked=false, legacy_write_code_cleaned=false, historical_read_access_valid=true)",
            s510,
            SPRINT_STATUS_PATH,
        ))

    # 4. Story 4.8 observability invariants (billed_cost="unknown", zero speedup/cost gate, zero 2nd state machine).
    obs_timing = obs.get("timing_and_cost_summary") or {}
    obs_inv = obs.get("invariants") or {}
    obs_qf = obs.get("quality_floor") or {}
    observability_ok = bool(
        obs_timing.get("billed_cost") == "unknown"
        and obs_inv.get("speedup_gate_enforced") is False
        and obs_inv.get("cost_reduction_gate_enforced") is False
        and obs_inv.get("second_state_machine") is False
        and obs_qf.get("process_metrics_can_offset") is False
    )
    if not observability_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "b_route_observability",
            "billed_cost=unknown, speedup_or_cost_gate_enforced=false, second_state_machine_created=false",
            {"billed_cost": obs_timing.get("billed_cost"), "invariants": obs_inv},
            None,
        ))

    # 5. sprint-status.yaml MUST keep 5-10=blocked and epic-5=in-progress (fail closed on premature done!).
    statuses = sprint.get("statuses") or {}
    sprint_5_10 = statuses.get(STORY_5_10_KEY)
    sprint_epic_5 = statuses.get("epic-5")
    prereq_stories_ok = all(
        statuses.get(k) == "done"
        for k in (
            "4-9-对齐全部生产者消费者与治理文档",
            "4-10-在windows故障与共享变更下核对端到端结论",
            "5-1-固定奖励真实变更与存量复用边界",
            "5-2-在无变更task时正式采纳奖励规划",
            "5-3-以存量增量路径承接真实任务和实施绑定",
            "5-4-实现奖励受控生产命令与只读状态边界",
            "5-5-将原生reward场景接入必要c-薄适配",
            "5-6-使奖励重入与continue沿既有存档边界恢复",
            "5-7-以windows真实输入完成奖励双路径取证",
            "5-8-在证据齐备后切换新增需求默认入口为b",
            "5-9-核对a退出资格并交付统一门禁能力",
        )
    )
    sprint_ok = bool(
        sprint.get("present") is True
        and sprint_5_10 == "blocked"
        and sprint_epic_5 == "in-progress"
        and prereq_stories_ok
    )
    if not sprint_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            SPRINT_STATUS_PATH,
            "sprint-status.yaml keeps 5-10=blocked, epic-5=in-progress, and 4.9/4.10/5.1-5.9=done",
            {
                "present": sprint.get("present"),
                "story_5_10_status": sprint_5_10,
                "epic_5_status": sprint_epic_5,
                "prereq_stories_ok": prereq_stories_ok,
            },
            SPRINT_STATUS_PATH,
        ))

    # 6. Committed docs/planning/b-route/migration-closeout.v1.json parity check.
    committed_ok = True
    committed_detail: dict[str, Any] = {"checked": verify_committed_summary}
    if verify_committed_summary:
        committed_ok = False
        comm_raw, comm_doc = _read_json(root_path, CLOSEOUT_SUMMARY_PATH, optional=True)
        if comm_raw is None or not isinstance(comm_doc, dict):
            diagnostics.append(_diag(
                codec.ReasonCode.FILE_NOT_FOUND,
                codec.Stage.BUNDLE,
                CLOSEOUT_SUMMARY_PATH,
                "committed docs/planning/b-route/migration-closeout.v1.json",
                "missing_or_invalid",
                CLOSEOUT_SUMMARY_PATH,
            ))
        else:
            committed_detail["committed_raw_digest"] = codec.raw_digest(comm_raw)
            committed_detail["committed_canonical_digest"] = codec.canonical_digest(comm_doc)
            committed_detail["fresh_canonical_digest"] = codec.canonical_digest(fresh_summary)
            honest_committed_flags = bool(
                comm_doc.get("schema_version") == SUMMARY_SCHEMA_VERSION
                and comm_doc.get("default_b_for_new_work_switched") is True
                and comm_doc.get("a_exit_gate_delivered") is True
                and comm_doc.get("live_a_exit_eligibility") == "blocked"
                and comm_doc.get("a_write_revoked") is False
                and comm_doc.get("legacy_write_code_cleaned") is False
                and comm_doc.get("story_5_10_status") == "blocked"
                and comm_doc.get("historical_read_access_valid") is True
                and comm_doc.get("reward_dual_path_runtime_verified") is True
                and comm_doc.get("reward_manual_visual_feel_pending") is True
                and comm_doc.get("reward_flow_completed") is False
                and comm_doc.get("cumulative_full_mvg_completed") is False
                and comm_doc.get("epic_5_overall_completed") is False
                and comm_doc.get("epic_5_sprint_status_required") == "in-progress"
            )
            if state["snapshot_present"]:
                parity_ok = codec.canonical_digest(comm_doc) == codec.canonical_digest(fresh_summary)
            else:
                comm_h = comm_doc.get("a_exit_and_revocation_handoff") or {}
                parity_ok = (
                    codec.canonical_digest(_strip_snapshot_only_fields(comm_doc))
                    == codec.canonical_digest(_strip_snapshot_only_fields(fresh_summary))
                    and comm_h.get("live_a_exit_eligibility") == "blocked"
                    and comm_h.get("active_a_count") == 46
                    and comm_h.get("historical_evidence_not_proven_count") == 87
                    and comm_h.get("total_legacy_a_count") == 133
                    and comm_h.get("a_exit_allowed") is False
                )
            committed_ok = bool(honest_committed_flags and parity_ok)
            committed_detail["honest_committed_flags"] = honest_committed_flags
            committed_detail["parity_ok"] = parity_ok
            if not committed_ok:
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.BUNDLE,
                    CLOSEOUT_SUMMARY_PATH,
                    "committed migration-closeout.v1.json matching live deterministic state and honest flags",
                    committed_detail,
                    CLOSEOUT_SUMMARY_PATH,
                ))

    align_ok = bool(state["ca_ver"].get("ok") is True)
    if not align_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "b_route_consumer_alignment",
            "audit_b_route_consumer_alignment ok=True",
            {"ok": state["ca_ver"].get("ok")},
            "docs/workflows/b-route-consumer-alignment.md",
        ))

    checks = {
        "policy_and_default_b_switch_valid": formal_ok,
        "consumer_alignment_valid": align_ok,
        "reward_dual_path_and_23_ac_br_valid": reward_ok,
        "a_exit_gate_live_blocked_truth": gate_59_ok,
        "story_5_10_honestly_blocked_truth": story_510_ok,
        "observability_honest_invariants": observability_ok,
        "sprint_status_preserves_5_10_blocked_and_epic_5_in_progress": sprint_ok,
        "committed_summary_deterministic_parity": committed_ok,
    }
    return checks, diagnostics, {
        "snapshot_present_in_workspace": bool(state["snapshot_present"]),
        "ac_br_count": len(ac_locators),
        "ac_br_ids": ac_ids,
        "committed_summary": committed_detail,
    }


def verify_migration_closeout(
    root: Path | str,
    *,
    run_isolated_probes: bool = True,
    verify_committed_summary: bool = True,
) -> dict[str, Any]:
    """Full Story 5.11 read-only verification: AC-1..AC-3 isolated probes + AC-4/AC-5 live closeout reconciliation."""
    root_path = observability._validate_root(root)
    before_live = _protected_live_snapshot(root_path)

    state = _collect_live_closeout_state(root_path)
    fresh_summary = _build_summary_from_state(state)
    live_checks, diagnostics, live_details = _verify_live_reconciliation(
        root_path,
        state,
        fresh_summary,
        verify_committed_summary=verify_committed_summary,
    )

    probes_result: dict[str, Any] = {
        "executed": bool(run_isolated_probes),
        "ac1_compensation_preservation": None,
        "ac2_fault_and_conflict_guards": None,
        "ac3_selective_invalidation_and_reuse": None,
    }
    probes_ok = True
    if run_isolated_probes:
        with tempfile.TemporaryDirectory(prefix="nr-s511-all-") as td:
            tpl = Path(td) / "tpl"
            iso = Path(td) / "work"
            tpl.mkdir()
            iso.mkdir()
            _materialize_isolated_closeout_workspace(root_path, tpl)
            ac1 = verify_compensation_preservation_counterexamples(root_path, _template_root=tpl, _work_root=iso)
            ac2 = verify_compensation_fault_and_conflict_guards(root_path, _template_root=tpl, _work_root=iso)
            ac3 = verify_selective_invalidation_and_reuse(root_path, _template_root=tpl, _work_root=iso)
        probes_result["ac1_compensation_preservation"] = ac1
        probes_result["ac2_fault_and_conflict_guards"] = ac2
        probes_result["ac3_selective_invalidation_and_reuse"] = ac3
        probes_ok = bool(ac1.get("ok") and ac2.get("ok") and ac3.get("ok"))
        for name, probe in (("ac1", ac1), ("ac2", ac2), ("ac3", ac3)):
            if not probe.get("ok"):
                failed_keys = [k for k, v in (probe.get("checks") or {}).items() if not v]
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.BUNDLE,
                    f"isolated_probe:{name}",
                    f"all {name} compensation counterexample checks passing",
                    {"failed_checks": failed_keys},
                    OWNING_DOC_PATH,
                ))

    after_live = _protected_live_snapshot(root_path)
    live_untouched = before_live == after_live
    if not live_untouched:
        changed = sorted(k for k in before_live if before_live.get(k) != after_live.get(k))
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.TARGET,
            "live_authority_snapshot",
            "zero live mutations during read-only closeout verification",
            {"changed_paths": changed},
            None,
        ))

    ok = bool(all(live_checks.values()) and probes_ok and live_untouched)
    reason_code = (
        codec.ReasonCode.OK.value
        if ok
        else (diagnostics[0]["reason_code"] if diagnostics else codec.ReasonCode.CONFLICT.value)
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": ok,
        "reason_code": reason_code,
        "story_key": STORY_KEY,
        "default_b_for_new_work_switched": fresh_summary["default_b_for_new_work_switched"],
        "a_exit_gate_delivered": fresh_summary["a_exit_gate_delivered"],
        "live_a_exit_eligibility": fresh_summary["live_a_exit_eligibility"],
        "a_write_revoked": fresh_summary["a_write_revoked"],
        "legacy_write_code_cleaned": fresh_summary["legacy_write_code_cleaned"],
        "story_5_10_status": fresh_summary["story_5_10_status"],
        "historical_read_access_valid": fresh_summary["historical_read_access_valid"],
        "reward_dual_path_runtime_verified": fresh_summary["reward_dual_path_runtime_verified"],
        "reward_manual_visual_feel_pending": fresh_summary["reward_manual_visual_feel_pending"],
        "reward_flow_completed": fresh_summary["reward_flow_completed"],
        "cumulative_full_mvg_completed": fresh_summary["cumulative_full_mvg_completed"],
        "epic_5_overall_completed": fresh_summary["epic_5_overall_completed"],
        "epic_5_sprint_status_required": fresh_summary["epic_5_sprint_status_required"],
        "live_checks": {**live_checks, "live_authority_untouched": live_untouched},
        "live_details": live_details,
        "isolated_probes": probes_result,
        "summary": fresh_summary,
        "diagnostics": diagnostics,
        "invariants": {
            **STATIC_INVARIANTS,
            "live_authority_mutated": not live_untouched,
            "default_b_for_new_work_switched": fresh_summary["default_b_for_new_work_switched"],
            "a_exit_gate_delivered": fresh_summary["a_exit_gate_delivered"],
            "a_write_revoked": fresh_summary["a_write_revoked"],
            "legacy_write_code_cleaned": fresh_summary["legacy_write_code_cleaned"],
            "historical_read_access_valid": fresh_summary["historical_read_access_valid"],
            "reward_dual_path_runtime_verified": fresh_summary["reward_dual_path_runtime_verified"],
            "reward_manual_visual_feel_pending": fresh_summary["reward_manual_visual_feel_pending"],
            "reward_flow_completed": fresh_summary["reward_flow_completed"],
            "cumulative_full_mvg_completed": fresh_summary["cumulative_full_mvg_completed"],
            "story_5_10_hidden_or_waived": False,
        },
        **FLAGS,
    }
