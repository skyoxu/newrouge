"""Chapter6 gate lease receipt."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_lease_receipt_path(_owner, root_path, raw_path, entity_id):
    rel_norm = raw_path.replace("\\", "/").strip()
    try:
        if Path(rel_norm).is_absolute():
            candidate = Path(rel_norm)
            for ancestor in reversed((candidate, *candidate.parents)):
                _owner.inventory.no_reparse(ancestor)
            resolved = candidate.resolve()
            rel_norm = resolved.relative_to(root_path.resolve()).as_posix()
        rel_clean = _owner.preflight.path(rel_norm)
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected=f"contained lease receipt under {_owner.LEASE_DIR}/",
            actual={"path": raw_path, "error": type(exc).__name__, "return_stage": "5"},
        )
    if not rel_clean.startswith(_owner.LEASE_DIR + "/") or rel_clean.count("/") != _owner.LEASE_DIR.count("/") + 1:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected=f"direct receipt file under {_owner.LEASE_DIR}/",
            actual={"path": rel_clean, "return_stage": "5"},
            resume_ref=rel_clean,
        )
    try:
        receipt_file = _owner.inventory.safe_input(root_path.resolve(), rel_clean, allow_logs=True)
    except (ValueError, OSError) as exc:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected="non-reparse contained lease receipt",
            actual={"path": rel_clean, "error": type(exc).__name__, "return_stage": "5"},
            resume_ref=rel_clean,
        )
    if not receipt_file.is_file():
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="existing parent lease receipt",
            actual={"path": rel_clean, "exists": False, "return_stage": "5"},
            resume_ref=rel_clean,
        )
    return rel_clean, receipt_file


def _load_parent_lease_document(_owner, receipt_file, rel_clean, entity_id):
    try:
        _owner.inventory.no_reparse(receipt_file)
        info = receipt_file.lstat()
        if not _owner.stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            _owner._fail(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                stage=_owner.codec.Stage.PATH,
                entity_id=entity_id,
                expected="regular non-hardlinked lease receipt file",
                actual={"path": rel_clean, "return_stage": "5"},
                resume_ref=rel_clean,
            )
        receipt = _owner.codec.strict_json_loads(receipt_file.read_bytes())
    except _owner.codec.CodecError:
        raise
    except OSError as exc:
        _owner._fail(
            _owner.codec.ReasonCode.READ_ERROR,
            stage=_owner.codec.Stage.DECODE,
            entity_id=entity_id,
            expected="readable parent lease receipt JSON",
            actual={"error": str(exc), "return_stage": "5"},
            resume_ref=rel_clean,
        )

    if type(receipt) is not dict or receipt.get("schema_version") != _owner.LEASE_RECEIPT_SCHEMA:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected=_owner.LEASE_RECEIPT_SCHEMA,
            actual={"schema_version": receipt.get("schema_version") if type(receipt) is dict else type(receipt).__name__, "return_stage": "5"},
            resume_ref=rel_clean,
        )
    return receipt


def _verify_parent_lease_scope_identity(_owner, receipt, raw_secret, root_path, tid, entity_id, rel_clean):
    expected_secret_hash = receipt.get("secret_sha256")
    actual_secret_hash = _owner.hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()
    if type(expected_secret_hash) is not str or not _owner.hmac.compare_digest(expected_secret_hash, actual_secret_hash):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="matching parent lease secret SHA-256",
            actual={"spoofed_secret": True, "return_stage": "5"},
            resume_ref=rel_clean,
        )

    receipt_tids = receipt.get("task_ids")
    tid_matched = (receipt.get("task_id") == tid) or (
        isinstance(receipt_tids, list)
        and all(type(x) is int and not isinstance(x, bool) for x in receipt_tids)
        and tid in receipt_tids
    )
    if not tid_matched:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"task_id": tid},
            actual={"task_id": receipt.get("task_id"), "task_ids": receipt_tids, "return_stage": "5"},
            resume_ref=rel_clean,
        )

    try:
        receipt_root = Path(str(receipt.get("root_resolved") or "")).resolve()
    except OSError:
        receipt_root = None
    if receipt_root != root_path.resolve():
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected=str(root_path.resolve()),
            actual={"root_resolved": receipt.get("root_resolved"), "return_stage": "5"},
            resume_ref=rel_clean,
        )


def _verify_parent_lease_owner_and_digest(_owner, receipt, root_path, tid, entity_id, rel_clean):
    owner_pid = receipt.get("owner_pid")
    if type(owner_pid) is not int or not _owner._is_pid_alive(owner_pid):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="live parent owner_pid",
            actual={"owner_pid": owner_pid, "alive": False, "return_stage": "5"},
            resume_ref=rel_clean,
        )
    expected_create_time = receipt.get("owner_create_time")
    if expected_create_time is not None:
        actual_create_time = _owner._get_process_create_time(owner_pid)
        if type(expected_create_time) is not int or actual_create_time != expected_create_time:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="matching parent owner_create_time",
                actual={"owner_pid": owner_pid, "owner_create_time_match": False, "return_stage": "5"},
                resume_ref=rel_clean,
            )

    scope_ids = receipt.get("scope_ids")
    if type(scope_ids) is not list or not scope_ids or any(type(s) is not str or s == _owner.op_scope.WRITER_SCOPE for s in scope_ids):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="nonempty business scope_ids without writer:planning",
            actual={"scope_ids": scope_ids, "return_stage": "5"},
            resume_ref=rel_clean,
        )

    # Probe OS byte lock non-blocking on EVERY claimed scope_id!
    for sid in scope_ids:
        if not _owner._probe_scope_lock_is_held(root_path, sid):
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected=f"active OS byte lock held for scope {sid}",
                actual={"scope_id": sid, "os_lock_held": False, "return_stage": "5"},
                resume_ref=rel_clean,
            )

    per_task_digests = receipt.get("per_task_input_set_digests")
    digest = (
        per_task_digests.get(str(tid))
        if isinstance(per_task_digests, dict) and str(tid) in per_task_digests
        else receipt.get("input_set_digest")
    )
    if type(digest) is not str or _owner._DIGEST_RE.fullmatch(digest) is None:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_DIGEST,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected="sha256:<64 hex> input_set_digest in lease receipt",
            actual=digest,
            resume_ref=rel_clean,
        )

    return {**receipt, "input_set_digest": digest, "receipt_rel": rel_clean}


def _verify_inherited_lease_receipt(
    _owner, root_path: Path, tid: int, raw_path: str, raw_secret: str,
) -> dict[str, Any]:
    """Verify parent lease receipt via path containment, SHA-256 secret, live PID, and OS lock probe."""
    entity_id = str(tid)
    if not raw_path or not raw_secret:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="complete parent lease path and secret pair",
            actual={"has_path": bool(raw_path), "has_secret": bool(raw_secret), "return_stage": "5"},
        )
    rel_clean, receipt_file = _inspect_lease_receipt_path(_owner, root_path, raw_path, entity_id)
    receipt = _load_parent_lease_document(_owner, receipt_file, rel_clean, entity_id)
    _verify_parent_lease_scope_identity(_owner, receipt, raw_secret, root_path, tid, entity_id, rel_clean)
    return _verify_parent_lease_owner_and_digest(_owner, receipt, root_path, tid, entity_id, rel_clean)
