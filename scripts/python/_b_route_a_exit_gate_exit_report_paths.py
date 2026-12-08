"""Exit report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _is_gate_reserved_report_path(_owner, cleaned: str) -> bool:
    folded = cleaned.replace("\\", "/").casefold()
    if _owner.alignment._is_alignment_reserved_report_path(folded):
        return True
    for prefix in _owner.GATE_RESERVED_REPORT_PREFIXES:
        p_folded = prefix.casefold()
        if folded == p_folded or folded.startswith(p_folded + "/"):
            return True
    if folded.startswith("logs/ci/b-route-source") or "/b-route-source" in folded:
        return True
    parts = folded.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci":
        sub = parts[3]
        if sub == "b-route-protection" or sub.startswith("b-route-source"):
            return True
    return False


def validate_gate_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    target, cleaned, root_path = _owner.observability.validate_reserved_log_write_path(
        root, report_rel, suffix=".json", field="report",
    )
    if _owner._is_gate_reserved_report_path(cleaned):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            "report",
            "path outside reserved operational and producer log directories",
            cleaned,
            cleaned,
        ))
    if _owner.os.path.lexists(target):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        ))
    return target, cleaned, root_path


def write_gate_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    target, cleaned, root_path = _owner.validate_gate_report_path(root, report_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _owner.observability._check_ancestors_no_reparse(root_path, target)
        _owner.inventory.no_reparse(target)
    except ValueError as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            "report",
            "report parent and target without symlink or reparse point",
            str(exc)[:200],
            cleaned,
        )) from exc
    payload["report_path"] = cleaned
    data = (_owner.json.dumps(payload, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    try:
        with open(target, "xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        )) from exc
    except OSError as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.TARGET,
            "report",
            "writable non-reserved report path",
            str(exc)[:200],
            cleaned,
        )) from exc
    return target
