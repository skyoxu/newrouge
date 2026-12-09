"""Chapter4 binding observations."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_observed_public_evidence(_owner, root, envelope, intent, facts, permitted, _read, _digest):
    for entry in envelope["frozen"]["refinement"]["public_sync_entries"]:
        actual = _digest(_read(root, entry["path"], optional=True))
        _owner._require(
            actual == entry["after_sha256"],
            entry["after_sha256"],
            actual,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=entry["path"],
            resume_ref=entry["path"],
        )
        facts.file(str(root / entry["path"]), actual)

    for name, expected in intent["files"].items():
        if name == str(root / _owner.records.CATALOG_PATH):
            continue
        obs_path = Path(name)
        _owner.journal._operation_no_reparse(obs_path)
        rel = obs_path.resolve().relative_to(root.resolve()).as_posix()
        actual = _digest(_read(root, rel, optional=True))
        _owner._require(
            actual in permitted.get(name, {expected}),
            "unchanged chapter4 input or exact sealed target image",
            rel,
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        facts.file(name, actual)

    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] == _owner.records.CATALOG_PATH:
            continue
        actual = _digest(_read(root, ref["path"], optional=True))
        key = str(root / ref["path"])
        if ref["path"].startswith("logs/") and actual is None and key not in intent["files"]:
            continue
        _owner._require(
            actual in permitted.get(key, {ref["raw_digest"]}),
            ref["raw_digest"],
            ref["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        facts.file(key, actual)


def _verify_observed_sealed_targets(_owner, root, envelope, facts, published, sealed, _classify_target):
    for target in envelope["frozen"]["targets"]:
        checked = _classify_target(root, target, sealed=sealed)
        if published:
            _owner._require(
                checked["state"] == "after",
                "all sealed targets in after state once published",
                target["path"],
                _owner.codec.ReasonCode.CONFLICT,
            )
        facts.file(str(root / target["path"]), checked["actual_raw_digest"])


def _verify_observed_catalog(_owner, root, envelope, intent, facts, published, _catalog_frame, _decode, _digest, _read):
    actual_catalog = _read(root, _owner.records.CATALOG_PATH)
    expected_catalog = _decode(intent["catalog_after"]) if published else _decode(intent["catalog_before"])
    if actual_catalog != expected_catalog and (published or actual_catalog != _decode(intent["catalog_after"])):
        _owner._require(
            _catalog_frame(root, envelope, actual_catalog, intent["before_files"])
            == _catalog_frame(root, envelope, expected_catalog, intent["before_files"]),
            "unchanged affected catalog scope after unrelated publication",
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


def verify_saved(_owner, root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved operation envelope and public-sync state during unfinished commit/recover."""
    root = Path(root).resolve()
    _owner.journal._operation_validate(root, envelope)
    _owner.op_scope._legacy_pending(root, None)
    if envelope["frozen"]["refinement"]["has_public_changes"]:
        pub_doc = _owner.validate_public_sync_local(root, envelope)
        _owner._require(
            pub_doc is not None and pub_doc["phase"] in ("applied", "complete"),
            "applied or complete public-sync-journal.json during commit step",
            None if pub_doc is None else pub_doc["phase"],
            _owner.codec.ReasonCode.PENDING,
            entity_id=envelope["operation_id"],
            resume_ref=_owner.public_sync_paths(envelope["operation_id"])[0],
        )
        for entry in pub_doc["entries"]:
            actual = _owner._read_bytes(root, entry["path"])
            _owner._require(
                _owner.codec.raw_digest(actual) == entry["after_sha256"],
                entry["after_sha256"],
                _owner.codec.raw_digest(actual),
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=entry["path"],
                resume_ref=entry["path"],
            )


def verify_observations(
    _owner,
    root: Path,
    envelope: dict[str, Any],
    intent: dict[str, Any],
    *,
    facts,
    published: bool,
) -> None:
    """Verify frozen commit.json observations plus synced public files and sealed targets."""
    from _b_route_commit import _catalog_frame, _classify_target, _decode, _digest, _read, _sealed_targets
    import _b_route_adoption_review as review

    root = Path(root).absolute()
    _owner._require(
        intent["policy_identity"] == review.policy_identity(),
        "same reviewed chapter4_binding rules",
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

    _verify_observed_public_evidence(_owner, root, envelope, intent, facts, permitted, _read, _digest)
    _verify_observed_sealed_targets(_owner, root, envelope, facts, published, sealed, _classify_target)
    _verify_observed_catalog(_owner, root, envelope, intent, facts, published, _catalog_frame, _decode, _digest, _read)
