"""Task preview intent identity."""

from __future__ import annotations

from typing import Any


def _is_story_like_id(_owner, value: Any) -> bool:
    if isinstance(value, str):
        return _owner.STORY_ID_RE.fullmatch(value.strip()) is not None
    return False


def _validate_nonempty_str(_owner, value: Any, label: str, *, owning_stage: str, path: str | None) -> str:
    if type(value) is not str or not value.strip() or value != value.strip():
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            owning_stage=owning_stage,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=label,
            expected="nonempty unpadded string",
            actual=value,
            path=path,
        )
    return value


def _candidate_key(
    _owner, plan_id: str, view: str, action: str, flow_ids: list[str], requirement_ids: list[str],
    split_index: int,
) -> str:
    seed = {
        "plan_id": plan_id,
        "view": view,
        "action": action,
        "flow_ids": sorted(set(flow_ids)),
        "requirement_ids": sorted(set(requirement_ids)),
        "split_index": split_index,
    }
    digest = _owner.codec.canonical_digest(seed).split(":", 1)[1][:12]
    return f"cand:{plan_id}:{view}:{digest}"


def _candidate_business_id(_owner, view: str, candidate_key: str) -> str:
    suffix = candidate_key.rsplit(":", 1)[-1].upper()
    prefix = "GM-CAND" if view == "gameplay" else "NG-CAND"
    return f"{prefix}-{suffix}"


def _dedupe_owned_refs(_owner, refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for ref in refs:
        key = _owner.codec.canonical_digest(ref)
        if key not in seen:
            seen[key] = _owner.copy.deepcopy(ref)
    return [seen[k] for k in sorted(seen)]


def _mirror_audit_observations(
    _owner, obs: preflight.Observations, audit_obs: sources.Observations, *, ignore_errors: bool,
) -> None:
    for rel_path, raw in sorted(audit_obs.files.items()):
        try:
            obs.read(rel_path, optional=raw is None)
        except _owner.codec.CodecError:
            if not ignore_errors:
                raise
