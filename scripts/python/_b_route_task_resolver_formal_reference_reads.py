"""Task resolver formal reference reads."""

from __future__ import annotations

from typing import Any


def _plan_ref_sort_key(_owner, ref: dict[str, Any]) -> tuple[str, int, str, str]:
    return (ref["entity_id"], ref["revision"], ref["path"], ref["digest"])


def _owned_ref_sort_key(_owner, ref: dict[str, Any]) -> tuple[str, str, str]:
    return (ref["owner"], ref["ref"], _owner.codec.canonical_digest(ref["files"]))


def _def_owner_sort_key(_owner, row: dict[str, Any]) -> tuple[str, str, str, int, str]:
    pref = row["plan_ref"]
    return (row["kind"], row["definition_id"], pref["entity_id"], pref["revision"], pref["digest"])


def _disposition_sort_key(_owner, row: dict[str, Any]) -> tuple[str, int, str, str]:
    return (row["plan_id"], row["plan_revision"], row["requirement_id"], row["disposition"])


def _load_formal_json(_owner, observations: preflight.Observations, ref: dict[str, Any]) -> dict[str, Any]:
    raw = observations.read(ref["path"])
    doc = _owner.codec.strict_json_loads(raw)
    digest = _owner.codec.raw_digest(raw) if ref["verification_mode"] == "raw" else _owner.codec.canonical_digest(doc)
    if digest != ref["digest"]:
        _owner._fail(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=ref["entity_id"],
            expected=ref["digest"],
            actual=digest,
            resume_ref=ref["path"],
        )
    return doc


def _observe_non_log_owned_ref(_owner, ref: dict[str, Any], observations: preflight.Observations) -> None:
    """Resolve/read non-log external OwnedRef files via Observations while preserving clean-clone log seals."""
    files = ref.get("files") if type(ref) is dict else None
    if type(files) is not list or not files:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            stage=_owner.codec.Stage.REFERENCE,
            expected="nonempty OwnedRef files",
            actual=ref,
        )
    has_log = any(_owner.preflight.path(row["path"]).startswith("logs/") for row in files)
    if not has_log and ref.get("owner") != "contract":
        ref_loc = ref["ref"].partition("#")[0]
        if _owner.preflight.path(ref_loc).startswith("logs/"):
            has_log = True
    if not has_log:
        pre_sync = _owner.commit._READ_PRESYNC_BYTES.get()
        if pre_sync and any(_owner.preflight.path(row["path"]) in pre_sync for row in files):
            from _b_route_record_owners import resolve_owned_ref
            for row in files:
                rel = _owner.preflight.path(row["path"])
                if rel not in pre_sync:
                    observations.read(rel)
            def _read_with_presync(rel_p: str) -> bytes:
                norm = _owner.preflight.path(rel_p)
                if norm in pre_sync:
                    return pre_sync[norm]
                return observations.read(norm)
            def _contracts_with_presync() -> dict[str, bytes]:
                base = _owner.records._Bytes(pre_sync, observations.root)
                return base.contracts()
            resolve_owned_ref(ref, read_bytes=_read_with_presync, contract_sources=_contracts_with_presync)
            return
        _owner.preflight.owned(ref, observations)
        return
    pre_sync = _owner.commit._READ_PRESYNC_BYTES.get() or {}
    for row in files:
        rel = _owner.preflight.path(row["path"])
        if rel.startswith("logs/"):
            continue
        raw = pre_sync[rel] if rel in pre_sync else observations.read(rel)
        actual = _owner.codec.raw_digest(raw)
        if actual != row["raw_digest"]:
            _owner._fail(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                stage=_owner.codec.Stage.REFERENCE,
                expected={"path": rel, "raw_digest": row["raw_digest"]},
                actual={"path": rel, "raw_digest": actual},
                resume_ref=rel,
            )
