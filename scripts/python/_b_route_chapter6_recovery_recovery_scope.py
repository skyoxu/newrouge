"""Chapter6 recovery recovery scope."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Iterator
import _b_route_chapter6_recovery_recovery_owned_context as _recovery_owned_context


def _verify_recovery_parent_scope_receipt(
    _owner, root_path, tid, operation, consumer, union_scopes, pre_res, started, env_path,
    env_secret,
):
    try:
        receipt = _owner.ch6_gate._verify_inherited_lease_receipt(
            root_path,
            tid,
            str(env_path or ""),
            str(env_secret or ""),
        )
    except _owner.codec.CodecError as err:
        diag = err.diagnostic.to_dict()
        if diag.get("entity_id") is None:
            diag["entity_id"] = str(tid)
        blocked = _owner._blocked_recovery_result(
            task_id=tid,
            operation=operation,
            consumer=consumer,
            recommendation_only=False,
            route="blocked",
            reason_code=diag["reason_code"],
            reason=f"invalid_parent_lease:{diag['reason_code']}",
            return_stage="5",
            resume_ref=diag.get("resume_ref"),
            diagnostics=[diag],
            started=started,
        )
        raise _owner.Chapter6RecoveryBlockedError(blocked) from err
    if not set(union_scopes).issubset(set(receipt["scope_ids"])):
        diag = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected=receipt["scope_ids"],
            actual={"union_scopes": list(union_scopes), "return_stage": "5"},
            resume_ref=receipt["receipt_rel"],
        )
        blocked = _owner._blocked_recovery_result(
            task_id=tid,
            operation=operation,
            consumer=consumer,
            recommendation_only=False,
            route=str(pre_res.get("route") or "B"),
            reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
            reason="recovery_scope_exceeds_parent_lease",
            return_stage="5",
            resume_ref=receipt["receipt_rel"],
            diagnostics=[diag],
            started=started,
        )
        raise _owner.Chapter6RecoveryBlockedError(blocked)
    return receipt


def _build_inherited_recovery_handle(_owner, root_path, tid, operation, consumer, out_dir_path, pre_res, receipt):
    live_iset = _owner.input_set.resolve_input_set(root_path, tid, operation=operation)
    frozen_path = (
        _owner.write_recovery_input_set(root_path, out_dir_path, pre_res, input_set_snapshot=live_iset)
        if out_dir_path is not None
        else None
    )
    return _owner.Chapter6RecoveryHandle(
        root=root_path,
        task_id=tid,
        operation=operation,
        consumer=consumer,
        recovery_result=pre_res,
        input_set_snapshot=live_iset,
        scope_ids=tuple(receipt["scope_ids"]),
        inherited_lease=True,
        lease_receipt_path=receipt["receipt_rel"],
        out_dir=out_dir_path,
        frozen_baseline_path=frozen_path,
        uses_global_writer_lock=False,
    )


def _build_legacy_recovery_handle(_owner, root_path, tid, operation, consumer, out_dir_path, pre_res):
    return _owner.Chapter6RecoveryHandle(
        root=root_path,
        task_id=tid,
        operation=operation,
        consumer=consumer,
        recovery_result=pre_res,
        input_set_snapshot=None,
        scope_ids=tuple(pre_res.get("scope_ids") or ()),
        inherited_lease=False,
        lease_receipt_path=None,
        out_dir=out_dir_path,
        frozen_baseline_path=None,
        uses_global_writer_lock=False,
    )


def guarded_chapter6_recovery(
    _owner, root: Path | str, task_id: Any, *, run_dir: Path | str | None,
    out_dir: Path | str | None, operation: str, consumer: str, enforce_durable_stop_loss: bool,
) -> Iterator[Chapter6RecoveryHandle]:
    """Acquire business-scope locks in public lock order (short metadata -> sorted union scopes) and freeze recovery InputSet."""
    started = _owner.time.monotonic()
    root_path = _owner.task_resolver._validate_root(Path(root))
    tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    run_dir_path = (
        (Path(run_dir).resolve() if Path(run_dir).is_absolute() else (root_path / run_dir).resolve())
        if run_dir is not None and str(run_dir).strip()
        else None
    )
    out_dir_path = (
        (Path(out_dir).resolve() if Path(out_dir).is_absolute() else (root_path / out_dir).resolve())
        if out_dir is not None and str(out_dir).strip()
        else None
    )

    exclude_current = out_dir_path if (out_dir_path is not None and out_dir_path != run_dir_path) else None
    pre_res = _owner.evaluate_chapter6_recovery(
        root_path,
        tid,
        run_dir=run_dir_path,
        operation=operation,
        recommendation_only=False,
        consumer=consumer,
        lock_mode="none",
        enforce_durable_stop_loss=enforce_durable_stop_loss,
        current_run_dir=exclude_current,
    )
    if not pre_res.get("ok"):
        raise _owner.Chapter6RecoveryBlockedError(pre_res)

    if pre_res.get("legacy_a_passthrough"):
        yield _build_legacy_recovery_handle(_owner, root_path, tid, operation, consumer, out_dir_path, pre_res)
        return

    prior_baseline = _owner.load_run_recovery_baseline(root_path, run_dir_path)
    union_scopes_set = {str(s) for s in list(pre_res.get("scope_ids") or []) if isinstance(s, str) and s}
    if isinstance(prior_baseline, dict):
        union_scopes_set.update(str(s) for s in list(prior_baseline.get("scope_ids") or []) if isinstance(s, str) and s)
    union_scopes_set.discard(_owner.op_scope.WRITER_SCOPE)
    union_scopes = tuple(sorted(union_scopes_set))

    env_path = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_PATH)
    env_secret = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_SECRET)
    if env_path is not None or env_secret is not None:
        receipt = _verify_recovery_parent_scope_receipt(_owner,
            root_path, tid, operation, consumer, union_scopes, pre_res, started, env_path, env_secret,
        )
        yield _build_inherited_recovery_handle(_owner, root_path, tid, operation, consumer, out_dir_path, pre_res, receipt)
        return

    # Acquire business-scope locks in strict public lock order (short metadata -> sorted union scopes; NEVER writer:planning).
    yield from _recovery_owned_context._yield_owned_recovery_scope(_owner,
        root_path, tid, operation, consumer, out_dir_path, run_dir_path, enforce_durable_stop_loss,
        exclude_current, union_scopes, pre_res, started,
    )
