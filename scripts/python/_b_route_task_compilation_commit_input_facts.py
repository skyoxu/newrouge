"""Task compilation commit input facts."""

from __future__ import annotations

from pathlib import Path


def _verify_compilation_input_facts(_owner, root, envelope, intent, facts, permitted, _read, _digest):
    for name, expected in intent["files"].items():
        if name == str(root / _owner.records.CATALOG_PATH):
            continue
        obs_path = Path(name)
        _owner.journal._operation_no_reparse(obs_path)
        rel = obs_path.resolve().relative_to(root.resolve()).as_posix()
        actual = _digest(_read(root, rel, optional=True))
        _owner._require(
            actual in permitted.get(name, {expected}),
            "unchanged compilation input or exact sealed target image",
            rel,
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        facts.file(name, actual)

    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] == _owner.records.CATALOG_PATH:
            continue
        actual = _digest(_read(root, ref["path"], optional=True))
        key = str(root / ref["path"])
        _owner._require(
            actual in permitted.get(key, {ref["raw_digest"]}),
            ref["raw_digest"],
            ref["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        facts.file(key, actual)


def _verify_compilation_catalog_facts(_owner, root, envelope, intent, facts, published, _read, _decode, _digest, _catalog_frame):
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
