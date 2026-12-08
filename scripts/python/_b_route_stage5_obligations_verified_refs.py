"""Stage5 obligations verified refs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_owned_ref(
    _owner, root: Path, ref: dict[str, Any], *, snapshot: Stage5Snapshot,
    virtual_files: dict[str, bytes] | None, entity_id: str | None, return_stage: str,
) -> list[tuple[str, bytes, str]]:
    """Verify OwnedRef syntax, file containment, locator semantics, and exact raw_digest."""
    vfiles = virtual_files or {}
    _owner._require(
        type(ref) is dict and set(ref) == {"owner", "ref", "files"},
        "valid OwnedRef object",
        ref,
        _owner.codec.ReasonCode.INVALID_REFERENCE,
        entity_id=entity_id,
        return_stage=return_stage,
    )
    files = ref["files"]
    _owner._require(
        type(files) is list and bool(files),
        "nonempty OwnedRef.files",
        ref,
        _owner.codec.ReasonCode.INVALID_REFERENCE,
        entity_id=entity_id,
        return_stage=return_stage,
    )
    if ref["owner"] != "contract":
        ref_loc = ref["ref"].partition("#")[0]
        _owner._require(
            _owner._is_substantive_text(ref_loc),
            "non-empty non-N/A OwnedRef.ref locator",
            ref["ref"],
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=entity_id,
            return_stage=return_stage,
        )

    def _rb(rel_p: str) -> bytes:
        norm = _owner.codec.validate_reference_path(rel_p)
        if norm in vfiles:
            return vfiles[norm]
        raw = snapshot.read(norm)
        assert raw is not None
        return raw

    def _contracts() -> dict[str, bytes]:
        return _owner.records._Bytes(vfiles, root).contracts()

    try:
        _owner.record_owners.resolve_owned_ref(ref, read_bytes=_rb, contract_sources=_contracts)
    except _owner.codec.CodecError as err:
        _owner._fail(
            err.diagnostic.reason_code,
            err.diagnostic.expected,
            err.diagnostic.actual,
            entity_id=entity_id or err.diagnostic.entity_id,
            resume_ref=err.diagnostic.resume_ref or ref["ref"],
            stage=err.diagnostic.stage,
            return_stage=return_stage,
        )

    observed: list[tuple[str, bytes, str]] = []
    for row in files:
        rel = _owner.codec.validate_reference_path(row["path"])
        raw = _rb(rel)
        dg = _owner.codec.raw_digest(raw)
        _owner._require(
            dg == row["raw_digest"],
            row["raw_digest"],
            dg,
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=entity_id,
            resume_ref=rel,
            stage=_owner.codec.Stage.REFERENCE,
            return_stage=return_stage,
        )
        observed.append((rel, raw, dg))
    return observed
