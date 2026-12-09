"""Resolve whether current acceptance references require RED evidence."""

from __future__ import annotations


def _red_requirement_state(m, triplet, *, task_id: str) -> dict[str, object]:
    machine: list[str] = []
    non_machine: list[str] = []
    unclassified: list[str] = []
    saw_acceptance = False
    mapping = m.collect_acceptance_verification(triplet)

    for view in (getattr(triplet, "back", None), getattr(triplet, "gameplay", None)):
        if not isinstance(view, dict):
            continue
        acceptance = view.get("acceptance")
        if not isinstance(acceptance, list):
            continue
        for index, raw in enumerate(acceptance, start=1):
            if not str(raw or "").strip():
                continue
            saw_acceptance = True
            anchor = f"ACC:T{task_id}.{index}"
            classified = mapping.get(anchor)
            if not isinstance(classified, dict):
                unclassified.append(anchor)
                continue
            raw_obligations = classified.get("obligations")
            if raw_obligations is None:
                rows = [classified]
            elif isinstance(raw_obligations, list) and raw_obligations:
                rows = raw_obligations
            else:
                unclassified.append(anchor)
                continue
            for row in rows:
                if not isinstance(row, dict):
                    unclassified.append(anchor)
                    continue
                obligation_id = str(row.get("obligation_id") or "").strip()
                label = f"{anchor}#{obligation_id}" if raw_obligations is not None else anchor
                surface = str(row.get("verification_surface") or "").strip()
                if surface == "human-experience":
                    non_machine.append(label)
                    continue
                if surface == "player-journey":
                    journey_scope = str(row.get("journey_scope") or "task-local").strip().lower()
                    if journey_scope in {"mvg-critical", "mvg-full"}:
                        non_machine.append(label)
                        continue
                    if journey_scope == "task-local":
                        machine.append(label)
                        continue
                    unclassified.append(label)
                    continue
                if surface in {"core-behavior", "godot-scene"}:
                    machine.append(label)
                    continue
                unclassified.append(label)

    def unique(values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    machine = unique(machine)
    non_machine = unique(non_machine)
    unclassified = unique(unclassified)
    red_not_required = bool(saw_acceptance and non_machine and not machine and not unclassified)
    return {
        "red_not_required": red_not_required,
        "machine_obligations": machine,
        "non_machine_obligations": non_machine,
        "unclassified_anchors": unclassified,
    }
