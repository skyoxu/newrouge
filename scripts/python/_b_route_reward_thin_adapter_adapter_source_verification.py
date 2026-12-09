"""Adapter source verification."""

from __future__ import annotations

from _b_route_reward_thin_adapter_adapter_origin_inputs import _verify_adapter_thin_gameplay_origin
from _b_route_reward_thin_adapter_adapter_script_boundaries import _report_adapter_script_api_boundaries
from _b_route_reward_thin_adapter_adapter_standalone_scene import _verify_adapter_scene_and_binding
from _b_route_reward_thin_adapter_adapter_typed_session_contract import _verify_thin_adapter_and_bridge
from pathlib import Path
from typing import Any


def _verify_ac1(_owner, root: Path, plan_id: str, diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    start_len = len(diagnostics)
    sources: dict[str, str] = {}
    catalog, policy, plan_doc, binding2, binding3, tasks_master, origin_ok, gp_task = _verify_adapter_thin_gameplay_origin(
        _owner, diagnostics, root, plan_id,
    )

    # Stage-4/5 binding verification
    b2_ok, b3_ok, objects_ok, reward_raw_digest, reward_standalone, reward_embedded_in_combat = _verify_adapter_scene_and_binding(
        _owner, diagnostics, sources, root, plan_id, binding2, binding3,
    )

    # C# Thin Adapter & Session Bridge checks
    _verify_thin_adapter_and_bridge(_owner, diagnostics, sources, root)

    # GDScript production decoupling checks
    return _report_adapter_script_api_boundaries(
        _owner, start_len, diagnostics, sources, catalog, root, policy, plan_doc, binding3, tasks_master,
        origin_ok, gp_task, b2_ok, b3_ok, objects_ok, reward_raw_digest, reward_standalone,
        reward_embedded_in_combat,
    )
