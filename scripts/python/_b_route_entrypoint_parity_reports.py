"""Entrypoint parity reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_report_path(_owner, root: Path | str, report_rel: str) -> tuple[Path, str]:
    """Validate an explicit canonical new logs/ci/.../*.json report path without touching disk."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    if type(report_rel) is not str or not report_rel.strip():
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                _owner.codec.ReasonCode.INVALID_ARGUMENT,
                _owner.codec.Stage.PATH,
                None,
                "nonempty repository-relative logs/ci/.../*.json path",
                report_rel,
                None,
            )
        )
    raw_stripped = report_rel.strip()
    try:
        norm = _owner.inventory.canonical_path(raw_stripped, allow_logs=True)
    except (_owner.codec.CodecError, ValueError) as exc:
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                None,
                "canonical POSIX repository-relative logs/ci/.../*.json path",
                report_rel,
                None,
            )
        ) from exc
    if not norm.startswith("logs/ci/") or not norm.endswith(".json"):
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                None,
                "repository-relative path under logs/ci/ ending with .json",
                report_rel,
                None,
            )
        )
    target = _owner.inventory.safe_input(root_path, norm, allow_logs=True)
    logs_ci_root = (root_path / "logs" / "ci").resolve()
    cur = target.parent
    ancestors: list[Path] = []
    while True:
        ancestors.append(cur)
        if cur == root_path.resolve() or cur == cur.parent:
            break
        cur = cur.parent
    for anc in reversed(ancestors):
        if anc.exists():
            _owner.inventory.no_reparse(anc)
    try:
        target.resolve().relative_to(logs_ci_root)
    except ValueError as exc:
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                None,
                "path strictly contained within logs/ci/",
                report_rel,
                None,
            )
        ) from exc
    if target.exists():
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.PATH,
                None,
                "non-existing report path (exclusive creation)",
                norm,
                norm,
            )
        )
    return target, norm


def write_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Exclusively write JSON report under logs/ci/ and stamp report_path BEFORE writing."""
    target, norm = _owner.validate_report_path(root, report_rel)
    payload["report_path"] = norm
    target.parent.mkdir(parents=True, exist_ok=True)
    for anc in (target.parent, *target.parent.parents):
        if anc.exists():
            _owner.inventory.no_reparse(anc)
        if anc == Path(root).resolve():
            break
    encoded = (_owner.json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    try:
        with target.open("xb") as handle:
            handle.write(encoded)
    except FileExistsError as exc:
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.PATH,
                None,
                "non-existing report path (exclusive creation)",
                norm,
                norm,
            )
        ) from exc
    return norm
