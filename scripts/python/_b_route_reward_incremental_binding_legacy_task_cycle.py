"""Legacy task cycle."""

from __future__ import annotations

from typing import Any


def _verify_retained_task_triplet(_owner, diagnostics, root):
    master_doc, _, _ = _owner._safe_read_json(root, _owner.TASKS_MASTER_PATH, diagnostics)
    back_doc, _, _ = _owner._safe_read_json(root, _owner.TASKS_BACK_PATH, diagnostics)
    gameplay_doc, _, _ = _owner._safe_read_json(root, _owner.TASKS_GAMEPLAY_PATH, diagnostics)

    master_rows = (
        ((master_doc.get("master") or {}).get("tasks") or [])
        if type(master_doc) is dict and type(master_doc.get("master")) is dict
        else []
    )
    back_rows = back_doc if type(back_doc) is list else []
    gameplay_rows = gameplay_doc if type(gameplay_doc) is list else []

    master_by_id: dict[int, dict[str, _owner.Any]] = {
        r["id"]: r for r in master_rows if type(r) is dict and type(r.get("id")) is int
    }
    back_by_tid: dict[int, dict[str, _owner.Any]] = {
        r["taskmaster_id"]: r for r in back_rows if type(r) is dict and type(r.get("taskmaster_id")) is int
    }
    gameplay_by_tid: dict[int, dict[str, _owner.Any]] = {
        r["taskmaster_id"]: r for r in gameplay_rows if type(r) is dict and type(r.get("taskmaster_id")) is int
    }

    legacy_ids = sorted(tid for tid in master_by_id if 1 <= tid <= _owner.LEGACY_MASTER_TASK_COUNT)
    legacy_done = sum(1 for tid in legacy_ids if master_by_id[tid].get("status") == "done")
    legacy_cancelled = sum(1 for tid in legacy_ids if master_by_id[tid].get("status") == "cancelled")
    legacy_back_count = sum(1 for tid in back_by_tid if 1 <= tid <= _owner.LEGACY_MASTER_TASK_COUNT)
    legacy_gameplay_count = sum(1 for tid in gameplay_by_tid if 1 <= tid <= _owner.LEGACY_MASTER_TASK_COUNT)

    witness_hits: list[int] = []
    for tid in legacy_ids:
        row_l = _owner.json.dumps(master_by_id[tid], ensure_ascii=True).lower()
        if any(m in row_l for m in _owner._PREMATURE_WITNESS_MARKERS):
            witness_hits.append(tid)

    legacy_133_intact = (
        legacy_ids == list(range(1, _owner.LEGACY_MASTER_TASK_COUNT + 1))
        and legacy_done == _owner.LEGACY_DONE_COUNT
        and legacy_cancelled == _owner.LEGACY_CANCELLED_COUNT
        and legacy_back_count == _owner.LEGACY_BACK_TASK_COUNT
        and legacy_gameplay_count == _owner.LEGACY_GAMEPLAY_TASK_COUNT
        and not witness_hits
    )
    if not legacy_133_intact:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.TASKS_MASTER_PATH,
            {
                "legacy_master_count": _owner.LEGACY_MASTER_TASK_COUNT,
                "legacy_done": _owner.LEGACY_DONE_COUNT,
                "legacy_cancelled": _owner.LEGACY_CANCELLED_COUNT,
                "legacy_back_count": _owner.LEGACY_BACK_TASK_COUNT,
                "legacy_gameplay_count": _owner.LEGACY_GAMEPLAY_TASK_COUNT,
                "witness_hits": [],
            },
            {
                "legacy_master_count": len(legacy_ids),
                "legacy_done": legacy_done,
                "legacy_cancelled": legacy_cancelled,
                "legacy_back_count": legacy_back_count,
                "legacy_gameplay_count": legacy_gameplay_count,
                "witness_hits": witness_hits,
            },
            _owner.TASKS_MASTER_PATH,
        ))
    return back_rows, gameplay_rows, master_by_id, back_by_tid, gameplay_by_tid, legacy_ids, legacy_done, legacy_cancelled


def _verify_existing_reward_tasks_remain_a(
    _owner, diagnostics, master_by_id, back_by_tid, gameplay_by_tid, origins_doc,
):
    origins_tids = {
        r.get("task_id")
        for r in ((origins_doc.get("tasks") or []) if type(origins_doc) is dict else [])
        if type(r) is dict and type(r.get("task_id")) is int
    }
    legacy_reward_preserved = True
    for rtid in _owner.LEGACY_REWARD_TASK_IDS:
        mrow = master_by_id.get(rtid)
        if not isinstance(mrow, dict) or mrow.get("status") != "done" or rtid in origins_tids:
            legacy_reward_preserved = False
            break
        if rtid != 61 and rtid not in back_by_tid:
            legacy_reward_preserved = False
            break
        if rtid not in gameplay_by_tid:
            legacy_reward_preserved = False
            break
    if not legacy_reward_preserved:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "legacy_reward_tasks",
            {"ids": list(_owner.LEGACY_REWARD_TASK_IDS), "status": "done", "rewritten_in_b_origins": False},
            {"rewritten_ids": sorted(set(_owner.LEGACY_REWARD_TASK_IDS) & origins_tids)},
            _owner.TASKS_MASTER_PATH,
        ))
    return legacy_reward_preserved
