"""Chapter6 gate execution owned context."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _yield_owned_execution_scope(_owner, root_path, tid, validated_op, consumer, out_dir_path, started, pre_res):
    iset_cm, iset_handle = _enter_owned_execution_lease(_owner,
        root_path, tid, validated_op, consumer, out_dir_path, started, pre_res,
    )
    receipt_file: Path | None = None
    prev_env_path = _owner.os.environ.get(_owner.ENV_LEASE_PATH)
    prev_env_secret = _owner.os.environ.get(_owner.ENV_LEASE_SECRET)
    exc_info: tuple[Any, Any, Any] = (None, None, None)
    try:
        entered_res, entered_iset = _evaluate_active_execution_scope(_owner,
            root_path, tid, validated_op, consumer, out_dir_path, started, iset_handle,
        )
        lease_id = _owner.uuid.uuid4().hex[:16]
        secret = _owner.secrets.token_hex(32)
        receipt_rel = f"{_owner.LEASE_DIR}/task-{tid}-{lease_id}.json"
        lease_dir = root_path / _owner.LEASE_DIR
        lease_dir.mkdir(parents=True, exist_ok=True)
        receipt_file = root_path / receipt_rel
        _publish_active_lease_receipt(_owner,
            root_path, tid, iset_handle, entered_res, lease_id, secret, receipt_file,
        )
        _owner.os.environ[_owner.ENV_LEASE_PATH] = receipt_rel
        _owner.os.environ[_owner.ENV_LEASE_SECRET] = secret

        handle = _owner.Chapter6ExecutionHandle(
            root=root_path,
            task_id=tid,
            operation=validated_op,
            consumer=consumer,
            gate_result=entered_res,
            input_set_snapshot=entered_iset or iset_handle.snapshot,
            scope_ids=tuple(iset_handle.scope_ids),
            inherited_lease=False,
            lease_receipt_path=receipt_rel,
            out_dir=out_dir_path,
            uses_global_writer_lock=False,
        )
        yield handle
    except BaseException:
        exc_info = _owner.sys.exc_info()
        raise
    finally:
        _restore_execution_lease_environment(_owner, prev_env_path, prev_env_secret, receipt_file)
        iset_cm.__exit__(*exc_info)


def _enter_owned_execution_lease(_owner, root_path, tid, validated_op, consumer, out_dir_path, started, pre_res):
    try:
        iset_cm = _owner.input_set.guarded_input_set(root_path, tid, operation=validated_op)
        iset_handle = iset_cm.__enter__()
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = str(tid)
        blocked = _owner._blocked_result(
            task_id=tid,
            operation=validated_op,
            consumer=consumer,
            lock_mode="scope",
            route=pre_res["route"],
            reason_code=d["reason_code"],
            reason=f"scope_lease_acquire_failed:{d['reason_code']}",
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
    return iset_cm, iset_handle


def _evaluate_active_execution_scope(_owner, root_path, tid, validated_op, consumer, out_dir_path, started, iset_handle):
    entered_res, entered_iset = _owner._evaluate_gate_core(
        root_path,
        tid,
        operation=validated_op,
        expected_input_set_digest=iset_handle.input_set_digest,
        expected_input_set_snapshot=iset_handle.snapshot,
        consumer=consumer,
        lock_mode="scope",
        check_legacy_a_obligations=True,
        started=started,
    )
    if not entered_res["ok"]:
        if out_dir_path is not None:
            _owner.record_chapter6_gate_event(
                root_path,
                task_id=tid,
                consumer=consumer,
                event_kind="blocked_gate",
                gate_result=entered_res,
                out_dir=out_dir_path,
            )
        raise _owner.Chapter6GateBlockedError(entered_res)
    return entered_res, entered_iset


def _publish_active_lease_receipt(_owner, root_path, tid, iset_handle, entered_res, lease_id, secret, receipt_file):
    receipt_payload = {
        "schema_version": _owner.LEASE_RECEIPT_SCHEMA,
        "lease_id": lease_id,
        "owner_pid": _owner.os.getpid(),
        "owner_create_time": _owner._get_process_create_time(_owner.os.getpid()),
        "root_resolved": str(root_path.resolve()),
        "task_id": tid,
        "route": entered_res["route"],
        "scope_ids": list(iset_handle.scope_ids),
        "input_set_digest": iset_handle.input_set_digest,
        "applicable_set_digest": entered_res.get("applicable_set_digest"),
        "secret_sha256": _owner.hashlib.sha256(secret.encode("utf-8")).hexdigest(),
        **_owner.INVARIANT_FLAGS,
    }
    _owner._atomic_write_json(receipt_file, receipt_payload)


def _restore_execution_lease_environment(_owner, prev_env_path, prev_env_secret, receipt_file):
    if prev_env_path is None:
        _owner.os.environ.pop(_owner.ENV_LEASE_PATH, None)
    else:
        _owner.os.environ[_owner.ENV_LEASE_PATH] = prev_env_path
    if prev_env_secret is None:
        _owner.os.environ.pop(_owner.ENV_LEASE_SECRET, None)
    else:
        _owner.os.environ[_owner.ENV_LEASE_SECRET] = prev_env_secret
    if receipt_file is not None and receipt_file.exists():
        try:
            receipt_file.unlink()
        except OSError:
            pass
