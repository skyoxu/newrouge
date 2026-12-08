"""Input set owned ref observation."""

from __future__ import annotations

from typing import Any


def _observe_owned_contract_files(
    _owner,
    ref,
    declared_rows,
    entity_id,
    owner,
    ref_str,
    _verify_effective_owned,
    _read_effective,
    _put_item,
):
    _verify_effective_owned(ref)
    observed_files: list[tuple[str, bytes | None, str]] = []
    for rel, expected_dg in declared_rows:
        raw = _read_effective(rel)
        assert raw is not None
        actual_dg = _owner.codec.raw_digest(raw)
        if actual_dg != expected_dg:
            _owner._fail(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=entity_id,
                expected=expected_dg,
                actual=actual_dg,
                resume_ref=rel,
            )
        observed_files.append((rel, raw, actual_dg))
        _put_item(rel, actual_dg, sealed_log=False, details={"owner": owner, "ref": ref_str})
    return observed_files


def _observe_owned_artifact_files(
    _owner,
    ref,
    declared_rows,
    allow_sealed_logs,
    entity_id,
    owner,
    ref_str,
    _verify_effective_owned,
    _read_effective,
    _put_item,
    sealed_digests,
    sealed_log_paths,
):
    raw_by_rel: dict[str, bytes | None] = {}
    for rel, _expected_dg in declared_rows:
        can_seal = allow_sealed_logs and rel.startswith("logs/")
        raw_by_rel[rel] = _read_effective(rel, optional=can_seal)

    all_present = all(raw is not None for raw in raw_by_rel.values())
    if all_present:
        # Full resolve_owned_ref verification (including JSON Pointer / line-range / native record)
        # whenever all declared files exist on disk, even for logs/ references.
        _verify_effective_owned(ref)

    observed_files = []
    for rel, expected_dg in declared_rows:
        raw = raw_by_rel[rel]
        if raw is not None:
            actual_dg = _owner.codec.raw_digest(raw)
            if actual_dg != expected_dg:
                _owner._fail(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected=expected_dg,
                    actual=actual_dg,
                    resume_ref=rel,
                )
            observed_files.append((rel, raw, actual_dg))
            _put_item(rel, actual_dg, sealed_log=False, details={"owner": owner, "ref": ref_str})
        else:
            if expected_dg not in sealed_digests.get(rel, set()):
                _owner._fail(
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected="receipt-sealed historical log digest for absent clean-clone log",
                    actual={"path": rel, "raw_digest": expected_dg},
                    resume_ref=rel,
                )
            sealed_log_paths.add(rel)
            observed_files.append((rel, None, expected_dg))
            _put_item(
                rel,
                expected_dg,
                sealed_log=True,
                details={"owner": owner, "ref": ref_str, "clean_clone_sealed": True},
            )
    return observed_files


def _observe_owned_ref_items(
    _owner,
    ref: dict[str, Any],
    *,
    observations: preflight.Observations,
    sealed_digests: dict[str, set[str]],
    allow_sealed_logs: bool,
    category: str,
    return_stage: str,
    committed: bool,
    items: dict[tuple[str, str], dict[str, Any]],
    sealed_log_paths: set[str],
    entity_id: str,
    candidate_overlay: dict[str, bytes] | None,
) -> list[tuple[str, bytes | None, str]]:
    """Verify an OwnedRef (live non-log bytes + receipt-sealed clean-clone logs) and emit InputSet items."""
    owner, ref_str, declared_rows = _owner._validate_owned_ref_syntax(ref, entity_id=entity_id)
    pre_sync = _owner.commit._READ_PRESYNC_BYTES.get() if committed else None
    active_overlay: dict[str, bytes] | None = (
        candidate_overlay if (not committed and candidate_overlay) else (pre_sync if pre_sync else None)
    )

    def _read_effective(rel_p: str, *, optional: bool = False) -> bytes | None:
        norm = _owner.preflight.path(rel_p)
        if active_overlay and norm in active_overlay:
            return active_overlay[norm]
        return observations.read(norm, optional=optional)

    def _verify_effective_owned(target_ref: dict[str, Any]) -> None:
        if active_overlay and any(_owner.preflight.path(f["path"]) in active_overlay for f in target_ref["files"]):
            def _rb(rel_p: str) -> bytes:
                norm = _owner.preflight.path(rel_p)
                if norm in active_overlay:
                    return active_overlay[norm]
                return observations.read(norm)

            def _contracts() -> dict[str, bytes]:
                return _owner.records._Bytes(active_overlay, observations.root).contracts()

            _owner.record_owners.resolve_owned_ref(target_ref, read_bytes=_rb, contract_sources=_contracts)
            return
        _owner.preflight.owned(target_ref, observations)

    def _put_item(
        rel: str,
        dg: str,
        *,
        sealed_log: bool,
        details: dict[str, Any],
    ) -> None:
        key = (category, rel)
        prev = items.get(key)
        eff_committed = (bool(prev["committed"]) and bool(committed)) if prev is not None else bool(committed)
        items[key] = _owner._make_item(
            category=category,
            locator=rel,
            raw_digest=dg,
            normalization_mode="raw_bytes",
            codec_version=_owner.codec.CODEC_VERSION,
            normalized_digest=dg,
            return_stage=return_stage,
            sealed_log=sealed_log,
            committed=eff_committed,
            details=details,
        )

    if owner == "contract":
        return _observe_owned_contract_files(_owner,
            ref, declared_rows, entity_id, owner, ref_str, _verify_effective_owned, _read_effective, _put_item,
        )
    return _observe_owned_artifact_files(_owner,
        ref, declared_rows, allow_sealed_logs, entity_id, owner, ref_str, _verify_effective_owned,
        _read_effective, _put_item, sealed_digests, sealed_log_paths,
    )
