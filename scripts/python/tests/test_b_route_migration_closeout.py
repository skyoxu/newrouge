"""Deterministic unit and integration tests for Story 5.11 compensation counterexamples and honest migration closeout."""
from __future__ import annotations

import ast
import contextlib
from copy import deepcopy
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PY = ROOT / "scripts/python"
if str(SCRIPTS_PY) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PY))

import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_compensation as compensation
import _b_route_default_switch as default_switch
import _b_route_inventory as inventory
import _b_route_migration_closeout as closeout
import _b_route_records as records
import _b_route_schema_resources as schema_resources
import _b_route_source_audit as source_audit
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal
import dev_cli
import dev_cli_builders
import verify_b_route_migration_closeout as closeout_cli
from scripts.python.tests.test_b_route_a_exit_gate import (
    _copy_entry,
    _materialize_full_governance_workspace,
    _snapshot_protected_files,
)


def _run_cli_json(argv: list[str], *, via_dev_cli: bool = False) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = dev_cli.main(["b-route-migration-closeout", *argv]) if via_dev_cli else closeout_cli.main(argv)
    out = buf.getvalue().strip()
    assert out, f"empty CLI stdout for argv={argv} (rc={rc})"
    return rc, codec.strict_json_loads(out.encode("utf-8"))


def _restore_mutable_work_clone(src_tpl: Path, work_clone: Path) -> None:
    (work_clone / "docs/workflows/story-5-11-post-edit-marker.md").unlink(missing_ok=True)
    for rel_dir in (
        "docs/planning/b-route",
        ".taskmaster/tasks",
        "_bmad-output/implementation-artifacts/b-route",
    ):
        dst_dir = work_clone / rel_dir
        src_dir = src_tpl / rel_dir
        if dst_dir.exists():
            shutil.rmtree(dst_dir)
        if src_dir.exists():
            shutil.copytree(src_dir, dst_dir)
    src_logs = src_tpl / "logs"
    dst_logs = work_clone / "logs"
    if not (src_tpl / closeout.SNAPSHOT_REL).is_file() or not (work_clone / closeout.SNAPSHOT_REL).is_file():
        if dst_logs.exists():
            shutil.rmtree(dst_logs)
        if src_logs.exists():
            shutil.copytree(src_logs, dst_logs)
    else:
        for sub in ("logs/ci/2026-12-01", "logs/ci/b-route-operations", "logs/ci/b-route-reopen"):
            p = work_clone / sub
            if p.exists():
                shutil.rmtree(p)


class BRouteMigrationCloseoutTests(unittest.TestCase):
    _base_td: tempfile.TemporaryDirectory[str]
    _clean_tpl: Path
    _work_tpl: Path
    _full_res: dict

    @classmethod
    def setUpClass(cls) -> None:
        cls._full_res = closeout.verify_migration_closeout(
            ROOT, run_isolated_probes=True, verify_committed_summary=True,
        )
        cls._base_td = tempfile.TemporaryDirectory(prefix="nr-s511-tpl-")
        base_dir = Path(cls._base_td.name)
        cls._clean_tpl = base_dir / "clean-tpl"
        cls._clean_tpl.mkdir()
        _materialize_full_governance_workspace(ROOT, cls._clean_tpl)
        for extra_rel in (
            "NewRouge.csproj",
            "Game.Core/Game.Core.csproj",
            "Game.Core.Tests",
            "Game.Godot/Scenes",
            "Game.Godot/Translations",
            "Tests.Godot/tests",
            "knowledge/indexes",
            "_bmad-output/planning-artifacts/prds",
            "_bmad-output/prds",
            "logs/ci/2026-11-26/b-route-protection/reward-52-prot",
            "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare",
            "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json",
            "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json",
        ):
            _copy_entry(ROOT, cls._clean_tpl, extra_rel)
        cls._work_tpl = base_dir / "work-tpl"
        shutil.copytree(cls._clean_tpl, cls._work_tpl)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._base_td.cleanup()

    @contextlib.contextmanager
    def _mutable_workspace(self):
        _restore_mutable_work_clone(self._clean_tpl, self._work_tpl)
        try:
            yield self._work_tpl
        finally:
            _restore_mutable_work_clone(self._clean_tpl, self._work_tpl)

    def test_01_ast_zero_json_loads_tool_identity_and_lock_set_1_untouched(self) -> None:
        for rel in (
            "scripts/python/_b_route_migration_closeout.py",
            "scripts/python/verify_b_route_migration_closeout.py",
            "scripts/python/tests/test_b_route_migration_closeout.py",
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if (
                        node.func.attr == "loads"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "json"
                    ):
                        self.fail(f"Forbidden json.loads call found in {rel}:{node.lineno}")

        runner = ROOT / "scripts/python/openai_isolated_model_runner.py"
        tid = source_audit.tool_identity(ROOT, runner, "gpt-5.4")
        tool_keys = set((tid.get("tools") or {}).keys())
        self.assertFalse(any("_b_route_migration_closeout" in k for k in tool_keys), sorted(tool_keys))
        self.assertFalse(any("verify_b_route_migration_closeout" in k for k in tool_keys), sorted(tool_keys))
        self.assertEqual(7, len(schema_resources.FORMAL))
        self.assertNotIn(closeout.SUMMARY_SCHEMA_VERSION, schema_resources.FORMAL)
        self.assertNotIn(closeout.SCHEMA_VERSION, schema_resources.FORMAL)
        self.assertTrue(hasattr(inventory, "GROUPS"))

    def test_02_live_closeout_reconciliation_and_committed_summary_deterministic_parity(self) -> None:
        res = self._full_res
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertEqual("ok", res["reason_code"])
        self.assertTrue(all(res["live_checks"].values()), res["live_checks"])
        self.assertFalse(res["invariants"]["live_authority_mutated"])
        self.assertFalse(res["invariants"]["publish_pointer_mutated"])
        self.assertFalse(res["invariants"]["workflow_md_mutated"])
        self.assertFalse(res["invariants"]["a_write_compatibility_retired"])
        self.assertFalse(res["invariants"]["whole_game_accepted"])
        self.assertFalse(res["invariants"]["epic_5_overall_completed"])
        self.assertFalse(res["runtime_verified"])
        self.assertFalse(res["default_b_enabled"])
        comm_raw = (ROOT / closeout.CLOSEOUT_SUMMARY_PATH).read_bytes()
        comm_doc = codec.strict_json_loads(comm_raw)
        if (ROOT / closeout.SNAPSHOT_REL).is_file():
            self.assertEqual(codec.canonical_digest(comm_doc), codec.canonical_digest(res["summary"]))
        else:
            self.assertEqual(
                codec.canonical_digest(closeout._strip_snapshot_only_fields(comm_doc)),
                codec.canonical_digest(closeout._strip_snapshot_only_fields(res["summary"])),
            )

    def test_03_ac1_policy_switch_rollback_preserves_post_edits_task_progress_and_b_origins(self) -> None:
        ac1 = self._full_res["isolated_probes"]["ac1_compensation_preservation"]
        self.assertIsNotNone(ac1)
        self.assertTrue(ac1["ok"], ac1)
        checks = ac1["checks"]
        self.assertTrue(checks["policy_switch_compensation_committed"])
        self.assertTrue(checks["post_edit_preserved"])
        self.assertTrue(checks["live_task_status_preserved"])
        self.assertTrue(checks["b_origins_not_downgraded_to_a"])
        self.assertEqual("A", ac1["details"]["compensated_default_route"])
        self.assertEqual(3, ac1["details"]["compensated_policy_revision"])
        self.assertEqual([134, 135], ac1["details"]["preserved_b_task_ids"])

    def test_04_ac1_binding_compensation_preserves_b_tasks_and_blocks_missing_b_governance_without_downgrade_to_a(self) -> None:
        ac1 = self._full_res["isolated_probes"]["ac1_compensation_preservation"]
        self.assertTrue(ac1["checks"]["insufficient_b_governance_blocked_not_legacy_a"], ac1)
        self.assertTrue(ac1["checks"]["binding_compensation_preserved_history_status_and_b_origins"], ac1)
        with self._mutable_workspace() as iso:
            if not (iso / closeout.SNAPSHOT_REL).is_file():
                closeout._compact_clean_clone_commits_in_isolated_ws(iso)
            _, pol_before = closeout._read_json(iso, closeout.POLICY_PATH)
            comp_cand = default_switch.build_candidate_policy(iso, current_policy_doc=pol_before, target_default_route="A", a_write_allowed=True)
            comp_req = default_switch.build_switch_request(
                iso, operation_id="OP-test04-policy-comp", action="compensate_policy_switch",
                candidate_policy=comp_cand, compensates=closeout._switch_compensates_relation(iso, default_switch.DEFAULT_OPERATION_ID),
            )
            default_switch._execute_commit_lifecycle(iso, "OP-test04-policy-comp", comp_req)
            closeout._publish_binding_compensation_rev6(
                iso,
                operation_id="OP-test04-stage4-rollback",
                rationale_note="Test 04 Stage-4 rollback leaves Stage-5 insufficient",
                target_stage="4",
            )
            graph = journal.operation_state_graph(iso)
            self.assertTrue(all(op["operation_id"] in graph["terminals"] for op in graph["operations"]))
            for tid in (134, 135):
                origin = task_resolver.resolve_task_origin(iso, tid)
                gate = ch6_gate.evaluate_chapter6_gate(iso, tid, operation="run-single-task-chapter6")
                self.assertTrue(origin.get("ok"), origin)
                self.assertEqual("B", origin.get("route"))
                self.assertFalse(gate.get("ok"))
                self.assertFalse(gate.get("execution_allowed"))
                self.assertEqual("B", gate.get("route"))
                self.assertTrue(bool(gate.get("diagnostics")))

    def test_05_ac1_stale_historical_before_overwrite_on_policy_or_binding_is_blocked(self) -> None:
        ac1 = self._full_res["isolated_probes"]["ac1_compensation_preservation"]
        self.assertTrue(ac1["checks"]["stale_before_overwrite_rejected"], ac1)
        self.assertTrue(ac1["checks"]["plan_preserve_rejects_stale_overwrite"], ac1)
        self.assertEqual(codec.ReasonCode.INPUT_STALE.value, ac1["details"]["plan_stale_overwrite_code"])
        with self._mutable_workspace() as iso:
            _, plan_doc = closeout._read_json(iso, closeout.PLAN_1_REL)
            post_edited = deepcopy(plan_doc)
            post_edited["requirements"][0]["acceptance_intent"] = (
                f"{post_edited['requirements'][0]['acceptance_intent']} [post-edit-guard]"
            )
            with self.assertRaises(codec.CodecError) as ctx:
                compensation._preserve_plan(post_edited, deepcopy(plan_doc), deepcopy(plan_doc))
            self.assertEqual(codec.ReasonCode.INPUT_STALE, ctx.exception.diagnostic.reason_code)

    def test_06_ac2_identical_compensation_replay_is_noop_and_preserves_history(self) -> None:
        ac2 = self._full_res["isolated_probes"]["ac2_fault_and_conflict_guards"]
        self.assertIsNotNone(ac2)
        self.assertTrue(ac2["ok"], ac2)
        self.assertTrue(ac2["checks"]["identical_compensation_replay_noop"])
        self.assertFalse(ac2["details"]["runtime_verified"])
        self.assertFalse(ac2["details"]["fake_model_admission"])

    def test_07_ac2_msvcrt_lock_contention_and_mid_commit_interruption_halt_and_recover(self) -> None:
        ac2 = self._full_res["isolated_probes"]["ac2_fault_and_conflict_guards"]
        self.assertTrue(ac2["checks"]["msvcrt_lock_contention_fail_closed"], ac2)
        self.assertEqual(codec.ReasonCode.CONFLICT.value, ac2["details"]["lock_contention_code"])
        self.assertTrue(ac2["checks"]["interrupted_compensation_recovery_preserves_audit_and_budgets"], ac2)
        self.assertTrue(ac2["checks"]["interrupted_compensation_post_edit_halts_without_overwrite"], ac2)
        self.assertIn(
            ac2["details"]["interrupted_postedit_code"],
            (codec.ReasonCode.INPUT_STALE.value, codec.ReasonCode.CONFLICT.value),
        )

    def test_08_ac2_corrupt_bytes_and_same_id_different_content_conflict_preserve_prior_audit_and_budgets(self) -> None:
        ac2 = self._full_res["isolated_probes"]["ac2_fault_and_conflict_guards"]
        self.assertTrue(ac2["checks"]["corrupt_envelope_and_receipt_halt_fail_closed"], ac2)
        self.assertIsNotNone(ac2["details"]["corrupt_envelope_code"])
        self.assertIsNotNone(ac2["details"]["corrupt_receipt_code"])
        self.assertTrue(ac2["checks"]["same_operation_id_different_content_conflict"], ac2)
        self.assertEqual(codec.ReasonCode.CONFLICT.value, ac2["details"]["same_id_different_content_code"])
        self.assertTrue(ac2["checks"]["zero_budget_epoch_reopen_reset_or_fake_runtime_pass"], ac2)

    def test_09_ac3_selective_invalidation_invalidates_reward_scope_and_reuses_unaffected_continue_flow(self) -> None:
        ac3 = self._full_res["isolated_probes"]["ac3_selective_invalidation_and_reuse"]
        self.assertIsNotNone(ac3)
        self.assertTrue(ac3["ok"], ac3)
        checks = ac3["checks"]
        self.assertTrue(checks["affected_task_input_set_invalidated"])
        self.assertTrue(checks["affected_chapter5_readiness_invalidated"])
        self.assertTrue(checks["affected_flow_scope_invalidated"])
        self.assertTrue(checks["unaffected_flow_same_snapshot_reusable"])
        self.assertTrue(checks["stale_reward_runtime_verdict_blocked"])
        self.assertNotEqual(
            ac3["details"]["before_reward_scope_id"],
            ac3["details"]["after_reward_scope_id"],
        )

    def test_10_ac3_cross_snapshot_splicing_and_single_flow_as_full_mvg_are_rejected(self) -> None:
        ac3 = self._full_res["isolated_probes"]["ac3_selective_invalidation_and_reuse"]
        self.assertTrue(ac3["checks"]["cross_snapshot_splicing_rejected"], ac3)
        self.assertTrue(ac3["checks"]["partial_or_single_flow_cannot_claim_full_mvg"], ac3)

    def test_11_ac3_knowledge_and_planning_page_follow_canonical_catalog_with_zero_pointer_writes(self) -> None:
        ac3 = self._full_res["isolated_probes"]["ac3_selective_invalidation_and_reuse"]
        self.assertTrue(ac3["checks"]["knowledge_and_planning_page_aligned_to_canonical_catalog"], ac3)
        self.assertTrue(ac3["details"]["publish_pointers_unchanged"], ac3)

    def test_12_ac4_summary_tracks_4_9_to_5_10_ac_br_01_to_23_and_observability_invariants(self) -> None:
        summary = self._full_res["summary"]
        self.assertEqual(closeout.SUMMARY_SCHEMA_VERSION, summary["schema_version"])
        self.assertTrue(summary["default_b_for_new_work_switched"])
        self.assertTrue(summary["a_exit_gate_delivered"])
        expected_elig = "blocked" if (ROOT / closeout.SNAPSHOT_REL).is_file() else "unknown"
        self.assertEqual(expected_elig, summary["live_a_exit_eligibility"])
        self.assertEqual("NewRouge.csproj", summary["reward_dual_path_handoff"]["environment"]["csproj_path"])
        self.assertFalse(summary["a_write_revoked"])
        self.assertFalse(summary["legacy_write_code_cleaned"])
        self.assertEqual("blocked", summary["story_5_10_status"])
        self.assertTrue(summary["historical_read_access_valid"])
        self.assertTrue(summary["reward_dual_path_runtime_verified"])
        self.assertTrue(summary["reward_manual_visual_feel_pending"])
        self.assertFalse(summary["reward_flow_completed"])
        self.assertFalse(summary["cumulative_full_mvg_completed"])
        self.assertFalse(summary["epic_5_overall_completed"])
        self.assertEqual("in-progress", summary["epic_5_sprint_status_required"])
        self.assertEqual(23, summary["reward_dual_path_handoff"]["ac_br_count"])
        self.assertEqual("unknown", summary["observability_handoff"]["billed_cost"])
        self.assertFalse(summary["observability_handoff"]["speedup_or_cost_gate_enforced"])
        self.assertFalse(summary["observability_handoff"]["second_state_machine_created"])
        for key in ("4.9", "4.10", "5.1", "5.2", "5.3", "5.4", "5.5", "5.6", "5.7", "5.8", "5.9", "5.10", "5.11"):
            self.assertIn(key, summary["story_evidence_refs"])

    def test_13_ac5_tampering_sprint_status_5_10_done_or_epic_5_done_fails_closed(self) -> None:
        for needle, replacement in (
            (f"{closeout.STORY_5_10_KEY}: blocked", f"{closeout.STORY_5_10_KEY}: done"),
            ("epic-5: in-progress", "epic-5: done"),
        ):
            with self._mutable_workspace() as iso:
                sp = iso / closeout.SPRINT_STATUS_PATH
                txt = sp.read_text(encoding="utf-8")
                self.assertIn(needle, txt)
                sp.write_text(txt.replace(needle, replacement, 1), encoding="utf-8")
                rc, payload = _run_cli_json(["--root", str(iso), "--fast", "--verify-committed"])
                self.assertEqual(2, rc, payload)
                self.assertFalse(payload["ok"])
                self.assertFalse(payload["live_checks"]["sprint_status_preserves_5_10_blocked_and_epic_5_in_progress"])

    def test_14_clean_clone_without_logs_passes_verify_committed_fast_with_zero_writes(self) -> None:
        with self._mutable_workspace() as clone_root:
            shutil.rmtree(clone_root / "logs", ignore_errors=True)
            self.assertFalse((clone_root / "logs").exists())
            before = _snapshot_protected_files(clone_root)
            rc, payload = _run_cli_json(["--root", str(clone_root), "--fast", "--verify-committed"], via_dev_cli=True)
            after = _snapshot_protected_files(clone_root)
            self.assertEqual(0, rc, payload)
            self.assertTrue(payload["ok"], payload)
            self.assertFalse(payload["live_details"]["snapshot_present_in_workspace"])
            self.assertEqual(before, after)
            self.assertFalse((clone_root / "logs").exists())

    def test_15_cli_forbids_mutation_bypass_skip_flags_and_dev_cli_parity(self) -> None:
        for bad_flag in (
            "--apply",
            "--rollback-live",
            "--force-epic-done",
            "--retire-a",
            "--write",
            "--commit",
            "--publish",
            "--mutate-tasks",
            "--force",
            "--skip-probes",
        ):
            rc1, p1 = _run_cli_json([bad_flag])
            rc2, p2 = _run_cli_json([bad_flag], via_dev_cli=True)
            self.assertEqual(2, rc1, bad_flag)
            self.assertEqual(2, rc2, bad_flag)
            self.assertFalse(p1["ok"])
            self.assertFalse(p2["ok"])
            self.assertEqual(codec.ReasonCode.INVALID_ARGUMENT.value, p1["reason_code"])
            self.assertEqual(codec.ReasonCode.INVALID_ARGUMENT.value, p2["reason_code"])
        rc_combo, p_combo = _run_cli_json(["--write-summary", "--verify-committed"])
        self.assertEqual(2, rc_combo)
        self.assertEqual(codec.ReasonCode.INVALID_ARGUMENT.value, p_combo["reason_code"])

    def test_16_report_path_confinement_rejects_case_insensitive_reserved_prefixes_and_overwrite(self) -> None:
        with self._mutable_workspace() as iso:
            for bad_rel in (
                "logs/B-ROUTE/bad.json",
                "logs/ci/B-ROUTE-PROTECTION/bad.json",
                "logs/ci/CAPABILITY-PLANNING/bad.json",
                "logs/ci/B-ROUTE-SOURCE-AUDIT/bad.json",
                "logs/other/B-ROUTE-SOURCE/bad.json",
                "docs/planning/b-route/bad-report.json",
            ):
                with self.assertRaises(codec.CodecError) as ctx:
                    closeout.validate_closeout_report_path(iso, bad_rel)
                self.assertIn(
                    ctx.exception.diagnostic.reason_code,
                    (codec.ReasonCode.UNSAFE_PATH, codec.ReasonCode.INVALID_ARGUMENT),
                    bad_rel,
                )
            good_rel = "logs/ci/2026-12-01/story-5-11-unit/report.json"
            written = closeout.write_closeout_report(iso, good_rel, {"ok": True})
            self.assertTrue(written.is_file())
            with self.assertRaises(codec.CodecError) as dup_ctx:
                closeout.validate_closeout_report_path(iso, good_rel)
            self.assertEqual(codec.ReasonCode.CONFLICT, dup_ctx.exception.diagnostic.reason_code)

    def test_17_clean_clone_without_logs_passes_full_isolated_probes_with_zero_writes(self) -> None:
        with self._mutable_workspace() as clone_root:
            shutil.rmtree(clone_root / "logs", ignore_errors=True)
            self.assertFalse((clone_root / "logs").exists())
            before = _snapshot_protected_files(clone_root)
            rc, payload = _run_cli_json(["--root", str(clone_root), "--verify-committed"], via_dev_cli=True)
            after = _snapshot_protected_files(clone_root)
            self.assertEqual(0, rc, payload.get("diagnostics"))
            self.assertTrue(payload["ok"], payload.get("diagnostics"))
            self.assertTrue(payload["isolated_probes"]["executed"])
            self.assertEqual(before, after)
            self.assertFalse((clone_root / "logs").exists())

    def test_18_tampered_committed_summary_and_write_summary_pre_write_guards(self) -> None:
        with self._mutable_workspace() as iso:
            sum_path = iso / closeout.CLOSEOUT_SUMMARY_PATH
            orig_bytes = sum_path.read_bytes()
            tampered = codec.strict_json_loads(orig_bytes)
            tampered["story_key"] = "tampered-key"
            tampered_bytes = projection.serialized(tampered)
            sum_path.write_bytes(tampered_bytes)
            rc_t, p_t = _run_cli_json(["--root", str(iso), "--fast", "--verify-committed"])
            self.assertEqual(2, rc_t, p_t)
            self.assertEqual(codec.ReasonCode.DIGEST_MISMATCH.value, p_t["reason_code"])
            self.assertFalse(p_t["live_checks"]["committed_summary_deterministic_parity"])

            sum_path.write_bytes(orig_bytes)
            sp = iso / closeout.SPRINT_STATUS_PATH
            orig_sp = sp.read_text(encoding="utf-8")
            sp.write_text(orig_sp.replace("epic-5: in-progress", "epic-5: done", 1), encoding="utf-8")
            rc_bad_sp, _ = _run_cli_json(["--root", str(iso), "--write-summary", "--fast"])
            self.assertEqual(2, rc_bad_sp)
            self.assertEqual(orig_bytes, sum_path.read_bytes())
            sp.write_text(orig_sp, encoding="utf-8")

            shutil.rmtree(iso / "logs", ignore_errors=True)
            rc_no_snap, _ = _run_cli_json(["--root", str(iso), "--write-summary", "--fast"])
            self.assertEqual(2, rc_no_snap)
            self.assertEqual(orig_bytes, sum_path.read_bytes())

        if (ROOT / closeout.SNAPSHOT_REL).is_file():
            with self._mutable_workspace() as iso:
                rc_ws, p_ws = _run_cli_json(["--root", str(iso), "--write-summary", "--fast"])
                self.assertEqual(0, rc_ws, p_ws)
                self.assertTrue(p_ws["summary_written"])
                self.assertFalse(p_ws["invariants"]["read_only_live_verification"])

    def test_19_setting_story_5_11_done_preserves_zero_summary_digest_drift(self) -> None:
        with self._mutable_workspace() as iso:
            sp = iso / closeout.SPRINT_STATUS_PATH
            txt = sp.read_text(encoding="utf-8")
            in_prog_txt = (
                txt.replace(f"{closeout.STORY_KEY}: done", f"{closeout.STORY_KEY}: in-progress", 1)
                if f"{closeout.STORY_KEY}: done" in txt
                else txt
            )
            sp.write_text(in_prog_txt, encoding="utf-8")
            rc_ip, payload_ip = _run_cli_json(["--root", str(iso), "--fast", "--verify-committed"])
            self.assertEqual(0, rc_ip, payload_ip.get("diagnostics"))
            self.assertTrue(payload_ip["ok"])

            done_txt = in_prog_txt.replace(f"{closeout.STORY_KEY}: in-progress", f"{closeout.STORY_KEY}: done", 1)
            sp.write_text(done_txt, encoding="utf-8")
            rc, payload = _run_cli_json(["--root", str(iso), "--fast", "--verify-committed"])
            self.assertEqual(0, rc, payload.get("diagnostics"))
            self.assertTrue(payload["ok"])
            self.assertEqual(codec.canonical_digest(payload_ip["summary"]), codec.canonical_digest(payload["summary"]))
            comm_doc = codec.strict_json_loads((iso / closeout.CLOSEOUT_SUMMARY_PATH).read_bytes())
            if (iso / closeout.SNAPSHOT_REL).is_file():
                self.assertEqual(codec.canonical_digest(comm_doc), codec.canonical_digest(payload["summary"]))
            else:
                self.assertEqual(
                    codec.canonical_digest(closeout._strip_snapshot_only_fields(comm_doc)),
                    codec.canonical_digest(closeout._strip_snapshot_only_fields(payload["summary"])),
                )


if __name__ == "__main__":
    unittest.main()
