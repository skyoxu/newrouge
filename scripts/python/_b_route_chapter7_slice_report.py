"""Validate evidence destinations and write the optional report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_report_path(m, root: Path | str, report_rel: str) -> tuple[Path, str]:
    """Validate that a report target is a new non-reparse logs/ci/.../*.json path without writing."""
    root_path = m.task_resolver._validate_root(Path(root))
    target, rel = m.ch5_b._validate_log_path(root_path, report_rel, require_logs=True)
    if m.os.path.lexists(target):
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.CONFLICT,
                m.codec.Stage.PATH,
                rel,
                "new non-existent report path",
                {"path": rel, "exists": True},
                rel,
            )
        )
    m._check_ancestors_no_reparse(root_path.resolve(), target)
    return target, rel


def write_report(m, root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Exclusively create a report at a new non-reparse logs/ci/.../*.json path with report_path set before write."""
    root_path = m.task_resolver._validate_root(Path(root))
    target, rel = m.validate_report_path(root_path, report_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    m._check_ancestors_no_reparse(root_path.resolve(), target.parent)
    output_payload = m.deepcopy(payload)
    output_payload["report_path"] = rel
    raw = (m.json.dumps(output_payload, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    try:
        with target.open("xb") as fh:
            fh.write(raw)
    except FileExistsError as exc:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.CONFLICT,
                m.codec.Stage.PATH,
                rel,
                "new non-existent report path",
                {"path": rel, "exists": True},
                rel,
            )
        ) from exc
    return rel
