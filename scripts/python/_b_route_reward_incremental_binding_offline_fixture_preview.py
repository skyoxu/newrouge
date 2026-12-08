"""Offline fixture preview."""

from __future__ import annotations

def _verify_offline_reward_change_preview(_owner, wroot, scope_id, plan_id, audit_ref, req_id, flow_id):
    ci_rel = "logs/ci/probe-change-intents.json"
    _owner._write_temp_file(wroot, ci_rel, _owner._encode_json_bytes({
        "schema_version": "newrouge.b-route-task-change-intents.v1",
        "operations": [{
            "action": "create",
            "view": "back",
            "candidate_key": "cand-probe-producer",
            "title": "Implement governed confirm command",
            "requirement_ids": [req_id],
            "flow_ids": [flow_id],
            "part_kinds": ["domain_rules"],
            "roles": ["producer"],
            "rationale": "Incremental gap for governed confirm command.",
            "proposed_fields": {
                "description": "Implement governed confirm command.",
                "depends_on": ["1"],
                "layer": "core",
                "owner": "architecture",
                "priority": "P1",
                "adr_refs": ["ADR-0004"],
                "overlay_refs": [],
                "contractRefs": [],
                "test_refs": ["Game.Core.Tests/ProbeTests.cs"],
            },
        }],
    }))
    rc_prev, prev_doc = _owner._invoke_cli_json(_owner.prev_cli.main, [
        "--root", str(wroot), "--plan-id", plan_id, "--scope-id", scope_id,
        "--audit-ref", audit_ref, "--change-intents", ci_rel, "--run-id", "probe-prev-01",
    ])
    if rc_prev != 0 or not (prev_doc or {}).get("ok"):
        raise RuntimeError(f"AC-5 probe 3.1 preview failed: rc={rc_prev}")
    return ci_rel, prev_doc


def _cache_offline_reward_3c_fixture(_owner, wroot, td, scope_id, plan_id, audit_ref, ci_rel, prev_doc):
    base_files = {
        p.relative_to(wroot).as_posix(): p.read_bytes()
        for p in sorted(wroot.rglob("*"))
        if p.is_file()
    }
    meta = {
        "plan_id": plan_id,
        "scope_id": scope_id,
        "audit_ref": audit_ref,
        "preview_path": prev_doc["report_path"],
        "change_intents_path": ci_rel,
    }
    _owner._CACHED_AC5_PROBE_TEMPLATE = (td, wroot, base_files, meta)
    return wroot, base_files, meta
