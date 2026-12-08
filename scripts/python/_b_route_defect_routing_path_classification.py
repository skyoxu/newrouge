"""Defect routing path classification."""

from __future__ import annotations

from pathlib import Path


def _classify_path(_owner, rel_path: str, *, root_path: Path | None) -> tuple[str, str]:
    """Return (classification, owning_stage_or_impl) for a single normalized repo-relative path."""
    norm = _owner._norm_rel(rel_path)
    low = norm.lower()
    if (
        low.startswith("sources/")
        or low.startswith("docs/prd/")
        or low.startswith("docs/gdd/")
        or low == ".taskmaster/docs/prd.txt"
        or low == "docs/workflows/chapter3-source-set.json"
        or low.startswith("logs/ci/b-route-sources/")
        or low.startswith("logs/ci/b-route-source-audit/")
    ):
        return "definition", "3A"
    if (
        low.startswith("docs/planning/b-route/plans/")
        or low == "docs/planning/b-route/catalog.v1.json"
        or low == "docs/planning/b-route/policy.v1.json"
        or low.startswith("docs/planning/b-route/commits/")
    ):
        return "definition", "3B"
    if (
        low.startswith(".taskmaster/tasks/")
        or low == "docs/planning/b-route/task-origins.v1.json"
    ):
        return "definition", "3C"
    if low.startswith("docs/planning/b-route/bindings/"):
        if root_path is not None:
            bfile = root_path / norm
            if bfile.is_file():
                bdoc = _owner.ch6_recovery._safe_read_json(bfile)
                if isinstance(bdoc, dict):
                    stg = str(bdoc.get("stage") or "").strip().upper()
                    if stg in {"3C", "4", "5"}:
                        return "definition", stg
        return "definition", "4"
    if (
        low.startswith("game.core/contracts/")
        or low.startswith("docs/adr/")
        or low.startswith("docs/architecture/overlays/")
        or low.startswith("docs/architecture/base/")
        or low.startswith("scenes/")
    ):
        return "definition", "4"
    if (
        low.startswith("docs/testing/mvg/")
        or low.startswith("docs/testing/")
        or low.startswith("logs/ci/chapter5/")
    ):
        return "definition", "5"
    if any(low.startswith(prefix) for prefix in _owner._PURE_IMPL_PREFIXES):
        return "pure_implementation", "6"
    # Harness workflow/agent/knowledge docs and logs are non-product repo docs, not Task definitions.
    if (
        low.startswith("docs/workflows/")
        or low.startswith("docs/agents/")
        or low.startswith("docs/knowledge/")
        or low.startswith("logs/")
        or low.startswith("_bmad-output/")
        or low.startswith(".github/")
    ):
        return "pure_implementation", "6"
    # Fail closed on unrecognized planning/taskmaster governance paths.
    if low.startswith("docs/planning/") or low.startswith(".taskmaster/"):
        return "definition", "4"
    return "pure_implementation", "6"
