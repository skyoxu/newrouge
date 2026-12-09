"""Task resolver task trace scan."""

from __future__ import annotations

from typing import Any


def _extract_labels(_owner, row: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for field in ("labels", "tags"):
        values = row.get(field)
        if type(values) is list:
            for item in values:
                if type(item) is str and item.strip():
                    found.append(item.strip())
        elif type(values) is str:
            for part in _owner.re.split(r"[;,]", values):
                token = part.strip()
                if token:
                    found.append(token)
    details = row.get("details")
    if type(details) is str:
        for line in details.splitlines():
            stripped = line.strip()
            lowered = stripped.lower()
            if lowered.startswith("labels:") or lowered.startswith("tags:"):
                raw_labels = stripped.split(":", 1)[1]
                for part in _owner.re.split(r"[;,]", raw_labels):
                    token = part.strip()
                    if token:
                        found.append(token)
    return found


def _iter_strings(_owner, value: Any):
    if type(value) is str:
        yield value
    elif type(value) is list:
        for item in value:
            yield from _owner._iter_strings(item)
    elif type(value) is dict:
        for item in value.values():
            yield from _owner._iter_strings(item)


def _scan_row_traces(_owner, row: Any, location: str) -> tuple[list[str], list[str]]:
    """Return (residual_b_traces, free_na_labels) for one Task row and its subtasks."""
    b_traces: list[str] = []
    na_labels: list[str] = []
    if type(row) is not dict:
        return b_traces, na_labels
    for key in sorted(row):
        lowered = key.casefold()
        if "b_route" in lowered or lowered in _owner._B_TRACE_KEYS:
            b_traces.append(f"{location}:key:{key}")
        if lowered in ("mvg_applicable", "flow_applicable"):
            val = row[key]
            if val is False or (type(val) is str and _owner._NA_LABEL_RE.fullmatch(val.strip())):
                na_labels.append(f"{location}:{key}={val}")
    for field in (
        "source_refs",
        "evidence_refs",
        "overlay_refs",
        "history_refs",
        "refs",
        "acceptance",
        "test_refs",
        "details",
        "overlay",
    ):
        if field in row:
            for text_val in _owner._iter_strings(row[field]):
                if "docs/planning/b-route/" in text_val.replace("\\", "/").casefold():
                    b_traces.append(f"{location}:{field}:{text_val}")
    for label in _owner._extract_labels(row):
        if _owner._B_LABEL_RE.fullmatch(label):
            b_traces.append(f"{location}:label:{label}")
        if _owner._NA_LABEL_RE.fullmatch(label):
            na_labels.append(f"{location}:label:{label}")
    subtasks = row.get("subtasks")
    if type(subtasks) is list:
        for s_idx, sub in enumerate(subtasks):
            sub_b, sub_na = _owner._scan_row_traces(sub, f"{location}.subtasks[{s_idx}]")
            b_traces.extend(sub_b)
            na_labels.extend(sub_na)
    return b_traces, na_labels


def _scan_triplet_traces(_owner, docs: dict[str, Any]) -> tuple[list[str], dict[int, tuple[list[str], list[str]]]]:
    global_b: list[str] = []
    per_task: dict[int, tuple[list[str], list[str]]] = {}
    for idx, row in enumerate(docs["master"]["master"]["tasks"]):
        tid = row["id"]
        b_list, na_list = _owner._scan_row_traces(row, f"master[{idx}]")
        global_b.extend(b_list)
        entry = per_task.setdefault(tid, ([], []))
        entry[0].extend(b_list)
        entry[1].extend(na_list)
    for view_name in ("back", "gameplay"):
        for idx, row in enumerate(docs[view_name]):
            tid = row["taskmaster_id"]
            b_list, na_list = _owner._scan_row_traces(row, f"{view_name}[{idx}]")
            global_b.extend(b_list)
            entry = per_task.setdefault(tid, ([], []))
            entry[0].extend(b_list)
            entry[1].extend(na_list)
    return sorted(set(global_b)), {
        tid: (sorted(set(b_list)), sorted(set(na_list)))
        for tid, (b_list, na_list) in per_task.items()
    }
