"""Scope unplanned changes."""

from __future__ import annotations

from typing import Any


def _detect_unplanned_scope_witnesses(
    _owner, post_active, governed_b_ids_allowed, master_tasks, back_list, gp_list, diagnostics,
):
    premature_task_hits: list[dict[str, _owner.Any]] = []
    fake_witness_hits: list[dict[str, _owner.Any]] = []
    post_adoption_governed_b_task_ids: set[int] = set()
    for source_rel, rows in (
        (".taskmaster/tasks/tasks.json", master_tasks),
        (".taskmaster/tasks/tasks_back.json", back_list),
        (".taskmaster/tasks/tasks_gameplay.json", gp_list),
    ):
        for row in rows:
            if not isinstance(row, dict):
                continue
            serialized = _owner.json.dumps(row, ensure_ascii=False, sort_keys=True)
            markers = _owner._text_mentions_change_delta(serialized)
            tid = row.get("id") if source_rel.endswith("tasks.json") else row.get("taskmaster_id")
            is_new_id = type(tid) is int and tid > _owner.EXPECTED_EXISTING_MASTER_COUNT
            title_low = str(row.get("title", "")).casefold()
            is_witness = (
                "witness" in title_low
                or "fake_witness" in serialized.casefold()
                or row.get("witness") is True
                or row.get("is_witness_task") is True
            )
            if is_witness:
                fake_witness_hits.append({"file": source_rel, "task_id": tid, "title": row.get("title")})
            if markers or is_new_id:
                if post_active and is_new_id and tid in governed_b_ids_allowed and not is_witness:
                    post_adoption_governed_b_task_ids.add(tid)
                else:
                    premature_task_hits.append({
                        "file": source_rel,
                        "task_id": tid,
                        "title": row.get("title"),
                        "matched_markers": markers,
                    })

    if fake_witness_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "fake_witness_task",
            "zero fake witness tasks before Task-free 3A/3B planning",
            fake_witness_hits,
            ".taskmaster/tasks/tasks.json",
        ))
    if premature_task_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.INCREMENTAL_SOURCE_PATH,
            "zero dedicated implementation tasks before 3A/3B planning adoption",
            premature_task_hits,
            ".taskmaster/tasks/tasks.json",
        ))
    return premature_task_hits, fake_witness_hits, post_adoption_governed_b_task_ids
