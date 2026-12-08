"""Core commands and snapshot."""

from __future__ import annotations

from _b_route_reward_core_commands_core_command_surface import _verify_core_production_commands
from _b_route_reward_core_commands_core_readonly_snapshot import _verify_core_readonly_snapshot
from typing import Any


def _verify_ac2_readonly_state_and_commands(_owner, sources: dict[str, str], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    snapshot_src, owner_src, cmd_src, uses_readonly_collection, mutable_snapshot_props, public_snapshot_setters = _verify_core_readonly_snapshot(
        _owner, diagnostics, sources,
    )

    for_test_hits, cancel_hits, missing_cmd_methods, missing_owner_methods = _verify_core_production_commands(
        _owner, diagnostics, snapshot_src, owner_src, cmd_src,
    )

    return {
        "ok": len(diagnostics) == start_len,
        "uses_readonly_collection": uses_readonly_collection,
        "mutable_snapshot_prop_count": len(mutable_snapshot_props),
        "public_snapshot_setter_count": len(public_snapshot_setters),
        "public_for_test_hits": for_test_hits,
        "public_cancel_hits": cancel_hits,
        "missing_command_methods": missing_cmd_methods,
        "missing_owner_methods": missing_owner_methods,
    }
