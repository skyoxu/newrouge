"""Chapter6 gate execution context."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Iterator
import _b_route_chapter6_gate_execution_owned_context as _execution_owned_context


def _discover_top_level_execution_route(_owner, root_path, tid, validated_op, consumer, out_dir_path, started):
    pre_res, pre_iset = _owner._evaluate_gate_core(
        root_path,
        tid,
        operation=validated_op,
        expected_input_set_digest=None,
        expected_input_set_snapshot=None,
        consumer=consumer,
        lock_mode="none",
        check_legacy_a_obligations=True,
        started=started,
    )
    if not pre_res["ok"]:
        if out_dir_path is not None:
            _owner.record_chapter6_gate_event(
                root_path,
                task_id=tid,
                consumer=consumer,
                event_kind="blocked_gate",
                gate_result=pre_res,
                out_dir=out_dir_path,
            )
        raise _owner.Chapter6GateBlockedError(pre_res)
    return pre_res, pre_iset


def _admit_inherited_execution_scope(_owner, root_path, tid, validated_op, consumer, out_dir_path, started, env_path, env_secret):
    try:
        receipt = _owner._verify_inherited_lease_receipt(
            root_path,
            tid,
            str(env_path or ""),
            str(env_secret or ""),
        )
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = str(tid)
        blocked = _owner._blocked_result(
            task_id=tid,
            operation=validated_op,
            consumer=consumer,
            lock_mode="scope",
            route="blocked",
            reason_code=d["reason_code"],
            reason=f"invalid_parent_lease:{d['reason_code']}",
            return_stage=_owner._extract_return_stage_from_diag(d, default="5"),
            diagnostics=[d],
            started=started,
        )
        if out_dir_path is not None:
            _owner.record_chapter6_gate_event(
                root_path,
                task_id=tid,
                consumer=consumer,
                event_kind="blocked_gate",
                gate_result=blocked,
                out_dir=out_dir_path,
            )
        raise _owner.Chapter6GateBlockedError(blocked) from err
    return receipt


def _collect_inherited_execution_handle(_owner, root_path, tid, validated_op, consumer, out_dir_path, started, receipt):
    res, live_iset = _owner._evaluate_gate_core(
        root_path,
        tid,
        operation=validated_op,
        expected_input_set_digest=receipt["input_set_digest"],
        expected_input_set_snapshot=None,
        consumer=consumer,
        lock_mode="scope",
        check_legacy_a_obligations=True,
        started=started,
    )
    if not res["ok"]:
        if out_dir_path is not None:
            _owner.record_chapter6_gate_event(
                root_path,
                task_id=tid,
                consumer=consumer,
                event_kind="blocked_gate",
                gate_result=res,
                out_dir=out_dir_path,
            )
        raise _owner.Chapter6GateBlockedError(res)

    if not set(res.get("scope_ids") or ()).issubset(set(receipt["scope_ids"])):
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected=receipt["scope_ids"],
            actual={"scope_ids": res.get("scope_ids"), "return_stage": "5"},
            resume_ref=receipt["receipt_rel"],
        )
        blocked = _owner._blocked_result(
            task_id=tid,
            operation=validated_op,
            consumer=consumer,
            lock_mode="scope",
            route=str(res.get("route") or "B"),
            reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
            reason="child_scope_ids_exceed_parent_lease",
            return_stage="5",
            diagnostics=[d],
            started=started,
        )
        raise _owner.Chapter6GateBlockedError(blocked)

    handle = _owner.Chapter6ExecutionHandle(
        root=root_path,
        task_id=tid,
        operation=validated_op,
        consumer=consumer,
        gate_result=res,
        input_set_snapshot=live_iset,
        scope_ids=tuple(receipt["scope_ids"]),
        inherited_lease=True,
        lease_receipt_path=receipt["receipt_rel"],
        out_dir=out_dir_path,
        uses_global_writer_lock=False,
    )
    return handle


def guarded_chapter6_execution(
    _owner, root: Path | str, task_id: Any, *, operation: str | None, consumer: str,
    out_dir: Path | str | None,
) -> Iterator[Chapter6ExecutionHandle]:
    """Acquire business-scope lease (or verify parent lease) and enforce unified Chapter 6 gate."""
    started = _owner.time.monotonic()
    root_path = _owner.task_resolver._validate_root(Path(root))
    tid = _owner.parse_strict_task_id(task_id)
    validated_op = _owner.task_resolver._validate_operation(operation)
    out_dir_path = Path(out_dir).resolve() if out_dir is not None else None

    env_path = _owner.os.environ.get(_owner.ENV_LEASE_PATH)
    env_secret = _owner.os.environ.get(_owner.ENV_LEASE_SECRET)

    # Child reentrancy path when parent lease env vars are present.
    if env_path is not None or env_secret is not None:
        receipt = _admit_inherited_execution_scope(_owner,
            root_path, tid, validated_op, consumer, out_dir_path, started, env_path, env_secret,
        )
        handle = _collect_inherited_execution_handle(_owner,
            root_path, tid, validated_op, consumer, out_dir_path, started, receipt,
        )
        yield handle
        return

    # Top-level holder path: run read-only gate first to discover route and fail fast if blocked.
    pre_res, pre_iset = _discover_top_level_execution_route(_owner,
        root_path, tid, validated_op, consumer, out_dir_path, started,
    )

    # Clean explicit_not_enabled_a: do NOT create B-route lock files in pure A repo!
    if pre_res["route"] == "explicit_not_enabled_a":
        handle = _owner.Chapter6ExecutionHandle(
            root=root_path,
            task_id=tid,
            operation=validated_op,
            consumer=consumer,
            gate_result=pre_res,
            input_set_snapshot=pre_iset,
            scope_ids=tuple(pre_res.get("scope_ids") or ()),
            inherited_lease=False,
            lease_receipt_path=None,
            out_dir=out_dir_path,
            uses_global_writer_lock=False,
        )
        yield handle
        return

    # Route B or frozen A: acquire business-scope lease via Story 3.5 guarded_input_set (NEVER writer:planning).
    yield from _execution_owned_context._yield_owned_execution_scope(_owner, root_path, tid, validated_op, consumer, out_dir_path, started, pre_res)
