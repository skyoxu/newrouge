"""Revocation saved observations."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_revocation_snapshot_refs(
    _owner, root, intent, _sealed_targets, published, _digest, _decode, _read, facts, envelope,
):
    root = _owner.Path(root).absolute()
    _owner._require(
        intent["policy_identity"] == _owner.review.policy_identity(),
        "same reviewed a_revocation rules",
        "policy changed",
        _owner.codec.ReasonCode.INPUT_STALE,
    )
    sealed = _sealed_targets(intent)
    permitted = {
        str(root / path): (
            {row["after_digest"]} if published else {row["before_digest"], row["after_digest"]}
        )
        for path, row in sealed.items()
    }
    permitted[str(root / _owner.records.CATALOG_PATH)] = {_digest(_decode(intent["catalog_before"]))}
    if intent["catalog_after"] is not None:
        permitted[str(root / _owner.records.CATALOG_PATH)].add(_digest(_decode(intent["catalog_after"])))

    for name, expected in intent["files"].items():
        if name == str(root / _owner.records.CATALOG_PATH):
            continue
        obs_path = _owner.Path(name)
        _owner.journal._operation_no_reparse(obs_path)
        rel = obs_path.resolve().relative_to(root.resolve()).as_posix()
        actual = _digest(_read(root, rel, optional=True))
        _owner._require(
            actual in permitted.get(name, {expected}),
            "unchanged a_revocation input or exact sealed policy target image",
            rel,
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        facts.file(name, actual)

    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] == _owner.records.CATALOG_PATH:
            continue
        actual = _digest(_read(root, ref["path"], optional=False))
        key = str(root / ref["path"])
        _owner._require(
            actual in permitted.get(key, {ref["raw_digest"]}),
            ref["raw_digest"],
            ref["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        facts.file(key, actual)
    return root, sealed


def _verify_sealed_policy_and_catalog_bytes(
    _owner, root, intent, sealed, published, _digest, _decode, _read, facts, envelope, _classify_target,
    _catalog_frame,
):
    for target in envelope["frozen"]["targets"]:
        checked = _classify_target(root, target, sealed=sealed)
        if published:
            _owner._require(
                checked["state"] == "after",
                "policy target in after state once published",
                target["path"],
                _owner.codec.ReasonCode.CONFLICT,
            )
        facts.file(str(root / target["path"]), checked["actual_raw_digest"])

    actual_catalog = _read(root, _owner.records.CATALOG_PATH)
    expected_catalog = _decode(intent["catalog_after"]) if published else _decode(intent["catalog_before"])
    if actual_catalog != expected_catalog and (published or actual_catalog != _decode(intent["catalog_after"])):
        _owner._require(
            _catalog_frame(root, envelope, actual_catalog, intent["before_files"])
            == _catalog_frame(root, envelope, expected_catalog, intent["before_files"]),
            "unchanged affected policy catalog scope after unrelated publication",
            _owner.records.CATALOG_PATH,
            _owner.codec.ReasonCode.INPUT_STALE,
        )
    _owner._require(
        _catalog_frame(
            root,
            envelope,
            _decode(intent["catalog_before"]),
            intent["before_files"],
            origins_raw=_decode(intent["origins_before"]),
        )
        == intent["catalog_frame"],
        "exact original catalog before frame",
        envelope["operation_id"],
        _owner.codec.ReasonCode.CONFLICT,
    )
    facts.file(str(root / _owner.records.CATALOG_PATH), _digest(actual_catalog))


def verify_observations(_owner, root: Path, envelope: dict[str, Any], intent: dict[str, Any], *, facts, published: bool) -> None:
    """Verify frozen commit.json observations and sealed policy target bytes."""
    from _b_route_commit import _catalog_frame, _classify_target, _decode, _digest, _read, _sealed_targets

    root, sealed = _verify_revocation_snapshot_refs(
        _owner, root, intent, _sealed_targets, published, _digest, _decode, _read, facts, envelope,
    )

    _verify_sealed_policy_and_catalog_bytes(
        _owner, root, intent, sealed, published, _digest, _decode, _read, facts, envelope, _classify_target,
        _catalog_frame,
    )
