"""Entrypoint parity page run selection."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _resolve_optional_run_dir(
    _owner,
    root_path: Path,
    *,
    task_id: int,
    latest: str | None,
    run_id: str | None,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Safely resolve an optional run directory inside root_path without trusting escape or reparse paths."""
    if latest and str(latest).strip():
        norm = _owner._norm_rel(str(latest))
        try:
            target = _owner.inventory.safe_input(root_path, norm, allow_logs=True)
        except (_owner.codec.CodecError, ValueError, OSError) as exc:
            return None, _owner._diag(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                stage=_owner.codec.Stage.PATH,
                entity_id=str(task_id),
                expected="repository-contained latest.json path",
                actual=str(exc),
                resume_ref=norm,
            )
        doc = _owner._safe_read_json(target)
        if isinstance(doc, dict):
            raw_out = str(doc.get("latest_out_dir") or "").strip()
            if raw_out:
                out_norm = _owner._norm_rel(raw_out)
                try:
                    return _owner.inventory.safe_input(root_path, out_norm, allow_logs=True), None
                except (_owner.codec.CodecError, ValueError, OSError) as exc:
                    return None, _owner._diag(
                        _owner.codec.ReasonCode.UNSAFE_PATH,
                        stage=_owner.codec.Stage.PATH,
                        entity_id=str(task_id),
                        expected="repository-contained latest_out_dir",
                        actual=str(exc),
                        resume_ref=out_norm,
                    )
        return target.parent, None
    if run_id and str(run_id).strip():
        rid = str(run_id).strip()
        if not _owner.re.fullmatch(r"[A-Za-z0-9._-]{1,128}", rid):
            return None, _owner._diag(
                _owner.codec.ReasonCode.INVALID_ARGUMENT,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=str(task_id),
                expected="portable run_id token",
                actual=rid,
            )
        logs_ci = root_path / "logs" / "ci"
        if _owner.os.path.lexists(logs_ci):
            try:
                _owner.inventory.no_reparse(logs_ci)
                if logs_ci.is_dir():
                    matches = sorted(logs_ci.glob(f"*/sc-review-pipeline-task-{task_id}-{rid}"))
                    if matches:
                        cand = matches[-1]
                        for anc in (logs_ci, cand.parent, cand):
                            _owner.inventory.no_reparse(anc)
                        if not cand.is_dir():
                            raise ValueError("matched run_dir is not a directory")
                        resolved_cand = cand.resolve()
                        resolved_cand.relative_to(logs_ci.resolve())
                        return resolved_cand, None
            except (_owner.codec.CodecError, ValueError, OSError) as exc:
                return None, _owner._diag(
                    _owner.codec.ReasonCode.UNSAFE_PATH,
                    stage=_owner.codec.Stage.PATH,
                    entity_id=str(task_id),
                    expected="non-reparse run_dir strictly contained within logs/ci/",
                    actual=str(exc),
                    resume_ref="logs/ci",
                )
    return None, None
