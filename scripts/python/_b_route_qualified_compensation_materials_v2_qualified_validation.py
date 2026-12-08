"""Qualified validation."""

from __future__ import annotations

from _b_route_qualified_compensation_materials_v2_qualified_frame_inventory import _index_checked_qualified_frames
from _b_route_qualified_compensation_materials_v2_qualified_frame_reachability import _verify_qualified_frame_reachability
from _b_route_qualified_compensation_materials_v2_qualified_packet_envelopes import _parse_qualified_packet_envelope
from _b_route_qualified_compensation_materials_v2_qualified_role_binding_validation import _verify_qualified_role_bindings


def _validate(_owner, packet, *, work):
    profile, SUBJECT, FRAME, p, rs, ms, documents = _parse_qualified_packet_envelope(_owner, packet, work)
    frames, rows, used = _index_checked_qualified_frames(_owner, profile, FRAME, ms, documents)
    _verify_qualified_frame_reachability(_owner, SUBJECT, p, rs, documents, frames, rows, used)
    return _verify_qualified_role_bindings(_owner, packet, documents, frames, rows)
