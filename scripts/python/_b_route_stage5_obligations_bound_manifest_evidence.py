"""Stage5 obligations bound manifest evidence."""

from __future__ import annotations

from typing import Any


def _load_bound_manifest_evidence(_owner, plan_id, request, root, snapshot, triplet, virtual_files):
    expected_m_shas = dict(request.get("expected_manifest_sha256") or {})
    impact = request.get("impact_analysis") or {}
    bound_manifest_refs = _owner.deepcopy(list(request.get("manifest_refs") or []))
    cumulative_manifest_refs = _owner.deepcopy(list(impact.get("cumulative_manifest_refs") or []))

    bound_manifests = _collect_verified_stage5_manifest_refs(_owner, root, plan_id, snapshot, virtual_files, triplet, expected_m_shas, bound_manifest_refs, label="manifest_refs")
    # Also harvest any manifest refs embedded directly on obligations[].verification_refs.
    for ospec in request.get("obligations") or []:
        for vref in ospec.get("verification_refs") or []:
            if type(vref) is dict and vref.get("owner") == "manifest":
                extra_loaded = _collect_verified_stage5_manifest_refs(_owner, root, plan_id, snapshot, virtual_files, triplet, expected_m_shas, [vref], label=f"obligations[{ospec['id']}].verification_refs")
                for m_rel, tup in extra_loaded.items():
                    if m_rel not in bound_manifests:
                        bound_manifests[m_rel] = tup
                        bound_manifest_refs.append(_owner.deepcopy(vref))

    cumulative_manifests = _collect_verified_stage5_manifest_refs(_owner, root, plan_id, snapshot, virtual_files, triplet, expected_m_shas, cumulative_manifest_refs, label="impact_analysis.cumulative_manifest_refs")
    return bound_manifest_refs, bound_manifests, cumulative_manifests, impact


def _collect_verified_stage5_manifest_refs(_owner, root, plan_id, snapshot, virtual_files, triplet, expected_m_shas, refs_list, *, label):
    loaded: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], str]] = {}
    for mref in refs_list:
        _owner._require(
            type(mref) is dict and mref.get("owner") == "manifest",
            f"ManifestRef with owner='manifest' in {label}",
            mref,
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=plan_id,
            return_stage="5",
        )
        obs_rows = _owner._verify_owned_ref(
            root,
            mref,
            snapshot=snapshot,
            virtual_files=virtual_files,
            entity_id=plan_id,
            return_stage="5",
        )
        for m_rel, m_raw, _m_raw_dg in obs_rows:
            m_doc, m_sha = _owner._validate_manifest_decoupled(
                root=root,
                manifest_rel=m_rel,
                manifest_raw=m_raw,
                master_tasks=triplet["master"],
                entity_id=m_rel,
                virtual_files=virtual_files,
            )
            if m_rel in expected_m_shas:
                _owner._require(
                    m_sha == expected_m_shas[m_rel],
                    expected_m_shas[m_rel],
                    m_sha,
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    entity_id=m_rel,
                    resume_ref=m_rel,
                    return_stage="5",
                )
            if m_rel in loaded:
                _owner._require(
                    loaded[m_rel][3] == m_sha,
                    loaded[m_rel][3],
                    m_sha,
                    _owner.codec.ReasonCode.CONFLICT,
                    entity_id=m_rel,
                    resume_ref=m_rel,
                    return_stage="5",
                )
            else:
                loaded[m_rel] = (mref, m_raw, m_doc, m_sha)
    return loaded
