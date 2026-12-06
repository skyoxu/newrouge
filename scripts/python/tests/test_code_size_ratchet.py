#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for scripts/python/check_code_size_ratchet.py."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PY = REPO_ROOT / "scripts" / "python"
SCRIPTS_SC = REPO_ROOT / "scripts" / "sc"
for _dir in (str(SCRIPTS_PY), str(SCRIPTS_SC)):
    if _dir not in sys.path:
        sys.path.insert(0, _dir)

import _b_route_source_audit as source_audit
import check_code_size_ratchet as ratchet


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ratchet.main(argv)
    return rc, buf.getvalue()


class CodeSizeRatchetTests(unittest.TestCase):
    def test_live_repo_ratchet_and_tool_identity_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "summary.json"
            rc, _ = _run_cli(["--root", str(REPO_ROOT), "--out", str(out_file)])
            self.assertEqual(rc, 0)
            summary = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            openai_runner = SCRIPTS_PY / "openai_isolated_model_runner.py"
            gemini_runner = SCRIPTS_PY / "gemini_isolated_model_runner.py"
            openai_ti = source_audit.tool_identity(REPO_ROOT, openai_runner, "gpt-5.4")
            openai_py = {k for k in openai_ti["tools"] if k.endswith(".py")}
            self.assertEqual(summary["closures"]["openai_runner"], len(openai_py))
            with mock.patch.object(
                source_audit,
                "inspect_isolated_runner",
                return_value={"requested_reasoning_effort": "high"},
            ):
                gemini_ti = source_audit.tool_identity(REPO_ROOT, gemini_runner, "gemini-2.5-pro")
            gemini_py = {k for k in gemini_ti["tools"] if k.endswith(".py")}
            self.assertEqual(summary["closures"]["gemini_runner"], len(gemini_py))

    def test_unregistered_file_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = _write(root / "scripts/python/sample.py", "# line\n" * 401)
            out_file = root / "out.json"
            rc, _ = _run_cli(["--root", str(root), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc, 1)
            codes = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertIn("new_or_unregistered_file_too_large", codes)
            _write(target, "# line\n" * 400)
            rc_ok, _ = _run_cli(["--root", str(root), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc_ok, 0)

    def test_registered_oversized_file_ratchet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = _write(root / "scripts/python/legacy.py", "# line\n" * 450)
            baseline = root / "docs/workflows/code-size-ratchet.json"
            out_file = root / "out.json"
            rc_w, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--write-baseline", "--skip-closure"])
            self.assertEqual(rc_w, 0)
            _write(target, "# line\n" * 451)
            rc_fail, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc_fail, 1)
            codes = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertIn("file_ratchet_exceeded", codes)
            _write(target, "# line\n" * 445)
            rc_pass, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc_pass, 0)

    def test_function_length_and_ratchet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long_fn = "def big_func():\n" + ("    x = 1\n" * 80)
            target = _write(root / "scripts/python/funcs.py", long_fn)
            out_file = root / "out.json"
            rc, _ = _run_cli(["--root", str(root), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc, 1)
            codes = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertIn("new_or_unregistered_function_too_long", codes)
            baseline = root / "docs/workflows/code-size-ratchet.json"
            self.assertEqual(
                _run_cli(["--root", str(root), "--baseline", str(baseline), "--write-baseline", "--skip-closure"])[0],
                0,
            )
            _write(target, long_fn + "    x = 2\n")
            rc_grow, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc_grow, 1)
            codes_grow = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertIn("function_ratchet_exceeded", codes_grow)

    def test_closure_growth_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "scripts/python/_b_route_source_audit.py", "import _b_route_sources\n")
            _write(root / "scripts/python/_b_route_sources.py", "X = 1\n")
            _write(root / "scripts/python/openai_isolated_model_runner.py", "Y = 2\n")
            baseline = root / "docs/workflows/code-size-ratchet.json"
            out_file = root / "out.json"
            self.assertEqual(
                _run_cli(["--root", str(root), "--baseline", str(baseline), "--write-baseline"])[0],
                0,
            )
            _write(root / "scripts/python/_extra_dep.py", "Z = 3\n")
            _write(root / "scripts/python/_b_route_sources.py", "import _extra_dep\n")
            rc, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--out", str(out_file)])
            self.assertEqual(rc, 1)
            codes = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertIn("tool_identity_closure_grew", codes)

    def test_missing_baseline_fails_closed_in_real_repo_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "scripts/python/_b_route_source_audit.py", "X = 1\n")
            out_file = root / "out.json"
            rc, _ = _run_cli(["--root", str(root), "--out", str(out_file), "--skip-closure"])
            self.assertEqual(rc, 1)
            codes = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertEqual(codes, ["baseline_missing"])

    def test_logical_owner_rejects_flat_swap_and_allows_same_owner_split(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "scripts/python/_b_route_source_audit.py", "import _b_route_sources\n")
            _write(root / "scripts/python/_b_route_sources.py", "import old_leaf\n")
            _write(root / "scripts/python/old_leaf.py", "A = 1\n")
            _write(root / "scripts/python/openai_isolated_model_runner.py", "Y = 2\n")
            baseline = root / "docs/workflows/code-size-ratchet.json"
            out_file = root / "out.json"
            self.assertEqual(
                _run_cli(["--root", str(root), "--baseline", str(baseline), "--write-baseline"])[0],
                0,
            )
            # Swap old_leaf.py for unrelated_module.py so total closure count stays flat (4 -> 4).
            (root / "scripts/python/old_leaf.py").unlink()
            _write(root / "scripts/python/unrelated_module.py", "B = 2\n")
            _write(root / "scripts/python/_b_route_sources.py", "import unrelated_module\n")
            rc_swap, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--out", str(out_file)])
            self.assertEqual(rc_swap, 1)
            swap_codes = [v["code"] for v in json.loads(out_file.read_text(encoding="utf-8"))["violations"]]
            self.assertIn("tool_identity_unexpected_owner", swap_codes)
            self.assertNotIn("tool_identity_closure_grew", swap_codes)
            # Restore valid closure and add same-owner split helper _b_route_sources_helper.py.
            (root / "scripts/python/unrelated_module.py").unlink()
            _write(root / "scripts/python/old_leaf.py", "A = 1\n")
            _write(root / "scripts/python/_b_route_sources_helper.py", "H = 1\n")
            _write(root / "scripts/python/_b_route_sources.py", "import old_leaf\nimport _b_route_sources_helper\n")
            base_doc = json.loads(baseline.read_text(encoding="utf-8"))
            base_doc["tool_identity_closure_max"] = {k: v + 1 for k, v in base_doc["tool_identity_closure_max"].items()}
            baseline.write_text(json.dumps(base_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            rc_split, _ = _run_cli(["--root", str(root), "--baseline", str(baseline), "--out", str(out_file)])
            self.assertEqual(rc_split, 0)


if __name__ == "__main__":
    unittest.main()
