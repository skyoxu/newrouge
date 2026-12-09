"""Exercise SC unit evidence through red verification, reused acceptance and the dotnet gate."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts/sc"), str(ROOT / "scripts/python")]
import _acceptance_check_context as acceptance_context
import _acceptance_steps as acceptance
import _acceptance_testgen_red as red
import _review_pipeline_summary as pipeline
import _unit_metrics as metrics
import run_dotnet
from _unit_test_evidence import save_unit_artifacts


TARGET = "Game.Core.Tests/Combat/RewardTests.cs"
FAILED_TRX = (
    '<TestRun><Results><UnitTestResult testName="RewardTests.ShouldAward" outcome="Failed">'
    '<Output><ErrorInfo><Message>Expected: 2; Actual: 1</Message></ErrorInfo></Output>'
    '</UnitTestResult></Results></TestRun>'
)
PASSED_TRX = '<TestRun><ResultSummary><Counters total="9" passed="9" failed="0"/></ResultSummary></TestRun>'


def coverage_xml(percent):
    return f'<coverage lines-covered="{percent}" lines-valid="100" branches-covered="90" branches-valid="100"/>'


class UnitEvidenceConsumerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sc = self.root / "logs/ci/2026-12-09/sc-test"
        self.sc.mkdir(parents=True)
        self.out = self.sc.parent / "acceptance"
        self.out.mkdir()
        self.daily = self.root / "logs/unit/2026-12-09"

    def record_unit(self, *, failed):
        source = self.root / "current-unit"
        source.mkdir()
        trx = source / "tests.trx"
        cov = source / "coverage.cobertura.xml"
        trx.write_text(FAILED_TRX if failed else PASSED_TRX, encoding="utf-8")
        cov.write_text(coverage_xml(91), encoding="utf-8")
        unit = {
            "restore_rc": 0, "test_rc": int(failed), "status": "tests_failed" if failed else "ok",
            "filter": "FullyQualifiedName~RewardTests", "threshold_ok": True,
            "coverage": {"line_pct": 91.0, "branch_pct": 90.0},
            "artifacts_detected": {"trx_paths": [str(trx)], "coverage_paths": [str(cov)]},
            "artifacts_selected": {"trx": str(trx), "coverage": str(cov)},
        }
        (source / "summary.json").write_text(json.dumps(unit), encoding="utf-8")
        saved = save_unit_artifacts(source_dir=source, out_dir=self.sc, run_id="requested")
        summary = {
            "cmd": "sc-test", "status": "fail" if failed else "ok", "type": "unit",
            "run_id": "requested", "task_id": "7", "steps": [{"name": "unit", "artifacts_dir": str(saved)}],
        }
        (self.sc / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        (self.sc / "run_id.txt").write_text("requested", encoding="utf-8")
        return saved

    def verify_red(self, expected_run="requested"):
        return red.evaluate_red_verification(
            repo_root=self.root, out_dir=self.out, verify_mode="unit",
            test_step={"rc": 1, "run_id": expected_run},
            verify_log_text=f"SC_TEST status=fail out={self.sc}\n", expected_test_refs=[TARGET],
        )

    def test_red_verifier_reads_the_matching_archived_assertion(self):
        self.record_unit(failed=True)
        result = self.verify_red()
        self.assertEqual("unit_behavior_red", result["reason"])
        self.assertEqual(["RewardTests.ShouldAward"], result["unit_failed_tests"])
        self.assertEqual("fail", self.verify_red(expected_run="another-run")["status"])

    def test_explicit_archive_cannot_fall_back_to_a_daily_failure(self):
        saved = self.record_unit(failed=True)
        self.daily.mkdir(parents=True)
        for name in ("summary.json", "tests.trx", "run_id.txt"):
            (self.daily / name).write_bytes((saved / name).read_bytes())
        (saved / "run_id.txt").write_text("another-run", encoding="utf-8")
        self.assertEqual("fail", self.verify_red()["status"])

    def test_reused_acceptance_metrics_follow_the_copied_sc_snapshot(self):
        saved = self.record_unit(failed=False)
        snapshot, summary = pipeline.snapshot_step_artifacts(
            step={"reported_out_dir": str(self.sc)}, out_dir=self.root / "pipeline", step_name="sc-test",
        )
        archived = Path(snapshot) / saved.relative_to(self.sc)
        with patch.dict(os.environ, {"SC_TEST_REUSE_SUMMARY": summary}):
            result = acceptance.step_tests_all(self.out, None, run_id="requested", test_type="unit", task_id="7")
        self.assertTrue(result.details["reused"])
        dependencies = SimpleNamespace(collect_unit_metrics=metrics.collect_unit_metrics, repo_root=lambda: self.root,
                                       today_str=lambda: self.daily.name)

        def read_metrics():
            return acceptance_context._collect_metrics(dependencies, [result]).get("unit")

        (saved / "tests.trx").write_text(PASSED_TRX.replace('"9"', '"99"'), encoding="utf-8")
        self.assertEqual(9, read_metrics()["tests"]["passed"])
        self.sc.rename(self.root / "retired-live-sc")
        Path(result.log).unlink()
        observed = read_metrics()
        self.assertEqual(str(archived), observed["unit_dir"])
        self.assertEqual(9, observed["tests"]["total"])
        self.assertEqual(91.0, observed["coverage"]["line_pct"])
        (archived / "run_id.txt").write_text("another-run", encoding="utf-8")
        self.assertIsNone(read_metrics())
        other = json.loads(Path(summary).read_text(encoding="utf-8"))
        other["run_id"] = "another-run"
        Path(summary).write_text(json.dumps(other), encoding="utf-8")
        self.assertIsNone(read_metrics())

    def run_coverage_gate(self, out, isolate, percent=None, *, silent=False):
        args = ["--solution", "Game.Core.Tests.csproj", "--out-dir", str(out)]
        if isolate:
            args.append("--isolate-results")
        def child(cmd, **kwargs):
            if cmd[1] == "restore" or percent is None:
                return 0, "Succeeded"
            attempt = Path(cmd[cmd.index("--results-directory") + 1])
            attempt.mkdir(parents=True, exist_ok=True)
            report = attempt / "coverage.cobertura.xml"
            report.write_text(coverage_xml(percent), encoding="utf-8")
            return 0, "Succeeded" if silent else f"Attachments:\n  {report}"
        env = {"COVERAGE_GATE_MODE": "hard", "COVERAGE_LINES_THRESHOLD": "90", "COVERAGE_BRANCHES_THRESHOLD": "85"}
        with (
            patch.dict(os.environ, env), patch.object(run_dotnet.os, "getcwd", return_value=str(self.root)),
            patch.object(run_dotnet, "run_cmd", side_effect=child), patch.object(run_dotnet, "_best_effort_cleanup_testhosts"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            rc = run_dotnet.main(args)
        return rc, json.loads((out / "summary.json").read_text(encoding="utf-8"))

    def test_hard_gate_rejects_old_coverage_in_both_output_modes(self):
        for isolate in (False, True):
            with self.subTest(isolate=isolate):
                out = self.root / f"reused-{isolate}"
                rc, first = self.run_coverage_gate(out, isolate, 100, silent=not isolate)
                self.assertEqual(0, rc)
                self.assertEqual(100.0, first["measured_line_coverage"])
                rc, current = self.run_coverage_gate(out, isolate)
                self.assertEqual(2, rc)
                self.assertIsNone(current["artifacts_selected"]["coverage"])
                self.assertIsNone(current["measured_line_coverage"])
                self.assertFalse(current["threshold_ok"])

    def test_failed_archive_copy_cannot_replace_current_measurement_with_old_coverage(self):
        out = self.root / "reused-copy"
        self.assertEqual(0, self.run_coverage_gate(out, True, 100)[0])
        with patch.object(run_dotnet.shutil, "copyfile", side_effect=PermissionError("locked archive")):
            rc, current = self.run_coverage_gate(out, True, 41)
        self.assertEqual(2, rc)
        self.assertEqual(41.0, current["measured_line_coverage"])
