"""Chapter6 gate gate entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _evaluate_with_parent_scope_receipt(
    _owner, root_path, validated_tid, validated_op, expected_input_set_digest,
    expected_input_set_snapshot, consumer, check_legacy_a_obligations, started,
    enforce_eligibility, env_path, env_secret,
):
    try:
        receipt = _owner._verify_inherited_lease_receipt(
            root_path,
            validated_tid,
            str(env_path or ""),
            str(env_secret or ""),
        )
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = str(validated_tid)
        return _owner._blocked_result(
            task_id=validated_tid,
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
    res, _iset = _owner._evaluate_gate_core(
        root_path,
        validated_tid,
        operation=validated_op,
        expected_input_set_digest=expected_input_set_digest or receipt["input_set_digest"],
        expected_input_set_snapshot=expected_input_set_snapshot,
        consumer=consumer,
        lock_mode="scope",
        check_legacy_a_obligations=check_legacy_a_obligations,
        started=started,
        enforce_eligibility=enforce_eligibility,
    )
    if res["ok"] and not set(res.get("scope_ids") or ()).issubset(set(receipt["scope_ids"])):
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(validated_tid),
            expected=receipt["scope_ids"],
            actual={"scope_ids": res.get("scope_ids"), "return_stage": "5"},
            resume_ref=receipt["receipt_rel"],
        )
        return _owner._blocked_result(
            task_id=validated_tid,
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
    res["lock_mode"] = "scope"
    res["uses_global_writer_lock"] = False
    return res


def _evaluate_with_owned_scope_lease(
    _owner, root_path, validated_tid, validated_op, expected_input_set_digest,
    expected_input_set_snapshot, consumer, check_legacy_a_obligations, started,
    enforce_eligibility,
):
    pre_res, _pre_iset = _owner._evaluate_gate_core(
        root_path,
        validated_tid,
        operation=validated_op,
        expected_input_set_digest=expected_input_set_digest,
        expected_input_set_snapshot=expected_input_set_snapshot,
        consumer=consumer,
        lock_mode="none",
        check_legacy_a_obligations=check_legacy_a_obligations,
        started=started,
        enforce_eligibility=enforce_eligibility,
    )
    if not pre_res["ok"] or pre_res["route"] == "explicit_not_enabled_a":
        pre_res["lock_mode"] = "scope"
        pre_res["uses_global_writer_lock"] = False
        return pre_res

    try:
        with _owner.input_set.guarded_input_set(root_path, validated_tid, operation=validated_op) as iset_handle:
            res, _iset = _owner._evaluate_gate_core(
                root_path,
                validated_tid,
                operation=validated_op,
                expected_input_set_digest=expected_input_set_digest or iset_handle.input_set_digest,
                expected_input_set_snapshot=expected_input_set_snapshot or iset_handle.snapshot,
                consumer=consumer,
                lock_mode="scope",
                check_legacy_a_obligations=check_legacy_a_obligations,
                started=started,
                enforce_eligibility=enforce_eligibility,
                _preverified_iset=iset_handle.snapshot,
            )
            res["lock_mode"] = "scope"
            res["uses_global_writer_lock"] = False
            return res
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = str(validated_tid)
        return _owner._blocked_result(
            task_id=validated_tid,
            operation=validated_op,
            consumer=consumer,
            lock_mode="scope",
            route="blocked",
            reason_code=d["reason_code"],
            reason=f"scope_lease_blocked:{d['reason_code']}",
            return_stage=_owner._extract_return_stage_from_diag(d, default="5"),
            diagnostics=[d],
            started=started,
        )


def evaluate_chapter6_gate(
    _owner, root: Path | str, task_id: Any, *, operation: str | None,
    expected_input_set_digest: str | None, expected_input_set_snapshot: dict[str, Any] | None,
    consumer: str, lock_mode: str, check_legacy_a_obligations: bool, enforce_eligibility: bool,
) -> dict[str, Any]:
    """Evaluate the unified Chapter 6 execution gate for one master Task ID."""
    started = _owner.time.monotonic()
    validated_tid: int | None = None
    validated_op: str | None = None
    validated_lock = "none"
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
        validated_tid = _owner.parse_strict_task_id(task_id)
        validated_op = _owner.task_resolver._validate_operation(operation)
        validated_lock = _owner.input_set._validate_lock_mode(lock_mode)
        if expected_input_set_digest is not None:
            if type(expected_input_set_digest) is not str or _owner._DIGEST_RE.fullmatch(expected_input_set_digest) is None:
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_DIGEST,
                    stage=_owner.codec.Stage.CONTENT,
                    entity_id=str(validated_tid),
                    expected="sha256:<64 lowercase hex digits>",
                    actual=expected_input_set_digest,
                )
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None and validated_tid is not None:
            d["entity_id"] = str(validated_tid)
        return _owner._blocked_result(
            task_id=validated_tid,
            operation=validated_op,
            consumer=consumer,
            lock_mode=validated_lock,
            route="blocked",
            reason_code=d["reason_code"],
            reason=f"invalid_arguments:{d['reason_code']}",
            return_stage=_owner._extract_return_stage_from_diag(d, default="5"),
            diagnostics=[d],
            started=started,
        )

    if validated_lock == "scope":
        env_path = _owner.os.environ.get(_owner.ENV_LEASE_PATH)
        env_secret = _owner.os.environ.get(_owner.ENV_LEASE_SECRET)
        if env_path is not None or env_secret is not None:
            return _evaluate_with_parent_scope_receipt(_owner,
                root_path, validated_tid, validated_op, expected_input_set_digest,
                expected_input_set_snapshot, consumer, check_legacy_a_obligations, started,
                enforce_eligibility, env_path, env_secret,
            )
        return _evaluate_with_owned_scope_lease(_owner,
            root_path, validated_tid, validated_op, expected_input_set_digest,
            expected_input_set_snapshot, consumer, check_legacy_a_obligations, started, enforce_eligibility,
        )

    res, _iset = _owner._evaluate_gate_core(
        root_path,
        validated_tid,
        operation=validated_op,
        expected_input_set_digest=expected_input_set_digest,
        expected_input_set_snapshot=expected_input_set_snapshot,
        consumer=consumer,
        lock_mode="none",
        check_legacy_a_obligations=check_legacy_a_obligations,
        started=started,
        enforce_eligibility=enforce_eligibility,
    )
    return res
