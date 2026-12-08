"""Input set task dependencies."""

from __future__ import annotations

from typing import Any


def _parse_dependency_id(
    _owner,
    raw: Any,
    *,
    master_tasks: dict[int, dict[str, Any]],
    views: dict[str, dict[str, int]],
    entity_id: str,
    source_path: str,
) -> int:
    if type(raw) is int:
        if raw < 1 or raw not in master_tasks:
            _owner._fail(
                _owner.codec.ReasonCode.UNKNOWN_ENTITY,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="existing positive integer dependency Task ID",
                actual=raw,
                resume_ref=source_path,
            )
        return raw
    if type(raw) is str:
        if not raw or raw != raw.strip():
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=entity_id,
                expected="unpadded dependency Task ID or business view ID",
                actual=raw,
                resume_ref=source_path,
            )
        if _owner._POS_INT_STR_RE.fullmatch(raw):
            parsed = int(raw)
            if parsed not in master_tasks:
                _owner._fail(
                    _owner.codec.ReasonCode.UNKNOWN_ENTITY,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="existing dependency master Task ID",
                    actual=parsed,
                    resume_ref=source_path,
                )
            return parsed
        if raw in views["back"]:
            return views["back"][raw]
        if raw in views["gameplay"]:
            return views["gameplay"][raw]
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_ENTITY,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="existing dependency Task ID or business view ID",
            actual=raw,
            resume_ref=source_path,
        )
    _owner._fail(
        _owner.codec.ReasonCode.INVALID_TYPE,
        stage=_owner.codec.Stage.CONTENT,
        entity_id=entity_id,
        expected="dependency Task ID (int or string)",
        actual=type(raw).__name__,
        resume_ref=source_path,
    )
    return -1


def _collect_direct_dependencies(
    _owner,
    tid: int,
    *,
    master_tasks: dict[int, dict[str, Any]],
    back_by_tid: dict[int, list[dict[str, Any]]],
    gameplay_by_tid: dict[int, list[dict[str, Any]]],
    views: dict[str, dict[str, int]],
    entity_id: str,
) -> list[int]:
    deps: list[int] = []
    seen: set[int] = set()
    master_row = master_tasks[tid]
    raw_master_deps = master_row.get("dependencies", [])
    if type(raw_master_deps) is not list:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected="list in master task dependencies",
            actual=type(raw_master_deps).__name__,
            resume_ref=_owner.resolver.TRIPLET["master"],
        )
    for raw_dep in raw_master_deps:
        dep_tid = _owner._parse_dependency_id(
            raw_dep,
            master_tasks=master_tasks,
            views=views,
            entity_id=entity_id,
            source_path=_owner.resolver.TRIPLET["master"],
        )
        if dep_tid not in seen:
            seen.add(dep_tid)
            deps.append(dep_tid)
    for view_name, rows in (("back", back_by_tid.get(tid, [])), ("gameplay", gameplay_by_tid.get(tid, []))):
        for row in rows:
            raw_view_deps = row.get("depends_on", [])
            if type(raw_view_deps) is not list:
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_TYPE,
                    stage=_owner.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected=f"list in {view_name} task depends_on",
                    actual=type(raw_view_deps).__name__,
                    resume_ref=_owner.resolver.TRIPLET[view_name],
                )
            for raw_dep in raw_view_deps:
                dep_tid = _owner._parse_dependency_id(
                    raw_dep,
                    master_tasks=master_tasks,
                    views=views,
                    entity_id=entity_id,
                    source_path=_owner.resolver.TRIPLET[view_name],
                )
                if dep_tid not in seen:
                    seen.add(dep_tid)
                    deps.append(dep_tid)
    return sorted(deps)


def _compute_dependency_closure(
    _owner,
    root_tid: int,
    *,
    master_tasks: dict[int, dict[str, Any]],
    back_by_tid: dict[int, list[dict[str, Any]]],
    gameplay_by_tid: dict[int, list[dict[str, Any]]],
    views: dict[str, dict[str, int]],
) -> tuple[list[int], list[int]]:
    """Compute direct and transitive dependency Task IDs; fail closed on unknown or cyclic edges."""
    entity_id = str(root_tid)
    direct = _owner._collect_direct_dependencies(
        root_tid,
        master_tasks=master_tasks,
        back_by_tid=back_by_tid,
        gameplay_by_tid=gameplay_by_tid,
        views=views,
        entity_id=entity_id,
    )
    transitive: set[int] = set()
    visited: set[int] = set()
    visiting: list[int] = [root_tid]
    visiting_set: set[int] = {root_tid}

    def _dfs(curr: int, children: list[int]) -> None:
        for nxt in children:
            if nxt in visiting_set:
                cycle_start = visiting.index(nxt)
                _owner._fail(
                    _owner.codec.ReasonCode.DIGEST_CYCLE,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="acyclic Task dependency closure",
                    actual={"cycle": [*visiting[cycle_start:], nxt]},
                    resume_ref=_owner.resolver.TRIPLET["master"],
                )
            transitive.add(nxt)
            if nxt in visited:
                continue
            visiting.append(nxt)
            visiting_set.add(nxt)
            nxt_children = _owner._collect_direct_dependencies(
                nxt,
                master_tasks=master_tasks,
                back_by_tid=back_by_tid,
                gameplay_by_tid=gameplay_by_tid,
                views=views,
                entity_id=entity_id,
            )
            _dfs(nxt, nxt_children)
            visiting.pop()
            visiting_set.remove(nxt)
            visited.add(nxt)

    _dfs(root_tid, direct)
    return direct, sorted(transitive)


def _task_projection_bundle(
    _owner,
    tid: int,
    *,
    master_tasks: dict[int, dict[str, Any]],
    back_by_tid: dict[int, list[dict[str, Any]]],
    gameplay_by_tid: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    master_row = master_tasks[tid]
    back_rows = back_by_tid.get(tid, [])
    gameplay_rows = gameplay_by_tid.get(tid, [])
    _owner.protection._task_state(master_row, master=True)
    for row in (*back_rows, *gameplay_rows):
        _owner.protection._task_state(row, master=False)
    return {
        "master": _owner.protection.task_definition_projection(master_row),
        "back": [_owner.protection.task_definition_projection(row) for row in back_rows],
        "gameplay": [_owner.protection.task_definition_projection(row) for row in gameplay_rows],
    }
