"""Deterministic unit tests for Story 5.5 Reward native scene C# thin adapter verifier."""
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

import _b_route_reward_core_commands as reward_core
import _b_route_reward_thin_adapter as reward_adapter
import dev_cli
import dev_cli_builders
import verify_b_route_reward_thin_adapter as adapter_cli


def _copy_minimal_adapter_fixture(dest: Path) -> None:
    """Copy minimal files required by verify_reward_thin_adapter into an isolated temp workspace."""
    plan_id = reward_adapter.DEFAULT_PLAN_ID
    rel_files = [
        "docs/planning/b-route/catalog.v1.json",
        "docs/planning/b-route/policy.v1.json",
        "docs/planning/b-route/task-origins.v1.json",
        reward_core.REWARD_SCOPE_BASELINE_PATH,
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        f"docs/planning/b-route/bindings/{plan_id}/2.json",
        f"docs/planning/b-route/bindings/{plan_id}/3.json",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_gameplay.json",
        reward_adapter.REWARD_SCENE_PATH,
        reward_adapter.THIN_ADAPTER_PATH,
        reward_adapter.SESSION_BRIDGE_PATH,
        reward_adapter.REWARD_GD_PATH,
        reward_adapter.MAIN_GD_PATH,
        reward_adapter.EVENT_TYPES_PATH,
        *reward_adapter.NON_TARGET_SCENES,
        *reward_adapter.TRANSLATION_FILES,
        reward_adapter.NEW_GDUNIT_SUITE_PATH,
        *reward_adapter.EXISTING_GDUNIT_SUITES,
        *reward_core.M1_PRESERVED_CONTRACTS,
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
        rc = adapter_cli.main(argv)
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
        '<testsuites tests="21" failures="0" skipped="0">\n'
        '  <testsuite name="test_reward_thin_adapter_production_flow" tests="8" failures="0" errors="0" skipped="0">\n'
        '    <testcase name="test_a" classname="test_reward_thin_adapter_production_flow"/>\n'
        '  </testsuite>\n'
        '  <testsuite name="test_reward_scene_route_roundtrip" tests="10" failures="0" errors="0" skipped="0">\n'
        '    <testcase name="test_b" classname="test_reward_scene_route_roundtrip"/>\n'
        '  </testsuite>\n'
        '  <testsuite name="test_reward_input_journey" tests="1" failures="0" errors="0" skipped="0">\n'
        '    <testcase name="test_c" classname="test_reward_input_journey"/>\n'
        '  </testsuite>\n'
        '  <testsuite name="test_reward_claim_idempotency" tests="2" failures="0" errors="0" skipped="0">\n'
        '    <testcase name="test_d" classname="test_reward_claim_idempotency"/>\n'
        '  </testsuite>\n'
        '</testsuites>\n'
    )


def _valid_chapter7_payload() -> dict:
    return {
        "ok": True,
        "route": "B",
        "target_flow_id": reward_adapter.EXPECTED_FLOW_ID,
        "target_task_ids": [134, 135],
        "native_scene_manual_regions_preserved": True,
        "flow_completed": False,
        "cumulative_milestone_completed": False,
        "task_triplet_written": False,
        "runtime_verified": False,
        "default_b_enabled": False,
    }


class TestBRouteRewardThinAdapter(unittest.TestCase):
    def test_live_repo_passes_all_five_acs_fast(self) -> None:
        t0 = time.monotonic()
        res = reward_adapter.verify_reward_thin_adapter(REPO_ROOT)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 5.0)
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertEqual("passed", res["status"])
        self.assertEqual(reward_adapter.SCHEMA_VERSION, res["schema_version"])
        self.assertEqual("5-5", res["story_key"])
        self.assertTrue(res["ac1_task135_origin_standalone_scene_and_thin_adapter"]["ok"])
        self.assertTrue(res["ac1_task135_origin_standalone_scene_and_thin_adapter"]["reward_scene_raw_digest_matches"])
        self.assertTrue(res["ac2_manual_zones_assets_localization_and_bounded_scope"]["ok"])
        self.assertTrue(res["ac2_manual_zones_assets_localization_and_bounded_scope"]["wiring_static_ok"])
        self.assertTrue(res["ac3_fail_closed_bindings_and_evidence_tier_separation"]["ok"])
        self.assertTrue(res["ac4_duplicate_submit_guard_and_session_handoff_to_5_6"]["ok"])
        self.assertTrue(res["ac5_chapter7_slice_traceability_and_preserved_obligations"]["ok"])
        self.assertTrue(res["thin_adapter_scope_only"])
        self.assertTrue(res["native_scene_manual_regions_preserved"])
        self.assertFalse(res["runtime_verified"])
        self.assertFalse(res["flow_completed"])
        self.assertFalse(res["cumulative_milestone_completed"])
        self.assertFalse(res["default_b_enabled"])
        self.assertFalse(res["a_write_compatibility_retired"])
        self.assertFalse(res["second_state_machine_created"])
        self.assertFalse(res["speed_or_cost_gate_used"])

    def test_negative_tamper_reward_tscn_digest_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            scene = tmp / reward_adapter.REWARD_SCENE_PATH
            scene.write_text(scene.read_text(encoding="utf-8").replace("offset_left = 12.0", "offset_left = 99.0"), encoding="utf-8")
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertEqual("conflict", res["reason_code"])
            self.assertFalse(res["ac1_task135_origin_standalone_scene_and_thin_adapter"]["reward_scene_raw_digest_matches"])

    def test_negative_inject_fortest_in_reward_gd_production_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            gd = tmp / reward_adapter.REWARD_GD_PATH
            gd.write_text(gd.read_text(encoding="utf-8").replace("return _thin_adapter", "ResolveRewardForTest({})\n\treturn _thin_adapter"), encoding="utf-8")
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertTrue(res["ac1_task135_origin_standalone_scene_and_thin_adapter"]["reward_gd_production_forbidden_hits"])

    def test_negative_inject_mutable_dict_in_main_gd_production_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            gd = tmp / reward_adapter.MAIN_GD_PATH
            gd.write_text(gd.read_text(encoding="utf-8").replace("func _ready() -> void:", "func _ready() -> void:\n\tvar _leak = _reward_selection_state_by_context"), encoding="utf-8")
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertTrue(res["ac1_task135_origin_standalone_scene_and_thin_adapter"]["main_gd_production_forbidden_hits"])

    def test_negative_broken_missing_getnode_in_adapter_blocks_wiring(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            cs = tmp / reward_adapter.THIN_ADAPTER_PATH
            cs.write_text(
                cs.read_text(encoding="utf-8").replace(
                    '_legacyConfirmButton = sceneRoot.GetNodeOrNull<Button>("VBox/Actions/ConfirmButton");',
                    '_legacyConfirmButton = sceneRoot.GetNode<Button>("VBox/Actions/MissingBtn");',
                ),
                encoding="utf-8",
            )
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac2_manual_zones_assets_localization_and_bounded_scope"]["wiring_static_ok"])

    def test_negative_wrong_type_getnode_in_adapter_blocks_wiring(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            cs = tmp / reward_adapter.THIN_ADAPTER_PATH
            cs.write_text(
                cs.read_text(encoding="utf-8").replace(
                    '_legacyConfirmButton = sceneRoot.GetNodeOrNull<Button>("VBox/Actions/ConfirmButton");',
                    'var _bad = sceneRoot.GetNode<Label>("VBox/Actions/ConfirmButton");\n        _legacyConfirmButton = sceneRoot.GetNodeOrNull<Button>("VBox/Actions/ConfirmButton");',
                ),
                encoding="utf-8",
            )
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac2_manual_zones_assets_localization_and_bounded_scope"]["wiring_static_ok"])

    def test_negative_getnode_inside_constructor_blocks_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            cs = tmp / reward_adapter.THIN_ADAPTER_PATH
            cs.write_text(
                cs.read_text(encoding="utf-8").replace(
                    "public bool IsBindingValid { get; private set; }",
                    'public RewardSceneThinAdapter() { var _x = GetNode<Button>("VBox/Actions/ConfirmButton"); }\n    public bool IsBindingValid { get; private set; }',
                ),
                encoding="utf-8",
            )
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac2_manual_zones_assets_localization_and_bounded_scope"]["wiring_static_ok"])

    def test_negative_missing_required_adapter_methods_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            cs = tmp / reward_adapter.THIN_ADAPTER_PATH
            cs.write_text(
                cs.read_text(encoding="utf-8").replace("public global::Godot.Collections.Dictionary OnRouteReturnRequested()", "private global::Godot.Collections.Dictionary _RemovedReturn()"),
                encoding="utf-8",
            )
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac1_task135_origin_standalone_scene_and_thin_adapter"]["ok"])

    def test_negative_skipped_or_empty_gdunit_test_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            gd = tmp / reward_adapter.NEW_GDUNIT_SUITE_PATH
            gd.write_text(gd.read_text(encoding="utf-8") + "\n\nfunc test_empty_stub() -> void:\n\tpass\n", encoding="utf-8")
            res = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac4_duplicate_submit_guard_and_session_handoff_to_5_6"]["ok"])

    def test_cli_forbids_mutation_flags_skip_probes_and_unsafe_reports(self) -> None:
        for flag in ("--apply", "--switch-default-b", "--retire-a", "--refresh-knowledge", "--draft", "--allow-unready"):
            rc, payload = _run_cli(["--root", str(REPO_ROOT), flag])
            self.assertEqual(2, rc, flag)
            self.assertFalse(payload["ok"])
            self.assertFalse(payload["runtime_verified"])
        rc_skip, payload_skip = _run_cli(["--root", str(REPO_ROOT), "--skip-contract-probes"])
        self.assertEqual(2, rc_skip)
        self.assertFalse(payload_skip["ok"])

        for bad_report in ("../escape.json", "docs/report.json", "logs/ci/chapter5/reserved.json"):
            rc_bad, payload_bad = _run_cli(["--root", str(REPO_ROOT), "--report", bad_report])
            self.assertEqual(2, rc_bad, bad_report)
            self.assertFalse(payload_bad["ok"])

    def test_valid_report_exclusive_write_and_dev_cli_parity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            rel_rep = "logs/ci/2026-11-30/test-out.json"
            rc1, out1 = _run_cli(["--root", str(tmp), "--report", rel_rep])
            self.assertEqual(0, rc1, out1.get("diagnostics"))
            self.assertTrue(out1["ok"])
            self.assertTrue((tmp / rel_rep).is_file())
            # Existing report path must fail closed (exclusive create, no overwrite).
            rc2, out2 = _run_cli(["--root", str(tmp), "--report", rel_rep])
            self.assertEqual(2, rc2)
            self.assertFalse(out2["ok"])

            parser = dev_cli.build_parser()
            parsed = parser.parse_args(["b-route-reward-adapter-verify", "--root", str(tmp)])
            self.assertEqual("b-route-reward-adapter-verify", parsed.cmd)
            cmd = dev_cli_builders.build_b_route_reward_adapter_verify_cmd(parsed)
            self.assertIn("verify_b_route_reward_thin_adapter.py", cmd[2])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_dev = dev_cli.main(["b-route-reward-adapter-verify", "--root", str(tmp)])
            self.assertEqual(0, rc_dev)
            self.assertTrue(json.loads(buf.getvalue())["ok"])

    def test_gdunit_xml_and_json_report_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            log_dir = tmp / "logs" / "ci" / "2026-11-30"
            log_dir.mkdir(parents=True, exist_ok=True)

            valid_xml = log_dir / "valid.xml"
            valid_xml.write_text(_valid_gdunit_xml(), encoding="utf-8")
            rc_ok, out_ok = _run_cli(["--root", str(tmp), "--gdunit-report", "logs/ci/2026-11-30/valid.xml"])
            self.assertEqual(0, rc_ok, out_ok.get("diagnostics"))
            self.assertEqual("evidence_validated_pre_5_7", out_ok["ac3_fail_closed_bindings_and_evidence_tier_separation"]["evidence_levels"]["real_engine_input"]["status"])
            self.assertFalse(out_ok["runtime_verified"])

            # Missing one required Reward suite blocks
            missing_suite_xml = log_dir / "missing_suite.xml"
            missing_suite_xml.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<testsuites tests="19" failures="0" skipped="0">\n'
                '  <testsuite name="test_reward_thin_adapter_production_flow" tests="8" failures="0" errors="0" skipped="0"/>\n'
                '  <testsuite name="test_reward_scene_route_roundtrip" tests="10" failures="0" errors="0" skipped="0"/>\n'
                '  <testsuite name="test_reward_input_journey" tests="1" failures="0" errors="0" skipped="0"/>\n'
                '</testsuites>\n',
                encoding="utf-8",
            )
            rc_ms, out_ms = _run_cli(["--root", str(tmp), "--gdunit-report", "logs/ci/2026-11-30/missing_suite.xml"])
            self.assertEqual(2, rc_ms)
            self.assertFalse(out_ms["ok"])
            self.assertEqual("blocked", out_ms["ac3_fail_closed_bindings_and_evidence_tier_separation"]["evidence_levels"]["real_engine_input"]["status"])

            # failures=1, skipped=1, and <!DOCTYPE XML all block
            for name, content in (
                ("fail.xml", _valid_gdunit_xml().replace('failures="0" errors="0" skipped="0"', 'failures="1" errors="0" skipped="0"', 1)),
                ("skip.xml", _valid_gdunit_xml().replace('failures="0" errors="0" skipped="0"', 'failures="0" errors="0" skipped="1"', 1)),
                ("dtd.xml", '<?xml version="1.0"?>\n<!DOCTYPE foo [<!ENTITY x "y">]>\n' + _valid_gdunit_xml().split("\n", 1)[1]),
            ):
                p = log_dir / name
                p.write_text(content, encoding="utf-8")
                rc_bad, out_bad = _run_cli(["--root", str(tmp), "--gdunit-report", f"logs/ci/2026-11-30/{name}"])
                self.assertEqual(2, rc_bad, name)
                self.assertFalse(out_bad["ok"], name)
                self.assertEqual("blocked", out_bad["ac3_fail_closed_bindings_and_evidence_tier_separation"]["evidence_levels"]["real_engine_input"]["status"], name)

            # JSON strict int checks: bool failures, negative errors, tests=0 all block
            for name, body in (
                ("bool_fail.json", {"tests": 5, "failures": True, "errors": 0, "skipped": 0}),
                ("neg_err.json", {"tests": 5, "failures": 0, "errors": -1, "skipped": 0}),
                ("zero_tests.json", {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}),
            ):
                p = log_dir / name
                p.write_text(json.dumps(body), encoding="utf-8")
                rc_j, out_j = _run_cli(["--root", str(tmp), "--gdunit-report", f"logs/ci/2026-11-30/{name}"])
                self.assertEqual(2, rc_j, name)
                self.assertFalse(out_j["ok"], name)
                self.assertEqual("blocked", out_j["ac3_fail_closed_bindings_and_evidence_tier_separation"]["evidence_levels"]["real_engine_input"]["status"], name)

    def test_chapter7_report_validation_and_mixed_aggregation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            log_dir = tmp / "logs" / "ci" / "2026-11-30"
            log_dir.mkdir(parents=True, exist_ok=True)

            valid_xml = log_dir / "valid.xml"
            valid_xml.write_text(_valid_gdunit_xml(), encoding="utf-8")
            valid_c7 = log_dir / "c7_ok.json"
            valid_c7.write_text(json.dumps(_valid_chapter7_payload()), encoding="utf-8")

            rc_ok, out_ok = _run_cli([
                "--root", str(tmp),
                "--gdunit-report", "logs/ci/2026-11-30/valid.xml",
                "--chapter7-report", "logs/ci/2026-11-30/c7_ok.json",
            ])
            self.assertEqual(0, rc_ok, out_ok.get("diagnostics"))
            self.assertEqual("evidence_validated_pre_5_7", out_ok["ac3_fail_closed_bindings_and_evidence_tier_separation"]["evidence_levels"]["real_engine_input"]["status"])

            for name, patch in (
                ("c7_not_ok.json", {"ok": False}),
                ("c7_flow_done.json", {"flow_completed": True}),
                ("c7_rt_true.json", {"runtime_verified": True}),
            ):
                bad_doc = dict(_valid_chapter7_payload(), **patch)
                (log_dir / name).write_text(json.dumps(bad_doc), encoding="utf-8")
                rc_bad, out_bad = _run_cli([
                    "--root", str(tmp),
                    "--gdunit-report", "logs/ci/2026-11-30/valid.xml",
                    "--chapter7-report", f"logs/ci/2026-11-30/{name}",
                ])
                self.assertEqual(2, rc_bad, name)
                self.assertFalse(out_bad["ok"], name)
                self.assertEqual(
                    "blocked",
                    out_bad["ac3_fail_closed_bindings_and_evidence_tier_separation"]["evidence_levels"]["real_engine_input"]["status"],
                    name,
                )

    def test_negative_generic_fortest_string_call_and_static_func_in_main_gd_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_minimal_adapter_fixture(tmp)
            gd = tmp / reward_adapter.MAIN_GD_PATH
            original = gd.read_text(encoding="utf-8")

            gd.write_text(
                original.replace(
                    "func _ready() -> void:",
                    'func _ready() -> void:\n\tif false:\n\t\tcall("ResetForTest")',
                ),
                encoding="utf-8",
            )
            res_call = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res_call["ok"])
            self.assertTrue(res_call["ac1_task135_origin_standalone_scene_and_thin_adapter"]["main_gd_production_forbidden_hits"])

            gd.write_text(
                original + "\nstatic func _helper_leak() -> void:\n\tFooForTest()\n",
                encoding="utf-8",
            )
            res_static = reward_adapter.verify_reward_thin_adapter(tmp)
            self.assertFalse(res_static["ok"])
            self.assertTrue(res_static["ac1_task135_origin_standalone_scene_and_thin_adapter"]["main_gd_production_forbidden_hits"])

    def test_negative_windows_directory_junction_report_path_rejected_as_unsafe_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tmp = base / "repo"
            outside = base / "outside"
            tmp.mkdir(parents=True, exist_ok=True)
            _copy_minimal_adapter_fixture(tmp)
            junction = tmp / "logs" / "ci" / "junc"
            _create_dir_reparse(junction, outside)
            try:
                rc, payload = _run_cli(["--root", str(tmp), "--report", "logs/ci/junc/out.json"])
                self.assertEqual(2, rc)
                self.assertFalse(payload["ok"])
                self.assertEqual("unsafe_path", payload["reason_code"])
            finally:
                _remove_dir_reparse(junction)

    def test_ast_purity_no_private_json_loads_in_new_b_route_modules(self) -> None:
        for rel in ("scripts/python/_b_route_reward_thin_adapter.py", "scripts/python/verify_b_route_reward_thin_adapter.py"):
            tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "loads":
                    if isinstance(node.value, ast.Name) and node.value.id == "json":
                        self.fail(f"Forbidden json.loads found in {rel}")


if __name__ == "__main__":
    unittest.main()
