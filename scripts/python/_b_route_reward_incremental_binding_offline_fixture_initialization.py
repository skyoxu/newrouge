"""Offline fixture initialization."""

from __future__ import annotations

from _b_route_reward_incremental_binding_offline_fixture_preview import _cache_offline_reward_3c_fixture
from _b_route_reward_incremental_binding_offline_fixture_preview import _verify_offline_reward_change_preview
from _b_route_reward_incremental_binding_offline_fixture_publication import _write_offline_commit_and_catalog
from _b_route_reward_incremental_binding_offline_fixture_publication import _write_offline_policy_and_origins
from _b_route_reward_incremental_binding_offline_fixture_publication import _write_offline_reward_plan
from _b_route_reward_incremental_binding_offline_fixture_source_accounting import _prepare_offline_3c_source_accounting
from _b_route_reward_incremental_binding_offline_fixture_source_accounting import _write_offline_reward_authority_sources
from pathlib import Path
from typing import Any


def _prepare_offline_reward_3c_fixtures(_owner):
    td = _owner.tempfile.TemporaryDirectory(prefix="b_route_s53_ac5_cache_")
    _owner.atexit.register(td.cleanup)
    wroot = _owner.Path(td.name).resolve()
    scripts_dir = str(_owner.Path(_owner.__file__).resolve().parent)

    _owner._write_temp_file(
        wroot,
        "docs/gdd/reward-probe.md",
        b"# Reward Probe\n\n## Governed Command\nConfirm reward command writes once and preserves legacy tasks.\n",
    )
    _owner._write_temp_file(
        wroot,
        "docs/workflows/chapter3-source-set.json",
        _owner._encode_json_bytes({
            "schema_version": "chapter3.source-set.v1",
            "active_patterns": ["docs/gdd/reward-probe.md"],
            "active_sources": ["docs/gdd/reward-probe.md"],
            "retirements": [],
        }),
    )
    runner_src = _owner._EMBEDDED_OFFLINE_RUNNER.replace(
        '"fresh_session_per_invocation": True",',
        '"fresh_session_per_invocation": True,',
    ).replace("__SCRIPTS_DIR__", repr(scripts_dir))
    _owner._write_temp_file(wroot, "probe_runner.py", runner_src.encode("utf-8"))

    scope_id = "combat-reward-return"
    plan_id = "PLAN-s53probe0001"
    date_str = _owner.dt.datetime.now(_owner.dt.timezone.utc).date().isoformat()
    return wroot, td, scope_id, plan_id, date_str


def _get_cached_ac5_probe_workspace(_owner) -> tuple[Path, dict[str, bytes], dict[str, Any]]:
    if _owner._CACHED_AC5_PROBE_TEMPLATE is not None:
        _td, wroot, base_files, meta = _owner._CACHED_AC5_PROBE_TEMPLATE
        for path in sorted(wroot.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_file() or path.is_symlink():
                rel = path.relative_to(wroot).as_posix()
                if rel not in base_files:
                    path.unlink()
            elif path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    pass
        for rel, raw in base_files.items():
            tgt = wroot / rel
            if not tgt.is_file() or tgt.read_bytes() != raw:
                tgt.parent.mkdir(parents=True, exist_ok=True)
                tgt.write_bytes(raw)
        return wroot, base_files, meta

    wroot, td, scope_id, plan_id, date_str = _prepare_offline_reward_3c_fixtures(_owner)

    prep_dir, block_ids, audit_ref = _prepare_offline_3c_source_accounting(
        _owner, wroot, scope_id, date_str,
    )

    manifest_rel, ledger_rel, manifest_raw, ledger_raw, manifest_doc, auth_note_raw, adr_raw, proof_raw = _write_offline_reward_authority_sources(
        _owner, wroot, prep_dir,
    )

    req_id, flow_id, plan_rel, plan_raw, plan_ref = _write_offline_reward_plan(
        _owner, wroot, plan_id, block_ids, manifest_rel, ledger_rel, manifest_raw, ledger_raw,
        manifest_doc, proof_raw,
    )

    policy_raw, policy_ref, origins_raw, origins_ref = _write_offline_policy_and_origins(
        _owner, wroot, auth_note_raw, adr_raw,
    )

    _write_offline_commit_and_catalog(
        _owner, wroot, scope_id, manifest_rel, ledger_rel, manifest_raw, ledger_raw, auth_note_raw, adr_raw,
        proof_raw, flow_id, plan_rel, plan_raw, plan_ref, policy_raw, policy_ref, origins_raw, origins_ref,
    )

    ci_rel, prev_doc = _verify_offline_reward_change_preview(
        _owner, wroot, scope_id, plan_id, audit_ref, req_id, flow_id,
    )

    return _cache_offline_reward_3c_fixture(
        _owner, wroot, td, scope_id, plan_id, audit_ref, ci_rel, prev_doc,
    )
