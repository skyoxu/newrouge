"""Core origin assurance."""

from __future__ import annotations

from _b_route_reward_core_commands_core_bcl_boundaries import _scan_core_bcl_boundary
from _b_route_reward_core_commands_core_expected_declarations import _scan_core_declarations_and_summarize
from _b_route_reward_core_commands_core_governed_origin import _verify_core_b_origin
from _b_route_reward_core_commands_core_origin_input_reads import _read_core_chapter6_origin_inputs
from _b_route_reward_core_commands_core_stage4_binding import _verify_core_stage4_state_types
from pathlib import Path
from typing import Any


def _verify_ac1_origin_bcl_and_stage4_types(_owner, root: Path, plan_id: str, diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, str]]:
    start_len = len(diagnostics)

    pol_doc, binding_rel, plan_doc, binding_doc, in_master, orig_row, cat_row, b_map_row = _read_core_chapter6_origin_inputs(
        _owner, diagnostics, root, plan_id,
    )

    resolved_route = _verify_core_b_origin(
        _owner, diagnostics, pol_doc, plan_id, in_master, orig_row, cat_row, b_map_row,
    )

    expected_types, state_owners = _verify_core_stage4_state_types(
        _owner, diagnostics, binding_rel, plan_doc, binding_doc,
    )

    # Check Game.Core/Game.Core.csproj XML for zero Godot and zero third-party packages.
    csproj_bcl_only, core_cs_files, godot_violations = _scan_core_bcl_boundary(_owner, diagnostics, root)

    # Verify the three Story 5.4 C# service files exist and declare expected namespace/types.
    return _scan_core_declarations_and_summarize(
        _owner, start_len, diagnostics, root, plan_id, resolved_route, expected_types, state_owners,
        csproj_bcl_only, core_cs_files, godot_violations,
    )
