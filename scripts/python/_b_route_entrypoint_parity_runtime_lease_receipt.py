"""Entrypoint parity runtime lease receipt."""

from __future__ import annotations


def _collect_runtime_lease_input_digests(_owner, root_path, recheck, gated_ids):
    per_task_digests: dict[str, str] = {}
    first_digest: str | None = None
    for prow in recheck.get("per_task") or []:
        if isinstance(prow, dict) and prow.get("task_id") is not None and prow.get("input_set_digest"):
            dg = str(prow["input_set_digest"])
            per_task_digests[str(prow["task_id"])] = dg
            if first_digest is None:
                first_digest = dg
    if first_digest is None:
        iset0 = _owner.input_set.resolve_input_set(root_path, gated_ids[0])
        first_digest = str(iset0.get("input_set_digest") or ("sha256:" + ("0" * 64)))

    return first_digest, per_task_digests


def _build_runtime_lease_payload(
    _owner,
    root_path,
    lease_id,
    secret,
    gated_ids,
    scope_ids,
    recheck,
    first_digest,
    per_task_digests,
):
    receipt_payload = {
        "schema_version": _owner.ch6_gate.LEASE_RECEIPT_SCHEMA,
        "lease_id": lease_id,
        "owner_pid": _owner.os.getpid(),
        "owner_create_time": _owner.ch6_gate._get_process_create_time(_owner.os.getpid()),
        "root_resolved": str(root_path.resolve()),
        "task_id": gated_ids[0],
        "task_ids": gated_ids,
        "route": str(recheck.get("route") or "B"),
        "scope_ids": scope_ids,
        "input_set_digest": first_digest,
        "per_task_input_set_digests": per_task_digests,
        "secret_sha256": _owner.hashlib.sha256(secret.encode("utf-8")).hexdigest(),
        **_owner.INVARIANT_FLAGS,
    }
    return receipt_payload
