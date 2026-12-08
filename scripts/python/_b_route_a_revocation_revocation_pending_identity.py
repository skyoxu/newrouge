"""Revocation pending identity."""

import _b_route_codec as codec


EMPTY_ACTIVE_OP_STATE_DIGEST: str = codec.canonical_digest({
    "pending_index_raw_digest": None,
    "pending_state_unknown": False,
    "active_pending_ops": [],
    "unresolved_legacy_journals": [],
})
