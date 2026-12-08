"""Stage5 obligations other verification evidence."""

from __future__ import annotations


def _verify_other_evidence(_owner, plan_id, req_obligations, request, root, snapshot, virtual_files):
    other_verif_refs = _owner.deepcopy(list(request.get("other_verification_refs") or []))
    other_verif_seen: set[str] = set()
    for oref in other_verif_refs:
        _owner._verify_owned_ref(
            root,
            oref,
            snapshot=snapshot,
            virtual_files=virtual_files,
            entity_id=plan_id,
            return_stage="5",
        )
        other_verif_seen.add(_owner.codec.canonical_digest(oref))
    for ospec in req_obligations:
        for vref in ospec["verification_refs"]:
            if vref["owner"] == "other_verification":
                key = _owner.codec.canonical_digest(vref)
                if key not in other_verif_seen:
                    other_verif_seen.add(key)
                    other_verif_refs.append(_owner.deepcopy(vref))
    return other_verif_refs, other_verif_seen
