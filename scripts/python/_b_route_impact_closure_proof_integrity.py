"""Governed impact closure proof integrity."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _require(_owner, condition: bool, code: codec.ReasonCode, expected: Any, actual: Any) -> None:
    if not condition:
        raise _owner._err(code, expected, actual, stage=_owner.codec.Stage.SCHEMA)


def _validate_proof(_owner, proof: Any) -> None:
    failed = _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED
    _owner._require(type(proof) is dict, failed, "impact proof object", type(proof).__name__)
    _owner._require("schema_version" in proof, failed, "schema_version field")
    _owner._require(proof.get("schema_version") == _owner.SCHEMA, _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.SCHEMA, proof.get("schema_version"))
    _owner._require(proof.get("ok") is True, failed, "sealed ok proof", proof.get("ok"))
    for flag, value in _owner.INVARIANT_FLAGS.items():
        _owner._require(proof.get(flag) is value, failed, f"{flag}={value}", proof.get(flag))
    roots = proof.get("change_roots")
    _owner._require(type(roots) is list and bool(roots) and all(
        type(r) is dict and set(r) == {"kind", "id"} and all(type(v) is str for v in r.values()) for r in roots),
        failed, "nonempty typed change_roots")
    for field in ("plan_ids_filter", "manifest_paths_filter", "covered_partitions", "unknown_items", "shared_rules",
                  "cycle_witnesses", "expansion_reasons"):
        _owner._require(type(proof.get(field)) is list, failed, f"{field} list")
    for field in ("plan_ids_filter", "manifest_paths_filter"):
        _owner._require(all(type(v) is str for v in proof[field]), failed, f"{field} strings")
    for _, name in _owner.REPORTED_LISTS:
        _owner._require(type(proof.get(name)) is list and all(type(i) is dict for i in proof[name]), failed, f"{name} list")
    _owner._require(type(proof.get("conservative_expanded")) is bool, failed, "conservative_expanded bool")
    covered = proof["covered_partitions"]
    _owner._require(bool(covered) and all(type(k) is str and k for k in covered), failed, "nonempty covered_partitions")
    identities = proof.get("input_identities")
    _owner._require(type(identities) is list and bool(identities), failed, "typed input_identities records",
             type(identities).__name__)
    for item in identities:
        _owner._require(type(item) is dict and set(item) == set(_owner.IDENTITY_FIELDS), failed, list(_owner.IDENTITY_FIELDS),
                 sorted(item) if type(item) is dict else type(item).__name__)
        for field in ("category", "locator", "normalization_mode"):
            _owner._require(type(item[field]) is str and bool(item[field]), failed, f"{field} string")
        _owner._require(type(item["partition_keys"]) is list and bool(item["partition_keys"])
                 and all(type(k) is str and k for k in item["partition_keys"]), failed, "partition_keys list")
        for field in ("raw_digest", "normalized_digest"):
            _owner._require(type(item[field]) is str and bool(_owner.DIGEST_RE.fullmatch(item[field])),
                     _owner.codec.ReasonCode.INVALID_DIGEST, "sha256 digest", item[field])
        _owner._require(item["codec_version"] == _owner.codec.CODEC_VERSION, _owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION,
                 _owner.codec.CODEC_VERSION, item["codec_version"])
    digests = proof.get("partition_digests")
    _owner._require(type(digests) is dict and set(digests) == set(covered), failed, "partition_digests for covered partitions")
    for field in ("impact_input_digest", "impact_proof_id"):
        _owner._require(type(proof.get(field)) is str and bool(_owner.DIGEST_RE.fullmatch(proof[field])),
                 _owner.codec.ReasonCode.INVALID_DIGEST, f"{field} sha256 digest", proof.get(field))
    mismatch = _owner.codec.ReasonCode.DIGEST_MISMATCH
    _owner._require(_owner._partition_digests(identities, covered) == digests, mismatch, "partition digests match input identities")
    _owner._require(_owner.codec.canonical_digest({"partition_digests": digests}) == proof["impact_input_digest"], mismatch,
             "impact_input_digest matches partition digests")
    try:
        body_digest = _owner.codec.canonical_digest(_owner._proof_body(proof))
    except (TypeError, KeyError, AttributeError, ValueError, _owner.codec.CodecError) as exc:
        raise _owner._err(failed, "well-formed impact proof body", str(exc), stage=_owner.codec.Stage.SCHEMA) from exc
    _owner._require(body_digest == proof["impact_proof_id"], mismatch, "impact_proof_id seals the full proof body")


def _load_proof(_owner, root_path: Path, proof_or_path: Any) -> dict[str, Any]:
    if type(proof_or_path) is dict:
        _owner.codec.validate_json_value(proof_or_path)
        return _owner.copy.deepcopy(proof_or_path)
    if type(proof_or_path) is str and proof_or_path.strip():
        rel = _owner._normalize_rel(proof_or_path, allow_logs=True)
        raw = _owner._read_bytes(root_path, rel, allow_logs=True)
        if raw is None:
            raise _owner._err(_owner.codec.ReasonCode.FILE_NOT_FOUND, "existing impact proof file", rel, entity=rel,
                       stage=_owner.codec.Stage.PATH)
        return _owner.codec.strict_json_loads(raw)
    raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "impact proof object or repository-relative path",
               type(proof_or_path).__name__)


def _proof_keys(_owner, proof: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for item in [i for _, name in _owner.REPORTED_LISTS for i in proof[name]] + list(proof["shared_rules"]):
        keys.add(f"{item.get('entity_kind')}:{item.get('entity_id')}")
        for step in item.get("witness_path") or []:
            if type(step) is dict and type(step.get("node")) is str:
                keys.add(step["node"])
    return keys
