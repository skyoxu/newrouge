"""Input set guarded input."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Callable
from typing import Iterator


def _verify_initial_guard_snapshot(_owner, initial, validated_tid):
    if not initial["ok"] or not initial["stable"] or not initial["valid_input_set"]:
        first_diag = initial["diagnostics"][0] if initial["diagnostics"] else None
        if first_diag is not None:
            raise _owner.codec.CodecError(
                _owner.codec.Diagnostic(
                    _owner.codec.ReasonCode(first_diag["reason_code"]),
                    _owner.codec.Stage(first_diag["stage"]) if first_diag.get("stage") else _owner.codec.Stage.BUNDLE,
                    first_diag.get("entity_id"),
                    first_diag.get("expected"),
                    first_diag.get("actual"),
                    first_diag.get("resume_ref"),
                )
            )
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(validated_tid),
            expected="valid InputSet prior to acquiring business scope guard",
            actual=initial.get("route"),
        )

    scope_ids = tuple(s for s in initial["scope_ids"] if s != _owner.op_scope.WRITER_SCOPE)
    if not scope_ids:
        scope_ids = _owner.op_scope.resource_scopes(task_ids=[validated_tid])
    return scope_ids


def _enter_input_scope_guard(_owner, root_path, scope_ids, validated_tid):
    try:
        guard_cm = _owner.op_scope.business_guard(
            root_path,
            scope_ids,
            operation_id=None,
            review_only=True,
        )
        guard_cm.__enter__()
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(validated_tid),
            expected="available business scope lease",
            actual=f"{type(error).__name__}: {error}",
            resume_ref=_owner.resolver.OP_STORE,
        )
    return guard_cm


def _validate_held_input_snapshot(
    _owner,
    before_enter_revalidate,
    root_path,
    validated_tid,
    validated_op,
    cand_str,
    scope_ids,
    initial,
):
    if before_enter_revalidate is not None:
        before_enter_revalidate()
    # 3. Revalidate internal snapshot consistency immediately upon entering the lease (baseline=None).
    entered = _owner.resolve_input_set(
        root_path,
        validated_tid,
        operation=validated_op,
        candidate_binding=cand_str,
        baseline=None,
        max_attempts=1,
    )
    entered["lock_mode"] = "scope"
    entered["uses_global_writer_lock"] = False
    if not entered["ok"] or not entered["stable"]:
        first_diag = entered["diagnostics"][0] if entered["diagnostics"] else None
        if first_diag is not None:
            raise _owner.codec.CodecError(
                _owner.codec.Diagnostic(
                    _owner.codec.ReasonCode(first_diag["reason_code"]),
                    _owner.codec.Stage(first_diag["stage"]) if first_diag.get("stage") else _owner.codec.Stage.BUNDLE,
                    first_diag.get("entity_id"),
                    first_diag.get("expected"),
                    first_diag.get("actual"),
                    first_diag.get("resume_ref"),
                )
            )
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(validated_tid),
            expected=initial["input_set_digest"],
            actual=entered.get("input_set_digest"),
        )
    if entered["input_set_digest"] != initial["input_set_digest"]:
        cmp_entry = _owner.compare_input_sets(initial, entered)
        first_diag = cmp_entry["diagnostics"][0] if cmp_entry["diagnostics"] else None
        if first_diag is not None:
            raise _owner.codec.CodecError(
                _owner.codec.Diagnostic(
                    _owner.codec.ReasonCode(first_diag["reason_code"]),
                    _owner.codec.Stage(first_diag["stage"]) if first_diag.get("stage") else _owner.codec.Stage.BUNDLE,
                    first_diag.get("entity_id"),
                    first_diag.get("expected"),
                    first_diag.get("actual"),
                    first_diag.get("resume_ref"),
                )
            )
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(validated_tid),
            expected=initial["input_set_digest"],
            actual=entered["input_set_digest"],
        )
    if tuple(entered["scope_ids"]) != scope_ids:
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(validated_tid),
            expected={"digest": initial["input_set_digest"], "scope_ids": list(scope_ids)},
            actual={"digest": entered["input_set_digest"], "scope_ids": entered["scope_ids"]},
        )
    return entered


def _release_input_scope_guard(_owner, guard_cm, exc_info, validated_tid):
    try:
        guard_cm.__exit__(*exc_info)
    except _owner.codec.CodecError:
        if exc_info[0] is None:
            raise
    except (OSError, ValueError) as error:
        if exc_info[0] is None:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(validated_tid),
                expected="clean business scope lease release",
                actual=f"{type(error).__name__}: {error}",
                resume_ref=_owner.resolver.OP_STORE,
            )


def guarded_input_set(
    _owner,
    root: Path | str,
    task_id: Any,
    *,
    operation: str | None,
    candidate_binding: str | Path | None,
    baseline: dict[str, Any] | str | Path | None,
    operation_id: str | None,
    max_attempts: int,
    before_enter_revalidate: Callable[[], None] | None,
) -> Iterator[GuardedInputSetHandle]:
    """Acquire ONLY business-scope leases (review_only=True, no global writer lock) and revalidate on entry."""
    root_path = _owner.resolver._validate_root(Path(root))
    validated_tid = _owner.codec.validate_task_id(task_id)
    validated_op = _owner.resolver._validate_operation(operation)
    attempts_limit = _owner._validate_max_attempts(max_attempts)
    if operation_id is not None:
        _owner.codec.validate_business_id(operation_id)
    cand_str = (
        _owner.preflight.path(str(candidate_binding).replace("\\", "/"))
        if candidate_binding is not None
        else None
    )

    # 1. Resolve read-only with baseline=None before locking to discover exact business scopes.
    initial = _owner.resolve_input_set(
        root_path,
        validated_tid,
        operation=validated_op,
        candidate_binding=cand_str,
        baseline=None,
        max_attempts=attempts_limit,
    )
    scope_ids = _verify_initial_guard_snapshot(_owner, initial, validated_tid)
    guard_cm = _enter_input_scope_guard(_owner, root_path, scope_ids, validated_tid)

    exc_info: tuple[Any, Any, Any] = (None, None, None)
    try:
        entered = _validate_held_input_snapshot(_owner,
            before_enter_revalidate, root_path, validated_tid, validated_op, cand_str, scope_ids, initial,
        )
        handle = _owner.GuardedInputSetHandle(
            root=root_path,
            task_id=validated_tid,
            operation=validated_op,
            candidate_binding=cand_str,
            snapshot=entered,
            scope_ids=scope_ids,
            baseline=baseline,
            lock_mode="scope",
            uses_global_writer_lock=False,
        )
        yield handle
    except BaseException:
        exc_info = _owner.sys.exc_info()
        raise
    finally:
        _release_input_scope_guard(_owner, guard_cm, exc_info, validated_tid)
