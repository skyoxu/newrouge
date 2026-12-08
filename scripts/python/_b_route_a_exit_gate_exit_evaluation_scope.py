"""Exit evaluation scope."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _evaluate_unlocked(_owner, root_path: Path, *, prior_doc: dict[str, Any] | None, prior_ref: str | None, prior_err: dict[str, Any] | None, scope_leases_acquired: bool, inflight_before_candidates: dict[str, bytes] | None) -> dict[str, Any]:
    import _b_route_commit as commit
    with commit.pass_cache_scope():
        return _owner._evaluate_unlocked_inner(
            root_path,
            prior_doc=prior_doc,
            prior_ref=prior_ref,
            prior_err=prior_err,
            scope_leases_acquired=scope_leases_acquired,
            inflight_before_candidates=inflight_before_candidates,
        )
