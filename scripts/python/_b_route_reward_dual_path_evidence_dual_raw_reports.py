"""Dual raw reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _reverify_xml_or_trx_under_logs(_owner, root: Path, rel: str, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        target = _owner.reward_core._safe_path(root, rel, allow_logs=True)
        if not _owner.os.path.lexists(target) or not target.is_file():
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.PATH,
                rel,
                "existing regular raw .trx/.xml test report referenced by coverage-receipt.json",
                "missing",
                rel,
            ))
            return {"path": rel, "ok": False}
        info = _owner.reward_continue._parse_optional_test_report(
            root,
            rel,
            "raw_test_report",
            allowed_suffixes=(".trx", ".xml"),
            required_suite_name=None,
            diagnostics=diagnostics,
        )
    except _owner.codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = rel
        diagnostics.append(d)
        return {"path": rel, "ok": False}
    except (OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner.reward_core._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            rel,
            "readable non-reparse .trx/.xml test report",
            str(exc)[:200],
            rel,
        ))
        return {"path": rel, "ok": False}
    tests_count = int(info.get("tests") or 0)
    passed = info.get("status") == "passed" and tests_count > 0
    if not passed and info.get("status") == "passed":
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            rel,
            "nonempty raw .trx/.xml test report with tests > 0",
            {"tests": tests_count},
            rel,
        ))
    return {"path": rel, "ok": passed, "tests": tests_count}
