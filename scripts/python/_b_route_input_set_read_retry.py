"""Input set read retry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Callable


def resolve_input_set(
    _owner,
    root: Path | str,
    task_id: Any,
    *,
    operation: str | None,
    candidate_binding: str | Path | None,
    candidate_overlay: dict[str, bytes] | None,
    baseline: dict[str, Any] | str | Path | None,
    max_attempts: int,
    before_reread: Callable[..., None] | None,
) -> dict[str, Any]:
    """Pure read-only zero-write InputSet resolver with bounded re-read against transient drift."""
    validated_tid: int | None = None
    validated_op: str | None = None
    norm_overlay: dict[str, bytes] | None = None
    try:
        root_path = _owner.resolver._validate_root(Path(root))
        validated_tid = _owner.codec.validate_task_id(task_id)
        validated_op = _owner.resolver._validate_operation(operation)
        attempts_limit = _owner._validate_max_attempts(max_attempts)
        cand_str: str | None = None
        if candidate_binding is not None:
            cand_raw_str = str(candidate_binding).replace("\\", "/")
            cand_str = _owner.preflight.path(cand_raw_str)
        if candidate_overlay is not None:
            norm_overlay = {
                _owner.preflight.path(str(k).replace("\\", "/")): v
                for k, v in candidate_overlay.items()
            }
    except _owner.codec.CodecError as error:
        res = _owner._base_result(validated_tid, validated_op, lock_mode="none")
        diag = error.diagnostic.to_dict()
        if diag.get("entity_id") is None and validated_tid is not None:
            diag["entity_id"] = str(validated_tid)
        res["diagnostics"].append(diag)
        return res

    last_result = _owner._base_result(validated_tid, validated_op, lock_mode="none")
    for attempt in range(1, attempts_limit + 1):
        hook: Callable[[], None] | None = None
        if before_reread is not None:
            def _run_hook(_a: int = attempt) -> None:
                try:
                    before_reread(_a)
                except TypeError:
                    before_reread()
            hook = _run_hook

        res, is_drift = _owner._resolve_once(
            root_path=root_path,
            task_id=validated_tid,
            operation=validated_op,
            candidate_binding=cand_str,
            baseline_arg=baseline,
            lock_mode="none",
            before_reread=hook,
            candidate_overlay=norm_overlay,
        )
        res["read_attempts"] = attempt
        last_result = res
        if not is_drift:
            break

    # Re-assert mandatory non-authorization invariants.
    for key, val in _owner.AUTHORIZATION_FLAGS.items():
        last_result[key] = val
    last_result["authorization"] = dict(_owner.AUTHORIZATION_FLAGS)
    return last_result


def _apply_baseline_to_result(
    _owner,
    root_path: Path,
    task_id: int,
    result: dict[str, Any],
    baseline_arg: dict[str, Any] | str | Path,
) -> dict[str, Any]:
    """Evaluate a user-supplied baseline against a verified InputSet result via compare_input_sets."""
    if type(baseline_arg) is dict:
        baseline_doc = _owner._validate_baseline_doc(
            baseline_arg, expected_task_id=task_id, resume_ref=None
        )
    else:
        obs = _owner.preflight.Observations(root_path)
        b_rel = _owner.preflight.path(str(baseline_arg))
        b_raw = obs.read(b_rel)
        baseline_doc = _owner._validate_baseline_doc(
            _owner.codec.strict_json_loads(b_raw),
            expected_task_id=task_id,
            resume_ref=b_rel,
        )
        drift = obs.finish()
        if drift:
            first = drift[0]
            raise _owner.codec.CodecError(
                _owner.codec.Diagnostic(
                    _owner.codec.ReasonCode(first["reason_code"]),
                    _owner.codec.Stage(first["stage"]) if first.get("stage") else _owner.codec.Stage.BUNDLE,
                    first.get("entity_id") or str(task_id),
                    first.get("expected"),
                    first.get("actual"),
                    first.get("resume_ref"),
                )
            )
    cmp_res = _owner.compare_input_sets(baseline_doc, result)
    result["freshness"] = {
        "compared": True,
        "fresh": cmp_res["fresh"],
        "status": cmp_res["status"],
        "baseline_digest": cmp_res["baseline_digest"],
        "current_digest": cmp_res["current_digest"],
        "return_stage": cmp_res["return_stage"],
        "invalidated_items": cmp_res["invalidated_items"],
    }
    result["return_stage"] = cmp_res["return_stage"]
    if cmp_res["fresh"]:
        result["ok"] = True
    else:
        result["ok"] = False
        result["diagnostics"].extend(cmp_res["diagnostics"])
    return result
