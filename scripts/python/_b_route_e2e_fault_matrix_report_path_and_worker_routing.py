"""Report path and worker routing."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _is_e2e_extra_reserved_path(_owner, cleaned: str) -> bool:
    if any(cleaned == prefix or cleaned.startswith(prefix + "/") for prefix in _owner.E2E_EXTRA_RESERVED_REPORT_PREFIXES):
        return True
    parts = cleaned.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci" and _owner._E2E_DATE_DIR_RE.fullmatch(parts[2]):
        if parts[3] in _owner._E2E_DATED_RESERVED_NAMES:
            return True
    return False


def validate_e2e_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Pre-validate --report path: non-reserved logs/**/*.json, no reparse, no overwrite."""
    target, cleaned, root_path = _owner.alignment.validate_alignment_report_path(root, report_rel)
    if _owner._is_e2e_extra_reserved_path(cleaned):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            "report",
            "path outside reserved operational and producer log directories",
            cleaned,
            cleaned,
        ))
    return target, cleaned, root_path


def write_e2e_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically create a new JSON report under non-reserved logs/**/*.json without overwrite."""
    _owner.validate_e2e_report_path(root, report_rel)
    return _owner.alignment.write_alignment_report(root, report_rel, payload)


def _dispatch_parallel_worker(_owner, mode: str, extra: list[str]) -> dict[str, Any]:
    if mode == "ac1_stage":
        st_name, ws_str, op_id, req_rel = extra[0], extra[1], extra[2], extra[3]
        return _owner._ac1_run_post_reserve_stage(st_name, _owner.Path(ws_str).resolve(), op_id, req_rel)
    if mode == "ac1_full":
        return _owner._run_ac1_windows_fault_injection_matrix(_owner.Path(extra[0]).resolve())
    if mode == "ac2_full":
        return _owner._run_ac2_shared_task_and_scope_drift_matrix(_owner.Path(extra[0]).resolve())
    if mode == "ac2_drift":
        return _owner._ac2_run_drift_parity_worker(_owner.Path(extra[0]).resolve())
    if mode == "ac2_intowner":
        return _owner._verify_integration_owner_and_nonflow_verdicts(_owner.Path(extra[0]).resolve(), _owner.Path(extra[1]).resolve())
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(
        _owner.codec.ReasonCode.INVALID_ARGUMENT,
        _owner.codec.Stage.TARGET,
        "worker_mode",
        "ac1_stage|ac1_full|ac2_full|ac2_drift|ac2_intowner",
        mode,
        None,
    ))
