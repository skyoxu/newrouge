"""Continue source boundary."""

from __future__ import annotations

from _b_route_reward_continue_recovery_continue_domain_ownership import _verify_continue_domain_and_bridge
from _b_route_reward_continue_recovery_continue_entrypoint_contract import _verify_continue_entrypoints
from _b_route_reward_continue_recovery_continue_origin_sources import _read_continue_origins_and_sources
from pathlib import Path
from typing import Any


def _verify_ac1(_owner, root: Path, plan_id: str, diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, str]]:
    start_len = len(diagnostics)
    sources: dict[str, str] = {}

    verified_task_origins, adr_ok = _read_continue_origins_and_sources(
        _owner, diagnostics, sources, root, plan_id,
    )

    menu_clean, main_gd_clean, reward_gd_clean, missing_owner, missing_bridge = _verify_continue_domain_and_bridge(
        _owner, diagnostics, sources,
    )

    return _verify_continue_entrypoints(
        _owner, start_len, diagnostics, sources, verified_task_origins, adr_ok, menu_clean,
        main_gd_clean, reward_gd_clean, missing_owner, missing_bridge,
    )
