"""Verify hash-bound Capability admission chains."""

from __future__ import annotations



def admission_proof(m, state, seed, scopes, records, proposal):
    from _b_route_planning_runtime import enabled, admission_proof as proof_3b
    if enabled(state):
        return proof_3b(state, seed, scopes, records, proposal)
    """Compose admitted increments without inventing a whole-batch review."""
    return {"schema_version": m.PROOF_SCHEMA, "analysis_identity_sha256": state["analysis_identity_sha256"],
            "proposal_sha256": m.canonical_sha(proposal), "verdict": "approved", "findings": [],
            "seed": m.deepcopy(seed), "scopes": m.deepcopy(scopes), "records": m.deepcopy(records),
            "final_machine_status": "passed"}


def append_proof_errors(m, state, proposal, proof, semantics, allowed=None, *, root=None, prepared=None,
                        check_originals=True):
    """Revalidate the complete hash-bound chain without a final model call."""
    if not isinstance(proof, dict):
        return ['capability_admission_identity_invalid']
    required = {row["requirement_id"] for row in semantics.get("requirements", [])
                if row.get("status", "active") == "active" and row.get("delivery_relevant", True)}
    if allowed is not None:
        required &= allowed
    if (proof.get("schema_version") != m.PROOF_SCHEMA or proof.get("verdict") != "approved"
            or proof.get("findings") != [] or proof.get("final_machine_status") != "passed"
            or proof.get("analysis_identity_sha256") != state["analysis_identity_sha256"]
            or proof.get("proposal_sha256") != m.canonical_sha(proposal)):
        return ["capability_admission_identity_invalid"]
    scopes = proof.get("scopes", [])
    records = proof.get("records", [])
    accepted = proof.get("seed")
    if not isinstance(accepted, dict):
        return ["capability_admission_seed_missing"]
    if (not isinstance(scopes, list) or not isinstance(records, list)
            or any(not isinstance(scope, dict) or not isinstance(scope.get('capability_id'), str)
                   or any(not isinstance(scope.get(field), list)
                          or any(not isinstance(rid, str) for rid in scope[field])
                          for field in ('requirement_ids', 'cumulative_requirement_ids')) for scope in scopes)
            or any(not isinstance(record, dict) or not isinstance(record.get('delta'), dict) for record in records)):
        return ['capability_admission_chain_shape_invalid']
    from _mvg_requirement_accounting import boundary_errors
    seed_rows = accepted.get('coverage_table', [])
    if not isinstance(seed_rows, list) or any(not isinstance(row, dict)
            or not isinstance(row.get('requirement_id'), str) for row in seed_rows):
        return ['capability_admission_seed_accounting_invalid']
    seed_requirements = {row['requirement_id'] for row in seed_rows}
    if (not scopes or len(scopes) != len(records)
            or len({scope["capability_id"] for scope in scopes}) != len(scopes)
            or ({rid for scope in scopes for rid in scope["requirement_ids"]} | seed_requirements) != required):
        return ["capability_admission_scope_incomplete"]
    errors = boundary_errors(accepted, seed_requirements, root=root, prepared=prepared,
                             check_originals=check_originals, complete=False, enforce_protocol=False)
    if errors:
        return ['capability_admission_prefix:seed:' + error for error in errors]
    seen = {row["requirement_id"] for row in accepted.get("coverage_table", [])} & required
    for index, (scope, record) in enumerate(zip(scopes, records)):
        accepted, fatal = _apply_proof_record(m, state, scope, record, accepted, errors, semantics, index,
                                              prepared, root, check_originals, seen)
        if fatal is not None:
            return fatal
    if accepted != proposal:
        errors.append("capability_admission_final_proposal_changed")
    return errors


def append_execution_errors(m, state, proposal, execution, proof):
    lineages = execution.get("lineage_invocations")
    if lineages is not None:
        if (not isinstance(lineages, dict) or (not lineages and not all(
                    row.get("kind") == "adoption" for row in proof.get("records", [])))
                or any(type(count) is not int or not 0 < count <= 64 for count in lineages.values())
                or execution.get("total_invocations") != sum(lineages.values())):
            return ["capability_admission_lineage_execution_invalid"]
    if (execution.get("schema_version") != "newrouge.mvg-capability-admission-execution.v1"
            or execution.get("analysis_identity_sha256") != state["analysis_identity_sha256"]
            or execution.get("proposal_sha256") != m.canonical_sha(proposal)
            or execution.get("semantic_review_sha256") != m.canonical_sha(proof)
            or execution.get("records_sha256") != m.canonical_sha(proof.get("records"))
            or (lineages is None and not 0 < int(execution.get("total_invocations", 0)) <= 64)):
        return ["capability_admission_execution_invalid"]
    return []


def _review_record(m, state, scope, record, accepted, revised, errors, semantics, index, prepared):
    from _mvg_planning_review import semantic_review_errors, review_execution_errors
    projection, requirements = m.review_projection(scope, accepted, revised)
    bound = record.get("proof")
    if (not isinstance(bound, dict) or not isinstance(bound.get('required_requirement_ids'), list)
            or any(not isinstance(rid, str) for rid in bound['required_requirement_ids'])
            or not isinstance(bound.get('review'), dict) or not isinstance(record.get('execution'), dict)):
        return errors + ['capability_admission_record_shape_invalid:' + scope['capability_id']]
    if bound.get("projection") != projection or set(bound.get("required_requirement_ids", [])) != requirements:
        return errors + ["capability_admission_projection_changed"]
    if "evidence_transport" in bound:
        if (not isinstance(bound['evidence_transport'], dict)
                or not isinstance(bound['evidence_transport'].get('context'), dict)
                or not isinstance(bound['evidence_transport']['context'].get('input_identity'), dict)):
            return errors + ['capability_admission_transport_shape_invalid:' + scope['capability_id']]
        identity = bound["evidence_transport"].get("context", {}).get("input_identity", {})
        if (identity.get("run_id") != state.get("run_id")
                or identity.get("analysis_identity_sha256") != state.get("analysis_identity_sha256")
                or (state.get("input_envelope_sha256") is not None
                    and identity.get("envelope_sha256") != state.get("input_envelope_sha256"))):
            errors.append("evidence_transport_run_identity_changed")
        errors.extend(m.transport_proof_errors(bound["evidence_transport"], scope=scope,
                                            base=accepted, proposal=projection))
        if prepared is not None:
            errors.extend(m.evidence_scope_errors(prepared, scope, accepted, revised,
                bound["evidence_transport"]["context"]))
    review = bound.get("review") or {}
    directive = bound.get("reopen_context")
    from _mvg_global_audit import reopen_context, reopen_review_errors, record_generation
    try:
        expected = reopen_context(state, scope, record_generation(state, index))
        if directive != expected:
            errors.append("capability_admission_reopen_context_changed")
        if expected is not None:
            errors.extend(reopen_review_errors(directive, review))
    except (AttributeError, TypeError, KeyError, ValueError):
        errors.append("capability_admission_reopen_context_invalid")
    if any(key in record['execution'] and not isinstance(record['execution'][key], dict)
           for key in ('receipt', 'runner_info')):
        return errors + ['capability_admission_record_invalid:' + scope['capability_id'] + ':execution_shape']
    try:
        errors.extend(semantic_review_errors(state, projection, review, semantics, requirements))
        errors.extend(review_execution_errors(state, projection, record.get("execution") or {}, review))
    except (AttributeError, TypeError, KeyError, ValueError) as exc:
        return errors + ['capability_admission_record_invalid:' + scope['capability_id'] + ':' + type(exc).__name__]
    return None


def _apply_proof_record(m, state, scope, record, accepted, errors, semantics, index, prepared, root,
                        check_originals, seen):
    from _mvg_requirement_accounting import boundary_errors
    from _mvg_capability_append import merge_append
    seen |= set(scope["requirement_ids"])
    if set(scope["cumulative_requirement_ids"]) != seen:
        errors.append("capability_admission_scope_order_invalid")
    if record.get("scope") != scope or record.get("base_sha256") != m.canonical_sha(accepted):
        return accepted, errors + ["capability_admission_chain_identity_invalid"]
    if record.get("record_sha256") != m.canonical_sha({key: value for key, value in record.items()
                                                   if key != "record_sha256"}):
        errors.append("capability_admission_record_identity_invalid")
    try:
        revised = merge_append(accepted, record["delta"], scope)
    except (ValueError, TypeError, KeyError) as exc:
        return accepted, errors + ['capability_admission_delta_invalid:' + scope['capability_id'] + ':' + str(exc)]
    if record.get("proposal_sha256") != m.canonical_sha(revised) or m.preservation_errors(accepted, revised):
        return accepted, errors + ["capability_admission_chain_mutated"]
    prefix_errors = boundary_errors(revised, seen, root=root, prepared=prepared,
                                     check_originals=check_originals)
    if prefix_errors:
        return accepted, errors + ['capability_admission_prefix:' + scope['capability_id'] + ':' + error
                         for error in prefix_errors]
    if record.get("kind") == "adoption":
        if root is None or prepared is None:
            return accepted, errors + ["capability_adoption_verification_context_missing"]
        try:
            from _mvg_capability_recovery import verify_adoption_record
            verify_adoption_record(root, state, prepared, scope, accepted, revised, record,
                check_originals=check_originals)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            return accepted, errors + ["capability_adoption_invalid:" + str(exc)]
        return revised, None
    prefix_errors += ['requirement_source_gap:' + row['requirement_id'] for row in m.verification_rows(revised)
                     if isinstance(row, dict) and row.get('disposition') == 'source_gap']
    if prefix_errors:
        return accepted, errors + ['capability_admission_prefix:' + scope['capability_id'] + ':' + error
                         for error in prefix_errors]
    fatal = _review_record(m, state, scope, record, accepted, revised, errors, semantics, index, prepared)
    if fatal is not None:
        return accepted, fatal
    return revised, None
