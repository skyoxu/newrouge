"""Segmented candidates interaction source owners."""

from __future__ import annotations


def _observe_candidate_interaction_owners(_owner, values, context, core, forward, external, qualified, qualified_by_slot):
    content = _owner._content(values)
    byte_store = _owner.records._Bytes(context["byte_store"], None)
    owners, resolve, _plans = _owner.candidate.check_owners(content, byte_store)
    dependencies = {}
    for sid, row in values.items():
        if row["slot"]["target"] == "selected_dependencies":
            for reference in row["value"]:
                dependencies.setdefault((reference["entity_id"], reference["revision"]), []).append((sid, reference))
    for sid, row in values.items():
        for use in _owner.candidate.walk(row["value"]):
            if (use.get("kind") not in {"flow", "command", "state"} or "definition_id" not in use
                    or not ("proposed_owner_key" in use or "owner_plan_id" in use)):
                continue
            definition = resolve(use)
            key = use["kind"], use["definition_id"]
            owner = owners[key][0]
            identity = {"kind": key[0], "definition_id": key[1], "owner": list(owner),
                        "object_digest": _owner.codec.canonical_digest(definition)}
            identity_digest = _owner.codec.canonical_digest(identity)
            qualified[identity_digest] = identity
            qualified_by_slot[sid].add(identity_digest)
            if owner[0] == "existing":
                matches = dependencies.get((owner[1], owner[2]), [])
                core._require(matches, "candidate.interaction_selected_owner_missing")
                for dependency_slot, reference in matches:
                    forward[sid].add(dependency_slot)
                    external[sid].append({"path": reference["path"],
                                          "raw_digest": core._raw(byte_store.read(reference["path"])),
                                          "definition_identity": identity})
