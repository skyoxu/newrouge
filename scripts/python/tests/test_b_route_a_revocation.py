"""Deterministic unit & integration tests for Story 5.10 conditional A-write revocation and bounded block."""
from __future__ import annotations

import ast
import contextlib
from copy import deepcopy
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PY = ROOT / "scripts/python"
if str(SCRIPTS_PY) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PY))

import _b_route_a_exit_gate as a_exit_gate
import _b_route_a_revocation as a_revocation
import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_entrypoint_parity as entrypoint_parity
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_schema_resources as schema_resources
import _b_route_source_audit as source_audit
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal
import dev_cli
import dev_cli_builders
import revoke_b_route_a_compatibility as rev_cli
from scripts.python.tests.test_b_route_a_exit_gate import (
    _convert_workspace_to_allowed_fixture,
    _materialize_full_governance_workspace,
    _snapshot_protected_files,
)


def _run_cli_json(argv: list[str], *, via_dev_cli: bool = False) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = dev_cli.main(["b-route-a-revocation", *argv]) if via_dev_cli else rev_cli.main(argv)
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
    for rel_file in (
        "AGENTS.md",
        a_revocation.SPRINT_STATUS_PATH,
        *(t["path"] for t in a_revocation.LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS),
    ):
        src_f = src_allowed / rel_file
        dst_f = work_clone / rel_file
        if src_f.is_file():
            dst_f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_f, dst_f)


class BRouteARevocationTests(unittest.TestCase):
    _base_td: tempfile.TemporaryDirectory[str]
    _allowed_tpl: Path
    _revoked_tpl: Path
    _work_tpl: Path
    _fixture_meta: dict[str, list[int]]
    _allowed_gate: dict
    _revoked_rc: int
    _revoked_res: dict

    @classmethod
    def setUpClass(cls) -> None:
        cls._base_td = tempfile.TemporaryDirectory(prefix="nr-s510-tpl-")
        base_dir = Path(cls._base_td.name)
        cls._allowed_tpl = base_dir / "allowed-tpl"
        _materialize_full_governance_workspace(ROOT, cls._allowed_tpl)
        for opt_log in (
            "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare",
            "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json",
            "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json",
        ):
            src_log = ROOT / opt_log
            dst_log = cls._allowed_tpl / opt_log
            if src_log.is_dir():
                shutil.copytree(src_log, dst_log, dirs_exist_ok=True)
            elif src_log.is_file():
                dst_log.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_log, dst_log)
        cls._fixture_meta = _convert_workspace_to_allowed_fixture(cls._allowed_tpl)
        cls._work_tpl = base_dir / "work-tpl"
        shutil.copytree(cls._allowed_tpl, cls._work_tpl)
        cls._revoked_tpl = base_dir / "revoked-tpl"
        shutil.copytree(cls._allowed_tpl, cls._revoked_tpl)
        cls._revoked_rc, cls._revoked_res = _run_cli_json(
            ["--root", str(cls._revoked_tpl), "--apply"],
            via_dev_cli=True,
        )
        assert cls._revoked_rc == 0 and cls._revoked_res["ok"] is True, cls._revoked_res
        cls._allowed_gate = cls._revoked_res["gate_report"]
        assert cls._allowed_gate["allowed"] is True, cls._allowed_gate

    @classmethod
    def tearDownClass(cls) -> None:
        cls._base_td.cleanup()

    @contextlib.contextmanager
    def _mutable_allowed_workspace(self):
        _restore_mutable_work_clone(self._allowed_tpl, self._work_tpl)
        try:
            yield self._work_tpl
        finally:
            _restore_mutable_work_clone(self._allowed_tpl, self._work_tpl)

    @contextlib.contextmanager
    def _mutable_revoked_workspace(self):
        _restore_mutable_work_clone(self._revoked_tpl, self._work_tpl)
        try:
            yield self._work_tpl
        finally:
            _restore_mutable_work_clone(self._allowed_tpl, self._work_tpl)

    def test_01_ast_zero_json_loads_tool_identity_and_lock_set_1_untouched(self) -> None:
        for rel, min_line in (
            ("scripts/python/_b_route_a_revocation.py", 1),
            ("scripts/python/revoke_b_route_a_compatibility.py", 1),
            ("scripts/python/_b_route_commit.py", 1),
            ("scripts/python/_b_route_commit_projection.py", 1),
            ("scripts/python/_planning_apply_journal.py", 110),
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if (
                        node.lineno >= min_line
                        and node.func.attr == "loads"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "json"
                    ):
                        self.fail(f"Forbidden json.loads call found in {rel}:{node.lineno}")

        # Lock Set 2: Story 5.10 modules MUST NOT be imported into source_audit.tool_identity().
        runner = ROOT / "scripts/python/openai_isolated_model_runner.py"
        tid = source_audit.tool_identity(ROOT, runner, "gpt-5.4")
        tool_keys = set((tid.get("tools") or {}).keys())
        self.assertFalse(any("_b_route_a_revocation" in k for k in tool_keys), sorted(tool_keys))
        self.assertFalse(any("revoke_b_route_a_compatibility" in k for k in tool_keys), sorted(tool_keys))

        # Lock Set 1: 7 FORMAL schemas stay exact and unmodified.
        self.assertEqual(7, len(schema_resources.FORMAL))
        self.assertNotIn("newrouge.b-route-a-revocation-operation.v1", schema_resources.FORMAL)
        self.assertTrue((ROOT / "docs/planning/b-route/schemas/a-revocation-operation.schema.json").is_file())

    def test_02_live_repo_bounded_block_refuses_apply_and_verifies_readiness(self) -> None:
        before = _snapshot_protected_files(ROOT)
        rc_apply, res_apply = _run_cli_json(["--root", str(ROOT), "--apply"], via_dev_cli=True)
        after_apply = _snapshot_protected_files(ROOT)
        self.assertEqual(2, rc_apply, res_apply)
        self.assertFalse(res_apply["ok"])
        self.assertEqual("blocked_prerequisites_unmet", res_apply["revocation_status"])
        self.assertFalse(res_apply["applied"])
        self.assertFalse(res_apply["published"])
        self.assertFalse(res_apply["story_5_10_completed"])
        self.assertFalse(res_apply["a_write_compatibility_retired"])
        self.assertEqual("blocked", res_apply["story_5_10_status"])
        self.assertTrue(res_apply["bounded_live_a_preserved"])
        self.assertFalse(res_apply["code_deleted"])
        self.assertTrue(len(res_apply["unmet_conditions"]) > 0)
        self.assertEqual(before, after_apply)

        pol_doc = codec.strict_json_loads((ROOT / a_revocation.POLICY_PATH).read_bytes())
        self.assertEqual("B", pol_doc["switch_boundary"]["default_route"])
        self.assertTrue(pol_doc["switch_boundary"]["a_write_allowed"])

        rc_bb, res_bb = _run_cli_json(["--root", str(ROOT), "--verify-bounded-block"], via_dev_cli=True)
        self.assertEqual(0, rc_bb, res_bb)
        self.assertTrue(res_bb["ok"])
        self.assertTrue(res_bb["bounded_block_verified"])
        self.assertFalse(res_bb["story_5_10_completed"])
        self.assertFalse(res_bb["a_write_compatibility_retired"])
        self.assertEqual("blocked", res_bb["story_5_10_status"])
        self.assertTrue(res_bb["sprint_status_check"]["story_5_10_blocked"])
        self.assertTrue(res_bb["sprint_status_check"]["epic_5_in_progress"])

        rc_rd, res_rd = _run_cli_json(["--root", str(ROOT), "--verify-readiness"], via_dev_cli=True)
        self.assertEqual(0, rc_rd, res_rd)
        self.assertTrue(res_rd["ok"])
        self.assertEqual("blocked", res_rd["story_5_10_status"])
        self.assertEqual(before, _snapshot_protected_files(ROOT))

    def test_03_fixture_governed_revocation_commits_policy_and_enforces_all_write_entrypoints(self) -> None:
        with self._mutable_revoked_workspace() as iso:
            rc, res = self._revoked_rc, self._revoked_res
            self.assertEqual(0, rc, res)
            self.assertTrue(res["ok"])
            self.assertEqual("policy_revoked_committed", res["revocation_status"])
            self.assertTrue(res["applied"])
            self.assertTrue(res["published"])
            self.assertFalse(res["noop"])
            self.assertFalse(res["invariants"]["journal_deletes_source_code"])
            self.assertFalse(res["invariants"]["publish_pointer_mutated"])

            # Policy updated via journal + minimal receipt + catalog-last publication.
            pol = codec.strict_json_loads((iso / a_revocation.POLICY_PATH).read_bytes())
            self.assertEqual("B", pol["switch_boundary"]["default_route"])
            self.assertFalse(pol["switch_boundary"]["a_write_allowed"])
            self.assertEqual(["resume-task", "chapter6-route"], pol["switch_boundary"]["allowed_a_operations"])
            self.assertTrue((iso / res["receipt_path"]).is_file())

            # Full formal published bundle validation passes cleanly.
            bundle = records.published_bundle(iso, task_join=commit._task_join(iso))
            self.assertTrue(bundle["scope_ids"])
            self.assertIn(a_revocation.POLICY_PATH, bundle["formal_paths"])

            # All real write entrypoints reject legacy-A writes while keeping B & historical reads intact.
            sample_a = self._fixture_meta["closure_ids"][0]
            enf = a_revocation.verify_post_revocation_enforcement(iso, legacy_a_task_id=sample_a, b_task_id=134)
            self.assertTrue(enf["ok"], enf)
            self.assertTrue(enf["checks"]["task_resolver_rejects_a_write"]["ok"])
            self.assertTrue(enf["checks"]["task_resolver_explicit_a_write_allowed_false"]["ok"])
            self.assertTrue(enf["checks"]["chapter6_gate_rejects_a_write"]["ok"])
            self.assertTrue(enf["checks"]["entrypoint_parity_rejects_a_write"]["ok"])
            self.assertTrue(enf["checks"]["planning_page_rejects_a_write"]["ok"])
            self.assertTrue(enf["checks"]["historical_readonly_origin_preserved"]["ok"])
            self.assertTrue(enf["checks"]["historical_knowledge_projection_preserved"]["ok"])
            self.assertTrue(enf["checks"]["b_origin_preserved"]["ok"])

            # Explicitly verify B-origin task 135 also stays intact.
            orig_135 = task_resolver.resolve_task_origin(iso, 135, operation="run-single-task-chapter6")
            self.assertTrue(orig_135["ok"] and orig_135["route"] == "B")

    def test_04_anti_bypass_stale_prior_eligibility_after_drift_blocks_apply_with_zero_writes(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            prior_rel = "logs/ci/2026-12-01/prior-allow.json"
            a_exit_gate.write_gate_report(iso, prior_rel, deepcopy(self._allowed_gate))

            # Introduce post-allow drift on tasks.json (modify a task title).
            tasks_p = iso / a_exit_gate.TRIPLET["master"]
            tasks_doc = codec.strict_json_loads(tasks_p.read_bytes())
            tasks_doc["master"]["tasks"][0]["title"] += " (post-allow-drift)"
            tasks_p.write_bytes(projection.serialized(tasks_doc))

            before = _snapshot_protected_files(iso)
            rc, res = _run_cli_json(
                ["--root", str(iso), "--apply", "--prior-eligibility", prior_rel],
                via_dev_cli=True,
            )
            after = _snapshot_protected_files(iso)
            self.assertEqual(2, rc, res)
            self.assertFalse(res["ok"])
            self.assertFalse(res["applied"])
            self.assertEqual("stale", res["revocation_status"])
            self.assertEqual("input_stale", res["reason_code"])
            self.assertEqual(before, after)

    def test_05_anti_bypass_contended_scope_lease_blocks_apply_with_zero_writes(self) -> None:
        with self._mutable_allowed_workspace() as iso, tempfile.TemporaryDirectory(prefix="nr-s510-lock-") as td:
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
                        _, err = proc.communicate(timeout=5)
                        self.fail(f"lock holder exited early: {err}")
                    time.sleep(0.05)
                self.assertTrue(ready_file.exists(), "lock holder did not acquire lease in time")
                before = _snapshot_protected_files(iso)
                res = a_revocation.apply_a_revocation(iso)
                after = _snapshot_protected_files(iso)
                self.assertFalse(res["ok"])
                self.assertFalse(res["applied"])
                self.assertEqual("locked", res["revocation_status"])
                self.assertTrue(res["lock_contended"])
                self.assertEqual("conflict", res["reason_code"])
                self.assertEqual(before, after)
            finally:
                release_file.write_text("GO", encoding="utf-8")
                try:
                    proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate(timeout=5)

    def test_06_journal_anti_deleter_rejects_source_code_and_non_policy_targets(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            for bad_target in (
                "scripts/python/_b_route_task_resolver.py",
                "Game.Core/Services/Reward/RewardProductionCommandService.cs",
                "Game.Godot/Scripts/RewardScene.gd",
                ".taskmaster/tasks/tasks.json",
                {"path": "scripts/python/_b_route_chapter6_gate.py"},
            ):
                with self.subTest(bad_target=bad_target):
                    with self.assertRaises(codec.CodecError) as ctx:
                        a_revocation.apply_a_revocation(iso, extra_targets=[bad_target])
                    self.assertIn(
                        ctx.exception.diagnostic.reason_code,
                        (codec.ReasonCode.UNSAFE_PATH, codec.ReasonCode.CONFLICT),
                    )
                    with self.assertRaises(codec.CodecError):
                        a_revocation.build_revocation_request(
                            iso,
                            operation_id="OP-anti-delete-510",
                            gate_report=self._allowed_gate,
                            extra_targets=[bad_target],
                        )

            # Direct helper guard also rejects source targets in journal target envelopes.
            with self.assertRaises(codec.CodecError) as ctx2:
                a_revocation._reject_source_or_non_policy_targets(
                    [{"path": "scripts/python/_b_route_default_switch.py"}],
                    operation_id="OP-tampered-journal-510",
                )
            self.assertEqual(codec.ReasonCode.UNSAFE_PATH, ctx2.exception.diagnostic.reason_code)

    def test_07_idempotent_identical_replay_returns_noop_without_rewriting_policy(self) -> None:
        with self._mutable_revoked_workspace() as iso:
            self.assertTrue(self._revoked_res["ok"])
            self.assertEqual("policy_revoked_committed", self._revoked_res["revocation_status"])
            self.assertFalse(self._revoked_res["noop"])
            pol_bytes = (iso / a_revocation.POLICY_PATH).read_bytes()
            cat_bytes = (iso / a_revocation.CATALOG_PATH).read_bytes()

            second = a_revocation.apply_a_revocation(iso, operation_id=a_revocation.DEFAULT_OPERATION_ID)
            self.assertTrue(second["ok"])
            self.assertEqual("committed_noop", second["revocation_status"])
            self.assertTrue(second["noop"])
            self.assertTrue(second["published"])
            self.assertEqual(pol_bytes, (iso / a_revocation.POLICY_PATH).read_bytes())
            self.assertEqual(cat_bytes, (iso / a_revocation.CATALOG_PATH).read_bytes())

    def test_08_interrupted_mid_commit_recovers_cleanly_from_journal_and_receipt(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            op_id = "OP-interrupt-recover-510"
            req = a_revocation.build_revocation_request(
                iso,
                operation_id=op_id,
                action="revoke_a_write_compatibility",
                gate_report=self._allowed_gate,
            )
            a_revocation.prepare(iso, operation_id=op_id, request=req, gate_report=self._allowed_gate)
            a_revocation.reserve(iso, operation_id=op_id, gate_report=self._allowed_gate)
            # Simulate crash right after apply (before catalog-last publish).
            mid = commit.execute(iso, operation_id=op_id, stage="apply")
            self.assertFalse(mid.get("published"))

            rc_insp, insp = _run_cli_json(
                ["--root", str(iso), "--recover-inspect", "--operation-id", op_id],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc_insp, insp)
            self.assertTrue(insp["ok"])
            self.assertEqual("recover_inspect", insp["mode"])
            self.assertFalse(insp["stale_before_overwritten"])

            rc_rec, rec = _run_cli_json(
                ["--root", str(iso), "--recover", "--operation-id", op_id],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc_rec, rec)
            self.assertTrue(rec["ok"])
            self.assertTrue(rec["published"])
            self.assertFalse(rec["stale_before_overwritten"])
            self.assertFalse(rec["automatic_source_code_restoration"])

            pol = codec.strict_json_loads((iso / a_revocation.POLICY_PATH).read_bytes())
            self.assertFalse(pol["switch_boundary"]["a_write_allowed"])
            self.assertTrue(records.published_bundle(iso, task_join=commit._task_join(iso))["scope_ids"])

    def test_09_unknown_post_edit_on_policy_halts_recovery_without_overwriting_post_edit(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            op_id = "OP-post-edit-halt-510"
            req = a_revocation.build_revocation_request(
                iso,
                operation_id=op_id,
                action="revoke_a_write_compatibility",
                gate_report=self._allowed_gate,
            )
            a_revocation.prepare(iso, operation_id=op_id, request=req, gate_report=self._allowed_gate)
            a_revocation.reserve(iso, operation_id=op_id, gate_report=self._allowed_gate)
            commit.execute(iso, operation_id=op_id, stage="apply")

            # Introduce an unknown post-edit on policy.v1.json AND advance a live Task status.
            pol_p = iso / a_revocation.POLICY_PATH
            pol_doc = codec.strict_json_loads(pol_p.read_bytes())
            pol_doc["policy_revision"] = 99
            post_edited_pol = projection.serialized(pol_doc)
            pol_p.write_bytes(post_edited_pol)

            tasks_p = iso / a_exit_gate.TRIPLET["master"]
            tasks_doc = codec.strict_json_loads(tasks_p.read_bytes())
            tasks_doc["master"]["tasks"][-1]["status"] = "in-progress"
            live_tasks_bytes = projection.serialized(tasks_doc)
            tasks_p.write_bytes(live_tasks_bytes)

            with self.assertRaises(codec.CodecError) as ctx:
                a_revocation.recover_a_revocation(iso, operation_id=op_id, inspect_only=False)
            self.assertIn(
                ctx.exception.diagnostic.reason_code,
                (codec.ReasonCode.CONFLICT, codec.ReasonCode.INPUT_STALE),
            )
            # Recovery MUST halt without overwriting post-edited policy or live Task progress with stale before bytes.
            self.assertEqual(post_edited_pol, pol_p.read_bytes())
            self.assertEqual(live_tasks_bytes, tasks_p.read_bytes())

    def test_10_same_operation_id_with_different_request_halts_with_conflict(self) -> None:
        with self._mutable_revoked_workspace() as iso:
            op_id = a_revocation.DEFAULT_OPERATION_ID

            # Reusing the same operation_id for a different action MUST halt with CONFLICT.
            with self.assertRaises(codec.CodecError) as ctx:
                a_revocation.apply_a_revocation(
                    iso,
                    operation_id=op_id,
                    action="compensate_a_revocation",
                    compensates_operation_id=op_id,
                )
            self.assertEqual(codec.ReasonCode.CONFLICT, ctx.exception.diagnostic.reason_code)

            # Preparing a mutated request payload under an already prepared operation_id MUST also halt with CONFLICT.
            op2 = "OP-conflict-prep-510"
            req_a = a_revocation.build_revocation_request(
                iso,
                operation_id=op2,
                action="compensate_a_revocation",
                compensates=a_revocation._extract_compensates_relation(iso, op_id),
            )
            a_revocation.prepare(iso, operation_id=op2, request=req_a)
            req_b = deepcopy(req_a)
            req_b["candidate_policy"]["policy_revision"] = int(req_b["candidate_policy"]["policy_revision"]) + 5
            req_b["candidate_policy_digest"] = codec.raw_digest(projection.serialized(req_b["candidate_policy"]))
            with self.assertRaises(codec.CodecError) as ctx2:
                a_revocation.prepare(iso, operation_id=op2, request=req_b)
            self.assertEqual(codec.ReasonCode.CONFLICT, ctx2.exception.diagnostic.reason_code)

    def test_11_policy_only_compensation_restores_a_write_allowed_without_claiming_code_restoration(self) -> None:
        with self._mutable_revoked_workspace() as iso:
            rev_op = a_revocation.DEFAULT_OPERATION_ID
            comp_op = "OP-comp-after-rev-510"

            rc, comp = _run_cli_json(
                [
                    "--root", str(iso),
                    "--compensate",
                    "--operation-id", comp_op,
                    "--compensates-operation-id", rev_op,
                ],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc, comp)
            self.assertTrue(comp["ok"])
            self.assertEqual("policy_compensation_committed", comp["revocation_status"])
            self.assertTrue(comp["published"])
            self.assertFalse(comp["invariants"]["automatic_source_code_restoration"])
            self.assertFalse(comp["invariants"]["journal_deletes_source_code"])
            self.assertFalse(comp["story_5_10_completed"])
            self.assertFalse(comp["a_write_compatibility_retired"])

            pol = codec.strict_json_loads((iso / a_revocation.POLICY_PATH).read_bytes())
            self.assertEqual("B", pol["switch_boundary"]["default_route"])
            self.assertTrue(pol["switch_boundary"]["a_write_allowed"])
            self.assertEqual(list(a_revocation.ACTIVE_A_OPERATIONS), pol["switch_boundary"]["allowed_a_operations"])
            self.assertTrue(records.published_bundle(iso, task_join=commit._task_join(iso))["scope_ids"])

    def test_12_completion_truth_gate_requires_all_three_live_requirements(self) -> None:
        # 1. On live ROOT: policy not revoked & shims remain -> story_5_10_completed MUST be False.
        live_comp = a_revocation.evaluate_story_5_10_completion(ROOT)
        self.assertTrue(live_comp["ok"])
        self.assertFalse(live_comp["story_5_10_completed"])
        self.assertFalse(live_comp["a_write_compatibility_retired"])
        self.assertFalse(live_comp["epic_5_can_close"])
        self.assertEqual("blocked", live_comp["story_5_10_status"])
        self.assertFalse(live_comp["gate_5_9_pass_substitutes_for_5_10"])
        self.assertFalse(live_comp["requirements"]["policy_revocation_committed"]["satisfied"])
        self.assertFalse(live_comp["requirements"]["legacy_write_code_cleanup_verified"]["satisfied"])
        self.assertTrue(live_comp["requirements"]["historical_read_access_verified"]["satisfied"])

        # 2. Story 5.9 gate allowed alone does NOT satisfy Story 5.10 completion!
        pre_comp = a_revocation.evaluate_story_5_10_completion(self._allowed_tpl)
        self.assertFalse(pre_comp["story_5_10_completed"])
        self.assertEqual("blocked", pre_comp["story_5_10_status"])

        with self._mutable_revoked_workspace() as iso:
            # 3. After policy revocation ONLY (before legacy write compat shims are cleaned) -> MUST still be False!
            mid_comp = a_revocation.evaluate_story_5_10_completion(iso)
            self.assertTrue(mid_comp["requirements"]["policy_revocation_committed"]["satisfied"])
            self.assertFalse(mid_comp["requirements"]["legacy_write_code_cleanup_verified"]["satisfied"])
            self.assertTrue(mid_comp["requirements"]["historical_read_access_verified"]["satisfied"])
            self.assertFalse(mid_comp["story_5_10_completed"])
            self.assertFalse(mid_comp["a_write_compatibility_retired"])
            self.assertEqual("blocked", mid_comp["story_5_10_status"])

            # CLI --completion-check --require-complete MUST exit 2 while incomplete!
            rc_inc, payload_inc = _run_cli_json(
                ["--root", str(iso), "--completion-check", "--require-complete"],
                via_dev_cli=True,
            )
            self.assertEqual(2, rc_inc, payload_inc)
            self.assertFalse(payload_inc["story_5_10_completed"])

            # 4. Simulate reviewed code cleanup removing the 3 legacy-A write compat tokens in isolated clone ONLY.
            for item in a_revocation.LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS:
                p = iso / item["path"]
                txt = p.read_text(encoding="utf-8")
                repl = (
                    "def _removed_in_isolated_cleanup"
                    if item["token"].startswith("def ")
                    else '"removed_in_isolated_cleanup"'
                )
                p.write_text(txt.replace(item["token"], repl), encoding="utf-8")

            # 5. Break historical read access (corrupt task-origins.v1.json) -> MUST still be False!
            orig_p = iso / a_revocation.ORIGINS_PATH
            orig_saved = orig_p.read_bytes()
            orig_p.write_bytes(b"{corrupt-json")
            broken_hist = a_revocation.evaluate_story_5_10_completion(iso)
            self.assertTrue(broken_hist["requirements"]["policy_revocation_committed"]["satisfied"])
            self.assertTrue(broken_hist["requirements"]["legacy_write_code_cleanup_verified"]["satisfied"])
            self.assertFalse(broken_hist["requirements"]["historical_read_access_verified"]["satisfied"])
            self.assertFalse(broken_hist["story_5_10_completed"])
            self.assertEqual("blocked", broken_hist["story_5_10_status"])

            # 6. Restore intact historical read access -> ALL 3 genuinely satisfied -> True!
            orig_p.write_bytes(orig_saved)
            all_comp = a_revocation.evaluate_story_5_10_completion(iso)
            self.assertTrue(all_comp["requirements"]["policy_revocation_committed"]["satisfied"])
            self.assertTrue(all_comp["requirements"]["legacy_write_code_cleanup_verified"]["satisfied"])
            self.assertTrue(all_comp["requirements"]["historical_read_access_verified"]["satisfied"])
            self.assertTrue(all_comp["story_5_10_completed"])
            self.assertTrue(all_comp["a_write_compatibility_retired"])
            self.assertTrue(all_comp["epic_5_can_close"])
            self.assertEqual("done", all_comp["story_5_10_status"])

            rc_done, payload_done = _run_cli_json(
                ["--root", str(iso), "--completion-check", "--require-complete"],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc_done, payload_done)
            self.assertTrue(payload_done["story_5_10_completed"])

    def test_13_cli_forbids_bypass_force_source_delete_and_skip_flags_and_dev_cli_parity(self) -> None:
        for flag in (*rev_cli.FORBIDDEN_FLAGS, "--skip-gate", "--skip-59"):
            with self.subTest(flag=flag):
                rc, payload = _run_cli_json(["--root", str(ROOT), flag], via_dev_cli=True)
                self.assertEqual(2, rc, payload)
                self.assertFalse(payload["ok"])
                self.assertEqual("invalid_argument", payload["reason_code"])

        # dev_cli_builders rejects every forbidden attribute and any skip_* attribute.
        for attr in (*dev_cli_builders.A_REVOCATION_FORBIDDEN_FLAGS, "skip_59_gate"):
            with self.subTest(builder_attr=attr):
                ns = SimpleNamespace(root=".", **{attr: True})
                with self.assertRaises(ValueError):
                    dev_cli_builders.build_b_route_a_revocation_cmd(ns)

        # Valid dev_cli_builders output parity with direct CLI script.
        cmd = dev_cli_builders.build_b_route_a_revocation_cmd(
            SimpleNamespace(
                root=".",
                verify_bounded_block=True,
                operation_id="OP-test-510",
                require_scope_leases=True,
                report="logs/ci/2026-12-01/rev-check.json",
            )
        )
        self.assertTrue(cmd[2].endswith("revoke_b_route_a_compatibility.py"))
        self.assertIn("--verify-bounded-block", cmd)
        self.assertIn("--require-scope-leases", cmd)
        self.assertIn("--operation-id", cmd)
        self.assertIn("--report", cmd)

        # dev_cli argparse exposes b-route-a-revocation subparser with expected flags.
        parser = dev_cli.build_parser()
        parsed = parser.parse_args(["b-route-a-revocation", "--root", ".", "--verify-bounded-block"])
        self.assertEqual("b-route-a-revocation", parsed.cmd)
        self.assertTrue(parsed.verify_bounded_block)

    def test_14_report_path_confinement_rejects_reserved_prefixes_non_logs_and_overwrite(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            for rel in (a_revocation.POLICY_PATH, a_revocation.ORIGINS_PATH, a_revocation.CATALOG_PATH):
                shutil.copy2(ROOT / rel, iso / rel)
            for bad_report in (
                "logs/b-route/revocation.json",
                "logs/ci/b-route-protection/revocation.json",
                "logs/ci/capability-planning/revocation.json",
                "logs/ci/2026-12-01/b-route-protection/revocation.json",
                "docs/planning/b-route/revocation.json",
                "../escape.json",
                "logs/ci/2026-12-01/report.txt",
            ):
                with self.subTest(bad_report=bad_report):
                    rc, payload = _run_cli_json(
                        ["--root", str(iso), "--inspect", "--report", bad_report],
                        via_dev_cli=True,
                    )
                    self.assertEqual(2, rc, payload)
                    self.assertFalse(payload["ok"])
                    self.assertIn(payload["reason_code"], ("unsafe_path", "invalid_argument"))

            good_rel = "logs/ci/2026-12-01/story-5-10/allowed-inspect.json"
            rc1, payload1 = _run_cli_json(
                ["--root", str(iso), "--inspect", "--report", good_rel],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc1, payload1)
            self.assertTrue((iso / good_rel).is_file())

            # Second write to exact same report path MUST fail closed (no overwrite).
            rc2, payload2 = _run_cli_json(
                ["--root", str(iso), "--inspect", "--report", good_rel],
                via_dev_cli=True,
            )
            self.assertEqual(2, rc2, payload2)
            self.assertFalse(payload2["ok"])
            self.assertEqual("conflict", payload2["reason_code"])

    def test_15_live_verify_bounded_block_detects_tampered_sprint_status(self) -> None:
        with self._mutable_allowed_workspace() as iso:
            # Make iso blocked by copying live ROOT policy/origins/catalog so 5.9 returns blocked.
            for rel in (a_revocation.POLICY_PATH, a_revocation.ORIGINS_PATH, a_revocation.CATALOG_PATH):
                shutil.copy2(ROOT / rel, iso / rel)
            # Tamper sprint-status.yaml to falsely claim 5-10 is done while live repo is blocked.
            sp = iso / a_revocation.SPRINT_STATUS_PATH
            txt = sp.read_text(encoding="utf-8")
            sp.write_text(
                txt.replace(
                    "5-10-在条件成熟后实际撤权并清理a写入兼容: blocked",
                    "5-10-在条件成熟后实际撤权并清理a写入兼容: done",
                ),
                encoding="utf-8",
            )
            rc, payload = _run_cli_json(["--root", str(iso), "--verify-bounded-block"], via_dev_cli=True)
            self.assertEqual(2, rc, payload)
            self.assertFalse(payload["ok"])
            self.assertFalse(payload["bounded_block_verified"])
            self.assertFalse(payload["checks"]["sprint_status_5_10_blocked"])

    def test_16_step4_status_guard_none_op_legacy_planners_and_readonly_aliases_on_revoked(self) -> None:
        import _b_route_chapter6_recovery as ch6_recovery
        import _b_route_consumer_alignment as consumer_alignment
        import plan_capabilities
        import plan_mvg

        iso = self._revoked_tpl
        sample_a = self._fixture_meta["closure_ids"][0]

        # (a) validate_taskmaster_status_write_guard & evaluate_chapter6_gate(operation=None) blocked on _revoked_tpl.
        with self.assertRaises(codec.CodecError) as sg_ctx:
            ch6_gate.validate_taskmaster_status_write_guard(iso, sample_a, "done")
        self.assertEqual(codec.ReasonCode.CONFLICT, sg_ctx.exception.diagnostic.reason_code)

        gate_none = ch6_gate.evaluate_chapter6_gate(iso, sample_a, operation=None)
        self.assertFalse(gate_none["ok"])
        self.assertFalse(gate_none["execution_allowed"])
        self.assertEqual("conflict", gate_none["reason_code"])
        self.assertEqual("B", gate_none.get("route_required"))

        # Read-only aliases pass policy switch_boundary check on _revoked_tpl (zero conflict; operation preserved),
        # and return full route="A" + execution_allowed=False on a frozen-A repo with complete source archive.
        for ro_op in ("inspect", "read", "resume", "resume-task", "route", "chapter6-route"):
            orig_ro = task_resolver.resolve_task_origin(iso, sample_a, operation=ro_op)
            self.assertEqual(ro_op, orig_ro["operation"])
            self.assertTrue(
                all(d.get("reason_code") != "conflict" for d in orig_ro.get("diagnostics", [])),
                (ro_op, orig_ro),
            )
        for wr_op in ("implement", "run-single-task-chapter6", "compile-triplet"):
            orig_wr = task_resolver.resolve_task_origin(iso, sample_a, operation=wr_op)
            self.assertFalse(orig_wr["ok"])
            self.assertEqual("conflict", orig_wr["diagnostics"][0]["reason_code"])
            self.assertEqual("B", orig_wr.get("route_required"))
            self.assertEqual(wr_op, orig_wr["operation"])

        import _b_route_protection as protection
        from scripts.python.tests.test_b_route_inventory import InventoryTests
        from scripts.python.tests.test_b_route_task_resolver import ResolverRepoBuilder, _build_binding_doc, _build_plan_doc, _make_flow, _owned_ref, _typed_ref

        inv_fix = InventoryTests(methodName="runTest")
        inv_fix.setUp()
        try:
            f_root = inv_fix.root
            r_builder = ResolverRepoBuilder(f_root)
            capture = protection.collect_protection(f_root, inv_fix.epics)
            snap_dir = f_root / "logs/ci/2026-11-23/b-route-protection/r510-ro"
            snap_dir.mkdir(parents=True, exist_ok=False)
            protection.write_capture(snap_dir, capture)
            snap_rel = "logs/ci/2026-11-23/b-route-protection/r510-ro/snapshot.json"
            snap_raw = (f_root / snap_rel).read_bytes()
            m_doc = inv_fix.load(task_resolver.TRIPLET["master"])
            frozen_ids = sorted(t["id"] for t in m_doc["master"]["tasks"])
            scope_raw = r_builder.put_json(
                task_resolver.CHAPTER3_TASK_SCOPE,
                {
                    "schema_version": "chapter3.task-scope.v1",
                    "mode": "reconcile-existing-only",
                    "master_path": task_resolver.TRIPLET["master"],
                    "expected_master_task_count": len(frozen_ids),
                    "allowed_numeric_task_ids": frozen_ids,
                },
            )
            f_tid = frozen_ids[0]
            b_doc = inv_fix.load(task_resolver.TRIPLET["back"])
            next_tid = max(t["id"] for t in m_doc["master"]["tasks"]) + 1
            m_doc["master"]["tasks"].append({"id": next_tid, "title": "B Task", "status": "pending", "dependencies": []})
            b_doc.append({"id": f"NG-{next_tid:04d}", "taskmaster_id": next_tid, "title": "B Task", "status": "pending"})
            inv_fix.dump(task_resolver.TRIPLET["master"], m_doc)
            inv_fix.dump(task_resolver.TRIPLET["back"], b_doc)
            src = r_builder.write_sources_and_proof(use_log_proof=True)
            p_path, b_path = "docs/planning/b-route/plans/p-ro/1.json", "docs/planning/b-route/bindings/p-ro/1.json"
            p_doc = _build_plan_doc(
                plan_id="p-ro", revision=1, source_manifest_ref=src["manifest_ref"], source_ledger_ref=src["ledger_ref"],
                source_revision=src["source_revision"], source_manifest_digest=src["source_manifest_digest"], proof_ref=src["proof_ref"],
                requirements=[{"requirement_id": "REQ-1", "source_block_ids": ["BLK-REWARD-1"], "acceptance_intent": "B", "non_task_sinks": []}],
                flows=[_make_flow("flow-b", ["REQ-1"])], commands=[], states=[], logical_references=[],
                requirement_verification=[{"requirement_id": "REQ-1", "disposition": "flow", "flow_id": "flow-b", "rationale": "B", "sink_id": None, "verification_ref": None, "authority_ref": None, "evidence_ids": []}],
                requirement_route_memberships=[{"requirement_id": "REQ-1", "flow_id": "flow-b", "observable_role": "primary"}],
                requirement_evidence=[], evidence_source_refs=[],
            )
            p_raw = r_builder.put_json(p_path, p_doc)
            p_ref = _typed_ref(p_path, "newrouge.b-route-plan.v1", "p-ro", 1, p_raw)
            b_doc_p = _build_binding_doc(
                plan_id="p-ro", binding_revision=1, plan_ref=p_ref, stage="3C",
                task_mappings=[{"task_id": next_tid, "view_refs": [{"view": "back", "business_id": f"NG-{next_tid:04d}"}], "requirement_ids": ["REQ-1"], "flow_ids": ["flow-b"], "part_kinds": ["domain_rules"], "roles": ["producer"], "obligation_ids": []}],
                obligations=[],
            )
            b_raw = r_builder.put_json(b_path, b_doc_p)
            b_ref = _typed_ref(b_path, "newrouge.b-route-binding.v1", "p-ro", 1, b_raw)
            r_builder.commit_bundle(
                operation_id="op-ro-510", plans=[(p_path, p_doc)], bindings=[(b_path, b_doc_p)],
                origins_tasks=[{"task_id": next_tid, "source_refs": [src["source_owned"]], "plan_refs": [p_ref], "binding_refs": [b_ref]}],
                frozen_a_refs=[_owned_ref("frozen_a_inventory", snap_rel, [(snap_rel, snap_raw)]), _owned_ref("authority", task_resolver.CHAPTER3_TASK_SCOPE, [(task_resolver.CHAPTER3_TASK_SCOPE, scope_raw)])],
                allowed_a_operations=["resume-task", "chapter6-route"], a_write_allowed=False,
                authority_pins=[(src["manifest_rel"], src["manifest_raw"]), (src["ledger_rel"], src["ledger_raw"]), (src["proof_rel"], src["proof_raw"]), (snap_rel, snap_raw)],
                scope_map={"scope-b": ([p_path], [b_path])},
            )
            for ro_op in ("inspect", "read", "resume", "resume-task", "route", "chapter6-route"):
                res_full_ro = task_resolver.resolve_task_origin(f_root, f_tid, operation=ro_op)
                self.assertTrue(res_full_ro["ok"] and res_full_ro["route"] == "A", (ro_op, res_full_ro))
                self.assertFalse(res_full_ro["frozen_a_boundary"]["a_write_allowed"])
        finally:
            inv_fix.tearDown()

        rec_exec = ch6_recovery.evaluate_chapter6_recovery(iso, sample_a, operation="resume", recommendation_only=False)
        self.assertFalse(rec_exec["ok"])
        self.assertFalse(rec_exec["execution_allowed"])

        # Legacy A planners reject apply / rebind_handoff on _revoked_tpl.
        with self.assertRaisesRegex(ValueError, "a_write_allowed=false"):
            plan_mvg.apply(iso, run_id="dummy-run", confirm=True)
        with self.assertRaisesRegex(ValueError, "a_write_allowed=false"):
            plan_mvg.rebind_handoff(iso, run_id="dummy-run", task_id="1", change_plan_path=None, out_path=None)
        with self.assertRaisesRegex(ValueError, "a_write_allowed=false"):
            plan_capabilities.apply(iso, run_id="dummy-run", alignment_override=None, confirm=True)

        # (e) consumer_alignment stays ok=True, default_b_enabled=True on _revoked_tpl.
        align = consumer_alignment.audit_b_route_consumer_alignment(iso, probe_temp_contracts=True)
        self.assertTrue(align["ok"], align.get("diagnostics"))
        self.assertTrue(align["invariants"]["default_b_enabled"], align)

    def test_17_step4_deleting_b_task_134_from_origins_blocks_without_downgrading_to_a(self) -> None:
        with self._mutable_revoked_workspace() as iso:
            orig_p = iso / a_revocation.ORIGINS_PATH
            orig_doc = codec.strict_json_loads(orig_p.read_bytes())
            orig_doc["tasks"] = [r for r in orig_doc["tasks"] if r.get("task_id") != 134]
            orig_p.write_bytes(projection.serialized(orig_doc))

            res_134 = task_resolver.resolve_task_origin(iso, 134, operation="resume")
            self.assertFalse(res_134["ok"])
            self.assertEqual("blocked", res_134["route"])
            self.assertEqual("B", res_134.get("route_required"))

    def test_18_step4_collision_post_compensate_non_noop_forged_compensate_and_prepared_recover(self) -> None:
        # (c.1) Cross-type operation_id collision (OP-b-route-default-switch-58) rejected before pending.json write.
        with self._mutable_allowed_workspace() as iso:
            pending_p = iso / "logs/b-route/pending.json"
            self.assertFalse(pending_p.exists())
            rc_col, res_col = _run_cli_json(
                ["--root", str(iso), "--apply", "--operation-id", "OP-b-route-default-switch-58"],
                via_dev_cli=True,
            )
            self.assertEqual(2, rc_col, res_col)
            self.assertEqual("conflict", res_col["reason_code"])
            self.assertFalse(pending_p.exists())

            # Forged --compensate while a_write_allowed is still True MUST fail closed.
            rc_fg1, res_fg1 = _run_cli_json(
                [
                    "--root", str(iso),
                    "--compensate",
                    "--operation-id", "OP-forged-comp-510",
                    "--compensates-operation-id", "OP-b-route-default-switch-58",
                ],
                via_dev_cli=True,
            )
            self.assertEqual(2, rc_fg1, res_fg1)
            self.assertEqual("conflict", res_fg1["reason_code"])

            # Interrupted prepared operation advances cleanly via --recover (reserve -> commit).
            prep_op = "OP-prepared-recover-510"
            req = a_revocation.build_revocation_request(iso, operation_id=prep_op, gate_report=self._allowed_gate)
            a_revocation.prepare(iso, operation_id=prep_op, request=req, gate_report=self._allowed_gate)
            rc_pr, res_pr = _run_cli_json(["--root", str(iso), "--recover", "--operation-id", prep_op], via_dev_cli=True)
            self.assertEqual(0, rc_pr, res_pr)
            self.assertTrue(res_pr["published"])

        # (c.2) Post-compensate --apply check & forged --compensate on _revoked_tpl.
        with self._mutable_revoked_workspace() as iso:
            rc_fg2, res_fg2 = _run_cli_json(
                [
                    "--root", str(iso),
                    "--compensate",
                    "--operation-id", "OP-forged-comp2-510",
                    "--compensates-operation-id", "OP-b-route-default-switch-58",
                ],
                via_dev_cli=True,
            )
            self.assertEqual(2, rc_fg2, res_fg2)
            self.assertEqual("conflict", res_fg2["reason_code"])

            rc_c, res_c = _run_cli_json(
                [
                    "--root", str(iso),
                    "--compensate",
                    "--operation-id", "OP-comp-valid-510",
                    "--compensates-operation-id", a_revocation.DEFAULT_OPERATION_ID,
                ],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc_c, res_c)

            # Reusing the compensated revocation operation_id MUST fail closed with CONFLICT (never noop=True!).
            rc_old, res_old = _run_cli_json(
                ["--root", str(iso), "--apply", "--operation-id", a_revocation.DEFAULT_OPERATION_ID],
                via_dev_cli=True,
            )
            self.assertEqual(2, rc_old, res_old)
            self.assertEqual("conflict", res_old["reason_code"])
            self.assertFalse(res_old["noop"])

            # Applying with a new operation_id after compensation executes real revocation (noop=False).
            rc_new, res_new = _run_cli_json(
                ["--root", str(iso), "--apply", "--operation-id", "OP-rerevoke-after-comp-510"],
                via_dev_cli=True,
            )
            self.assertEqual(0, rc_new, res_new)
            self.assertTrue(res_new["published"])
            self.assertFalse(res_new["noop"])

    def test_19_step4_code_cleanup_ast_missing_file_and_case_insensitive_report_and_cli_hardening(self) -> None:
        with self._mutable_revoked_workspace() as iso:
            # (d) Corrupting syntax OR deleting a target .py file fails _audit_legacy_write_code_cleanup.
            t0_path = iso / a_revocation.LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS[0]["path"]
            saved_bytes = t0_path.read_bytes()
            t0_path.write_text("def broken_syntax(:\n", encoding="utf-8")
            self.assertFalse(a_revocation._audit_legacy_write_code_cleanup(iso)["verified"])
            t0_path.unlink()
            self.assertFalse(a_revocation._audit_legacy_write_code_cleanup(iso)["verified"])
            t0_path.write_bytes(saved_bytes)

            # Deleting legacy A tasks from tasks.json fails completion without falling back to B task 134.
            tasks_p = iso / a_exit_gate.TRIPLET["master"]
            t_doc = codec.strict_json_loads(tasks_p.read_bytes())
            t_doc["master"]["tasks"] = [r for r in t_doc["master"]["tasks"] if r["id"] in (134, 135)]
            tasks_p.write_bytes(projection.serialized(t_doc))
            comp_del = a_revocation.evaluate_story_5_10_completion(iso)
            self.assertFalse(comp_del["requirements"]["historical_read_access_verified"]["satisfied"])

        # (f) Case-insensitive reserved report paths, --require-complete across inspect modes, & dev_cli ValueError.
        for bad_case_path in ("logs/B-ROUTE/bad.json", "logs/CI/B-ROUTE-SOURCE/bad.json", "logs/ci/2026-12-01/B-ROUTE-SOURCE/bad.json"):
            rc_r, res_r = _run_cli_json(["--root", str(ROOT), "--inspect", "--report", bad_case_path], via_dev_cli=True)
            self.assertEqual(2, rc_r, res_r)
            self.assertEqual("unsafe_path", res_r["reason_code"])

        for insp_flag in ("--inspect", "--verify-bounded-block", "--verify-readiness"):
            rc_ic, _ = _run_cli_json(["--root", str(ROOT), insp_flag, "--require-complete"], via_dev_cli=True)
            self.assertEqual(2, rc_ic, insp_flag)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_ve = dev_cli.cmd_b_route_a_revocation(SimpleNamespace(root="", inspect=True))
        self.assertEqual(2, rc_ve)
        ve_doc = codec.strict_json_loads(buf.getvalue().strip().encode("utf-8"))
        self.assertEqual("invalid_argument", ve_doc["reason_code"])
        self.assertEqual(6, len(ve_doc["diagnostics"][0]))


if __name__ == "__main__":
    unittest.main()
