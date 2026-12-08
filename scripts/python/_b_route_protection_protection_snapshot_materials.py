"""Protection snapshot materials."""

from __future__ import annotations

def _materials(_owner, report: dict, raw_files: dict[str, bytes]) -> tuple[dict, list, list, dict]:
    rows = _owner._inventory_rows(report)
    documents = {name: _owner.codec.strict_json_loads(raw_files[path]) for name, path in _owner.inventory.TRIPLET.items()}
    tasks, _views = _owner._join(documents)
    projected = _owner.triplet_definition_projection(documents)
    references = report.get("task_and_manifest_references")
    if type(references) is not list:
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "original reference closure array", references)
    reader = _owner._ArchivedReferences(raw_files)
    if not _owner._same_json(references, _owner._reference_closure(documents, report, raw_files, reader)):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, None, "reference closure rebuilt from original bytes", "different inventory reference closure")
    task_entries, candidates = [], []
    for task_id, task in tasks.items():
        definition = {"master": _owner.task_definition_projection(task), "back": [], "gameplay": []}
        state = {"master": _owner._task_state(task, master=True), "back": [], "gameplay": []}
        locators = [{"view": "master", "path": _owner.inventory.TRIPLET["master"],
                     "json_pointer": "/master/tasks/" + str(list(tasks).index(task_id))}]
        for name in ("back", "gameplay"):
            for index, row in enumerate(documents[name]):
                if row["taskmaster_id"] == task_id:
                    definition[name].append(_owner.task_definition_projection(row))
                    state[name].append({"id": row["id"], **_owner._task_state(row, master=False)})
                    locators.append({"view": name, "path": _owner.inventory.TRIPLET[name], "json_pointer": "/" + str(index)})
        owned_refs = [_owner.copy.deepcopy(row) for row in references if type(row) is dict and row.get("master_id") == task_id]
        sources = [row for row in owned_refs if row.get("field") == "source_refs"]
        definition_digest, state_digest = _owner.codec.canonical_digest(definition), _owner.codec.canonical_digest(state)
        task_entries.append({"task_id": task_id, "definition": definition, "definition_digest": definition_digest,
            "state": state, "state_digest": state_digest, "locators": locators,
            "source_test_history_references": owned_refs})
        source_set = rows.get(_owner.inventory.SOURCE_SET)
        source_scope = {"source_set": {"path": _owner.inventory.SOURCE_SET,
            "raw_digest": source_set.get("raw_sha256") if source_set else None}, "task_source_references": sources}
        blockers = ["committed_reverse_governance_not_proven"]
        if not sources or any(row.get("state") != "present" for row in sources):
            blockers.append("task_source_scope_not_proven")
        if any(row.get("state") != "present" for row in owned_refs if row.get("field") == "evidence_refs"):
            blockers.append("historical_evidence_not_proven")
        candidates.append({"task_id": task_id, "definition_digest": definition_digest,
            "projection_codec": _owner.codec.PROJECTION_CODEC, "source_scope": source_scope,
            "old_operation_candidates": [{"operation": operation, "entrypoint": path,
                "raw_digest": rows.get(path, {}).get("raw_sha256"), "authorized": False} for operation, path in _owner._OPERATIONS],
            "review_basis": {"epics": report["epics"], "epics_raw_digest": rows.get(report["epics"], {}).get("raw_sha256"),
                "review_status": "candidate_requires_external_review",
                "source_test_history_references": owned_refs},
            "status": "blocked", "blocking_reasons": blockers, "a_eligible": False})
    cumulative = []
    for row in report.get("manifests", []):
        path = row["path"]
        document = _owner.codec.strict_json_loads(raw_files[path])
        if not _owner._same_json(document, row["document"]):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, path, "inventory manifest object", "different raw document")
        cumulative.append({"path": path, "raw_digest": _owner.codec.raw_digest(raw_files[path]),
            "canonical_digest": _owner.codec.canonical_digest(document), "document": document,
            "execution_claim": "not-run; retained obligations do not prove acceptance"})
    task_summary = _owner.inventory.Snapshot.tasks(reader)
    if _owner.codec.canonical_digest(report.get("tasks")) != _owner.codec.canonical_digest(task_summary):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, None, "Task summary rebuilt by Story 1.1 from archived triplet bytes",
              "different inventory Task documents, counts, status authority or status differences")
    _owner._archive_closure(report, rows, reader)
    triplet = {"documents": documents, "definition": projected, "definition_digest": _owner.codec.canonical_digest(projected),
        "state_digest": _owner.codec.canonical_digest([row["state"] for row in task_entries]),
        "counts": _owner.copy.deepcopy(task_summary["counts"]),
        "status_differences": _owner.copy.deepcopy(task_summary["status_differences"])}
    frozen = {"task_set": "populated" if tasks else "verified-empty", "candidate_count": len(candidates),
              "candidates": candidates, "classification_authorized": False}
    return triplet, task_entries, cumulative, frozen
