"""Offline fixture source accounting."""

from __future__ import annotations

def _prepare_offline_3c_source_accounting(_owner, wroot, scope_id, date_str):
    rc_p, _ = _owner._invoke_cli_json(_owner.sources_cli.main, [
        "--stage", "prepare", "--root", str(wroot), "--run-id", "r3a", "--scope-id", scope_id,
        "--attempt-id", "p1", "--source-set", "docs/workflows/chapter3-source-set.json",
    ])
    if rc_p != 0:
        raise RuntimeError(f"AC-5 probe 3A prepare failed: rc={rc_p}")
    prep_dir = f"logs/ci/{date_str}/b-route-sources/r3a/p1/prepare"
    cand = _owner.codec.strict_json_loads((wroot / f"{prep_dir}/candidate.json").read_bytes())
    block_ids = [b["block_id"] for b in cand["block_results"]]
    for b in cand["block_results"]:
        b["delivery_potential"] = True
        b.update(
            disposition="atomized",
            atoms=[{
                "proposal_id": "proposal:reward-cmd",
                "kind": "functional",
                "statement": "Confirm reward command writes once.",
                "source_block_ids": block_ids,
                "acceptance_intent": "Verify confirm command writes once.",
                "prior_requirement_ids": ["FR-T0001"],
                "non_task_sinks": [],
            }],
        )
    for bs in cand["batch_summaries"]:
        bs["output_accounted_count"] = bs["input_block_count"]
    _owner._write_temp_file(wroot, "logs/ci/3a-cand.json", _owner._encode_json_bytes(cand))
    rc_a, _ = _owner._invoke_cli_json(_owner.sources_cli.main, [
        "--stage", "account", "--root", str(wroot), "--run-id", "r3a", "--scope-id", scope_id,
        "--attempt-id", "a1", "--prepared", f"{prep_dir}/prepared.json", "--candidate", "logs/ci/3a-cand.json",
    ])
    if rc_a != 0:
        raise RuntimeError(f"AC-5 probe 3A account failed: rc={rc_a}")
    acc_ref = f"logs/ci/{date_str}/b-route-sources/r3a/a1/account/report.json"
    rc_aud, _ = _owner._invoke_cli_json(_owner.sources_cli.main, [
        "--stage", "audit", "--root", str(wroot), "--run-id", "r3a-aud", "--scope-id", scope_id,
        "--attempt-id", "aud1", "--accounted", acc_ref, "--runner", "probe_runner.py",
        "--expected-model", "probe-fixture/verified-model-v1",
        "--request-budget", "4", "--active-budget-seconds", "300", "--timeout-seconds", "60",
    ])
    if rc_aud != 0:
        raise RuntimeError(f"AC-5 probe 3A audit failed: rc={rc_aud}")
    audit_ref = f"logs/ci/{date_str}/b-route-source-audit/r3a-aud/aud1/report.json"
    return prep_dir, block_ids, audit_ref


def _write_offline_reward_authority_sources(_owner, wroot, prep_dir):
    manifest_rel = f"{prep_dir}/source-manifest.json"
    ledger_rel = f"{prep_dir}/source-blocks.json"
    manifest_raw = (wroot / manifest_rel).read_bytes()
    ledger_raw = (wroot / ledger_rel).read_bytes()
    manifest_doc = _owner.codec.strict_json_loads(manifest_raw)

    auth_note_raw = _owner._write_temp_file(wroot, "docs/workflows/auth.md", b"# Auth\n").read_bytes()
    adr_raw = _owner._write_temp_file(wroot, "docs/adr/ADR-0004-probe.md", b"# ADR-0004\n").read_bytes()
    proof_raw = _owner._write_temp_file(wroot, "logs/ci/adopt-proof.json", _owner._encode_json_bytes({"ok": True})).read_bytes()
    test_cs_raw = _owner._write_temp_file(wroot, "Game.Core.Tests/ProbeTests.cs", b"namespace Game.Core.Tests { public class ProbeTests {} }\n").read_bytes()
    _ = test_cs_raw

    # Legacy task 1 (done)
    _owner._write_temp_file(wroot, _owner.TASKS_MASTER_PATH, _owner._encode_json_bytes({
        "master": {"tasks": [{
            "id": 1, "title": "Legacy reward baseline", "description": "Legacy baseline.",
            "status": "done", "priority": "P1", "dependencies": [], "subtasks": [],
        }]}
    }))
    _owner._write_temp_file(wroot, _owner.TASKS_BACK_PATH, _owner._encode_json_bytes([{
        "id": "FR-T0001", "taskmaster_id": 1, "title": "Legacy reward baseline",
        "description": "Legacy baseline.", "layer": "core", "priority": "P1", "status": "done",
        "depends_on": [], "adr_refs": ["ADR-0004"], "chapter_refs": ["CH04"], "overlay_refs": [],
        "contractRefs": [], "acceptance": ["Legacy reward works. Refs: Game.Core.Tests/ProbeTests.cs"],
        "test_refs": ["Game.Core.Tests/ProbeTests.cs"], "test_strategy": ["unit"],
    }]))
    _owner._write_temp_file(wroot, _owner.TASKS_GAMEPLAY_PATH, _owner._encode_json_bytes([]))
    return manifest_rel, ledger_rel, manifest_raw, ledger_raw, manifest_doc, auth_note_raw, adr_raw, proof_raw
