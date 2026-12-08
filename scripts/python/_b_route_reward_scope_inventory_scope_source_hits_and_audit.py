"""Scope source hits and audit."""

from __future__ import annotations

from typing import Any


def _find_line_hits(_owner, raw: bytes, token: str) -> list[dict[str, Any]]:
    text = raw.decode("utf-8-sig", errors="strict")
    hits: list[dict[str, _owner.Any]] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if token in line:
            hits.append({"line": line_no, "snippet": line.strip()})
    return hits


def _find_ui_for_test_hits(_owner, raw: bytes) -> list[dict[str, Any]]:
    text = raw.decode("utf-8-sig", errors="strict")
    hits: list[dict[str, _owner.Any]] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if "ResolveRewardForTest" in line or "SkipRemainingRewardsForTest" in line:
            continue
        if "ForTest" in line or _owner.re.search(r"\bfunc\s+.*ForTest\(", line):
            hits.append({"line": line_no, "snippet": line.strip()})
    return hits


def _audit_source_set(_owner, parsed_json: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    ss = parsed_json.get(_owner.SOURCE_SET_PATH)
    if not isinstance(ss, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.SOURCE_SET_PATH,
            "valid chapter3-source-set.json object",
            type(ss).__name__,
            _owner.SOURCE_SET_PATH,
        ))
        return {
            "cumulative_sources_valid": False,
            "active_sources": [],
            "active_patterns": [],
            "retirements_count": 0,
        }
    active_sources = [str(x) for x in ss.get("active_sources", []) if isinstance(x, str)]
    active_patterns = [str(x) for x in ss.get("active_patterns", []) if isinstance(x, str)]
    retirements = ss.get("retirements", [])
    ret_count = len(retirements) if isinstance(retirements, list) else 0
    has_baseline = _owner.TASK_BASELINE_SOURCE_PATH in active_sources and _owner.TASK_BASELINE_SOURCE_PATH in active_patterns
    has_incremental = _owner.INCREMENTAL_SOURCE_PATH in active_sources and _owner.INCREMENTAL_SOURCE_PATH in active_patterns
    if not has_baseline:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.SOURCE_SET_PATH,
            f"cumulative source-set preserving {_owner.TASK_BASELINE_SOURCE_PATH}",
            {"active_sources": active_sources, "active_patterns": active_patterns},
            _owner.SOURCE_SET_PATH,
        ))
    if not has_incremental:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.SOURCE_SET_PATH,
            f"cumulative source-set including {_owner.INCREMENTAL_SOURCE_PATH}",
            {"active_sources": active_sources, "active_patterns": active_patterns},
            _owner.SOURCE_SET_PATH,
        ))
    return {
        "cumulative_sources_valid": bool(has_baseline and has_incremental),
        "baseline_source_preserved": has_baseline,
        "incremental_source_registered": has_incremental,
        "active_sources": active_sources,
        "active_patterns": active_patterns,
        "retirements_count": ret_count,
    }
