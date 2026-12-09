"""Commit verify entry."""

from __future__ import annotations

import _b_route_commit_adoption_file_facts as _adoption_file_facts
import _b_route_commit_adoption_subject_proof as _adoption_subject_proof


def _verify_observations(_owner, root, envelope, intent, *, published, initial):
    facts = _owner._VerifiedFacts()
    _owner._validated_policy_facts(intent, facts)
    if envelope['schema_version'] == _owner.journal.COMPENSATION_SCHEMA:
        import _b_route_compensation as compensation
        compensation.verify_observations(root, envelope, intent, facts=facts, published=published)
        _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
        _owner._capture_boundary(root, envelope, intent, facts)
        return
    if _owner._is_task_compilation(envelope):
        import _b_route_task_compilation as task_compilation
        task_compilation.verify_observations(root, envelope, intent, facts=facts, published=published)
        _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
        _owner._capture_boundary(root, envelope, intent, facts)
        return
    if _owner._is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        chapter4_binding.verify_observations(root, envelope, intent, facts=facts, published=published)
        _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
        _owner._capture_boundary(root, envelope, intent, facts)
        return
    if _owner._is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        stage5_obligations.verify_observations(root, envelope, intent, facts=facts, published=published)
        _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
        _owner._capture_boundary(root, envelope, intent, facts)
        return
    if _owner._is_policy_switch(envelope):
        default_switch = _owner._load_default_switch()
        default_switch.verify_observations(root, envelope, intent, facts=facts, published=published)
        _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
        _owner._capture_boundary(root, envelope, intent, facts)
        return
    if _owner._is_a_revocation(envelope):
        a_revocation = _owner._load_a_revocation()
        a_revocation.verify_observations(root, envelope, intent, facts=facts, published=published)
        _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
        _owner._capture_boundary(root, envelope, intent, facts)
        return
    import _b_route_adoption_review as review
    from _b_route_frozen_native_reader import _safe
    _adoption_subject_proof._check_frozen_adoption_review_subject(_owner, root, envelope, intent, review)
    # Complete qualification is performed before the first formal write. From
    # then on only this exact operation's recorded before/after transitions are
    # allowed; no older summary or caller flag substitutes for its closure.
    permitted = _adoption_file_facts._collect_adoption_observed_files(_owner, root, envelope, intent, facts, _safe)
    expected_frame = _adoption_file_facts._check_adoption_scope_membership(_owner, root, envelope, intent, facts, _safe, published)
    _adoption_file_facts._verify_adoption_target_authority_facts(_owner, root, envelope, intent, facts, permitted, expected_frame)
    _owner._validated_local_facts(root, envelope, intent, facts, initial=initial)
    _owner._capture_boundary(root, envelope, intent, facts)
