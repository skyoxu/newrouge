"""Completion verdict integration owners."""

from __future__ import annotations

from typing import Any


def _compute_dedicated_integration_owners(
    _owner, manifest_doc: dict[str, Any] | None, bindings: dict[str, dict[str, Any]],
    flow_id: str | None,
) -> set[int]:
    """Cross-source dedicated integration-only owner calculation.

    Collects integration-only owner declarations AND producer/consumer participant
    roles across BOTH manifest handoffs and Stage-5 bindings using separate checks
    before subtracting all participants from all owners.
    """
    all_owners: set[int] = set()
    all_participants: set[int] = set()

    if isinstance(manifest_doc, dict):
        for mf in manifest_doc.get("flows") or []:
            if not isinstance(mf, dict):
                continue
            if flow_id is not None and mf.get("id") != flow_id:
                continue
            for edge in mf.get("handoffs") or []:
                if not isinstance(edge, dict):
                    continue
                owner = edge.get("owner_task")
                producer = edge.get("producer_task")
                consumer = edge.get("consumer_task")
                if type(owner) is int:
                    all_owners.add(owner)
                if type(producer) is int:
                    all_participants.add(producer)
                if type(consumer) is int:
                    all_participants.add(consumer)

    for binfo in bindings.values():
        bdoc = binfo.get("doc") or {}
        for tm in bdoc.get("task_mappings") or []:
            if not isinstance(tm, dict):
                continue
            tid = tm.get("task_id")
            if type(tid) is not int:
                continue
            fids = [str(f) for f in (tm.get("flow_ids") or []) if isinstance(f, str)]
            if flow_id is not None and flow_id not in fids:
                continue
            role_tokens: set[str] = set()
            for rkey in ("role", "ownership_role"):
                rval = tm.get(rkey)
                if isinstance(rval, str) and rval.strip():
                    role_tokens.add(rval.strip().lower())
            for ritem in tm.get("roles") or []:
                if isinstance(ritem, str) and ritem.strip():
                    role_tokens.add(ritem.strip().lower())
            if tm.get("integration_only_owner") is True or bool(
                role_tokens & {"integration_only_owner", "integration_owner", "owner_only"}
            ):
                all_owners.add(tid)
            if bool(role_tokens & {"producer", "consumer", "implementer", "participant"}):
                all_participants.add(tid)
        for obl in bdoc.get("obligations") or []:
            if not isinstance(obl, dict):
                continue
            ofids = [str(f) for f in (obl.get("flow_ids") or []) if isinstance(f, str)]
            if flow_id is not None and flow_id not in ofids:
                continue
            if type(obl.get("owner_task")) is int:
                all_owners.add(obl["owner_task"])
            if type(obl.get("producer_task")) is int:
                all_participants.add(obl["producer_task"])
            if type(obl.get("consumer_task")) is int:
                all_participants.add(obl["consumer_task"])

    return all_owners - all_participants
