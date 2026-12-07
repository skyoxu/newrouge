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
