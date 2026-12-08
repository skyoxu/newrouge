"""Deterministic unit tests for Story 5.6 Reward re-entry and Continue boundary recovery verifier."""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PYTHON = REPO_ROOT / "scripts" / "python"
if str(SCRIPTS_PYTHON) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PYTHON))

import _b_route_reward_continue_recovery as reward_continue
import _b_route_reward_core_commands as reward_core
import _b_route_reward_thin_adapter as reward_adapter
import dev_cli
import dev_cli_builders
import verify_b_route_reward_continue_recovery as continue_cli


def _copy_minimal_continue_fixture(dest: Path) -> None:
    """Copy minimal files required by verify_reward_continue_recovery into an isolated temp workspace."""
    plan_id = reward_continue.DEFAULT_PLAN_ID
    rel_files = [
        "docs/planning/b-route/catalog.v1.json",
        "docs/planning/b-route/policy.v1.json",
        "docs/planning/b-route/task-origins.v1.json",
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        f"docs/planning/b-route/bindings/{plan_id}/3.json",
        reward_continue.ADR_0032_PATH,
        reward_core.REWARD_STATE_OWNER_PATH,
        reward_core.REWARD_COMMAND_SERVICE_PATH,
        reward_adapter.REWARD_SCENE_PATH,
        reward_adapter.THIN_ADAPTER_PATH,
        reward_adapter.SESSION_BRIDGE_PATH,
        reward_continue.MAIN_MENU_CS_PATH,
        reward_adapter.MAIN_GD_PATH,
        reward_adapter.REWARD_GD_PATH,
        reward_continue.NEW_XUNIT_SUITE_PATH,
        reward_continue.NEW_GDUNIT_SUITE_PATH,
        *reward_continue.EXISTING_XUNIT_OFFER_SAVE_SUITES,
        *reward_continue.EXISTING_GDUNIT_CONTINUE_SUITES,
    ]
    for rel in rel_files:
        src = REPO_ROOT / rel
        if src.is_file():
            dst = dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = continue_cli.main(argv)
    return rc, json.loads(buf.getvalue())


def _create_dir_reparse(link_path: Path, target_path: Path) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise AssertionError(f"mklink /J failed: {proc.stdout} {proc.stderr}")
    else:
        os.symlink(target_path, link_path, target_is_directory=True)


def _remove_dir_reparse(link_path: Path) -> None:
    if not os.path.lexists(link_path):
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "rmdir", str(link_path)], capture_output=True, check=False)
    else:
        link_path.unlink(missing_ok=True)


def _valid_gdunit_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<testsuites tests="7" failures="0" skipped="0">\n'
        '  <testsuite name="test_reward_continue_and_reentry_boundary" tests="7" failures="0" errors="0" skipped="0">\n'
        '    <testcase name="test_a" classname="test_reward_continue_and_reentry_boundary"/>\n'
        '  </testsuite>\n'
        '</testsuites>\n'
    )


def _valid_trx_xml() -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">\n'
        '  <Results>\n'
        '    <UnitTestResult testName="Game.Core.Tests.Services.Reward.RewardContinueBoundaryRecoveryTests.ShouldRestoreExactLockedOffersAndAllowSingleConfirm_WhenContinuingFromBoundaryOneLockAutosave" outcome="Passed"/>\n'
        '  </Results>\n'
        '  <ResultSummary outcome="Completed">\n'
        '    <Counters total="10" executed="10" passed="10" failed="0" error="0" timeout="0" aborted="0" inconclusive="0" notExecuted="0"/>\n'
        '  </ResultSummary>\n'
        '</TestRun>\n'
    )


def _valid_xunit_junit_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<testsuites tests="2" failures="0" errors="0" skipped="0">\n'
        '  <testsuite name="Outer" tests="2" failures="0" errors="0" skipped="0">\n'
        '    <testsuite name="Game.Core.Tests.Services.Reward.RewardContinueBoundaryRecoveryTests" tests="2" failures="0" errors="0" skipped="0">\n'
        '      <testcase name="ShouldRestoreExactLockedOffersAndAllowSingleConfirm_WhenContinuingFromBoundaryOneLockAutosave" classname="Game.Core.Tests.Services.Reward.RewardContinueBoundaryRecoveryTests"/>\n'
        '      <testcase name="ShouldFailClosedWithCorruptCategory_WhenAutosaveJsonIsMalformedOrTruncated" classname="Game.Core.Tests.Services.Reward.RewardContinueBoundaryRecoveryTests"/>\n'
        '    </testsuite>\n'
        '  </testsuite>\n'
        '</testsuites>\n'
    )


class TestBRouteRewardContinueRecovery(unittest.TestCase):
    def test_live_repo_passes_all_five_acs_fast(self) -> None:
        t0 = time.monotonic()
        res = reward_continue.verify_reward_continue_recovery(REPO_ROOT)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 5.0)
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertEqual("passed", res["status"])
        self.assertEqual(reward_continue.SCHEMA_VERSION, res["schema_version"])
        self.assertEqual("5-6", res["story_key"])
        self.assertTrue(res["ac1_reentry_and_continue_locked_offer_determinism"]["ok"])
        self.assertTrue(res["ac2_settled_idempotency_and_no_parallel_state_authority"]["ok"])
        self.assertTrue(res["ac3_combat_boundary_and_atomic_write_preservation"]["ok"])
        self.assertTrue(res["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["ok"])
        self.assertTrue(res["ac5_reused_offer_save_tests_and_preserved_5_7_obligations"]["ok"])
        self.assertTrue(res["continue_boundary_scope_only"])
        self.assertFalse(res["runtime_verified"])
        self.assertFalse(res["flow_completed"])
        self.assertFalse(res["cumulative_milestone_completed"])
        self.assertFalse(res["default_b_enabled"])
        self.assertFalse(res["a_write_compatibility_retired"])
        self.assertFalse(res["second_state_machine_created"])
        self.assertFalse(res["mid_combat_autosave_added"])
        self.assertFalse(res["speed_or_cost_gate_used"])

    def test_negative_missing_validate_and_restore_continue_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            bridge = tmp / reward_adapter.SESSION_BRIDGE_PATH
            bridge.write_text(
                bridge.read_text(encoding="utf-8").replace("ValidateAndRestoreContinue(", "ValidateBypass("),
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac1_reentry_and_continue_locked_offer_determinism"]["ok"])

    def test_negative_missing_reward_lock_handling_in_main_gd_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            main_gd = tmp / reward_adapter.MAIN_GD_PATH
            main_gd.write_text(
                main_gd.read_text(encoding="utf-8").replace('"reward_lock:"', '"legacy_lock:"'),
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac1_reentry_and_continue_locked_offer_determinism"]["ok"])

    def test_negative_mid_combat_autosave_injection_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            main_gd = tmp / reward_adapter.MAIN_GD_PATH
            main_gd.write_text(
                main_gd.read_text(encoding="utf-8") + '\nfunc _inject_mid() -> String:\n    return "combat_mid_turn"\n',
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac3_combat_boundary_and_atomic_write_preservation"]["ok"])

    def test_negative_removing_atomic_tmp_write_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            bridge = tmp / reward_adapter.SESSION_BRIDGE_PATH
            bridge.write_text(
                bridge.read_text(encoding="utf-8").replace('targetPath + ".tmp"', "targetPath"),
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac3_combat_boundary_and_atomic_write_preservation"]["ok"])

    def test_negative_fortest_call_in_main_gd_production_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            main_gd = tmp / reward_adapter.MAIN_GD_PATH
            main_gd.write_text(
                main_gd.read_text(encoding="utf-8").replace(
                    "func _handle_continue_resume(nav: Node) -> void:",
                    'func _handle_continue_resume(nav: Node) -> void:\n    ResolveRewardForTest({"action": "skip"})',
                ),
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac2_settled_idempotency_and_no_parallel_state_authority"]["ok"])

    def test_negative_fortest_call_in_main_menu_production_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            menu = tmp / reward_continue.MAIN_MENU_CS_PATH
            orig = menu.read_text(encoding="utf-8")
            mutated = orig.replace(
                "private void OnContinuePressed()\n    {",
                "private void OnContinuePressed()\n    {\n        RefreshVisibleTextForTest();",
            )
            self.assertNotEqual(orig, mutated)
            menu.write_text(mutated, encoding="utf-8")
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac2_settled_idempotency_and_no_parallel_state_authority"]["ok"])

    def test_negative_fortest_string_call_generic_and_delegate_refs_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            menu = tmp / reward_continue.MAIN_MENU_CS_PATH
            orig_menu = menu.read_text(encoding="utf-8")
            mutated_menu = orig_menu.replace(
                "private void OnContinuePressed()\n    {",
                'private void OnContinuePressed()\n    {\n        this.Call("FooForTest");',
            )
            self.assertNotEqual(orig_menu, mutated_menu)
            menu.write_text(mutated_menu, encoding="utf-8")
            res_call = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res_call["ok"])
            self.assertFalse(res_call["ac2_settled_idempotency_and_no_parallel_state_authority"]["ok"])

            menu.write_text(orig_menu, encoding="utf-8")
            bridge = tmp / reward_adapter.SESSION_BRIDGE_PATH
            orig_bridge = bridge.read_text(encoding="utf-8")
            for snippet in (
                'this.HasMethod("ResetForTest");',
                "HelperForTest<int>();",
                "System.Action fn = ResetForTest;",
            ):
                mutated_bridge = orig_bridge.replace(
                    "public void StartNewRunSession()\n    {",
                    f"public void StartNewRunSession()\n    {{\n        {snippet}",
                )
                self.assertNotEqual(orig_bridge, mutated_bridge, snippet)
                bridge.write_text(mutated_bridge, encoding="utf-8")
                res = reward_continue.verify_reward_continue_recovery(tmp)
                self.assertFalse(res["ok"], snippet)
                self.assertFalse(res["ac2_settled_idempotency_and_no_parallel_state_authority"]["ok"], snippet)

    def test_negative_missing_session_context_integrity_cross_check_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            bridge = tmp / reward_adapter.SESSION_BRIDGE_PATH
            orig = bridge.read_text(encoding="utf-8")
            mutated = orig.replace("ValidateSessionEntriesAgainstSnapshot(", "BypassSessionEntries(")
            self.assertNotEqual(orig, mutated)
            bridge.write_text(mutated, encoding="utf-8")
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["ok"])
            self.assertFalse(res["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["session_context_cross_check_verified"])

    def test_negative_tamper_reward_tscn_digest_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            scene = tmp / reward_adapter.REWARD_SCENE_PATH
            scene.write_bytes(scene.read_bytes() + b"\n; tampered\n")
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac3_combat_boundary_and_atomic_write_preservation"]["ok"])

    def test_negative_xunit_skip_attribute_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            suite = tmp / reward_continue.NEW_XUNIT_SUITE_PATH
            suite.write_text(
                suite.read_text(encoding="utf-8").replace("[Fact]", '[Fact(Skip = "disabled")]', 1),
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac5_reused_offer_save_tests_and_preserved_5_7_obligations"]["ok"])

    def test_negative_gdunit_empty_pass_stub_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            gd = tmp / reward_continue.NEW_GDUNIT_SUITE_PATH
            gd.write_text(
                gd.read_text(encoding="utf-8") + "\nfunc test_empty_stub() -> void:\n\tpass\n",
                encoding="utf-8",
            )
            res = reward_continue.verify_reward_continue_recovery(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac5_reused_offer_save_tests_and_preserved_5_7_obligations"]["ok"])

    def test_optional_gdunit_report_xml_and_json_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            log_dir = tmp / "logs" / "ci" / "t56"
            log_dir.mkdir(parents=True, exist_ok=True)

            valid_xml = log_dir / "gd_ok.xml"
            valid_xml.write_text(_valid_gdunit_xml(), encoding="utf-8")
            rc, data = _run_cli(["--root", str(tmp), "--gdunit-report", "logs/ci/t56/gd_ok.xml"])
            self.assertEqual(0, rc, data)
            self.assertFalse(data["runtime_verified"])
            self.assertEqual("passed", data["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["evidence_separation"]["gdunit_engine_input"]["status"])

            valid_json = log_dir / "gd_ok.json"
            valid_json.write_text(json.dumps({
                "suite_name": reward_continue.REQUIRED_GDUNIT_SUITE_NAME,
                "tests": 7,
                "failures": 0,
                "errors": 0,
                "skipped": 0,
            }), encoding="utf-8")
            rc, data = _run_cli(["--root", str(tmp), "--gdunit-report", "logs/ci/t56/gd_ok.json"])
            self.assertEqual(0, rc, data)

            bad_cases = [
                ("dtd.xml", '<!DOCTYPE foo><testsuites><testsuite name="test_reward_continue_and_reentry_boundary" tests="1" failures="0" errors="0" skipped="0"/></testsuites>'),
                ("fail.xml", '<testsuites><testsuite name="test_reward_continue_and_reentry_boundary" tests="1" failures="1" errors="0" skipped="0"/></testsuites>'),
                ("skip.xml", '<testsuites><testsuite name="test_reward_continue_and_reentry_boundary" tests="1" failures="0" errors="0" skipped="1"/></testsuites>'),
                ("child_skip.xml", '<testsuites tests="1" failures="0" errors="0" skipped="0"><testsuite name="test_reward_continue_and_reentry_boundary" tests="1" failures="0" errors="0" skipped="0"><testcase name="t1" classname="test_reward_continue_and_reentry_boundary"><skipped/></testcase></testsuite></testsuites>'),
                ("missing_suite.xml", '<testsuites><testsuite name="other_suite" tests="7" failures="0" errors="0" skipped="0"/></testsuites>'),
                ("bool.json", json.dumps({"suite_name": reward_continue.REQUIRED_GDUNIT_SUITE_NAME, "tests": True, "failures": 0, "errors": 0, "skipped": 0})),
                ("neg.json", json.dumps({"suite_name": reward_continue.REQUIRED_GDUNIT_SUITE_NAME, "tests": 7, "failures": -1, "errors": 0, "skipped": 0})),
                ("passed_mismatch.json", json.dumps({"suite_name": reward_continue.REQUIRED_GDUNIT_SUITE_NAME, "tests": 7, "passed": 6, "failures": 0, "errors": 0, "skipped": 0})),
            ]
            for fname, body in bad_cases:
                p = log_dir / fname
                p.write_text(body, encoding="utf-8")
                rc, bad_data = _run_cli(["--root", str(tmp), "--gdunit-report", f"logs/ci/t56/{fname}"])
                self.assertEqual(2, rc, (fname, bad_data))

    def test_optional_xunit_report_trx_xml_and_json_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            log_dir = tmp / "logs" / "ci" / "t56"
            log_dir.mkdir(parents=True, exist_ok=True)

            trx_ok = log_dir / "xunit_ok.trx"
            trx_ok.write_text(_valid_trx_xml(), encoding="utf-8")
            rc, data = _run_cli(["--root", str(tmp), "--xunit-report", "logs/ci/t56/xunit_ok.trx"])
            self.assertEqual(0, rc, data)
            self.assertFalse(data["runtime_verified"])
            self.assertEqual("passed", data["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["evidence_separation"]["dotnet_unit"]["status"])

            xml_ok = log_dir / "xunit_ok.xml"
            xml_ok.write_text(_valid_xunit_junit_xml(), encoding="utf-8")
            rc, xml_data = _run_cli(["--root", str(tmp), "--xunit-report", "logs/ci/t56/xunit_ok.xml"])
            self.assertEqual(0, rc, xml_data)
            self.assertEqual(2, xml_data["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["evidence_separation"]["dotnet_unit"]["tests"])

            json_ok = log_dir / "xunit_ok.json"
            json_ok.write_text(json.dumps({
                "suites": [reward_continue.REQUIRED_XUNIT_SUITE_NAME],
                "tests": 10,
                "passed": 10,
                "failures": 0,
                "errors": 0,
                "skipped": 0,
            }), encoding="utf-8")
            rc, json_data = _run_cli(["--root", str(tmp), "--xunit-report", "logs/ci/t56/xunit_ok.json"])
            self.assertEqual(0, rc, json_data)
            self.assertEqual("passed", json_data["ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation"]["evidence_separation"]["dotnet_unit"]["status"])

            bad_cases = [
                ("entity.trx", '<!ENTITY xxe "bad"><TestRun/>'),
                ("fail.trx", _valid_trx_xml().replace('failed="0"', 'failed="1"').replace('passed="10"', 'passed="9"')),
                ("skip.trx", _valid_trx_xml().replace('notExecuted="0"', 'notExecuted="1"')),
                ("missing_suite.trx", _valid_trx_xml().replace("RewardContinueBoundaryRecoveryTests", "OtherUnrelatedTests")),
                ("missing_suite.xml", _valid_xunit_junit_xml().replace("RewardContinueBoundaryRecoveryTests", "OtherUnrelatedTests")),
                ("child_skipped.xml", _valid_xunit_junit_xml().replace("/>", "><skipped/></testcase>", 1)),
                ("missing_suite.json", json.dumps({"suites": ["OtherSuite"], "tests": 10, "passed": 10, "failures": 0, "errors": 0, "skipped": 0})),
                ("passed_mismatch.json", json.dumps({"suites": [reward_continue.REQUIRED_XUNIT_SUITE_NAME], "tests": 10, "passed": 9, "failures": 0, "errors": 0, "skipped": 0})),
                ("missing_keys.json", json.dumps({"suites": [reward_continue.REQUIRED_XUNIT_SUITE_NAME], "tests": 10, "failures": 0})),
                ("bool.json", json.dumps({"suites": [reward_continue.REQUIRED_XUNIT_SUITE_NAME], "tests": 10, "failures": False, "errors": 0, "skipped": 0})),
                ("none.json", json.dumps({"suites": [reward_continue.REQUIRED_XUNIT_SUITE_NAME], "tests": None, "failures": 0, "errors": 0, "skipped": 0})),
            ]
            for fname, body in bad_cases:
                (log_dir / fname).write_text(body, encoding="utf-8")
                rc, bad_data = _run_cli(["--root", str(tmp), "--xunit-report", f"logs/ci/t56/{fname}"])
                self.assertEqual(2, rc, (fname, bad_data))

    def test_windows_dir_junction_reparse_rejected_with_unsafe_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            outside = tmp / "outside_dir"
            outside.mkdir(parents=True, exist_ok=True)
            (outside / "gd.xml").write_text(_valid_gdunit_xml(), encoding="utf-8")
            link = tmp / "logs" / "ci" / "junction_dir"
            _create_dir_reparse(link, outside)
            try:
                rc, data = _run_cli(["--root", str(tmp), "--gdunit-report", "logs/ci/junction_dir/gd.xml"])
                self.assertEqual(2, rc, data)
                self.assertEqual("unsafe_path", data["reason_code"])
            finally:
                _remove_dir_reparse(link)

    def test_cli_forbids_mutation_flags_skip_probes_and_unsafe_reports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_continue_fixture(tmp)
            for flag in continue_cli.FORBIDDEN_MUTATION_FLAGS:
                rc, data = _run_cli(["--root", str(tmp), flag])
                self.assertEqual(2, rc, (flag, data))
            rc, data = _run_cli(["--root", str(tmp), "--skip-contract-probes"])
            self.assertEqual(2, rc, data)

            rc, data = _run_cli(["--root", str(tmp), "--report", "../escape.json"])
            self.assertEqual(2, rc, data)

            out_rel = "logs/ci/t56/continue-report.json"
            rc, data = _run_cli(["--root", str(tmp), "--report", out_rel])
            self.assertEqual(0, rc, data)
            self.assertTrue((tmp / out_rel).is_file())

            # Exclusive create rejects already-existing report file.
            rc2, data2 = _run_cli(["--root", str(tmp), "--report", out_rel])
            self.assertEqual(2, rc2, data2)

    def test_dev_cli_parity_and_builder_guard(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = dev_cli.main(["b-route-reward-continue-verify", "--root", str(REPO_ROOT)])
        self.assertEqual(0, rc, buf.getvalue())
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(reward_continue.SCHEMA_VERSION, payload["schema_version"])

        ns = type("Args", (), {"root": str(REPO_ROOT), "plan_id": reward_continue.DEFAULT_PLAN_ID, "xunit_report": None, "gdunit_report": None, "skip_contract_probes": False, "report": None, "apply": True})()
        with self.assertRaises(ValueError):
            dev_cli_builders.build_b_route_reward_continue_verify_cmd(ns)

    def test_ast_zero_json_loads_in_new_b_route_modules(self) -> None:
        for rel in (
            "scripts/python/_b_route_reward_continue_recovery.py",
            "scripts/python/verify_b_route_reward_continue_recovery.py",
        ):
            tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if isinstance(node.func.value, ast.Name) and node.func.value.id == "json" and node.func.attr == "loads":
                        self.fail(f"Forbidden json.loads call found in {rel}:{node.lineno}")


if __name__ == "__main__":
    unittest.main()
