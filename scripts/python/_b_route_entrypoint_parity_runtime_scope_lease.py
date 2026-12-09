"""Entrypoint parity runtime scope lease."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Iterator
import _b_route_entrypoint_parity_inherited_runtime_lease as _inherited_runtime_lease
import _b_route_entrypoint_parity_runtime_lease_receipt as _runtime_lease_receipt


def _enter_runtime_business_guard(_owner, root_path, scope_ids, mode):
    try:
        bg_cm = _owner.op_scope.business_guard(root_path, scope_ids, review_only=True)
        bg_cm.__enter__()
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        raise _owner.ch6_gate.Chapter6GateBlockedError(
            {
                "schema_version": _owner.RUNTIME_GATE_SCHEMA,
                "ok": False,
                "admitted": False,
                "legacy_a_passthrough": False,
                "route": "blocked",
                "mode": mode,
                "reason_code": d["reason_code"],
                "public_reason_code": d["reason_code"],
                "reason": f"scope_lease_acquire_failed:{d['reason_code']}",
                "blocked_by": "b_route_chapter6_gate",
                "return_stage": "5",
                "diagnostics": [d],
                **_owner.INVARIANT_FLAGS,
            }
        ) from err
    return bg_cm


def _recheck_runtime_lease_scopes(_owner, root_path, gated_ids, mode, consumer, scope_ids):
    recheck = _owner.enforce_runtime_task_gate(root_path, gated_ids, mode=mode, consumer=consumer)
    if not recheck.get("ok"):
        raise _owner.ch6_gate.Chapter6GateBlockedError(recheck)
    live_scopes = set(recheck.get("scope_ids") or ())
    if not live_scopes.issubset(set(scope_ids)):
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(gated_ids[0]),
            expected=scope_ids,
            actual={"scope_ids": sorted(live_scopes), "return_stage": "5"},
        )
        raise _owner.ch6_gate.Chapter6GateBlockedError(
            {
                "schema_version": _owner.RUNTIME_GATE_SCHEMA,
                "ok": False,
                "admitted": False,
                "legacy_a_passthrough": False,
                "route": "B",
                "mode": mode,
                "reason_code": _owner.codec.ReasonCode.INPUT_STALE.value,
                "public_reason_code": _owner.codec.ReasonCode.INPUT_STALE.value,
                "reason": "runtime_scope_ids_expanded_under_lease",
                "blocked_by": "b_route_chapter6_gate",
                "return_stage": "5",
                "diagnostics": [d],
                **_owner.INVARIANT_FLAGS,
            }
        )
    return recheck


def _hold_runtime_scope_lease(_owner, root_path, scope_ids, mode, gated_ids, consumer):
    bg_cm = _enter_runtime_business_guard(_owner, root_path, scope_ids, mode)
    receipt_file: Path | None = None
    prev_env_path = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_PATH)
    prev_env_secret = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_SECRET)
    exc_info: tuple[Any, Any, Any] = (None, None, None)
    try:
        recheck = _recheck_runtime_lease_scopes(_owner, root_path, gated_ids, mode, consumer, scope_ids)
        first_digest, per_task_digests = _runtime_lease_receipt._collect_runtime_lease_input_digests(_owner, root_path, recheck, gated_ids)
        lease_id = _owner.uuid.uuid4().hex[:16]
        secret = _owner.secrets.token_hex(32)
        receipt_rel = f"{_owner.ch6_gate.LEASE_DIR}/runtime-{lease_id}.json"
        receipt_file = root_path / receipt_rel
        receipt_payload = _runtime_lease_receipt._build_runtime_lease_payload(_owner,
            root_path, lease_id, secret, gated_ids, scope_ids, recheck, first_digest, per_task_digests,
        )
        _owner.ch6_gate._atomic_write_json(receipt_file, receipt_payload)
        _owner.os.environ[_owner.ch6_gate.ENV_LEASE_PATH] = receipt_rel
        _owner.os.environ[_owner.ch6_gate.ENV_LEASE_SECRET] = secret

        yield {
            "lease_acquired": True,
            "inherited_lease": False,
            "lease_receipt_path": receipt_rel,
            "scope_ids": scope_ids,
            "uses_global_writer_lock": False,
        }
    except BaseException:
        exc_info = _owner.sys.exc_info()
        raise
    finally:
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
        bg_cm.__exit__(*exc_info)


def acquire_runtime_scope_leases(
    _owner,
    root: Path | str,
    gate_res: dict[str, Any],
    *,
    consumer: str,
) -> Iterator[dict[str, Any]]:
    """Acquire business-scope leases for single- or multi-task runtime/MVG runs without self-deadlock."""
    if not isinstance(gate_res, dict) or gate_res.get("legacy_a_passthrough"):
        yield {
            "lease_acquired": False,
            "inherited_lease": False,
            "scope_ids": [],
            "uses_global_writer_lock": False,
        }
        return
    gated_ids = [_owner.ch6_gate.parse_strict_task_id(x) for x in (gate_res.get("gated_task_ids") or [])]
    scope_ids = sorted(set(str(s) for s in (gate_res.get("scope_ids") or []) if str(s).strip()))
    if not gated_ids or not scope_ids:
        yield {
            "lease_acquired": False,
            "inherited_lease": False,
            "scope_ids": [],
            "uses_global_writer_lock": False,
        }
        return

    root_path = _owner.task_resolver._validate_root(Path(root))
    mode = str(gate_res.get("mode") or "main")
    env_path = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_PATH)
    env_secret = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_SECRET)

    # Reentrant child / parent-lease verification path (prevents Windows msvcrt self-deadlock).
    if env_path is not None or env_secret is not None:
        yield from _inherited_runtime_lease._inherit_runtime_scope_lease(_owner, root_path, gated_ids, env_path, env_secret, mode, consumer)
        return
    yield from _hold_runtime_scope_lease(_owner, root_path, scope_ids, mode, gated_ids, consumer)
