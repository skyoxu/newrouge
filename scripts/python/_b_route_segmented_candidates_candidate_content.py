"""Segmented candidates candidate content."""

from __future__ import annotations


def _content(_owner, values):
    content = {"definitions": {"flows": [], "commands": [], "states": []}}
    for row in values.values():
        path, value = row["slot"]["target"].split("."), row["value"]
        parent = content
        for key in path[:-1]:
            parent = parent[key]
        key = path[-1]
        if row["slot"]["target"] == "source_identity":
            _owner._core()._require(key not in parent, "candidate.source_identity_duplicate")
            parent[key] = _owner.deepcopy(value)
        else:
            parent.setdefault(key, []).extend(_owner.deepcopy(value))
    return content


def _business_check(_owner, content, context):
    """The exact original full business predicates; no old provenance wrapper."""
    core = _owner._core()
    validator = _owner.schemas.validator(_owner.candidate.SCHEMA, auxiliary=True)
    error = next(validator.evolve(schema=validator.schema["properties"]["content"]).iter_errors(content), None)
    core._require(error is None, "candidate.complete_original_content_schema")
    byte_store = _owner.records._Bytes(context["byte_store"], None)
    owners, resolve, plans = _owner.candidate.check_owners(content, byte_store)
    blocks, scope = _owner.candidate.check_sources(content, context["frozen"], byte_store, plans)
    flows, graph = _owner.candidate.check_graph(content, owners, resolve, blocks)
    accounting = _owner.candidate.check_relations(content, flows)
    _owner.candidate.unique(content["implementation_objects"], lambda row: row["id"], "implementation_objects")
    for row in content["implementation_objects"]:
        core._require(row["availability"] != "existing" or row["target_ref"] is not None, "candidate.existing_implementation_reference")
    core._require(content["unresolved"] == [], "candidate.unresolved_business_effects")
    return {"scope": scope, "graph": graph, "accounting": accounting,
            "definitions": [{"kind": kind, "id": obj["id"], "object_digest": _owner.codec.canonical_digest(obj)}
                            for kind, plural in (("flow", "flows"), ("command", "commands"), ("state", "states"))
                            for obj in content["definitions"][plural]],
            "requirements": [{"requirement_id": r["requirement_id"], "object_digest": _owner.codec.canonical_digest(r)} for r in content["requirements"]]}


def request_contract(_owner, root, run_dir, plan, node):
    """Publish the actual business format and source identity, not guesswork."""
    if plan["candidate_contract"] is None:
        return None
    import _b_route_segmented_runtime as runtime
    context = runtime.candidate_context(root, run_dir, plan)
    runtime.verify_candidate_context(root, context)
    core = _owner._core()
    core._require(context["frozen"]["input_identity"] == plan["candidate_contract"]["source_input_identity"], "candidate.request_actual_input")
    view = _owner.deepcopy(plan["candidate_contract"])
    if node["phase"] != "selection":
        view["slots"] = [s for s in view["slots"] if s["candidate_label"] in node["candidate_labels"]]
        local_ids = {s["slot_id"] for s in view["slots"]}
        view["final_required_slot_ids"] = [s for s in view["final_required_slot_ids"] if s in local_ids]
    required = {s["target"] for s in _owner.expected_slots(plan, node)}
    if not required:
        required = {s["target"] for s in view["slots"]}
    documents = {_owner.codec.strict_json_loads(raw)["$id"]: _owner.codec.strict_json_loads(raw) for _name, raw in _owner.schemas.resources(auxiliary=True)}
    target_schemas, resources, pending = {}, {}, []
    for target in sorted(required):
        schema = documents[_owner.candidate.SCHEMA]["properties"]["content"]
        for key in target.split("."):
            schema = schema["properties"][key]
        target_schemas[target] = _owner.deepcopy(schema)
        pending.extend((_owner.candidate.SCHEMA, v["$ref"]) for v in _owner.candidate.walk(schema) if "$ref" in v)
    while pending:
        origin, reference = pending.pop()
        identity = reference.partition("#")[0] or origin
        core._require(identity in documents, "candidate.local_business_schema_resource")
        if identity not in resources:
            resources[identity] = documents[identity]
            pending.extend((identity, v["$ref"]) for v in _owner.candidate.walk(documents[identity]) if "$ref" in v)
    inputs = context["frozen"]["inputs"]
    proof = inputs["global_proof"]
    identity_choices = {"manifest_ref": [], "ledger_ref": []}
    for path, raw in context["byte_store"].items():
        if not raw.lstrip().startswith(b"{"):
            continue
        try:
            value = _owner.codec.strict_json_loads(raw)
        except ValueError:
            continue
        for key, proof_key, owner in (("manifest_ref", "manifest", "source_manifest"), ("ledger_ref", "ledger", "source_ledger")):
            if core._same(value, proof[proof_key]):
                identity_choices[key].append({"owner": owner, "ref": path,
                                               "files": [{"path": path, "raw_digest": core._raw(raw)}]})
    core._require(all(identity_choices.values()), "candidate.actual_original_source_reference")
    view["business_format"] = {"target_schemas": target_schemas, "local_resources": resources}
    view["source_frame"] = {"contract": _owner.deepcopy(inputs["contract"]), "closure": _owner.deepcopy(inputs["closure"]),
                            "source_inventory": _owner.deepcopy(inputs["source_inventory"]),
                            "source_block_paths": {b["block_id"]: b["source_path"] for b in proof["ledger"]["blocks"]},
                            "source_identity_choices": identity_choices,
                            "source_revision": proof["manifest"]["source_revision"],
                            "source_manifest_digest": proof["manifest"]["manifest_sha256"],
                            "audited_requirements": _owner.deepcopy(proof["proposals"])}
    runtime.verify_candidate_context(root, context)
    return view
