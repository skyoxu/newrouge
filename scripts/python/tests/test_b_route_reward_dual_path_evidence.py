"""Deterministic unit tests for Story 5.7 Windows real-input Reward dual-path evidence verifier."""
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
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PYTHON = REPO_ROOT / "scripts" / "python"
if str(SCRIPTS_PYTHON) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PYTHON))

import _b_route_codec as codec
import _b_route_reward_dual_path_evidence as dual_path
import dev_cli
import dev_cli_builders
import verify_b_route_reward_dual_path_evidence as dual_cli


def _collect_tracked_clean_clone_files() -> list[str]:
    """Collect every tracked (non-logs/) file referenced by reward-dual-path-evidence.v1.json and verifier."""
    ev_path = REPO_ROOT / dual_path.EXPECTED_EVIDENCE_PATH
    ev_doc = codec.strict_json_loads(ev_path.read_bytes())
    rels: set[str] = {
        dual_path.EXPECTED_EVIDENCE_PATH,
        "docs/planning/b-route/catalog.v1.json",
        "docs/planning/b-route/policy.v1.json",
        "docs/planning/b-route/task-origins.v1.json",
        "docs/planning/b-route/commits/OP-b-route-default-switch-58.json",
        "docs/planning/b-route/default-switch-record.v1.json",
        ".taskmaster/tasks/tasks.json",
        *dual_path.REQUIRED_LINEAGE_COMMITS,
        *[f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}/{r}.json" for r in dual_path.REQUIRED_BINDING_REVISIONS],
        f"docs/planning/b-route/plans/{dual_path.DEFAULT_PLAN_ID}/1.json",
    }
    sealed = (ev_doc.get("environment_and_snapshot") or {}).get("tracked_file_digests") or {}
    for p in sealed:
        if isinstance(p, str) and not p.startswith("logs/"):
            rels.add(p)
    for item in ev_doc.get("ac_br_audit") or []:
        if not isinstance(item, dict):
            continue
        for key in ("source_ref",):
            val = item.get(key)
            if isinstance(val, str):
                clean = val.split("#", 1)[0].replace("\\", "/")
                if not clean.startswith("logs/"):
                    rels.add(clean)
        for key in ("positive_evidence_refs", "negative_or_boundary_evidence_refs"):
            for val in item.get(key) or []:
                if isinstance(val, str):
                    clean = val.split("#", 1)[0].replace("\\", "/")
                    if not clean.startswith("logs/"):
                        rels.add(clean)
    return sorted(rels)


def _copy_clean_clone_fixture(dest: Path) -> None:
    """Materialize a clean-clone workspace with zero logs/** directory."""
    for rel in _collect_tracked_clean_clone_files():
        src = REPO_ROOT / rel
        if src.is_file():
            dst = dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    assert not (dest / "logs").exists()


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = dual_cli.main(argv)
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


def _write_synthetic_trx(path: Path, test_name: str = "Game.Core.Tests.Integration.MvgRewardOfferIntegrationTests.LockedOfferPersists") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">\n'
        '  <Results>\n'
        f'    <UnitTestResult testName="{test_name}" outcome="Passed" />\n'
        '  </Results>\n'
        '  <ResultSummary outcome="Completed">\n'
        '    <Counters total="1" executed="1" passed="1" failed="0" error="0" timeout="0" aborted="0" inconclusive="0" notExecuted="0" />\n'
        '  </ResultSummary>\n'
        '</TestRun>\n',
        encoding="utf-8",
    )


def _write_synthetic_gdunit_xml(path: Path, suite_name: str = "test_reward_input_journey") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<testsuites tests="1" failures="0" errors="0" skipped="0">\n'
        f'  <testsuite name="{suite_name}" tests="1" failures="0" errors="0" skipped="0">\n'
        f'    <testcase name="test_confirm_via_engine_input" classname="{suite_name}" time="0.1" />\n'
        '  </testsuite>\n'
        '</testsuites>\n',
        encoding="utf-8",
    )


def _make_synthetic_scope(ev_doc: dict) -> dict:
    env = ev_doc["environment_and_snapshot"]
    return {
        "schema_version": "newrouge.b-route-verification-scope.v1",
        "ok": True,
        "scope_id": env["scope_id"],
        "input_set_digest": env["scope_input_set_digest"],
        "obligations": [
            {"obligation_id": "test:reward-core", "tier": "existing_required", "test_ids": ["reward-core"]},
            {"obligation_id": "test:reward-input", "tier": "current_new", "test_ids": ["reward-input"]},
            {"obligation_id": "future:map-flow", "tier": "out_of_scope_future", "test_ids": ["map-route-scene"]},
        ],
        "flow_classifications": [
            {
                "flow_id": dual_path.EXPECTED_LOGICAL_FLOW_KEY,
                "has_existing_required": True,
                "has_current_new": True,
                "has_out_of_scope_future": False,
                "in_current_delivery_scope": True,
            }
        ],
        "execution_plan": {
            "executable_tests": ["reward-core", "reward-input"],
            "pending_obligations": [],
            "manual_obligations": [dual_path.MANUAL_SIGNOFF_ID],
            "other_verification_obligations": [],
        },
    }


def _make_synthetic_receipt(
    ev_doc: dict,
    *,
    snapshot_digest: str | None = None,
    protocol_fixture_only: bool = False,
    runtime_verified: bool = True,
    evidence_authenticity: str = "real_runtime",
    with_challenge: bool = True,
    challenge_defect_detected: bool = True,
    pollution_detected: bool = False,
    trx_rel: str = "logs/ci/test/run1/reward-core/results.trx",
    xml_rel: str = "logs/ci/test/run1/reward-input/results.xml",
    reused: bool = False,
    reused_from_run_id: str | None = None,
    original_executed_at: str = "2026-12-01T03:52:00+00:00",
    manifest: str = "docs/testing/mvg/m1-critical.json",
    run_id: str = "20261201T000000Z-synthetic",
) -> dict:
    env = ev_doc["environment_and_snapshot"]
    snap = env["snapshot_digest"] if snapshot_digest is None else snapshot_digest
    executed_tests = [
        {
            "id": "reward-core",
            "kind": "dotnet",
            "evidence_level": "domain-xunit",
            "status": "passed",
            "passed_cases": 1,
            "failed_cases": 0,
            "skipped_cases": 0,
            "reused": reused,
            "freshly_executed": not reused,
            "reused_from_run_id": reused_from_run_id if reused else None,
            "original_executed_at": original_executed_at,
            "report_paths": [trx_rel] if trx_rel else [],
            "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
        },
        {
            "id": "reward-input",
            "kind": "gdunit",
            "evidence_level": "engine-input",
            "status": "passed",
            "passed_cases": 1,
            "failed_cases": 0,
            "skipped_cases": 0,
            "reused": reused,
            "freshly_executed": not reused,
            "reused_from_run_id": reused_from_run_id if reused else None,
            "original_executed_at": original_executed_at,
            "report_paths": [xml_rel] if xml_rel else [],
            "input_authenticity": {
                "checked": True,
                "valid": True,
                "player_action_input_detected": True,
            },
        },
    ]
    return {
        "schema_version": "newrouge.b-route-execution-receipt.v1",
        "receipt_id": "sha256:" + "a" * 64,
        "run_id": run_id,
        "scope_id": env["scope_id"],
        "input_set_digest": env["scope_input_set_digest"],
        "manifest": manifest,
        "snapshot_digest": snap,
        "source_revision": f"workspace:{snap}",
        "workspace_dirty": True,
        "mode": "run",
        "status": "passed",
        "reason_code": "ok",
        "automated_scope_passed": True,
        "runtime_verified": runtime_verified,
        "authorizes_task_status_write": False,
        "task_completed": False,
        "flow_completed": False,
        "milestone_completed": False,
        "default_b_enabled": False,
        "executed_tests": executed_tests,
        "challenges": ([{"id": "reward-input", "defect_detected": challenge_defect_detected, "passed": challenge_defect_detected}] if with_challenge else []),
        "reuse_summary": {
            "unique_executed_test_count": len(executed_tests),
            "freshly_executed_count": 0 if reused else len(executed_tests),
            "reused_test_count": len(executed_tests) if reused else 0,
            "reused_test_ids": [t["id"] for t in executed_tests] if reused else [],
            "build_reuse_count": 2 if reused else 0,
            "rejection_count": 0,
        },
        "state_isolation": {
            "per_test_dirs_isolated": True,
            "pollution_detected": pollution_detected,
        },
        "coverage_summary": {
            "flow_count_inflation_prevented": True,
            "all_requested_automated_passed": True,
        },
        "environment": {
            "os_platform": "Windows-11-10.0.22621-SP0",
            "godot_version": "4.5.1.stable.mono.official.f62fdbde1",
            "godot_bin_kind": "real_godot",
            "godot_genuine": True,
            "dotnet_version": "8.0.415",
            "dotnet_genuine": True,
            "protocol_fixture_only": protocol_fixture_only,
            "evidence_authenticity": evidence_authenticity,
        },
    }


class TestBRouteRewardDualPathEvidence(unittest.TestCase):
    def test_live_repo_passes_all_seven_acs_fast(self) -> None:
        t0 = time.monotonic()
        res = dual_path.verify_reward_dual_path_evidence(REPO_ROOT)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 5.0)
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertEqual("passed", res["status"])
        self.assertEqual(dual_path.SCHEMA_VERSION, res["schema_version"])
        self.assertEqual("5-7", res["story_key"])
        self.assertEqual(not (REPO_ROOT / "logs" / "ci").exists(), res["clean_clone_mode"])
        self.assertTrue(res["ac1_real_windows_godot_csharp_runtime_and_challenge_proof"]["ok"])
        self.assertTrue(res["ac2_dual_path_lineage_and_single_flow_identity"]["ok"])
        self.assertTrue(res["ac3_reward_behaviors_and_manual_boundary_preservation"]["ok"])
        self.assertTrue(res["ac4_verification_scope_reuse_isolation_and_milestone_boundary"]["ok"])
        self.assertTrue(res["ac5_twenty_three_ac_br_item_audit"]["ok"])
        self.assertEqual(23, res["ac5_twenty_three_ac_br_item_audit"]["item_count"])
        self.assertTrue(res["ac6_pre_switch_review_summary_and_policy_boundary"]["ok"])
        self.assertTrue(res["ac7_seven_dimension_evidence_matrix_and_class_separation"]["ok"])
        self.assertFalse(res["protocol_fixture_only"])
        self.assertFalse(res["windows_os_proves_os_mouse_input"])
        self.assertTrue(res["automated_flow_passed"])
        self.assertTrue(res["manual_pending"])
        self.assertFalse(res["flow_completed"])
        self.assertFalse(res["cumulative_full_mvg_completed"])
        self.assertFalse(res["publish_pointer_mutated"])
        self.assertFalse(res["speed_or_cost_gate_used"])

    def test_clean_clone_without_logs_dir_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            self.assertFalse((tmp / "logs").exists())
            rc, payload = _run_cli(["--root", str(tmp)])
            self.assertEqual(0, rc, payload.get("diagnostics"))
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["clean_clone_mode"])
            self.assertFalse((tmp / "logs").exists())

    def test_self_contained_scope_and_run1_run2_receipts_reverify_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_doc = json.loads((tmp / dual_path.EXPECTED_EVIDENCE_PATH).read_text(encoding="utf-8"))

            trx_rel = "logs/ci/mvg-acceptance/run1/reward-core/results.trx"
            xml_rel = "logs/ci/mvg-acceptance/run1/reward-input/results.xml"
            _write_synthetic_trx(tmp / trx_rel)
            _write_synthetic_gdunit_xml(tmp / xml_rel)

            sc_rel = "logs/ci/story-5-7/verification-scope.json"
            r1_rel = "logs/ci/mvg-acceptance/run1/coverage-receipt.json"
            r2_rel = "logs/ci/mvg-acceptance/run2/coverage-receipt.json"
            (tmp / sc_rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / r1_rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / r2_rel).parent.mkdir(parents=True, exist_ok=True)

            (tmp / sc_rel).write_text(json.dumps(_make_synthetic_scope(ev_doc)), encoding="utf-8")
            rec1 = _make_synthetic_receipt(
                ev_doc,
                run_id="run1",
                manifest="docs/testing/mvg/m1-critical.json",
                trx_rel=trx_rel,
                xml_rel=xml_rel,
                with_challenge=True,
                reused=False,
                original_executed_at="2026-12-01T03:52:00+00:00",
            )
            rec2 = _make_synthetic_receipt(
                ev_doc,
                run_id="run2",
                manifest="docs/testing/mvg/reward-pilot.json",
                trx_rel=trx_rel,
                xml_rel=xml_rel,
                with_challenge=False,
                reused=True,
                reused_from_run_id="run1",
                original_executed_at="2026-12-01T03:52:00+00:00",
            )
            (tmp / r1_rel).write_text(json.dumps(rec1), encoding="utf-8")
            (tmp / r2_rel).write_text(json.dumps(rec2), encoding="utf-8")

            rc, payload = _run_cli([
                "--root", str(tmp),
                "--scope-report", sc_rel,
                "--receipt", r1_rel,
                "--receipt", r2_rel,
            ])
            self.assertEqual(0, rc, payload.get("diagnostics"))
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["clean_clone_mode"])
            self.assertEqual(
                4,
                payload["ac1_real_windows_godot_csharp_runtime_and_challenge_proof"]["raw_trx_xml_reverified_count"],
            )

        # Also verify live Windows Run 1/Run 2 logs when present and sealed with reuse on disk (always zero skipped tests).
        live_ev = json.loads((REPO_ROOT / dual_path.EXPECTED_EVIDENCE_PATH).read_text(encoding="utf-8"))
        live_env = live_ev.get("environment_and_snapshot") or {}
        live_sc = (live_ev.get("pre_switch_review_summary") or {}).get("recovery_locators", {}).get("verification_scope")
        live_r1 = live_env.get("run1_receipt_path")
        live_r2 = live_env.get("run2_receipt_path")
        if (
            live_sc and live_r1 and live_r2
            and int(live_env.get("run2_reused_test_count") or 0) >= 1
            and all((REPO_ROOT / p).is_file() for p in (live_sc, live_r1, live_r2))
        ):
            rc_live, payload_live = _run_cli([
                "--root", str(REPO_ROOT),
                "--scope-report", live_sc,
                "--receipt", live_r1,
                "--receipt", live_r2,
            ])
            self.assertEqual(0, rc_live, payload_live.get("diagnostics"))
            self.assertTrue(payload_live["ok"])
            self.assertFalse(payload_live["clean_clone_mode"])
            self.assertGreaterEqual(
                payload_live["ac1_real_windows_godot_csharp_runtime_and_challenge_proof"]["raw_trx_xml_reverified_count"],
                10,
            )

    def test_dev_cli_and_builder_parity(self) -> None:
        ns = types.SimpleNamespace(
            root=str(REPO_ROOT),
            plan_id=dual_path.DEFAULT_PLAN_ID,
            evidence=dual_path.EXPECTED_EVIDENCE_PATH,
            scope_report=None,
            receipt=[],
            report=None,
        )
        cmd = dev_cli_builders.build_verify_b_route_reward_dual_path_evidence_cmd(ns)
        self.assertIn("verify_b_route_reward_dual_path_evidence.py", cmd[2])
        self.assertIn("--root", cmd)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = dev_cli.main(["b-route-reward-dual-path-verify", "--root", str(REPO_ROOT)])
        self.assertEqual(0, rc)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["ok"])

        for bad_flag in ("apply", "write", "commit", "publish", "mutate_tasks", "enable_b", "switch_default", "draft", "allow_unready", "skip_contract_probes", "skip_anything_custom"):
            bad_ns = types.SimpleNamespace(root=".", **{bad_flag: True})
            with self.assertRaises(ValueError):
                dev_cli_builders.build_verify_b_route_reward_dual_path_evidence_cmd(bad_ns)

    def test_cli_forbids_mutation_draft_and_skip_flags_and_unsafe_reports(self) -> None:
        for flag in (
            "--apply",
            "--write",
            "--commit",
            "--publish",
            "--mutate-tasks",
            "--enable-b",
            "--switch-default",
            "--switch-default-b",
            "--draft",
            "--allow-unready",
            "--skip-contract-probes",
            "--skip-ac-audit",
        ):
            rc, payload = _run_cli(["--root", str(REPO_ROOT), flag])
            self.assertEqual(2, rc, flag)
            self.assertFalse(payload["ok"])
            self.assertEqual("conflict", payload["reason_code"])

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            # Non-logs report rejected
            rc1, p1 = _run_cli(["--root", str(tmp), "--report", "docs/bad.json"])
            self.assertEqual(2, rc1)
            self.assertFalse(p1["ok"])
            # Reserved logs/ci/chapter5 path rejected
            rc2, p2 = _run_cli(["--root", str(tmp), "--report", "logs/ci/chapter5/bad.json"])
            self.assertEqual(2, rc2)
            self.assertFalse(p2["ok"])
            # Valid new report succeeds once and refuses overwrite on second call
            rc3, p3 = _run_cli(["--root", str(tmp), "--report", "logs/ci/story-5-7/out.json"])
            self.assertEqual(0, rc3, p3.get("diagnostics"))
            self.assertTrue((tmp / "logs/ci/story-5-7/out.json").is_file())
            rc4, p4 = _run_cli(["--root", str(tmp), "--report", "logs/ci/story-5-7/out.json"])
            self.assertEqual(2, rc4)
            self.assertFalse(p4["ok"])

    def test_windows_junction_reparse_rejected_with_unsafe_path(self) -> None:
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as outside:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            out_dir = Path(outside) / "escape"
            link = tmp / "logs" / "ci" / "link_escape"
            try:
                _create_dir_reparse(link, out_dir)
                rc, payload = _run_cli(["--root", str(tmp), "--report", "logs/ci/link_escape/rep.json"])
                self.assertEqual(2, rc)
                self.assertFalse(payload["ok"])
                self.assertEqual("unsafe_path", payload["reason_code"])
            finally:
                _remove_dir_reparse(link)

    def test_ast_zero_json_loads_in_new_b_route_dual_path_modules(self) -> None:
        for rel in (
            "scripts/python/_b_route_reward_dual_path_evidence.py",
            "scripts/python/verify_b_route_reward_dual_path_evidence.py",
        ):
            tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"), filename=rel)
            hits: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr == "loads" and isinstance(node.func.value, ast.Name) and node.func.value.id == "json":
                        hits.append(f"{rel}:{node.lineno}")
            self.assertEqual([], hits, f"Forbidden json.loads found: {hits}")

    def test_negative_missing_ac_br_item_or_trivial_na_or_302_claim_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_file = tmp / dual_path.EXPECTED_EVIDENCE_PATH
            orig = json.loads(ev_file.read_text(encoding="utf-8"))

            # Missing AC-BR-23
            m1 = json.loads(json.dumps(orig))
            m1["ac_br_audit"] = [x for x in m1["ac_br_audit"] if x["ac_id"] != "AC-BR-23"]
            ev_file.write_text(json.dumps(m1), encoding="utf-8")
            r1 = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(r1["ok"])
            self.assertFalse(r1["ac5_twenty_three_ac_br_item_audit"]["ok"])

            # Trivial N/A applicability
            m2 = json.loads(json.dumps(orig))
            m2["ac_br_audit"][0]["applicability"] = "N/A"
            ev_file.write_text(json.dumps(m2), encoding="utf-8")
            r2 = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(r2["ok"])
            self.assertFalse(r2["ac5_twenty_three_ac_br_item_audit"]["ok"])

            # Legacy 302 script tests blanket claim
            m3 = json.loads(json.dumps(orig))
            m3["ac_br_audit"][1]["observed_evidence_summary"] = "Covered by 302 script tests in legacy suite."
            ev_file.write_text(json.dumps(m3), encoding="utf-8")
            r3 = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(r3["ok"])
            self.assertFalse(r3["ac5_twenty_three_ac_br_item_audit"]["ok"])

    def test_negative_claiming_flow_completed_while_manual_pending_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_file = tmp / dual_path.EXPECTED_EVIDENCE_PATH
            doc = json.loads(ev_file.read_text(encoding="utf-8"))
            doc["completion_verdicts_summary"]["flow_combat_reward_return"]["flow_completed"] = True
            doc["invariants"]["flow_completed"] = True
            ev_file.write_text(json.dumps(doc), encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac3_reward_behaviors_and_manual_boundary_preservation"]["ok"])

    def test_negative_claiming_cumulative_full_mvg_completed_from_single_flow_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_file = tmp / dual_path.EXPECTED_EVIDENCE_PATH
            doc = json.loads(ev_file.read_text(encoding="utf-8"))
            doc["completion_verdicts_summary"]["milestone_m1_critical"]["cumulative_full_mvg_completed"] = True
            doc["invariants"]["cumulative_full_mvg_completed"] = True
            ev_file.write_text(json.dumps(doc), encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac4_verification_scope_reuse_isolation_and_milestone_boundary"]["ok"])

    def test_negative_protocol_fixture_receipt_claiming_runtime_verified_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_doc = json.loads((tmp / dual_path.EXPECTED_EVIDENCE_PATH).read_text(encoding="utf-8"))
            fake_rec = _make_synthetic_receipt(
                ev_doc,
                protocol_fixture_only=True,
                runtime_verified=True,
                evidence_authenticity="protocol_fixture",
            )
            rec_rel = "logs/ci/test/fixture-receipt.json"
            rec_path = tmp / rec_rel
            rec_path.parent.mkdir(parents=True, exist_ok=True)
            rec_path.write_text(json.dumps(fake_rec), encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp, receipts=(rec_rel,))
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac1_real_windows_godot_csharp_runtime_and_challenge_proof"]["ok"])

    def test_negative_claiming_os_mouse_coverage_from_headless_input_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_file = tmp / dual_path.EXPECTED_EVIDENCE_PATH
            doc = json.loads(ev_file.read_text(encoding="utf-8"))
            doc["seven_dimension_evidence_matrix"]["six_evidence_and_input_classes"]["os_mouse_uncovered"]["covered"] = True
            doc["seven_dimension_evidence_matrix"]["windows_os_does_not_prove_os_mouse_input"]["os_mouse_input_proven"] = True
            ev_file.write_text(json.dumps(doc), encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac7_seven_dimension_evidence_matrix_and_class_separation"]["ok"])

    def test_negative_cross_snapshot_receipt_splicing_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_doc = json.loads((tmp / dual_path.EXPECTED_EVIDENCE_PATH).read_text(encoding="utf-8"))
            rec1 = _make_synthetic_receipt(ev_doc)
            rec2 = _make_synthetic_receipt(ev_doc, snapshot_digest="f" * 64, with_challenge=False)
            r1_rel = "logs/ci/test/r1.json"
            r2_rel = "logs/ci/test/r2.json"
            (tmp / r1_rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / r1_rel).write_text(json.dumps(rec1), encoding="utf-8")
            (tmp / r2_rel).write_text(json.dumps(rec2), encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp, receipts=(r1_rel, r2_rel))
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac4_verification_scope_reuse_isolation_and_milestone_boundary"]["ok"])

    def test_negative_tracked_file_digest_drift_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            gd = tmp / "Game.Godot/Scripts/RewardScene.gd"
            gd.write_text(gd.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res["ok"])
            self.assertEqual("digest_mismatch", res["reason_code"])

    def test_forward_compatible_post_58_policy_switch_only_with_governed_commit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            pol_path = tmp / "docs/planning/b-route/policy.v1.json"
            pol_doc = codec.strict_json_loads(pol_path.read_bytes())
            pol_doc["switch_boundary"]["default_route"] = "B"
            pol_bytes = (json.dumps(pol_doc, indent=2) + "\n").encode("utf-8")
            pol_path.write_bytes(pol_bytes)
            commit_path = tmp / dual_path.POST_58_SWITCH_COMMIT_REL
            if commit_path.exists():
                commit_path.unlink()

            # Ungoverned switch without OP-b-route-default-switch-58.json must block AND keep default_b_enabled=False
            res_ungov = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res_ungov["ok"])
            self.assertFalse(res_ungov["default_b_enabled"])
            self.assertFalse(res_ungov["ac6_pre_switch_review_summary_and_policy_boundary"]["ok"])

            # Governed switch with committed OP-b-route-default-switch-58.json matching catalog policy_ref & policy:default digests passes
            commit_path.parent.mkdir(parents=True, exist_ok=True)
            commit_bytes = (json.dumps({"operation_id": "OP-b-route-default-switch-58"}, indent=2) + "\n").encode("utf-8")
            commit_path.write_bytes(commit_bytes)
            cat_path = tmp / "docs/planning/b-route/catalog.v1.json"
            cat_doc = codec.strict_json_loads(cat_path.read_bytes())
            cat_doc["policy_ref"]["digest"] = codec.raw_digest(pol_bytes)
            cat_doc["scope_heads"] = [
                sh for sh in cat_doc["scope_heads"]
                if not (isinstance(sh, dict) and sh.get("scope_id") == "policy:default")
            ]
            cat_doc["scope_heads"].append({
                "scope_id": "policy:default",
                "plan_refs": [],
                "binding_refs": [],
                "receipt_ref": {
                    "path": dual_path.POST_58_SWITCH_COMMIT_REL,
                    "schema_version": "newrouge.b-route-commit.v1",
                    "entity_id": "OP-b-route-default-switch-58",
                    "revision": 1,
                    "digest": codec.raw_digest(commit_bytes),
                    "verification_mode": "raw",
                    "codec_version": None,
                },
            })
            cat_path.write_text(json.dumps(cat_doc), encoding="utf-8")
            res_gov = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertTrue(res_gov["ok"], res_gov.get("diagnostics"))
            self.assertTrue(res_gov["default_b_enabled"])

    def test_negative_missing_challenge_probe_pollution_and_invariant_tampering_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            ev_path = tmp / dual_path.EXPECTED_EVIDENCE_PATH
            ev_doc = json.loads(ev_path.read_text(encoding="utf-8"))

            trx_rel = "logs/ci/test/run1/reward-core/results.trx"
            xml_rel = "logs/ci/test/run1/reward-input/results.xml"
            _write_synthetic_trx(tmp / trx_rel)
            _write_synthetic_gdunit_xml(tmp / xml_rel)

            # 1. Missing --challenge-input probe on supplied receipt must block
            rec_no_ch = _make_synthetic_receipt(ev_doc, trx_rel=trx_rel, xml_rel=xml_rel, with_challenge=False)
            r_noch_rel = "logs/ci/test/rec-no-challenge.json"
            (tmp / r_noch_rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / r_noch_rel).write_text(json.dumps(rec_no_ch), encoding="utf-8")
            res_noch = dual_path.verify_reward_dual_path_evidence(tmp, receipts=(r_noch_rel,))
            self.assertFalse(res_noch["ok"])
            self.assertFalse(res_noch["ac1_real_windows_godot_csharp_runtime_and_challenge_proof"]["ok"])

            # 2. state_isolation.pollution_detected=True must block
            rec_poll = _make_synthetic_receipt(ev_doc, trx_rel=trx_rel, xml_rel=xml_rel, with_challenge=True, pollution_detected=True)
            r_poll_rel = "logs/ci/test/rec-polluted.json"
            (tmp / r_poll_rel).write_text(json.dumps(rec_poll), encoding="utf-8")
            res_poll = dual_path.verify_reward_dual_path_evidence(tmp, receipts=(r_poll_rel,))
            self.assertFalse(res_poll["ok"])
            self.assertFalse(res_poll["ac1_real_windows_godot_csharp_runtime_and_challenge_proof"]["ok"])

            # 3. Tampering invariants.publish_pointer_mutated=True must fail closed
            tampered = json.loads(json.dumps(ev_doc))
            tampered["invariants"]["publish_pointer_mutated"] = True
            ev_path.write_text(json.dumps(tampered), encoding="utf-8")
            res_inv = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res_inv["ok"])
            self.assertTrue(any(d.get("entity_id") == "invariants.publish_pointer_mutated" for d in res_inv["diagnostics"]))

    def test_negative_fake_witness_task_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _copy_clean_clone_fixture(tmp)
            tasks_path = tmp / ".taskmaster/tasks/tasks.json"
            tdoc = json.loads(tasks_path.read_text(encoding="utf-8"))
            tdoc["master"]["tasks"].append({"id": 136, "title": "Fake witness placeholder task", "status": "done"})
            tasks_path.write_text(json.dumps(tdoc), encoding="utf-8")
            res = dual_path.verify_reward_dual_path_evidence(tmp)
            self.assertFalse(res["ok"])
            self.assertFalse(res["ac2_dual_path_lineage_and_single_flow_identity"]["ok"])


if __name__ == "__main__":
    unittest.main()
