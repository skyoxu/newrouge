"""Adapter gdunit inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_gdunit_suite(_owner, root: Path, rel: str, *, min_tests: int, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    text = _owner.reward_core._safe_read_text(root, rel, diagnostics)
    if text is None:
        return {"path": rel, "exists": False, "test_count": 0, "ok": False}
    stripped = _owner._strip_gd_comments(text)
    if not stripped.strip():
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "non-empty GdUnit4 suite", "empty", rel))
        return {"path": rel, "exists": True, "test_count": 0, "ok": False}
    skip_match = _owner._GD_SKIP_MARKERS_RE.search(stripped)
    if skip_match:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "zero skip/ignore markers", skip_match.group(0), rel))
    # Parse test functions and reject empty/pass-only or early-return-only test bodies.
    lines = stripped.splitlines()
    test_names: list[str] = []
    empty_tests: list[str] = []
    idx = 0
    while idx < len(lines):
        m = _owner._GD_TEST_FUNC_RE.match(lines[idx])
        if not m:
            idx += 1
            continue
        tname = m.group(1)
        test_names.append(tname)
        idx += 1
        body_lines: list[str] = []
        while idx < len(lines):
            raw_line = lines[idx]
            if raw_line and not raw_line[0].isspace():
                break
            if raw_line.strip():
                body_lines.append(raw_line.strip())
            idx += 1
        if not body_lines or all(bl in {"pass", "return", "return null"} for bl in body_lines):
            empty_tests.append(tname)
    if len(test_names) < min_tests:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, f">= {min_tests} func test_ methods", len(test_names), rel))
    if empty_tests:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "non-empty test bodies", empty_tests, rel))
    ok = (len(test_names) >= min_tests) and not empty_tests and skip_match is None
    return {"path": rel, "exists": True, "test_count": len(test_names), "test_names": test_names, "ok": ok}


def _validate_optional_log_report(_owner, root: Path, rel: Any, name: str, *, allow_xml: bool) -> tuple[str, Path]:
    if type(rel) is not str or not rel.strip() or rel != rel.strip():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, name,
            "nonempty repository-relative logs/** report path", rel, None,
        ))
    norm = rel.replace("\\", "/")
    suffixes = (".json", ".xml") if allow_xml else (".json",)
    if not (norm.startswith("logs/") and norm.endswith(suffixes)):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, name,
            f"repository-relative logs/**/*{suffixes} path", rel, None,
        ))
    target = _owner.reward_core._safe_path(root, norm, allow_logs=True)
    if not target.is_file():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, norm,
            "existing report file under logs/**", "missing", norm,
        ))
    return norm, target
