"""Deterministic unit & integration tests for Story 5.9 read-only unified A-exit gate."""
from __future__ import annotations

import ast
import contextlib
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PY = ROOT / "scripts/python"
for _p in (SCRIPTS_PY, Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import _a_exit_gate_fixture_snapshot as fixture_snapshot
import _b_route_a_exit_gate as a_exit_gate
import _b_route_codec as codec
import _b_route_commit_projection as projection
import _b_route_operation_scope as op_scope
import _b_route_records as records
import _b_route_schema_resources as schema_resources
import _b_route_source_audit as source_audit
import _planning_apply_journal as journal
import check_b_route_a_exit_gate as gate_cli
import dev_cli
import dev_cli_builders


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

SNAPSHOT_REL = "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json"
ALLOWED_CLOSURE_REL = "docs/planning/b-route/a-exit-closure-proof.v1.json"
PLAN_1_REL = "docs/planning/b-route/plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json"
BINDING_5_REL = "docs/planning/b-route/bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/5.json"
FIXTURE_PREP_OP_ID = "OP-fixture-a-exit-prep-59"


def _copy_entry(src_root: Path, dst_root: Path, rel: str) -> None:
    src = src_root / rel
    if not src.exists():
        return
    dst = dst_root / rel
    if src.is_dir():
        shutil.copytree(src, dst, ignore=COPYTREE_IGNORE, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _materialize_full_governance_workspace(src_root: Path, dst_root: Path) -> None:
    """Copy minimal governance + non-log OwnedRef targets + triplet + single snapshot.json (zero raw/*.bin)."""
    for rel in (
        "AGENTS.md",
        "geminiuse.md",
        "workflow.md",
        "scripts/python",
        "scripts/sc",
        "scripts/ci",
        "docs",
        ".agents/skills",
        ".github/workflows",
        "_bmad-output/gdd.md",
        "_bmad-output/implementation-artifacts",
        "_bmad-output/planning-artifacts/architecture/architecture-newrouge-b-route-2026-11-03/planning-records.md",
        "_bmad-output/planning-artifacts/b-route/epics.md",
        "_bmad-output/planning-artifacts/gdd",
        "_bmad-output/specs/spec-newrouge-b-route",
        "Game.Core/Contracts",
        "Game.Core/Services",
        "Game.Godot/Scenes/Reward.tscn",
        "Game.Godot/Scripts",
        "knowledge/policies",
        "examples",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
    ):
        _copy_entry(src_root, dst_root, rel)

    b_route_dir = src_root / "docs/planning/b-route"
    for json_file in sorted(b_route_dir.rglob("*.json")):
        if "schemas" in json_file.parts:
            continue
        doc = codec.strict_json_loads(json_file.read_bytes())
        for node in records._walk(doc):
            for key in ("path", "ref"):
                val = node.get(key)
                if type(val) is str and val:
                    ref_path = val.partition("#")[0]
                    if ref_path and not ref_path.startswith(("http://", "https://", "logs/")) and "/" in ref_path:
                        _copy_entry(src_root, dst_root, ref_path)

    # Copy ONLY snapshot.json when present (NEVER reward-52-prot/raw/*.bin!); do not synthesize unsealed snapshots.
    _copy_entry(src_root, dst_root, SNAPSHOT_REL)


def _seal_fixture_governance(
    iso: Path,
    *,
    migrated_ids: list[int],
    closure_ids: list[int],
    op_id: str = FIXTURE_PREP_OP_ID,
) -> None:
    """Publish a 100% bundle-valid B-route fixture (5.json + origins + closure proof + policy + commit + catalog)."""
    snap_raw = (iso / SNAPSHOT_REL).read_bytes()
    snap_doc, snap_dg = codec.strict_json_loads(snap_raw), codec.raw_digest(snap_raw)
    tasks_doc = codec.strict_json_loads((iso / a_exit_gate.TRIPLET["master"]).read_bytes())
    back_doc = codec.strict_json_loads((iso / a_exit_gate.TRIPLET["back"]).read_bytes())
    gameplay_doc = codec.strict_json_loads((iso / a_exit_gate.TRIPLET["gameplay"]).read_bytes())
    master_by_id = {r["id"]: r for r in tasks_doc["master"]["tasks"]}
    snap_tasks_by_id = {r["task_id"]: r for r in snap_doc["tasks"]}
    back_by_tid = {r["taskmaster_id"]: r["id"] for r in back_doc}
    gameplay_by_tid = {r["taskmaster_id"]: r["id"] for r in gameplay_doc}

    bind_path, orig_path = iso / BINDING_5_REL, iso / a_exit_gate.ORIGINS_PATH
    bind_doc, orig_doc = codec.strict_json_loads(bind_path.read_bytes()), codec.strict_json_loads(orig_path.read_bytes())
    plan_doc, plan_ref, log_digests = fixture_snapshot.seal_fixture_plan_and_log_refs(
        iso, PLAN_1_REL, SNAPSHOT_REL, snap_dg, bind_doc, orig_doc,
    )
    pure_maps = [m for m in bind_doc["task_mappings"] if m["task_id"] in (134, 135)]
    tpl_map = deepcopy(next(m for m in pure_maps if m["task_id"] == 134))
    mig_maps = []
    for tid in sorted(migrated_ids):
        vrefs = []
        if tid in back_by_tid:
            vrefs.append({"view": "back", "business_id": back_by_tid[tid]})
        if tid in gameplay_by_tid:
            vrefs.append({"view": "gameplay", "business_id": gameplay_by_tid[tid]})
        mig_maps.append({**deepcopy(tpl_map), "task_id": tid, "view_refs": vrefs})
    bind_doc["task_mappings"] = sorted([*pure_maps, *mig_maps], key=lambda r: r["task_id"])
    bind_raw = projection.serialized(bind_doc)
    bind_path.write_bytes(bind_raw)
    bind_ref = projection.reference(BINDING_5_REL, bind_raw)

    pure_orig_by_id = {r["task_id"]: deepcopy(r) for r in orig_doc["tasks"] if r["task_id"] in (134, 135)}
    for r in pure_orig_by_id.values():
        r["plan_refs"], r["binding_refs"] = [plan_ref], [bind_ref]
    tpl_orig = deepcopy(pure_orig_by_id[134])
    all_b_ids = sorted({134, 135, *migrated_ids})
    orig_doc["tasks"] = [
        pure_orig_by_id[tid] if tid in pure_orig_by_id else {**deepcopy(tpl_orig), "task_id": tid}
        for tid in all_b_ids
    ]
    orig_doc["revision"] = 7
    fixture_snapshot.rewrite_log_digests(orig_doc, log_digests)
    orig_raw = projection.serialized(orig_doc)
    orig_path.write_bytes(orig_raw)
    orig_ref = projection.reference(a_exit_gate.ORIGINS_PATH, orig_raw)

    ev_rel = a_exit_gate.REWARD_DUAL_PATH_EVIDENCE_PATH
    ev_dg = codec.raw_digest((iso / ev_rel).read_bytes())
    closure_doc = {
        "schema_version": a_exit_gate.CLOSURE_PROOF_SCHEMA,
        "closures": [
            {
                "task_id": tid,
                "definition_digest": snap_tasks_by_id[tid]["definition_digest"],
                "status": master_by_id[tid]["status"],
                "zero_active_a_write_obligation": True,
                "zero_active_a_recovery_obligation": True,
                "reviewed_by_operation_id": op_id,
                "historical_evidence_refs": [{"path": ev_rel, "raw_digest": ev_dg}],
            }
            for tid in sorted(closure_ids)
        ],
    }
    closure_raw = projection.serialized(closure_doc)
    (iso / ALLOWED_CLOSURE_REL).write_bytes(closure_raw)
    closure_dg = codec.raw_digest(closure_raw)

    pol_path = iso / a_exit_gate.POLICY_PATH
    pol_doc = codec.strict_json_loads(pol_path.read_bytes())
    pol_doc["switch_boundary"]["authority_refs"] = [
        r for r in pol_doc["switch_boundary"]["authority_refs"] if r.get("ref") != ALLOWED_CLOSURE_REL
    ]
    pol_doc["switch_boundary"]["authority_refs"].append({
        "owner": "authority",
        "ref": ALLOWED_CLOSURE_REL,
        "files": [{"path": ALLOWED_CLOSURE_REL, "raw_digest": closure_dg}],
    })
    pol_doc["policy_revision"] = 3
    fixture_snapshot.rewrite_log_digests(pol_doc, log_digests)
    pol_raw = projection.serialized(pol_doc)
    pol_path.write_bytes(pol_raw)
    pol_ref = projection.reference(a_exit_gate.POLICY_PATH, pol_raw)

    cat_path = iso / a_exit_gate.CATALOG_PATH
    cat_doc = codec.strict_json_loads(cat_path.read_bytes())
    kept_53_heads, other_heads = [], []
    for h in cat_doc["scope_heads"]:
        if (h.get("receipt_ref") or {}).get("entity_id") == "OP-reward-53-3c-20261128" and len(log_digests) == 1:
            kept_53_heads.append(deepcopy(h))
        elif not str(h.get("scope_id", "")).startswith("task:"):
            nh = deepcopy(h)
            nh["plan_refs"] = [plan_ref if r.get("entity_id") == plan_ref["entity_id"] else r for r in nh.get("plan_refs", [])]
            nh["binding_refs"] = [bind_ref if r.get("entity_id") == bind_ref["entity_id"] else r for r in nh.get("binding_refs", [])]
            other_heads.append(nh)
    for tid in all_b_ids:
        other_heads.append({"scope_id": f"task:{tid}", "plan_refs": [plan_ref], "binding_refs": [bind_ref]})
    other_heads.sort(key=lambda h: h["scope_id"])
    sealed_scopes = [h["scope_id"] for h in other_heads]

    auth_pins = fixture_snapshot.sync_catalog_and_collect_pins(cat_doc, plan_ref, ALLOWED_CLOSURE_REL, closure_dg, plan_doc, bind_doc, pol_doc, orig_doc)
    target_pairs = [(BINDING_5_REL, bind_ref["digest"]), (a_exit_gate.POLICY_PATH, pol_ref["digest"]), (a_exit_gate.ORIGINS_PATH, orig_ref["digest"])]
    if not kept_53_heads:
        target_pairs.append((PLAN_1_REL, plan_ref["digest"]))
    targets = sorted(
        [{"path": p, "before_digest": None, "after_digest": d, "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": d} for p, d in target_pairs],
        key=lambda r: r["path"],
    )
    commit_rel = f"docs/planning/b-route/commits/{op_id}.json"
    receipt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": op_id,
        "revision": 1,
        "operation_digest": codec.canonical_digest({"op_id": op_id, "targets": [t["after_digest"] for t in targets]}),
        "scopes": sealed_scopes,
        "authority": [{"path": p, "before_digest": dg, "after_digest": dg} for p, dg in sorted(auth_pins.items())],
        "targets": targets,
        "plan_refs": [plan_ref],
        "binding_refs": [bind_ref],
        "resolved_definitions": deepcopy(cat_doc["definition_owners"]),
        "result": {"target_paths": [t["path"] for t in targets], "scope_ids": sealed_scopes},
    }
    receipt_raw = projection.serialized(receipt_doc)
    (iso / commit_rel).write_bytes(receipt_raw)
    receipt_ref = projection.reference(commit_rel, receipt_raw)
    for h in other_heads:
        h["receipt_ref"] = receipt_ref

    cat_doc["policy_ref"] = pol_ref
    cat_doc["origins_ref"] = orig_ref
    cat_doc["scope_heads"] = [*kept_53_heads, *other_heads]
    cat_doc["task_index"] = [{"task_id": tid, "plan_refs": [plan_ref], "binding_refs": [bind_ref]} for tid in all_b_ids]
    cat_doc["revision"] = 8
    cat_path.write_bytes(projection.serialized(cat_doc))


def _convert_workspace_to_allowed_fixture(iso: Path) -> dict[str, list[int]]:
    """Transform an isolated clone into a genuine FIXTURE_ALLOWED workspace."""
    fixture_snapshot.ensure_fixture_protection_snapshot(iso, iso, SNAPSHOT_REL)
    snap_doc = codec.strict_json_loads((iso / SNAPSHOT_REL).read_bytes())
    proven_ids, unproven_ids = [], []
    for cand in snap_doc["frozen_a"]["candidates"]:
        tid = cand["task_id"]
        if "historical_evidence_not_proven" in (cand.get("blocking_reasons") or []):
            unproven_ids.append(tid)
        else:
            proven_ids.append(tid)
    proven_ids.sort()
    unproven_ids.sort()
    migrated_ids = sorted(unproven_ids + proven_ids[:10])
    closure_ids = sorted(proven_ids[10:])
    _seal_fixture_governance(iso, migrated_ids=migrated_ids, closure_ids=closure_ids)
    return {
        "migrated_ids": migrated_ids,
        "closure_ids": closure_ids,
        "unproven_ids": unproven_ids,
        "proven_ids": proven_ids,
    }


def _snapshot_protected_files(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (
        a_exit_gate.POLICY_PATH,
        a_exit_gate.CATALOG_PATH,
        a_exit_gate.ORIGINS_PATH,
        a_exit_gate.TRIPLET["master"],
        a_exit_gate.TRIPLET["back"],
        a_exit_gate.TRIPLET["gameplay"],
        *a_exit_gate.PROTECTED_KNOWLEDGE_POINTERS,
    ):
        p = root / rel
        snap[rel] = codec.raw_digest(p.read_bytes()) if p.is_file() else None
    return snap


def _run_cli_json(argv: list[str], *, via_dev_cli: bool = False) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = dev_cli.main(["b-route-a-exit-gate", *argv]) if via_dev_cli else gate_cli.main(argv)
    out = buf.getvalue().strip()
    assert out, f"empty CLI stdout for argv={argv} (rc={rc})"
    return rc, codec.strict_json_loads(out.encode("utf-8"))


def _restore_mutable_work_clone(src_allowed: Path, work_clone: Path) -> None:
    for rel_dir in ("docs/planning/b-route", ".taskmaster/tasks", "logs"):
        dst_dir = work_clone / rel_dir
        src_dir = src_allowed / rel_dir
        if dst_dir.exists():
            shutil.rmtree(dst_dir)
        if src_dir.exists():
            shutil.copytree(src_dir, dst_dir)
    shutil.copy2(src_allowed / "AGENTS.md", work_clone / "AGENTS.md")


class AExitGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._td = tempfile.TemporaryDirectory(prefix="nr-59-tpl-")
        tpl_base = Path(cls._td.name)

        cls._allowed_tpl = tpl_base / "allowed_clone"
        cls._allowed_tpl.mkdir()
        _materialize_full_governance_workspace(ROOT, cls._allowed_tpl)
        cls._allowed_meta = _convert_workspace_to_allowed_fixture(cls._allowed_tpl)

        # Evaluate FIXTURE_ALLOWED once to capture canonical allowed payload for drift tests.
        cls._allowed_before_snap = _snapshot_protected_files(cls._allowed_tpl)
        cls._allowed_res = a_exit_gate.evaluate_a_exit_eligibility(cls._allowed_tpl)
        cls._allowed_after_snap = _snapshot_protected_files(cls._allowed_tpl)

        cls._work_tpl = tpl_base / "work_clone"
        shutil.copytree(cls._allowed_tpl, cls._work_tpl)

    @classmethod
    def tearDownClass(cls) -> None:
        td = getattr(cls, "_td", None)
        if td is not None:
            td.cleanup()

    @contextlib.contextmanager
    def _mutable_allowed_workspace(self):
        try:
            yield self._work_tpl
        finally:
            _restore_mutable_work_clone(self._allowed_tpl, self._work_tpl)

    def _assert_six_field_diag(self, diag: dict) -> None:
        self.assertEqual(
            {"reason_code", "stage", "entity_id", "expected", "actual", "resume_ref"},
            set(diag.keys()),
        )

    def test_01_zero_private_json_loads_and_not_in_source_audit_tool_identity(self) -> None:
        for rel in (
            "scripts/python/_b_route_a_exit_gate.py",
            "scripts/python/check_b_route_a_exit_gate.py",
        ):
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "loads"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "json"
                ):
                    self.fail(f"Forbidden json.loads found in {rel} at line {node.lineno}")

        # Verify Lock Set 1 formal schemas remain untouched.
        self.assertEqual(
            ("common", "policy", "plan", "binding", "origins", "commit", "catalog"),
            schema_resources.FORMAL,
        )

        # Verify _b_route_a_exit_gate.py is NOT pulled into _b_route_source_audit.tool_identity!
        runner = ROOT / "scripts/python/openai_isolated_model_runner.py"
        ident = source_audit.tool_identity(ROOT, runner, "gpt-5.4")
        tools_keys = set(ident["tools"].keys())
        self.assertFalse(
            any("_b_route_a_exit_gate" in k for k in tools_keys),
            f"_b_route_a_exit_gate.py leaked into source_audit.tool_identity: {sorted(tools_keys)}",
        )

    def test_02_live_repo_honest_blocked_handoff_to_story_5_10(self) -> None:
        before = _snapshot_protected_files(ROOT)
        rc, payload = _run_cli_json(["--root", str(ROOT)], via_dev_cli=True)
        after = _snapshot_protected_files(ROOT)

        self.assertEqual(0, rc)
        self.assertEqual(before, after)
        self.assertEqual(a_exit_gate.SCHEMA_VERSION, payload["schema_version"])
        self.assertFalse(payload["allowed"])
        self.assertTrue(payload["default_b_enabled"])
        self.assertFalse(payload["a_write_compatibility_retired"])
        self.assertFalse(payload["actual_revocation_executed"])
        self.assertFalse(payload["is_revocation_receipt"])
        self.assertFalse(payload["code_cleanup_proven"])
        self.assertFalse(payload["policy_mutated"])
        self.assertFalse(payload["runtime_verified"])
        self.assertEqual("blocked", payload["story_5_10_recommended_status"])
        self.assertEqual("blocked", payload["story_5_10_handoff"]["story_5_10_recommended_status"])

        counts = payload["counts"]
        self.assertEqual(135, counts["total_taskmaster_tasks"])
        self.assertEqual(2, counts["b_origin_task_count"])
        self.assertEqual(133, counts["total_legacy_a_count"])
        self.assertEqual(0, counts["governed_migrated_to_b_count"])
        self.assertEqual(0, counts["completed_with_proven_exit_closure_count"])
        self.assertTrue(payload["consumer_alignment"]["ok"])
        self.assertTrue(payload["bounded_live_a_continuation"]["a_write_allowed"])
        self.assertEqual(
            ["resume-task", "chapter6-route", "run-single-task-chapter6"],
            payload["bounded_live_a_continuation"]["allowed_a_operations"],
        )

        # --require-allowed MUST exit 2 on live repo!
        rc_req, payload_req = _run_cli_json(["--root", str(ROOT), "--require-allowed"])
        self.assertEqual(2, rc_req)
        self.assertFalse(payload_req["allowed"])
        fixture_snapshot.assert_live_root_snapshot_counts(
            self, payload, payload_req, has_snapshot=(ROOT / SNAPSHOT_REL).is_file(), snapshot_rel=SNAPSHOT_REL,
        )

    def test_03_isolated_allowed_fixture_returns_bound_allowed_with_zero_writes(self) -> None:
        res = self._allowed_res
        self.assertEqual(self._allowed_before_snap, self._allowed_after_snap)
        self.assertEqual("allowed", res["eligibility_status"], res.get("diagnostics"))
        self.assertTrue(res["allowed"])
        self.assertEqual("ok", res["reason_code"])
        self.assertTrue(res["default_b_enabled"])
        self.assertTrue(res["consumer_alignment"]["ok"])
        self.assertEqual(0, res["counts"]["active_a_count"])
        self.assertEqual(0, res["counts"]["unknown_count"])
        self.assertEqual(len(self._allowed_meta["migrated_ids"]), res["counts"]["governed_migrated_to_b_count"])
        self.assertEqual(len(self._allowed_meta["closure_ids"]), res["counts"]["completed_with_proven_exit_closure_count"])
        self.assertEqual(2, res["counts"]["b_origin_task_count"])
        self.assertTrue(str(res["authority_digest"]).startswith("sha256:"))
        self.assertEqual(
            res["authority_digest"],
            codec.canonical_digest(res["authority_digest_map"]),
        )
        # Verify records.published_bundle succeeds 100% on FIXTURE_ALLOWED.
        task_join = records.TaskJoinContext(
            master=codec.strict_json_loads((self._allowed_tpl / a_exit_gate.TRIPLET["master"]).read_bytes()),
            back=codec.strict_json_loads((self._allowed_tpl / a_exit_gate.TRIPLET["back"]).read_bytes()),
            gameplay=codec.strict_json_loads((self._allowed_tpl / a_exit_gate.TRIPLET["gameplay"]).read_bytes()),
        )
        bundle = records.published_bundle(
            self._allowed_tpl,
            catalog_raw=(self._allowed_tpl / a_exit_gate.CATALOG_PATH).read_bytes(),
            scope_ids=None,
            task_join=task_join,
        )
        self.assertIsNotNone(bundle)
        self.assertTrue(res["consumer_alignment"]["live_probes_executed"])

        # Eligibility result is NEVER a revocation receipt or code cleanup proof!
        self.assertFalse(res["is_revocation_receipt"])
        self.assertFalse(res["actual_revocation_executed"])
        self.assertFalse(res["code_cleanup_proven"])
        self.assertFalse(res["policy_mutated"])
        self.assertFalse(res["a_write_compatibility_retired"])
        self.assertFalse(res["runtime_verified"])
        self.assertEqual("ready_for_governed_revocation_review", res["story_5_10_recommended_status"])

        # CLI --require-allowed exits 0 on isolated allowed fixture with zero mutations.
        before = _snapshot_protected_files(self._allowed_tpl)
        rc, payload = _run_cli_json(["--root", str(self._allowed_tpl), "--require-allowed"], via_dev_cli=True)
        after = _snapshot_protected_files(self._allowed_tpl)
        self.assertEqual(0, rc)
        self.assertEqual(before, after)
        self.assertEqual("allowed", payload["eligibility_status"])
        self.assertTrue(payload["allowed"])

    def test_04_isolated_blocked_fixture_with_active_a_and_legacy_done_anti_bypass(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            # Remove exit closure proof for one proven-A task whose live status is "done".
            removed_tid = self._allowed_meta["closure_ids"][0]
            _seal_fixture_governance(
                iso,
                migrated_ids=self._allowed_meta["migrated_ids"],
                closure_ids=[tid for tid in self._allowed_meta["closure_ids"] if tid != removed_tid],
            )

            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("blocked", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertEqual(1, res["counts"]["active_a_count"])
            self.assertEqual(0, res["counts"]["unknown_count"])
            self.assertEqual([removed_tid], [r["task_id"] for r in res["classifications"]["active_a_blocking_exit"]])
            self.assertEqual(
                "legacy_done_without_governed_exit_closure_or_b_migration",
                res["classifications"]["active_a_blocking_exit"][0]["reason"],
            )
            self.assertTrue(res["default_b_enabled"])
            self.assertFalse(res["actual_revocation_executed"])
            self.assertFalse(res["out_of_scope_future_flows_forced"])
            self.assertEqual("blocked", res["story_5_10_recommended_status"])
            self.assertTrue(any(u["condition"] == "zero_active_a_blocking_exit" for u in res["unmet_conditions"]))

    def test_05_isolated_unknown_fixture_corrupt_json_and_missing_frozen_a_refs(self) -> None:
        # Subtest A: Corrupt policy.v1.json
        with self._mutable_allowed_workspace() as iso:
            (iso / a_exit_gate.POLICY_PATH).write_text("{corrupt_json", encoding="utf-8")
            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertEqual("invalid_json", res["reason_code"])
            self._assert_six_field_diag(res["diagnostics"][0])

        # Subtest B: Corrupt tasks.json
        with self._mutable_allowed_workspace() as iso:
            (iso / a_exit_gate.TRIPLET["master"]).write_text("{not_valid", encoding="utf-8")
            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertTrue(any(d["reason_code"] == "invalid_json" for d in res["diagnostics"]))

        # Subtest C: Stripping policy.frozen_a_refs = [] MUST fail closed as unknown (never zero active A!)
        with self._mutable_allowed_workspace() as iso:
            pol_path = iso / a_exit_gate.POLICY_PATH
            pol_doc = codec.strict_json_loads(pol_path.read_bytes())
            pol_doc["frozen_a_refs"] = []
            pol_raw = projection.serialized(pol_doc)
            pol_path.write_bytes(pol_raw)
            cat_path = iso / a_exit_gate.CATALOG_PATH
            cat_doc = codec.strict_json_loads(cat_path.read_bytes())
            cat_doc["policy_ref"] = projection.reference(a_exit_gate.POLICY_PATH, pol_raw)
            cat_path.write_bytes(projection.serialized(cat_doc))

            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertTrue(any(d["reason_code"] == "required_governance_missing" for d in res["diagnostics"]))

        # Subtest D: Missing snapshot.json (clean-clone missing log snapshot) -> unknown!
        with self._mutable_allowed_workspace() as iso:
            (iso / SNAPSHOT_REL).unlink()
            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertTrue(any(d["reason_code"] == "file_not_found" for d in res["diagnostics"]))

    def test_06_isolated_unknown_fixture_only_historical_evidence_not_proven_never_allows(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            # Un-migrate one unproven task (historical_evidence_not_proven) while leaving 0 active_a tasks.
            unproven_tid = self._allowed_meta["unproven_ids"][0]
            _seal_fixture_governance(
                iso,
                migrated_ids=[tid for tid in self._allowed_meta["migrated_ids"] if tid != unproven_tid],
                closure_ids=self._allowed_meta["closure_ids"],
            )

            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertEqual(0, res["counts"]["active_a_count"])
            self.assertEqual(1, res["counts"]["unknown_count"])
            self.assertEqual(1, res["counts"]["historical_evidence_not_proven_count"])
            self.assertEqual([unproven_tid], [r["task_id"] for r in res["classifications"]["unknown_or_unproven"]])

    def test_07_anti_bypass_deleting_frozen_a_task_or_origin_caught_via_snapshot(self) -> None:
        # Subtest A: Delete a frozen-A task from tasks.json & task-origins.v1.json
        with self._mutable_allowed_workspace() as iso:
            victim_tid = self._allowed_meta["closure_ids"][0]

            tasks_path = iso / a_exit_gate.TRIPLET["master"]
            tasks_doc = codec.strict_json_loads(tasks_path.read_bytes())
            tasks_doc["master"]["tasks"] = [t for t in tasks_doc["master"]["tasks"] if t["id"] != victim_tid]
            tasks_path.write_bytes(projection.serialized(tasks_doc))

            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertTrue(
                any(
                    r["task_id"] == victim_tid and r["reason"] == "deleted_from_taskmaster"
                    for r in res["classifications"]["unknown_or_unproven"]
                )
            )
            self.assertTrue(
                any(
                    d["reason_code"] == "identity_unprovable" and d["entity_id"] == f"task:{victim_tid}"
                    for d in res["diagnostics"]
                )
            )

        # Subtest B: Delete pure B task 134 from task-origins.v1.json -> orphan task caught!
        with self._mutable_allowed_workspace() as iso:
            orig_path = iso / a_exit_gate.ORIGINS_PATH
            orig_doc = codec.strict_json_loads(orig_path.read_bytes())
            orig_doc["tasks"] = [r for r in orig_doc["tasks"] if r["task_id"] != 134]
            orig_raw = projection.serialized(orig_doc)
            orig_path.write_bytes(orig_raw)
            cat_path = iso / a_exit_gate.CATALOG_PATH
            cat_doc = codec.strict_json_loads(cat_path.read_bytes())
            cat_doc["origins_ref"] = projection.reference(a_exit_gate.ORIGINS_PATH, orig_raw)
            cat_path.write_bytes(projection.serialized(cat_doc))

            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertTrue(
                any(
                    r["task_id"] == 134 and r["reason"] == "orphan_task_missing_from_origins_and_frozen_a"
                    for r in res["classifications"]["unknown_or_unproven"]
                )
            )

    def test_08_post_allow_drift_invalidates_prior_allow_report(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            prior_rel = "logs/ci/2026-12-01/story-5-9-test/prior-allow.json"
            a_exit_gate.write_gate_report(iso, prior_rel, deepcopy(self._allowed_res))

            # Before any drift: --reconsume re-verifies cleanly (never from cache).
            rc_ok, res_ok = _run_cli_json(["--root", str(iso), "--reconsume", prior_rel])
            self.assertEqual(0, rc_ok)
            self.assertEqual("allowed", res_ok["eligibility_status"])
            self.assertTrue(res_ok["allowed"])
            self.assertEqual("valid_reverified", res_ok["reconsume"]["verdict"])
            self.assertFalse(res_ok["cached_allow_authorized"])

            # Drift 1: Task definition mutation in tasks.json
            t_path = iso / a_exit_gate.TRIPLET["master"]
            orig_t_bytes = t_path.read_bytes()
            t_doc = codec.strict_json_loads(orig_t_bytes)
            t_doc["master"]["tasks"][0]["title"] = t_doc["master"]["tasks"][0]["title"] + " (drifted)"
            t_path.write_bytes(projection.serialized(t_doc))
            rc_d1, res_d1 = _run_cli_json(["--root", str(iso), "--reconsume", prior_rel])
            self.assertEqual(2, rc_d1)
            self.assertEqual("stale", res_d1["eligibility_status"])
            self.assertFalse(res_d1["allowed"])
            self.assertEqual("input_stale", res_d1["reason_code"])
            self.assertIn("triplet_definition_projection_digest", res_d1["reconsume"]["drifted_fields"])
            t_path.write_bytes(orig_t_bytes)

            # Drift 2: Origin mutation in task-origins.v1.json (+ matching catalog)
            o_path = iso / a_exit_gate.ORIGINS_PATH
            c_path = iso / a_exit_gate.CATALOG_PATH
            orig_o_bytes = o_path.read_bytes()
            orig_c_bytes = c_path.read_bytes()
            o_doc = codec.strict_json_loads(orig_o_bytes)
            o_doc["revision"] = int(o_doc["revision"]) + 1
            new_o_bytes = projection.serialized(o_doc)
            o_path.write_bytes(new_o_bytes)
            c_doc = codec.strict_json_loads(orig_c_bytes)
            c_doc["origins_ref"] = projection.reference(a_exit_gate.ORIGINS_PATH, new_o_bytes)
            c_path.write_bytes(projection.serialized(c_doc))
            rc_d2, res_d2 = _run_cli_json(["--root", str(iso), "--reconsume", prior_rel])
            self.assertEqual(2, rc_d2)
            self.assertEqual("stale", res_d2["eligibility_status"])
            self.assertEqual("input_stale", res_d2["reason_code"])
            self.assertIn("origins_raw_digest", res_d2["reconsume"]["drifted_fields"])
            o_path.write_bytes(orig_o_bytes)
            c_path.write_bytes(orig_c_bytes)

            # Drift 3: Policy revision drift (+ matching catalog)
            p_path = iso / a_exit_gate.POLICY_PATH
            orig_p_bytes = p_path.read_bytes()
            p_doc = codec.strict_json_loads(orig_p_bytes)
            p_doc["policy_revision"] = int(p_doc["policy_revision"]) + 1
            new_p_bytes = projection.serialized(p_doc)
            p_path.write_bytes(new_p_bytes)
            c_doc = codec.strict_json_loads(orig_c_bytes)
            c_doc["policy_ref"] = projection.reference(a_exit_gate.POLICY_PATH, new_p_bytes)
            c_path.write_bytes(projection.serialized(c_doc))
            rc_d3, res_d3 = _run_cli_json(["--root", str(iso), "--reconsume", prior_rel])
            self.assertEqual(2, rc_d3)
            self.assertEqual("stale", res_d3["eligibility_status"])
            self.assertEqual("input_stale", res_d3["reason_code"])
            self.assertIn("policy_raw_digest", res_d3["reconsume"]["drifted_fields"])
            p_path.write_bytes(orig_p_bytes)
            c_path.write_bytes(orig_c_bytes)

            # Drift 4: New active pending operation appears after prior allow
            self._stage_pending_op(iso, "OP-post-allow-drift-59")
            rc_d4, res_d4 = _run_cli_json(["--root", str(iso), "--reconsume", prior_rel])
            self.assertEqual(2, rc_d4)
            self.assertEqual("stale", res_d4["eligibility_status"])
            self.assertEqual("input_stale", res_d4["reason_code"])
            self.assertIn("active_operation_state_digest", res_d4["reconsume"]["drifted_fields"])

    def _stage_pending_op(self, iso: Path, op_id: str) -> None:
        pol_raw = (iso / a_exit_gate.POLICY_PATH).read_bytes()
        pol_doc = codec.strict_json_loads(pol_raw)
        orig_raw = (iso / a_exit_gate.ORIGINS_PATH).read_bytes()
        orig_doc = codec.strict_json_loads(orig_raw)
        cat_raw = (iso / a_exit_gate.CATALOG_PATH).read_bytes()
        adr_raw = (iso / a_exit_gate.ADR_0040_PATH).read_bytes()
        ev_raw = (iso / a_exit_gate.REWARD_DUAL_PATH_EVIDENCE_PATH).read_bytes()

        candidate_policy = deepcopy(pol_doc)
        candidate_policy["policy_revision"] = int(pol_doc["policy_revision"]) + 1
        after_pol_raw = projection.serialized(candidate_policy)
        preserved_b_ids = sorted(r["task_id"] for r in orig_doc["tasks"])
        request = {
            "schema_version": journal.POLICY_SWITCH_REQUEST,
            "producer": "policy_switch",
            "operation_id": op_id,
            "action": "switch_default_to_b",
            "target_scope": "policy:default",
            "contract_version": "newrouge.b-route-policy.v1",
            "candidate_policy": candidate_policy,
            "candidate_policy_digest": codec.canonical_digest(candidate_policy),
            "expected_before": {
                "policy_raw_digest": codec.raw_digest(pol_raw),
                "origins_raw_digest": codec.raw_digest(orig_raw),
                "catalog_raw_digest": codec.raw_digest(cat_raw),
            },
            "prerequisites": {
                "consumer_alignment_ok": True,
                "e2e_recovery_ready": True,
                "reward_dual_path_evidence_path": a_exit_gate.REWARD_DUAL_PATH_EVIDENCE_PATH,
                "reward_dual_path_evidence_digest": codec.raw_digest(ev_raw),
                "rehearsal_receipt_ref": None,
                "rehearsal_receipt_digest": None,
            },
            "compensates": None,
        }
        request_raw = projection.serialized(request)
        scope_ids = sorted({"policy:default", *op_scope.resource_scopes(target_paths=(a_exit_gate.POLICY_PATH,))})
        frozen = {
            "producer": "policy_switch",
            "request": deepcopy(request),
            "allocations": {
                "policy_id": candidate_policy["policy_id"],
                "policy_revision": candidate_policy["policy_revision"],
                "target_scope": "policy:default",
                "contract_version": "newrouge.b-route-policy.v1",
                "preserved_b_task_ids": preserved_b_ids,
                "task_definitions": {},
            },
            "scope_ids": scope_ids,
            "authority_refs": [
                {"path": a_exit_gate.ADR_0040_PATH, "schema_version": "newrouge.adr-markdown.v1", "raw_digest": codec.raw_digest(adr_raw)},
                {"path": a_exit_gate.CATALOG_PATH, "schema_version": "newrouge.b-route-catalog.v1", "raw_digest": codec.raw_digest(cat_raw)},
                {"path": a_exit_gate.ORIGINS_PATH, "schema_version": "newrouge.b-route-origins.v1", "raw_digest": codec.raw_digest(orig_raw)},
                {"path": a_exit_gate.REWARD_DUAL_PATH_EVIDENCE_PATH, "schema_version": "newrouge.b-route-reward-dual-path-evidence.v1", "raw_digest": codec.raw_digest(ev_raw)},
            ],
            "targets": [
                {
                    "path": a_exit_gate.POLICY_PATH,
                    "schema_version": "newrouge.b-route-policy.v1",
                    "before_raw_digest": codec.raw_digest(pol_raw),
                    "after_payload": candidate_policy,
                    "after_raw_digest": codec.raw_digest(after_pol_raw),
                    "verification_mode": "immutable_bytes",
                }
            ],
            "switch_meta": {
                "action": "switch_default_to_b",
                "target_scope": "policy:default",
                "contract_version": "newrouge.b-route-policy.v1",
                "candidate_policy_digest": request["candidate_policy_digest"],
                "policy_before_digest": codec.raw_digest(pol_raw),
                "policy_after_digest": codec.raw_digest(after_pol_raw),
                "origins_digest": codec.raw_digest(orig_raw),
                "catalog_before_digest": codec.raw_digest(cat_raw),
                "rehearsal_binding_digest": codec.canonical_digest({"op": op_id}),
                "preserved_b_task_ids": preserved_b_ids,
            },
        }
        journal.prepare_operation(iso, operation_id=op_id, request_raw=request_raw, frozen=frozen)
        journal.reserve_operation(iso, operation_id=op_id)

    def test_09_forged_or_timestamp_refreshed_prior_allow_rejected(self) -> None:
        # Forged digest in prior_eligibility MUST be rejected!
        forged = deepcopy(self._allowed_res)
        forged["authority_digest"] = "sha256:" + ("0" * 64)
        res_forged = a_exit_gate.evaluate_a_exit_eligibility(self._allowed_tpl, prior_eligibility=forged)
        self.assertFalse(res_forged["allowed"])
        self.assertEqual("stale", res_forged["eligibility_status"])
        self.assertEqual("digest_mismatch", res_forged["reason_code"])

        # Passing a non-allowed prior report MUST be rejected!
        not_allowed = deepcopy(self._allowed_res)
        not_allowed["eligibility_status"] = "blocked"
        not_allowed["allowed"] = False
        res_bad = a_exit_gate.evaluate_a_exit_eligibility(self._allowed_tpl, prior_eligibility=not_allowed)
        self.assertFalse(res_bad["allowed"])
        self.assertEqual("conflict", res_bad["reason_code"])

    def test_10_unresolved_pending_operation_blocks_exit(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            self._stage_pending_op(iso, "OP-unresolved-pending-59")
            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertFalse(res["allowed"])
            self.assertEqual("blocked", res["eligibility_status"], res.get("diagnostics"))
            self.assertEqual("pending", res["reason_code"])
            self.assertFalse(res["pending_operations"]["pending_state_unknown"])
            self.assertEqual(1, len(res["pending_operations"]["active_b_route_operations"]))
            self.assertEqual("OP-unresolved-pending-59", res["pending_operations"]["active_b_route_operations"][0]["operation_id"])
            self.assertTrue(
                any(u["condition"] == "zero_unresolved_pending_operations" for u in res["unmet_conditions"])
            )

    def test_11_windows_real_scope_lock_contention_rejects_with_conflict(self) -> None:
        with self._mutable_allowed_workspace() as iso, tempfile.TemporaryDirectory(prefix="nr-59-lock-") as td:
            ready_file = Path(td) / "ready.txt"
            release_file = Path(td) / "release.txt"
            child_code = (
                "import pathlib, sys, time\n"
                f"sys.path.insert(0, {str(SCRIPTS_PY)!r})\n"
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
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"}
            proc = subprocess.Popen(
                [sys.executable, "-B", "-c", child_code],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                for _ in range(200):
                    if ready_file.exists():
                        break
                    if proc.poll() is not None:
                        _, err = proc.communicate(timeout=5)
                        self.fail(f"lock holder exited early: {err}")
                    import time
                    time.sleep(0.05)
                self.assertTrue(ready_file.exists(), "lock holder did not acquire lease in time")

                # Programmatic call under lock contention MUST fail closed!
                res = a_exit_gate.evaluate_a_exit_eligibility(
                    iso,
                    prior_eligibility=self._allowed_res,
                    require_scope_leases=True,
                )
                self.assertFalse(res["allowed"])
                self.assertTrue(res["lock_contended"])
                self.assertEqual("blocked", res["eligibility_status"])
                self.assertEqual("conflict", res["reason_code"])
                self.assertEqual("rejected_locked", res["reconsume"]["verdict"])
                self._assert_six_field_diag(res["diagnostics"][0])
                self.assertEqual("busy scope", res["diagnostics"][0]["actual"])

                # CLI --require-scope-leases under lock contention MUST exit 2!
                rc_lock, cli_lock = _run_cli_json(["--root", str(iso), "--require-scope-leases"])
                self.assertEqual(2, rc_lock)
                self.assertTrue(cli_lock["lock_contended"])
                self.assertFalse(cli_lock["allowed"])
            finally:
                release_file.write_text("GO", encoding="utf-8")
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()

            # Once lock is released, --require-scope-leases succeeds cleanly!
            res_after = a_exit_gate.evaluate_a_exit_eligibility(
                iso,
                prior_eligibility=self._allowed_res,
                require_scope_leases=True,
            )
            self.assertTrue(res_after["allowed"], res_after.get("diagnostics"))
            self.assertTrue(res_after["scope_leases_acquired"])
            self.assertFalse(res_after["lock_contended"])

    def test_12_cli_forbids_mutation_revocation_force_cached_and_skip_flags(self) -> None:
        for bad_flag in (*gate_cli.FORBIDDEN_FLAGS, "--skip-alignment", "--skip-anything"):
            with self.subTest(cli_flag=bad_flag):
                rc, payload = _run_cli_json(["--root", str(ROOT), bad_flag])
                self.assertEqual(2, rc)
                self.assertFalse(payload["allowed"])
                self.assertEqual("conflict", payload["reason_code"])
                self._assert_six_field_diag(payload["diagnostics"][0])

        for attr in (*dev_cli_builders.A_EXIT_GATE_FORBIDDEN_FLAGS, "skip_alignment", "skip_custom"):
            with self.subTest(builder_attr=attr):
                ns = SimpleNamespace(root=str(ROOT), **{attr: True})
                with self.assertRaises(ValueError):
                    dev_cli_builders.build_b_route_a_exit_gate_cmd(ns)

    def test_13_report_output_strictly_exclusive_non_reserved_logs_only(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            # Reject report outside logs/**
            rc_out, _ = _run_cli_json(["--root", str(iso), "--report", "docs/planning/b-route/bad.json"])
            self.assertEqual(2, rc_out)
            self.assertFalse((iso / "docs/planning/b-route/bad.json").exists())

            # Reject all reserved operational and producer log directories
            for reserved_rel in (
                "logs/ci/b-route-operations/bad.json",
                "logs/b-route/bad.json",
                "logs/ci/b-route-protection/bad.json",
                "logs/ci/capability-planning/bad.json",
                "logs/ci/2026-12-01/b-route-protection/bad.json",
                "logs/ci/2026-12-01/b-route-sources/bad.json",
            ):
                with self.subTest(reserved_report=reserved_rel):
                    rc_res, res_payload = _run_cli_json(["--root", str(iso), "--report", reserved_rel])
                    self.assertEqual(2, rc_res)
                    self.assertEqual("unsafe_path", res_payload["reason_code"])
                    self.assertFalse((iso / reserved_rel).exists())

            # Use a fast blocked workspace state to verify exclusive report write & duplicate refusal.
            _seal_fixture_governance(
                iso,
                migrated_ids=self._allowed_meta["migrated_ids"],
                closure_ids=self._allowed_meta["closure_ids"][1:],
            )
            rep_rel = "logs/ci/2026-12-01/story-5-9-test/report.json"
            rc_ok, payload = _run_cli_json(["--root", str(iso), "--report", rep_rel])
            self.assertEqual(0, rc_ok)
            self.assertTrue((iso / rep_rel).is_file())
            self.assertEqual(rep_rel, payload.get("report_path"))

            rc_dup, dup_payload = _run_cli_json(["--root", str(iso), "--report", rep_rel])
            self.assertEqual(2, rc_dup)
            self.assertEqual("conflict", dup_payload["reason_code"])

    def test_14_consumer_alignment_failure_blocks_allowed_fixture(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            agents_path = iso / "AGENTS.md"
            agents_text = agents_path.read_text(encoding="utf-8")
            agents_path.write_text(agents_text.replace("b-route-a-exit-gate", "removed-gate-ref"), encoding="utf-8")

            res = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("blocked", res["eligibility_status"])
            self.assertFalse(res["allowed"])
            self.assertFalse(res["consumer_alignment"]["ok"])
            self.assertTrue(
                any(u["condition"] == "story_4_9_consumer_and_doc_alignment_ok" for u in res["unmet_conditions"])
            )

    def test_15_dev_cli_and_builder_parity(self) -> None:
        ns = SimpleNamespace(
            root=str(self._allowed_tpl),
            reconsume=None,
            report=None,
            require_scope_leases=True,
            require_allowed=True,
        )
        cmd = dev_cli_builders.build_b_route_a_exit_gate_cmd(ns)
        self.assertEqual(cmd[1], "-B")
        self.assertTrue(cmd[2].endswith("check_b_route_a_exit_gate.py"))
        self.assertIn("--require-allowed", cmd)
        self.assertIn("--require-scope-leases", cmd)

        rc_direct, payload_direct = _run_cli_json(["--root", str(ROOT)])
        rc_dev, payload_dev = _run_cli_json(["--root", str(ROOT)], via_dev_cli=True)
        self.assertEqual(0, rc_direct)
        self.assertEqual(0, rc_dev)
        self.assertEqual(payload_direct["authority_digest"], payload_dev["authority_digest"])
        self.assertEqual(payload_direct["counts"], payload_dev["counts"])

    def test_16_patch1_and_patch2_three_way_closure_seal_and_lease_scopes(self) -> None:
        # Subtest A: 3-way catalog.task_index mismatch MUST fail closed as unknown (mapping_mismatch).
        with self._mutable_allowed_workspace() as iso:
            cat_path = iso / a_exit_gate.CATALOG_PATH
            cat_doc = codec.strict_json_loads(cat_path.read_bytes())
            dropped_tid = self._allowed_meta["migrated_ids"][0]
            cat_doc["task_index"] = [r for r in cat_doc["task_index"] if r["task_id"] != dropped_tid]
            cat_path.write_bytes(projection.serialized(cat_doc))

            res_mm = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res_mm["eligibility_status"])
            self.assertFalse(res_mm["allowed"])
            self.assertTrue(any(d["reason_code"] == "mapping_mismatch" for d in res_mm["diagnostics"]))

        # Subtest B: Unsealed exit closure proof (not pinned in receipt.authority/targets) MUST be rejected.
        with self._mutable_allowed_workspace() as iso:
            commit_rel = f"docs/planning/b-route/commits/{FIXTURE_PREP_OP_ID}.json"
            commit_path = iso / commit_rel
            commit_doc = codec.strict_json_loads(commit_path.read_bytes())
            commit_doc["authority"] = [a for a in commit_doc["authority"] if a.get("path") != ALLOWED_CLOSURE_REL]
            commit_raw = projection.serialized(commit_doc)
            commit_path.write_bytes(commit_raw)
            commit_ref = projection.reference(commit_rel, commit_raw)

            cat_path = iso / a_exit_gate.CATALOG_PATH
            cat_doc = codec.strict_json_loads(cat_path.read_bytes())
            for h in cat_doc["scope_heads"]:
                if (h.get("receipt_ref") or {}).get("entity_id") == FIXTURE_PREP_OP_ID:
                    h["receipt_ref"] = commit_ref
            cat_path.write_bytes(projection.serialized(cat_doc))

            res_unsealed = a_exit_gate.evaluate_a_exit_eligibility(iso)
            self.assertEqual("unknown", res_unsealed["eligibility_status"])
            self.assertFalse(res_unsealed["allowed"])
            self.assertTrue(
                any(
                    d["reason_code"] == "identity_unprovable"
                    and isinstance(d.get("actual"), dict)
                    and d["actual"].get("receipt_pins_closure_proof") is False
                    for d in res_unsealed["diagnostics"]
                )
            )

        # Subtest C: Expanded _lease_scopes covers policy:default, TRIPLET/governance file:* scopes, and task:* scopes.
        scopes = set(a_exit_gate._lease_scopes(self._allowed_tpl))
        expected_res = set(
            op_scope.resource_scopes(
                target_paths=(
                    a_exit_gate.POLICY_PATH,
                    a_exit_gate.CATALOG_PATH,
                    a_exit_gate.ORIGINS_PATH,
                    *a_exit_gate.TRIPLET.values(),
                ),
                task_ids=(1, 134, 135),
            )
        )
        self.assertIn("policy:default", scopes)
        self.assertTrue(expected_res.issubset(scopes))


if __name__ == "__main__":
    unittest.main()
