"""Core tests."""

from __future__ import annotations

from _b_route_reward_core_commands_core_dotnet_summary import _verify_core_dotnet_summary
from _b_route_reward_core_commands_core_preserved_tests import _verify_core_named_and_preserved_tests
from pathlib import Path
from typing import Any


def _verify_ac4_tests_and_summary(_owner, root: Path, dotnet_summary_rel: str | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    fact_methods, naming_violations, missing_preserved_tests = _verify_core_named_and_preserved_tests(
        _owner, diagnostics, root,
    )

    return _verify_core_dotnet_summary(
        _owner, start_len, diagnostics, root, fact_methods, naming_violations, missing_preserved_tests,
        dotnet_summary_rel,
    )
