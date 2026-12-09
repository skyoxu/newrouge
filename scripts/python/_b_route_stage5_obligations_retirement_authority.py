"""Stage5 obligations retirement authority."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_formal_retirement_review(_owner, retirement, entity_id):
    auth_ref = retirement.get("authority_ref")
    review = retirement.get("authority_review")
    _owner._require(
        _owner._is_substantive_text(auth_ref),
        "repository-relative specification authority_ref for obligation reduction",
        auth_ref,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=entity_id,
        return_stage="5",
    )
    _owner._require(
        type(review) is dict,
        "authority_review object with status='reviewed' and rationale",
        review,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=entity_id,
        return_stage="5",
    )
    status = str(review.get("status") or "").strip().lower()
    rationale = review.get("rationale")
    _owner._require(
        status == "reviewed",
        "authority_review.status == 'reviewed'",
        status,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=entity_id,
        return_stage="5",
    )
    _owner._require(
        _owner._is_substantive_text(rationale),
        "non-empty substantive reviewed rationale for obligation reduction",
        rationale,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=entity_id,
        return_stage="5",
    )
    return auth_ref, review, rationale, status


def _validate_reviewed_authority_entry(
    _owner, root: Path, snapshot: Stage5Snapshot, retirement: dict[str, Any], *, entity_id: str,
) -> dict[str, Any]:
    """Enforce reviewed specification authority_ref + rationale for any obligation reduction."""
    auth_ref, review, rationale, status = _check_formal_retirement_review(_owner,
        retirement, entity_id,
    )
    assert isinstance(auth_ref, str)
    auth_path_text = auth_ref.split("#", 1)[0].strip()
    _owner._require(
        bool(auth_path_text),
        "repository-relative specification path in authority_ref",
        auth_ref,
        _owner.codec.ReasonCode.INVALID_REFERENCE,
        entity_id=entity_id,
        return_stage="5",
    )
    norm_auth = _owner.codec.validate_reference_path(auth_path_text)
    _owner._require(
        not norm_auth.casefold().startswith("logs/"),
        "non-log formal specification path in retirement authority_ref",
        auth_ref,
        _owner.codec.ReasonCode.UNSAFE_PATH,
        entity_id=entity_id,
        resume_ref=norm_auth,
        return_stage="5",
    )
    raw = snapshot.read(norm_auth, optional=True)
    _owner._require(
        raw is not None and bool(raw.strip()),
        f"existing non-empty specification file at authority_ref {norm_auth}",
        auth_ref,
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        entity_id=entity_id,
        resume_ref=norm_auth,
        return_stage="5",
    )
    assert raw is not None
    raw_dg = _owner.codec.raw_digest(raw)
    authority_owned_ref = {
        "owner": "authority",
        "ref": auth_ref.strip(),
        "files": [{"path": norm_auth, "raw_digest": raw_dg}],
    }
    _owner._verify_owned_ref(
        root,
        authority_owned_ref,
        snapshot=snapshot,
        virtual_files=None,
        entity_id=entity_id,
        return_stage="5",
    )
    return {
        "kind": retirement["kind"],
        "target_id": retirement["target_id"],
        "obligation_id": retirement.get("obligation_id"),
        "authority_ref": auth_ref.strip(),
        "authority_path": norm_auth,
        "authority_digest": raw_dg,
        "rationale": rationale.strip(),
        "authority_owned_ref": authority_owned_ref,
    }
