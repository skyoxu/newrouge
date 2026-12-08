"""Unit tests for parallel and sharded b_route_runtime_deterministic execution."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

from scripts.python import _run_gate_bundle_parallel as parallel
from scripts.python import run_gate_bundle as gates


ROOT = Path(__file__).resolve().parents[3]


def _base_env(temp_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    paths = [ROOT / "scripts/python", ROOT / "scripts/python/tests", ROOT / "scripts/sc", ROOT]
    env.update(
        {
            "PYTHONPATH": os.pathsep.join(str(path) for path in paths),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "NEWROGUE_CODEX_REASONING_EFFORT": "high",
            "NEWROGUE_B_ROUTE_FIXTURE_REASONING_EFFORT": "high",
            "TEMP": str(temp_dir),
            "TMP": str(temp_dir),
        }
    )
    return env


class RunGateBundleParallelTests(unittest.TestCase):
    def test_shard_partitioning_covers_all_selectors_once_and_balances_heavy_selectors(self) -> None:
        selectors = list(gates.B_ROUTE_RUNTIME_DETERMINISTIC_TESTS)
        shard1 = parallel.select_shard_selectors(selectors, "1/2")
        shard2 = parallel.select_shard_selectors(selectors, "2/2")
        self.assertEqual(len(shard1) + len(shard2), len(selectors))
        self.assertEqual(set(shard1) & set(shard2), set())
        self.assertEqual(set(shard1) | set(shard2), set(selectors))
        heavy = set(parallel.HEAVY_SELECTOR_KEYS)
        heavy1 = sum(1 for item in shard1 if item.rsplit(".", 1)[-1] in heavy)
        heavy2 = sum(1 for item in shard2 if item.rsplit(".", 1)[-1] in heavy)
        self.assertEqual(heavy1 + heavy2, len(heavy))
        self.assertLessEqual(abs(heavy1 - heavy2), 1)

    def test_four_shard_partitioning_covers_all_selectors_once_and_balances_heavy_selectors(self) -> None:
        selectors = list(gates.B_ROUTE_RUNTIME_DETERMINISTIC_TESTS)
        shards = [parallel.select_shard_selectors(selectors, f"{idx}/4") for idx in range(1, 5)]
        flat = [item for group in shards for item in group]
        self.assertEqual(len(flat), len(selectors))
        self.assertEqual(set(flat), set(selectors))
        heavy = set(parallel.HEAVY_SELECTOR_KEYS)
        heavy_counts = [sum(1 for item in group if item.rsplit(".", 1)[-1] in heavy) for group in shards]
        self.assertEqual(sum(heavy_counts), len(heavy))
        self.assertLessEqual(max(heavy_counts) - min(heavy_counts), 1)

    def test_six_shard_partitioning_covers_all_selectors_once_and_balances_heavy_selectors(self) -> None:
        selectors = list(gates.B_ROUTE_RUNTIME_DETERMINISTIC_TESTS)
        shards = [parallel.select_shard_selectors(selectors, f"{idx}/6") for idx in range(1, 7)]
        flat = [item for group in shards for item in group]
        self.assertEqual(len(flat), len(selectors))
        self.assertEqual(set(flat), set(selectors))
        heavy = set(parallel.HEAVY_SELECTOR_KEYS)
        heavy_counts = [sum(1 for item in group if item.rsplit(".", 1)[-1] in heavy) for group in shards]
        self.assertEqual(sum(heavy_counts), len(heavy))
        self.assertLessEqual(max(heavy_counts) - min(heavy_counts), 1)
        mega_counts = [sum(1 for item in group if item in parallel._EXPAND_TO_TESTS) for group in shards]
        self.assertEqual(sum(mega_counts), len(parallel._EXPAND_TO_TESTS))
        self.assertLessEqual(max(mega_counts) - min(mega_counts), 1)

    def test_expand_selectors_matches_unittest_loader_for_all_mega_modules(self) -> None:
        def iter_ids(suite: unittest.TestSuite) -> list[str]:
            found: list[str] = []
            for item in suite:
                if isinstance(item, unittest.TestSuite):
                    found.extend(iter_ids(item))
                else:
                    found.append(item.id())
            return found

        for selector in sorted(parallel._EXPAND_TO_TESTS):
            with self.subTest(selector=selector):
                expanded = parallel.expand_selectors([selector], repo_root=ROOT)
                self.assertEqual(len(expanded), len(set(expanded)))
                self.assertGreater(len(expanded), 1)
                loaded_direct = sorted(iter_ids(unittest.defaultTestLoader.loadTestsFromName(selector)))
                loaded_expanded = sorted(
                    tid for item in expanded for tid in iter_ids(unittest.defaultTestLoader.loadTestsFromName(item))
                )
                self.assertEqual(loaded_expanded, loaded_direct)
        compact = parallel.expand_selectors(
            ["scripts.python.tests.test_b_route_planning_runtime.CompactWireTests"], repo_root=ROOT
        )
        self.assertIn(
            "scripts.python.tests.test_b_route_planning_runtime.CompactWireTests."
            "test_compact_selector_virtual_files_and_original_file_tampering",
            compact,
        )
        untouched = ["scripts.python.tests.test_b_route_codec"]
        self.assertEqual(parallel.expand_selectors(untouched, repo_root=ROOT), untouched)

    def test_expand_selectors_preserves_same_file_inherited_tests_only_on_testcase_subclasses(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            mod_file = temp_root / "pkg" / "sample_inherit.py"
            mod_file.parent.mkdir(parents=True, exist_ok=True)
            mod_file.write_text(
                "import unittest\n"
                "class Mixin:\n"
                "    def test_from_mixin(self):\n"
                "        pass\n"
                "class ChildTests(Mixin, unittest.TestCase):\n"
                "    def test_own(self):\n"
                "        pass\n",
                encoding="utf-8",
            )
            with patch.object(parallel, "_EXPAND_TO_TESTS", frozenset({"pkg.sample_inherit", "pkg.sample_inherit.ChildTests"})):
                mod_exp = parallel.expand_selectors(["pkg.sample_inherit"], repo_root=temp_root)
                cls_exp = parallel.expand_selectors(["pkg.sample_inherit.ChildTests"], repo_root=temp_root)
        expected = ["pkg.sample_inherit.ChildTests.test_from_mixin", "pkg.sample_inherit.ChildTests.test_own"]
        self.assertEqual(sorted(mod_exp), expected)
        self.assertEqual(sorted(cls_exp), expected)

    def test_plan_shard_work_expands_before_sharding_and_balances_heavy_tests_across_six_shards(self) -> None:
        selectors = list(gates.B_ROUTE_RUNTIME_DETERMINISTIC_TESTS)
        raw_parallel, raw_serial = parallel.partition_serial_tail(selectors)
        expected_parallel = set(parallel.expand_selectors(raw_parallel, repo_root=ROOT))
        expected_serial = set(raw_serial)
        solo_expected = list(parallel._SOLO_SHARD_SELECTORS)
        self.assertEqual(len(solo_expected), 1)
        self.assertIn(solo_expected[0], expected_parallel)

        all_parallel: list[str] = []
        all_serial: list[str] = []
        non_solo_totals: list[int] = []
        reuse_counts: list[int] = []
        complete_wire_counts: list[int] = []
        source_audit_counts: list[int] = []
        for idx in range(1, 7):
            par, ser = parallel.plan_shard_work(selectors, workers=4, shard=f"{idx}/6", repo_root=ROOT)
            self.assertEqual(set(par) & set(ser), set())
            self.assertTrue(set(ser) <= parallel._SERIAL_TAIL_SELECTORS)
            self.assertEqual(set(par) & parallel._SERIAL_TAIL_SELECTORS, set())
            all_parallel.extend(par)
            all_serial.extend(ser)
            if idx == 1:
                self.assertEqual(par, solo_expected)
                self.assertEqual(ser, [])
                continue
            self.assertNotIn(solo_expected[0], par)
            non_solo_totals.append(len(par) + len(ser))
            reuse_counts.append(sum(1 for item in par if ".test_b_route_completed_reuse." in item))
            complete_wire_counts.append(sum(1 for item in par if ".CompleteWireTests." in item))
            source_audit_counts.append(sum(1 for item in par if ".test_b_route_source_audit." in item))

        self.assertEqual(len(all_parallel), len(set(all_parallel)))
        self.assertEqual(set(all_parallel), expected_parallel)
        self.assertEqual(len(all_serial), len(set(all_serial)))
        self.assertEqual(set(all_serial), expected_serial)
        self.assertLessEqual(max(non_solo_totals) - min(non_solo_totals), 2)
        self.assertTrue(all(count >= 5 for count in reuse_counts), reuse_counts)
        self.assertTrue(all(count >= 1 for count in complete_wire_counts), complete_wire_counts)
        self.assertTrue(all(count >= 10 for count in source_audit_counts), source_audit_counts)
        for full_shard in ("", "1/1"):
            par_full, ser_full = parallel.plan_shard_work(selectors, workers=4, shard=full_shard, repo_root=ROOT)
            self.assertIn(solo_expected[0], par_full)
            self.assertEqual(set(par_full), expected_parallel)
            self.assertEqual(set(ser_full), expected_serial)

    def test_snake_assignment_and_start_banner_invariants(self) -> None:
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch

        items = [f"s{i:02d}" for i in range(12)]
        shards = [parallel.select_shard_selectors(items, f"{idx}/3") for idx in range(1, 4)]
        self.assertEqual(shards[0], ["s00", "s05", "s06", "s11"])
        self.assertEqual(shards[1], ["s01", "s04", "s07", "s10"])
        self.assertEqual(shards[2], ["s02", "s03", "s08", "s09"])

        def fake_run(py_exe, selector, idx, slots, base_temp, environment):
            return idx, selector, 0, 0.01, "ok\n"

        cmd = [
            sys.executable, "-B", "-m", "unittest",
            "scripts.python.tests.test_b_route_codec",
            "scripts.python.tests.test_codex_app_server_stdio",
            "-v",
        ]
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(parallel, "_run_one_selector", side_effect=fake_run), \
                redirect_stdout(buf):
            rc, _ = parallel.run_b_route_parallel(cmd, Path(temporary) / "b.log", _base_env(Path(temporary)), workers=2, shard="1/2")
        self.assertEqual(rc, 0)
        self.assertIn("[b-route-parallel] start shard=1/2 workers=1 total=2 parallel=1 serial_tail=1", buf.getvalue())

    def test_serial_tail_runs_sequentially_after_all_parallel_workers_finish(self) -> None:
        from unittest.mock import patch
        import threading
        import time

        events: list[tuple[str, str]] = []
        active_serial = [0]
        max_serial = [0]
        lock = threading.Lock()

        def fake_run(py_exe, selector, idx, slots, base_temp, environment):
            is_serial = selector in parallel._SERIAL_TAIL_SELECTORS
            with lock:
                events.append(("start", selector))
                if is_serial:
                    active_serial[0] += 1
                    max_serial[0] = max(max_serial[0], active_serial[0])
            time.sleep(0.03)
            with lock:
                if is_serial:
                    active_serial[0] -= 1
                events.append(("end", selector))
            return idx, selector, 0, 0.03, "ok\n"

        selectors = [
            "scripts.python.tests.test_b_route_codec",
            "scripts.python.tests.test_codex_app_server_stdio",
            "scripts.python.tests.test_b_route_runtime_ci",
            "scripts.python.tests.test_inherited_pipe_cleanup",
        ]
        cmd = [sys.executable, "-B", "-m", "unittest", *selectors, "-v"]
        with tempfile.TemporaryDirectory() as temporary, patch.object(parallel, "_run_one_selector", side_effect=fake_run):
            log_path = Path(temporary) / "tail.log"
            rc, summary = parallel.run_b_route_parallel(cmd, log_path, _base_env(Path(temporary)), workers=4, shard="")
        self.assertEqual(rc, 0, summary)
        self.assertIn("serial_tail=2 total=4 passed=4 failed=0", summary)
        self.assertEqual(max_serial[0], 1)
        parallel_ends = [pos for pos, (ev, sel) in enumerate(events) if ev == "end" and sel not in parallel._SERIAL_TAIL_SELECTORS]
        serial_starts = [pos for pos, (ev, sel) in enumerate(events) if ev == "start" and sel in parallel._SERIAL_TAIL_SELECTORS]
        self.assertTrue(parallel_ends and serial_starts)
        self.assertLess(max(parallel_ends), min(serial_starts))

    def test_skip_b_route_in_hard_env_skips_only_b_route_in_hard_mode(self) -> None:
        from unittest.mock import patch
        with patch.dict(os.environ, {"BR_SKIP_B_ROUTE_IN_HARD": "1"}):
            self.assertEqual(
                gates._skip_reason_for_gate(
                    "b_route_runtime_deterministic", repo_root=ROOT, task_files=[], mode="hard"
                ),
                "delegated_to_b_route_hard_gate_matrix",
            )
            self.assertIsNone(
                gates._skip_reason_for_gate(
                    "b_route_runtime_deterministic", repo_root=ROOT, task_files=[], mode="b-route-runtime"
                )
            )
            self.assertIsNone(
                gates._skip_reason_for_gate(
                    "unrelated_hard_gate", repo_root=ROOT, task_files=[], mode="hard"
                )
            )

    def test_resolve_child_python_and_short_temp_root(self) -> None:
        self.assertEqual(parallel.resolve_child_python("venv-py", {}), "venv-py")
        self.assertEqual(
            parallel.resolve_child_python("venv-py", {"BR_BASE_PYTHON": sys.executable}),
            sys.executable,
        )
        self.assertEqual(
            parallel.resolve_child_python("venv-py", {"BR_BASE_PYTHON": str(ROOT / "missing-python-xyz.exe")}),
            "venv-py",
        )
        with tempfile.TemporaryDirectory() as temporary:
            base_temp, using_short = parallel.resolve_short_temp_root({"TEMP": temporary})
            if os.name == "nt" and Path("C:/").exists():
                self.assertTrue(using_short)
                self.assertEqual(base_temp, Path("C:/t"))
                self.assertLessEqual(len(str(base_temp / f"{os.getpid() % 997:03d}w0")), 10)
                try:
                    base_temp.rmdir()
                except OSError:
                    pass
            else:
                self.assertFalse(using_short)
                self.assertEqual(base_temp, Path(temporary))

    def test_parallel_execution_runs_selectors_with_isolated_temp_dirs_and_writes_log(self) -> None:
        selectors = [
            "scripts.python.tests.test_b_route_runtime_ci",
            "scripts.python.tests.test_b_route_codec",
        ]
        cmd = [sys.executable, "-B", "-m", "unittest", *selectors, "-v"]
        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            log_path = temp_root / "parallel.log"
            short_root = Path("C:/t")
            before_short = set(short_root.iterdir()) if os.name == "nt" and short_root.exists() else set()
            rc, summary = parallel.run_b_route_parallel(
                cmd,
                log_path,
                _base_env(temp_root),
                workers=2,
                shard="",
            )
            self.assertEqual(rc, 0, summary)
            self.assertIn("total=2 passed=2 failed=0", summary)
            self.assertTrue(log_path.is_file())
            log_text = log_path.read_text(encoding="utf-8")
            for selector in selectors:
                self.assertIn(selector, log_text)
            self.assertFalse((temp_root / "br-w0").exists())
            self.assertFalse((temp_root / "br-w1").exists())
            if os.name == "nt":
                after_short = set(short_root.iterdir()) if short_root.exists() else set()
                self.assertEqual(after_short, before_short)

    def test_failure_propagation_returns_rc_1_with_failed_output(self) -> None:
        failing = "scripts.python.tests.nonexistent_parallel_failure_probe"
        cmd = [
            sys.executable,
            "-B",
            "-m",
            "unittest",
            "scripts.python.tests.test_b_route_codec",
            failing,
            "-v",
        ]
        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            log_path = temp_root / "fail.log"
            rc, summary = parallel.run_b_route_parallel(
                cmd,
                log_path,
                _base_env(temp_root),
                workers=2,
                shard="",
            )
            self.assertEqual(rc, 1)
            self.assertIn("failed=1", summary)
            self.assertIn(failing, summary)
            self.assertTrue(log_path.is_file())

    def test_invalid_shard_fails_closed_with_value_error(self) -> None:
        cmd = [sys.executable, "-B", "-m", "unittest", "scripts.python.tests.test_b_route_codec", "-v"]
        for bad_shard in ("0/2", "3/2", "1/0", "abc", "1/2/3", "-1/2", "1/"):
            with self.subTest(shard=bad_shard):
                with self.assertRaises(ValueError):
                    parallel.select_shard_selectors(["a", "b"], bad_shard)
                with tempfile.TemporaryDirectory() as temporary:
                    temp_root = Path(temporary)
                    with self.assertRaises(ValueError):
                        parallel.run_b_route_parallel(
                            cmd,
                            temp_root / "bad.log",
                            _base_env(temp_root),
                            workers=2,
                            shard=bad_shard,
                        )


if __name__ == "__main__":
    unittest.main()
