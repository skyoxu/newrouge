"""Governed impact closure proof identities."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _identities(_owner, graph: _Graph, root: Path, covered: set[str], extra_locators: Iterable[str]) -> list[dict[str, Any]]:
    """Typed input identities: records, every referenced file of covered partitions, and governance gaps."""
    result = [dict(item) for item in graph.inputs if covered & set(item["partition_keys"])]
    locators = set(extra_locators)
    for rec in graph.nodes.values():
        if rec["kind"] in _owner.PATH_KINDS and covered & rec["partitions"]:
            locators.add(rec["id"])
    for rel in sorted(locators):
        key = graph.path_index.get(rel)
        partitions = sorted(graph.nodes[key]["partitions"]) if key else [f"path:{rel}"]
        category = graph.file_cat.get(rel) or (graph.nodes[key]["kind"] if key else _owner._classify_path(rel))
        raw = None
        if _owner._file_exists(root, rel):
            try:
                raw = _owner._read_bytes(root, rel)
            except _owner.codec.CodecError:
                raw = None
        if raw is None:
            marker = {"absent": rel}
            result.append({"category": category, "locator": rel, "partition_keys": partitions,
                           "raw_digest": _owner.codec.raw_digest(_owner._canonical_bytes(marker)),
                           "normalized_digest": _owner.codec.canonical_digest(marker), "normalization_mode": "absent_path",
                           "codec_version": _owner.codec.CODEC_VERSION})
        else:
            result.append({"category": category, "locator": rel, "partition_keys": partitions,
                           "raw_digest": _owner.codec.raw_digest(raw), "normalized_digest": _owner.codec.raw_digest(raw),
                           "normalization_mode": "raw_bytes", "codec_version": _owner.codec.CODEC_VERSION})
    relevant = [g for g in graph.gaps
                if g["partition_key"] in covered or g["partition_key"] == "governance" or g["trigger"] == "always"]
    result.append({"category": "governance_gaps", "locator": "graph.gaps", "partition_keys": ["governance"],
                   "raw_digest": _owner.codec.raw_digest(_owner._canonical_bytes(relevant)),
                   "normalized_digest": _owner.codec.canonical_digest(relevant), "normalization_mode": "canonical_json",
                   "codec_version": _owner.codec.CODEC_VERSION})
    result.sort(key=lambda i: (i["category"], i["locator"]))
    return result


def _partition_digests(_owner, identities: list[dict[str, Any]], covered: Iterable[str]) -> dict[str, str]:
    result = {}
    for key in sorted(set(covered)):
        rows = sorted([i["category"], i["locator"], i["normalized_digest"], i["normalization_mode"]]
                      for i in identities if key in i["partition_keys"])
        result[key] = _owner.codec.canonical_digest(rows)
    return result


def _attach_identities(_owner, payload: dict[str, Any], identities: list[dict[str, Any]]) -> None:
    payload["input_identities"] = identities
    payload["partition_digests"] = _owner._partition_digests(identities, payload["covered_partitions"])
    payload["impact_input_digest"] = _owner.codec.canonical_digest({"partition_digests": payload["partition_digests"]})


def _proof_body(_owner, payload: dict[str, Any]) -> dict[str, Any]:
    """Full canonical proof content: every field except volatile status/metrics/report bookkeeping."""
    return {key: value for key, value in payload.items() if key not in _owner.PROOF_VOLATILE_FIELDS}


def _seal(_owner, payload: dict[str, Any]) -> None:
    payload["impact_proof_id"] = _owner.codec.canonical_digest(_owner._proof_body(payload))
