"""Load task projections and resolve Taskmaster identities."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _semantic_tokens(m, text: str) -> set[str]:
    normalized = " ".join(str(text or "").casefold().split())
    latin = set(m.re.findall(r"[a-z0-9_]{2,}", normalized))
    cjk = "".join(m.re.findall(r"[\u3400-\u9fff]", normalized))
    bigrams = {cjk[i:i + 2] for i in range(max(0, len(cjk) - 1))}
    singles = set(cjk) if len(cjk) <= 3 else set()
    return latin | bigrams | singles


def semantic_similarity(m, left: str, right: str) -> float:
    a = m._semantic_tokens(left)
    b = m._semantic_tokens(right)
    if not a or not b:
        return 1.0 if " ".join(left.split()).casefold() == " ".join(right.split()).casefold() else 0.0
    return len(a & b) / len(a | b)


def _load_task_rows(m, root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in m.DEFAULT_TASK_VIEWS:
        payload = m._load_json(root / path, [])
        if not isinstance(payload, list):
            continue
        view = path.stem
        for row in payload:
            if not isinstance(row, dict):
                continue
            task_id = m._canonical_task_id(row.get("taskmaster_id") if row.get("taskmaster_id") is not None else row.get("id"))
            if not task_id:
                continue
            rows.append({
                "task_id": task_id,
                "view": view,
                "view_id": str(row.get("id") or "").strip(),
                "row": row,
            })
    return rows


def _task_dependency_maps(
    m,
    rows: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str], str], dict[str, str], dict[tuple[str, str], str], set[str], list[str]]:
    scoped: dict[tuple[str, str], str] = {}
    global_candidates: dict[str, set[str]] = {}
    master_to_view: dict[tuple[str, str], str] = {}
    master_ids: set[str] = set()
    errors: list[str] = []
    for item in rows:
        master = str(item.get("task_id") or "").strip()
        view = str(item.get("view") or "").strip()
        view_id = str(item.get("view_id") or "").strip()
        if not master:
            continue
        master_ids.add(master)
        if not view_id:
            continue
        key = (view, view_id)
        prior = scoped.get(key)
        if prior and prior != master:
            errors.append(f"ambiguous_view_task_id:{view}:{view_id}")
        scoped[key] = master
        global_candidates.setdefault(view_id, set()).add(master)
        reverse = (view, master)
        prior_view = master_to_view.get(reverse)
        if prior_view and prior_view != view_id:
            errors.append(f"ambiguous_taskmaster_view_id:{view}:{master}")
        master_to_view[reverse] = view_id
    global_unique = {
        view_id: next(iter(values))
        for view_id, values in global_candidates.items()
        if len(values) == 1
    }
    errors.extend(
        f"ambiguous_dependency_id:{view_id}"
        for view_id, values in global_candidates.items()
        if len(values) > 1
    )
    return scoped, global_unique, master_to_view, master_ids, sorted(set(errors))


def _resolve_dependency_id(
    m,
    value: Any,
    *,
    source_view: str | None,
    scoped: dict[tuple[str, str], str],
    global_unique: dict[str, str],
    master_ids: set[str],
) -> str | None:
    raw = m._canonical_task_id(value)
    if not raw:
        return None
    if raw in master_ids:
        return raw
    if source_view and (source_view, raw) in scoped:
        return scoped[(source_view, raw)]
    return global_unique.get(raw)


def _task_bundle(m, rows: list[dict[str, Any]], task_id: str) -> dict[str, Any]:
    selected = [item for item in rows if item["task_id"] == str(task_id)]
    semantic_refs: set[str] = set()
    capability_refs: set[str] = set()
    dependencies: set[str] = set()
    unresolved_dependencies: set[str] = set()
    scoped_ids, global_ids, _master_to_view, master_ids, identity_errors = m._task_dependency_maps(rows)
    acceptance: list[str] = []
    overlap: set[str] = set()
    overlays: set[str] = set()
    contracts: set[str] = set()
    for item in selected:
        row = item["row"]
        semantic_refs.update(str(x) for x in row.get("semantic_refs", row.get("requirement_ids", [])) if str(x).strip())
        capability_refs.update(str(x) for x in row.get("capability_refs", []) if str(x).strip())
        for raw_dependency in row.get("depends_on", []):
            resolved = m._resolve_dependency_id(
                raw_dependency,
                source_view=str(item.get("view") or ""),
                scoped=scoped_ids,
                global_unique=global_ids,
                master_ids=master_ids,
            )
            if resolved:
                dependencies.add(resolved)
            else:
                unresolved_dependencies.add(str(raw_dependency))
        for value in row.get("acceptance", []):
            text = str(value or "").strip()
            if text and text not in acceptance:
                acceptance.append(text)
        overlap.update(str(x) for x in row.get("implementation_overlap_candidates", []) if str(x).strip())
        overlays.update(str(x) for x in row.get("overlay_refs", []) if str(x).strip())
        contracts.update(str(x) for x in row.get("contractRefs", []) if str(x).strip())
    return {
        "task_id": str(task_id),
        "semantic_refs": sorted(semantic_refs),
        "capability_refs": sorted(capability_refs),
        "depends_on": sorted(dependencies),
        "unresolved_dependencies": sorted(unresolved_dependencies),
        "dependency_identity_errors": identity_errors,
        "acceptance": acceptance,
        "implementation_overlap_candidates": sorted(overlap),
        "overlay_refs": sorted(overlays),
        "contract_refs": sorted(contracts),
        "views": [item["view"] for item in selected],
    }


def _line_for_token(m, text: str, token: str) -> int | None:
    for index, line in enumerate(text.splitlines(), 1):
        if token in line:
            return index
    return None
