"""Input set item records."""

from __future__ import annotations

from typing import Any


def _make_item(
    _owner,
    *,
    category: str,
    locator: str,
    raw_digest: str,
    normalization_mode: str,
    codec_version: str,
    normalized_digest: str,
    return_stage: str,
    sealed_log: bool,
    committed: bool,
    details: dict[str, Any] | None,
) -> dict[str, Any]:
    if return_stage not in _owner.STAGE_RANK:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ENUM,
            stage=_owner.codec.Stage.CONTENT,
            expected=list(_owner.STAGE_ORDER),
            actual=return_stage,
        )
    return {
        "category": category,
        "locator": locator,
        "raw_digest": raw_digest,
        "normalization_mode": normalization_mode,
        "codec_version": codec_version,
        "normalized_digest": normalized_digest,
        "return_stage": return_stage,
        "sealed_log": bool(sealed_log),
        "committed": bool(committed),
        "details": _owner.deepcopy(details) if details is not None else {},
    }
