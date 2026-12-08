"""Chapter6 recovery recovery owned context."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _yield_owned_recovery_scope(
    _owner, root_path, tid, operation, consumer, out_dir_path, run_dir_path,
    enforce_durable_stop_loss, exclude_current, union_scopes, pre_res, started,
):
    guard_cm = _enter_owned_recovery_lease(_owner,
        root_path, tid, operation, consumer, union_scopes, pre_res, started,
    )
    receipt_file: Path | None = None
    prev_env_path = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_PATH)
    prev_env_secret = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_SECRET)
    exc_info: tuple[Any, Any, Any] = (None, None, None)
    try:
        entered_res, live_iset = _verify_recovery_under_owned_scope(_owner,
            root_path, tid, operation, consumer, run_dir_path, enforce_durable_stop_loss, exclude_current, started,
        )
        lease_id = _owner.uuid.uuid4().hex[:16]
        secret = _owner.secrets.token_hex(32)
        receipt_rel = f"{_owner.ch6_gate.LEASE_DIR}/task-{tid}-{lease_id}.json"
        lease_dir = root_path / _owner.ch6_gate.LEASE_DIR
        lease_dir.mkdir(parents=True, exist_ok=True)
        receipt_file = root_path / receipt_rel
        _publish_recovery_scope_receipt(_owner,
            root_path, tid, entered_res, union_scopes, lease_id, secret, receipt_file,
        )
        _owner.os.environ[_owner.ch6_gate.ENV_LEASE_PATH] = receipt_rel
        _owner.os.environ[_owner.ch6_gate.ENV_LEASE_SECRET] = secret

        frozen_path = (
            _owner.write_recovery_input_set(root_path, out_dir_path, entered_res, input_set_snapshot=live_iset)
            if out_dir_path is not None
            else None
        )
        yield _owner.Chapter6RecoveryHandle(
            root=root_path,
            task_id=tid,
            operation=operation,
            consumer=consumer,
            recovery_result=entered_res,
            input_set_snapshot=live_iset,
            scope_ids=union_scopes,
            inherited_lease=False,
            lease_receipt_path=receipt_rel,
            out_dir=out_dir_path,
            frozen_baseline_path=frozen_path,
            uses_global_writer_lock=False,
        )
    except BaseException:
        exc_info = _owner.sys.exc_info()
        raise
    finally:
        _restore_recovery_scope_receipt_environment(_owner, prev_env_path, prev_env_secret, receipt_file)
        guard_cm.__exit__(*exc_info)


def _restore_recovery_scope_receipt_environment(_owner, prev_env_path, prev_env_secret, receipt_file):
    if prev_env_path is None:
        _owner.os.environ.pop(_owner.ch6_gate.ENV_LEASE_PATH, None)
    else:
        _owner.os.environ[_owner.ch6_gate.ENV_LEASE_PATH] = prev_env_path
    if prev_env_secret is None:
        _owner.os.environ.pop(_owner.ch6_gate.ENV_LEASE_SECRET, None)
    else:
        _owner.os.environ[_owner.ch6_gate.ENV_LEASE_SECRET] = prev_env_secret
    if receipt_file is not None and receipt_file.exists():
        try:
            receipt_file.unlink()
        except OSError:
            pass


def _enter_owned_recovery_lease(_owner, root_path, tid, operation, consumer, union_scopes, pre_res, started):
    try:
        guard_cm = _owner.op_scope.business_guard(root_path, list(union_scopes), review_only=True)
        guard_cm.__enter__()
    except _owner.codec.CodecError as err:
        diag = err.diagnostic.to_dict()
        if diag.get("entity_id") is None:
            diag["entity_id"] = str(tid)
        blocked = _owner._blocked_recovery_result(
            task_id=tid,
            operation=operation,
            consumer=consumer,
            recommendation_only=False,
            route=str(pre_res.get("route") or "B"),
            reason_code=diag["reason_code"],
            reason=f"recovery_scope_lease_failed:{diag['reason_code']}",
            return_stage="5",
            resume_ref=diag.get("resume_ref"),
            diagnostics=[diag],
            started=started,
        )
        raise _owner.Chapter6RecoveryBlockedError(blocked) from err
    return guard_cm


def _verify_recovery_under_owned_scope(
    _owner, root_path, tid, operation, consumer, run_dir_path, enforce_durable_stop_loss,
    exclude_current, started,
):
    entered_res = _owner.evaluate_chapter6_recovery(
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
    if not entered_res.get("ok"):
        raise _owner.Chapter6RecoveryBlockedError(entered_res)
    live_iset = _owner.input_set.resolve_input_set(root_path, tid, operation=operation)
    if not live_iset.get("ok") or live_iset.get("input_set_digest") != entered_res.get("input_set_digest"):
        diag = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected=entered_res.get("input_set_digest"),
            actual={"input_set_digest": live_iset.get("input_set_digest"), "return_stage": "5"},
        )
        blocked = _owner._blocked_recovery_result(
            task_id=tid,
            operation=operation,
            consumer=consumer,
            recommendation_only=False,
            route=str(entered_res.get("route") or "B"),
            reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
            reason="input_set_drifted_under_lease",
            return_stage="5",
            resume_ref=None,
            diagnostics=[diag],
            started=started,
        )
        raise _owner.Chapter6RecoveryBlockedError(blocked)
    return entered_res, live_iset


def _publish_recovery_scope_receipt(_owner, root_path, tid, entered_res, union_scopes, lease_id, secret, receipt_file):
    receipt_payload = {
        "schema_version": _owner.ch6_gate.LEASE_RECEIPT_SCHEMA,
        "lease_id": lease_id,
        "owner_pid": _owner.os.getpid(),
        "owner_create_time": _owner.ch6_gate._get_process_create_time(_owner.os.getpid()),
        "root_resolved": str(root_path.resolve()),
        "task_id": tid,
        "route": entered_res["route"],
        "scope_ids": list(union_scopes),
        "input_set_digest": entered_res["input_set_digest"],
        "applicable_set_digest": entered_res.get("applicable_set_digest"),
        "secret_sha256": _owner.hashlib.sha256(secret.encode("utf-8")).hexdigest(),
        **_owner.INVARIANT_FLAGS,
    }
    _owner.ch6_gate._atomic_write_json(receipt_file, receipt_payload)
