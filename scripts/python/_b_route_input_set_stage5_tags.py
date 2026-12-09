"""Input set stage5 tags."""

from __future__ import annotations

from typing import Any


def _parse_stage5_obl_tag(_owner, responsibility: Any) -> dict[str, Any]:
    """Extract parsed Stage-5 obligation metadata object if present."""
    if type(responsibility) is not str:
        return {}
    s4_marker = " | " + _owner.ch4_binding.STAGE4_OBL_PREFIX
    s4_idx = responsibility.find(s4_marker)
    before_s4 = responsibility[:s4_idx] if s4_idx >= 0 else responsibility
    s5_marker = " | " + _owner._STAGE5_OBL_PREFIX
    idx = before_s4.find(s5_marker)
    if idx >= 0:
        payload = before_s4[idx + len(s5_marker) :].strip()
    elif before_s4.startswith(_owner._STAGE5_OBL_PREFIX):
        payload = before_s4[len(_owner._STAGE5_OBL_PREFIX) :].strip()
    else:
        return {}
    try:
        parsed = _owner.codec.strict_json_loads(payload)
    except _owner.codec.CodecError:
        return {}
    return parsed if type(parsed) is dict else {}


def _parse_stage5_non_catalog_flows(_owner, responsibility: Any) -> list[str]:
    """Extract non_catalog_flow_ids from a Stage-5 obligation tag if present."""
    parsed = _owner._parse_stage5_obl_tag(responsibility)
    raw_flows = parsed.get("non_catalog_flow_ids")
    if type(raw_flows) is not list:
        return []
    return [fid for fid in raw_flows if type(fid) is str and fid.strip()]


def _parse_stage5_flow_aliases(_owner, responsibility: Any) -> dict[str, str]:
    """Extract flow_manifest_aliases from a Stage-5 obligation tag if present."""
    parsed = _owner._parse_stage5_obl_tag(responsibility)
    raw_aliases = parsed.get("flow_manifest_aliases")
    if type(raw_aliases) is not dict:
        return {}
    return {
        k: v
        for k, v in raw_aliases.items()
        if type(k) is str and k.strip() and type(v) is str and v.strip()
    }
