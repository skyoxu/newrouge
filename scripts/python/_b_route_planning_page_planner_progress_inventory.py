"""Planning page planner progress inventory."""

from __future__ import annotations

from typing import Any


def _discover_visible_planner_runs(_owner, root, proj, run_id):
    registry_value, registry_problem = _owner._registry(root)
    archived_tids = _owner._archived_clear_transactions(root)
    reopen_markers = _owner._load_reopen_markers(root, proj)
    runs: list[dict[str, Any]] = []
    for family in ("capability-planning", "mvg-planning"):
        if run_id is not None:
            names = [run_id]
        else:
            names = _owner._children(root, f"logs/ci/{family}", limit=_owner.MAX_RUN_DIRS)[1]
        for name in names:
            if not _owner._RUN_ID_RE.fullmatch(name):
                continue
            record = _owner._run_record(root, family, name, registry_value, registry_problem,
                                 archived_tids=archived_tids, reopen_markers=reopen_markers)
            if record is not None:
                runs.append(record)
    return runs, registry_value, registry_problem
