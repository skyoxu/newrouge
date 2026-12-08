"""Core readonly snapshot."""

from __future__ import annotations

def _verify_core_readonly_snapshot(_owner, diagnostics, sources):
    snapshot_src = _owner._strip_cs_comments(sources.get(_owner.REWARD_SNAPSHOT_PATH, ""))
    owner_src = _owner._strip_cs_comments(sources.get(_owner.REWARD_STATE_OWNER_PATH, ""))
    cmd_src = _owner._strip_cs_comments(sources.get(_owner.REWARD_COMMAND_SERVICE_PATH, ""))

    uses_readonly_collection = (
        ("ReadOnlyCollection" in snapshot_src or "Array.AsReadOnly" in snapshot_src)
        and "Array.AsReadOnly" in snapshot_src
    )
    mutable_snapshot_props = _owner._PUBLIC_MUTABLE_PROP_RE.findall(snapshot_src)
    public_snapshot_setters = _owner._PUBLIC_SETTER_RE.findall(snapshot_src)
    snapshot_immutable_ok = (
        uses_readonly_collection
        and len(mutable_snapshot_props) == 0
        and len(public_snapshot_setters) == 0
    )
    if not snapshot_immutable_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_SNAPSHOT_PATH,
            {
                "uses_readonly_collection": True,
                "mutable_props": 0,
                "public_setters": 0,
            },
            {
                "uses_readonly_collection": uses_readonly_collection,
                "mutable_props": len(mutable_snapshot_props),
                "public_setters": len(public_snapshot_setters),
            },
            _owner.REWARD_SNAPSHOT_PATH,
        ))
    return snapshot_src, owner_src, cmd_src, uses_readonly_collection, mutable_snapshot_props, public_snapshot_setters
