"""Protection reference closure."""

from __future__ import annotations

def _reference_closure(_owner, documents: dict, report: dict, raw_files: dict[str, bytes], reader: _ArchivedReferences | None) -> list:
    reader = reader if reader is not None else _owner._ArchivedReferences(raw_files)
    for name in _owner.inventory.TRIPLET:
        rows = documents["master"]["master"]["tasks"] if name == "master" else documents[name]
        for index, task in enumerate(rows):
            pointer = ("/master/tasks/" if name == "master" else "/") + str(index)
            for field in ("source_refs", "test_refs", "evidence_refs"):
                if field not in task:
                    continue
                if type(task[field]) is not list:
                    _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, _owner.inventory.TRIPLET[name] + "#" + pointer + "/" + field,
                          "original reference array", type(task[field]).__name__)
                for ref_index, value in enumerate(task[field]):
                    reader.reference(_owner.inventory.TRIPLET[name], pointer + "/" + field + "/" + str(ref_index),
                        task["id"], task["id"] if name == "master" else task["taskmaster_id"], field, value)
    manifest_paths = []
    for role, path in report["discovery"]:
        if role != "manifest":
            continue
        document = reader.json(path, "cumulative-manifest")
        if not isinstance(document, dict):
            reader.diagnostic("invalid-manifest", path, "Manifest must be an object")
            continue
        # Story 1.1 retains every object whose reference traversal succeeds,
        # including objects with static validation errors. Rebuild that set
        # from discovery and raw bytes, rather than from the claimed projection.
        try:
            for index, test in enumerate(document.get("tests", [])):
                reader.reference(path, f"/tests/{index}/path", test.get("id"), None,
                    "manifest-test", test["path"], required=test.get("state") != "planned")
            for index, flow in enumerate(document.get("flows", [])):
                for source_index, source in enumerate(flow.get("source_paths", [])):
                    reader.reference(path, f"/flows/{index}/source_paths/{source_index}", flow.get("id"), None,
                        "manifest-source", source)
                for edge_index, edge in enumerate(flow.get("handoffs", [])):
                    reader.reference(path, f"/flows/{index}/handoffs/{edge_index}/contract_ref", flow.get("id"), None,
                        "manifest-contract", edge["contract_ref"])
            manifest_paths.append(path)
        except (KeyError, TypeError, ValueError, AttributeError, OSError) as error:
            reader.diagnostic("invalid-manifest", path, str(error))
    if not _owner._same_json([row["path"] for row in report["manifests"]], manifest_paths):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, None,
              "manifest membership rebuilt from archived discovery and original bytes", "different inventory manifest projection")
    from _b_route_initial_legacy import rederive
    legacy_state = rederive(report, raw_files)
    if legacy_state == "unknown":
        reader.diagnostic("legacy-manifest-requirement-unknown", "docs/testing/mvg", "Unknown governed initial boundary")
    if not manifest_paths and legacy_state != "initially_absent":
        reader.diagnostic("missing-manifests", "docs/testing/mvg", "No cumulative manifest could be inventoried")
    return reader.references
