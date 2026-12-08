"""Scope post adoption contract."""

from __future__ import annotations

def _verify_scope_evolved_contract(
    _owner, deterministic_baseline, committed_doc, has_governed_tasks, base_gap, live_gap,
):
    if has_governed_tasks:
        base_exp = base_gap.get("expected_reward_test_ids")
        live_exp = live_gap.get("expected_reward_test_ids")
        expected_tests_ok = (
            type(base_exp) is list
            and type(live_exp) is list
            and all(type(x) is str for x in base_exp)
            and all(type(x) is str for x in live_exp)
            and set(base_exp).issubset(set(live_exp))
        )
        base_mt = base_gap.get("mapped_tests")
        live_mt = live_gap.get("mapped_tests")
        if type(base_mt) is list and type(live_mt) is list:
            base_by_id = {
                t["test_id"]: t
                for t in base_mt
                if type(t) is dict and type(t.get("test_id")) is str
            }
            live_by_id = {
                t["test_id"]: t
                for t in live_mt
                if type(t) is dict and type(t.get("test_id")) is str
            }
            mapped_tests_ok = (
                len(base_by_id) == len(base_mt)
                and len(live_by_id) == len(live_mt)
                and set(base_by_id).issubset(set(live_by_id))
                and all(
                    live_by_id[tid].get("kind") == base_by_id[tid].get("kind")
                    and live_by_id[tid].get("path") == base_by_id[tid].get("path")
                    and live_by_id[tid].get("verified_on_disk") is True
                    for tid in base_by_id
                )
                and all(t.get("verified_on_disk") is True for t in live_mt)
            )
        else:
            mapped_tests_ok = False
        base_sg = committed_doc.get("scope_guardrails") or {}
        live_sg = deterministic_baseline["scope_guardrails"]
        guardrails_ok = (
            type(base_sg) is dict
            and type(live_sg) is dict
            and live_sg.get("target_flow_id") == base_sg.get("target_flow_id")
            and live_sg.get("standalone_route_owned_scene") == base_sg.get("standalone_route_owned_scene")
            and live_sg.get("standalone_scene_verified") is True
            and live_sg.get("save_boundary_preserved") is True
            and live_sg.get("map_return_ownership_preserved") is True
            and live_sg.get("offer_lock_and_order_preserved") is True
            and live_sg.get("ui_rng_non_advancement_preserved") is True
            and live_sg.get("manual_scene_zones_preserved") is True
            and live_sg.get("synonymous_reward_flows_detected") == []
            and live_sg.get("out_of_scope_expansions_rejected") == base_sg.get("out_of_scope_expansions_rejected")
        )
        base_inv = committed_doc.get("invariants") or {}
        live_inv = deterministic_baseline["invariants"]
        invariants_ok = (
            type(base_inv) is dict
            and type(live_inv) is dict
            and live_inv.get("read_only") is True
            and live_inv.get("runtime_verified") is False
            and live_inv.get("default_b_enabled") is False
            and live_inv.get("a_write_compatibility_retired") is False
            and live_inv.get("second_state_machine_created") is False
            and live_inv.get("implicit_global_refresh_performed") is False
        )
    else:
        expected_tests_ok = base_gap.get("expected_reward_test_ids") == live_gap.get("expected_reward_test_ids")
        mapped_tests_ok = base_gap.get("mapped_tests") == live_gap.get("mapped_tests")
        guardrails_ok = committed_doc.get("scope_guardrails") == deterministic_baseline["scope_guardrails"]
        invariants_ok = committed_doc.get("invariants") == deterministic_baseline["invariants"]
    return expected_tests_ok, mapped_tests_ok, guardrails_ok, invariants_ok


def _record_scope_post_adoption_parity(
    _owner, diagnostics, norm_baseline_rel, deterministic_baseline, committed_verification,
    committed_doc, committed_dg, recomputed_committed_dg, self_integrity_ok, evolved_paths,
    drifted_paths, extra_live_paths, strict_gap_keys, base_gap, live_gap, expected_tests_ok,
    mapped_tests_ok, guardrails_ok, invariants_ok,
):
    structural_ok = (
        committed_doc.get("schema_version") == _owner.SCHEMA_VERSION
        and committed_doc.get("story_key") == _owner.STORY_KEY_ID
        and committed_doc.get("source_set_audit") == deterministic_baseline["source_set_audit"]
        and guardrails_ok
        and invariants_ok
        and committed_doc.get("contract_reuse_audit") == deterministic_baseline["contract_reuse_audit"]
        and all(base_gap.get(k) == live_gap.get(k) for k in strict_gap_keys)
        and expected_tests_ok
        and mapped_tests_ok
        and not drifted_paths
        and not extra_live_paths
    )
    post_match = self_integrity_ok and structural_ok
    committed_verification["matched"] = post_match
    committed_verification["verification_mode"] = "post_adoption_governed_evolution"
    committed_verification["evolved_governed_paths"] = evolved_paths
    if not post_match:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            norm_baseline_rel,
            recomputed_committed_dg if not self_integrity_ok else "matching unchanged tracked digests and structural invariants",
            committed_dg if not self_integrity_ok else {"drifted_paths": drifted_paths, "extra_paths": extra_live_paths},
            norm_baseline_rel,
        ))
