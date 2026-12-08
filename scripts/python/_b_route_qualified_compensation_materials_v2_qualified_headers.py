"""Qualified headers."""

from __future__ import annotations

def _header(_owner, profile, json_views):
    instruction=_owner.INSTRUCTION if profile is _owner.profiles.ORIGINAL else profile.instruction
    if json_views:
        _owner.need(profile is _owner.profiles.PUBLISHED,'explicit published-history segment input only')
        return _owner.SEGMENT_DELIVERY+' '+instruction+' '+_owner.JSON_VIEW_INSTRUCTION+_owner.compact.instruction(_owner.compact.RESIDUAL_SCHEMA)
    return profile.name('delivery')+' '+instruction+' '+_owner.compact.instruction(_owner.compact.RESIDUAL_SCHEMA)
