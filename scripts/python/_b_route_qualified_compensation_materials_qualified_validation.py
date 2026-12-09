"""Qualified validation."""

from __future__ import annotations

from _b_route_qualified_compensation_materials_qualified_frame_inventory import _index_checked_qualified_frames
from _b_route_qualified_compensation_materials_qualified_frame_reachability import _verify_qualified_frame_reachability
from _b_route_qualified_compensation_materials_qualified_packet_envelopes import _parse_qualified_packet_envelope
from _b_route_qualified_compensation_materials_qualified_role_binding_validation import _verify_qualified_role_bindings


def _validate(_owner, packet, *, work):
    p, rs, ms, documents = _parse_qualified_packet_envelope(_owner, work, packet)
    frames, rows, used = _index_checked_qualified_frames(_owner, ms, documents)
    _verify_qualified_frame_reachability(_owner, p, rs, documents, frames, rows, used)
    return _verify_qualified_role_bindings(_owner, packet, documents, frames, rows)
