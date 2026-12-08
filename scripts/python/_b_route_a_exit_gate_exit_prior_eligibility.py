"""Exit prior eligibility."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_prior_eligibility_fields(_owner, prior_ref, doc):
    if not isinstance(doc, dict):
        return None, prior_ref, _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            "prior_a_exit_eligibility",
            "JSON object with schema_version=newrouge.b-route-a-exit-gate.v1",
            type(doc).__name__,
            prior_ref,
        )
    if doc.get("schema_version") != _owner.SCHEMA_VERSION:
        return None, prior_ref, _owner._diag(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            "prior_a_exit_eligibility",
            _owner.SCHEMA_VERSION,
            doc.get("schema_version"),
            prior_ref,
        )
    if doc.get("eligibility_status") != "allowed" or doc.get("allowed") is not True:
        return None, prior_ref, _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "prior_a_exit_eligibility",
            {"eligibility_status": "allowed", "allowed": True},
            {"eligibility_status": doc.get("eligibility_status"), "allowed": doc.get("allowed")},
            prior_ref,
        )
    prior_dg = doc.get("authority_digest")
    prior_map = doc.get("authority_digest_map")
    if type(prior_dg) is not str or not isinstance(prior_map, dict):
        return None, prior_ref, _owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.SCHEMA,
            "prior_a_exit_eligibility",
            "valid authority_digest and authority_digest_map",
            {"authority_digest": prior_dg, "has_map": isinstance(prior_map, dict)},
            prior_ref,
        )
    expected_dg = _owner.codec.canonical_digest(prior_map)
    if prior_dg != expected_dg:
        return None, prior_ref, _owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "prior_a_exit_eligibility",
            expected_dg,
            prior_dg,
            prior_ref,
        )
    return doc, prior_ref, None


def _load_prior_eligibility(_owner, root: Path, prior: dict[str, Any] | str | Path) -> tuple[dict[str, Any] | None, str | None, dict[str, Any] | None]:
    """Load and validate a prior Story 5.9 eligibility payload for AC-4 drift re-consumption."""
    prior_ref: str | None = None
    if isinstance(prior, dict):
        doc = prior
        prior_ref = "in_memory_prior_eligibility"
    else:
        raw_str = str(prior)
        prior_path = _owner.Path(raw_str)
        if prior_path.is_absolute():
            if ".." in prior_path.parts or (_owner.os.name == "nt" and raw_str.startswith(("\\\\?\\", "\\\\.\\"))):
                return None, raw_str, _owner._diag(
                    _owner.codec.ReasonCode.UNSAFE_PATH,
                    _owner.codec.Stage.PATH,
                    "reconsume",
                    "plain repository-contained prior eligibility path",
                    raw_str,
                    raw_str,
                )
            try:
                for anc in reversed((prior_path, *prior_path.parents)):
                    if _owner.os.path.lexists(anc):
                        _owner.inventory.no_reparse(anc)
                rel = prior_path.resolve().relative_to(root.resolve()).as_posix()
            except (OSError, ValueError):
                return None, raw_str, _owner._diag(
                    _owner.codec.ReasonCode.UNSAFE_PATH,
                    _owner.codec.Stage.PATH,
                    "reconsume",
                    "repository-relative prior eligibility report path without reparse points",
                    raw_str,
                    raw_str,
                )
        else:
            rel = raw_str.replace("\\", "/")
        prior_ref = rel
        _, doc, err = _owner._safe_read_json(root, rel)
        if err is not None:
            return None, prior_ref, err

    return _validate_prior_eligibility_fields(_owner, prior_ref, doc)
