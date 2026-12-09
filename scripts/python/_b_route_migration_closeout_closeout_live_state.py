"""Closeout live state."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _observe_live_closeout_inputs(_owner, root_path):
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH, optional=True)
    orig_raw, orig_doc = _owner._read_json(root_path, _owner.ORIGINS_PATH, optional=True)
    cat_raw, cat_doc = _owner._read_json(root_path, _owner.CATALOG_PATH, optional=True)
    sw_rec_raw, sw_rec_doc = _owner._read_json(root_path, _owner.SWITCH_RECORD_PATH, optional=True)
    sw_com_raw, sw_com_doc = _owner._read_json(root_path, _owner.SWITCH_COMMIT_PATH, optional=True)
    ev_raw, ev_doc = _owner._read_json(root_path, _owner.REWARD_EVIDENCE_PATH, optional=True)
    base_raw, base_doc = _owner._read_json(root_path, _owner.REWARD_BASELINE_PATH, optional=True)
    adr_raw = _owner._read_bytes(root_path, _owner.ADR_0040_PATH, optional=True)
    master_raw, master_doc = _owner._read_json(root_path, _owner.a_exit_gate.TRIPLET["master"], optional=True)
    back_raw = _owner._read_bytes(root_path, _owner.a_exit_gate.TRIPLET["back"], optional=True)
    gp_raw = _owner._read_bytes(root_path, _owner.a_exit_gate.TRIPLET["gameplay"], optional=True)
    snap_raw = _owner._read_bytes(root_path, _owner.SNAPSHOT_REL, optional=True)
    snapshot_present = snap_raw is not None

    eg = _owner.a_exit_gate.evaluate_a_exit_eligibility(root_path)
    s510 = _owner.a_revocation.evaluate_story_5_10_completion(root_path)
    obs = _owner.observability.build_b_route_observability_report(root_path)
    sprint = _owner._parse_sprint_status(root_path)
    sdk_info = _owner._check_godot_dotnet_sdk_target(root_path)
    return pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_raw, sw_rec_doc, sw_com_raw, sw_com_doc, ev_raw, ev_doc, base_raw, base_doc, adr_raw, master_raw, master_doc, back_raw, gp_raw, snap_raw, snapshot_present, eg, s510, obs, sprint, sdk_info


def _read_published_story_owner_results(
    _owner, pol_raw, root_path, orig_raw, cat_raw, sw_rec_raw, sw_com_raw, ev_raw, base_raw, adr_raw,
    master_raw, back_raw, gp_raw, snap_raw, eg,
):
    sub_diags: list[dict[str, _owner.Any]] = []
    try:
        _owner.records.published_bundle(root_path, task_join=_owner.commit._task_join(root_path))
        bundle_res: dict[str, _owner.Any] = {"ok": True}
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        sub_diags.append(d)
        bundle_res = {"ok": False, "diagnostics": [d]}

    def _safe_subcall(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            res = fn(*args, **kwargs)
            if not res.get("ok"):
                sub_diags.extend(res.get("diagnostics") or [])
            return res
        except _owner.codec.CodecError as err:
            d = err.diagnostic.to_dict()
            sub_diags.append(d)
            return {"ok": False, "diagnostics": [d]}

    dp_ver = _safe_subcall(_owner.dual_path.verify_reward_dual_path_evidence, root_path)
    ca_ver = _safe_subcall(_owner.alignment.audit_b_route_consumer_alignment, root_path)
    sw_key = _owner.codec.canonical_digest([
        *(None if b is None else _owner.codec.raw_digest(b) for b in (
            pol_raw, orig_raw, cat_raw, sw_rec_raw, sw_com_raw, ev_raw,
            base_raw, adr_raw, master_raw, back_raw, gp_raw, snap_raw,
        )),
        bool(bundle_res.get("ok")),
        bool(dp_ver.get("ok")),
        bool(ca_ver.get("ok")),
    ])
    if sw_key in _owner._SW_VERIFY_CACHE:
        sw_ver = _owner.deepcopy(_owner._SW_VERIFY_CACHE[sw_key])
        if not sw_ver.get("ok"):
            sub_diags.extend(sw_ver.get("diagnostics") or [])
    else:
        sw_ver = _safe_subcall(_owner.default_switch.verify_default_switch, root_path, run_isolated_probes=False)
        _owner._SW_VERIFY_CACHE[sw_key] = _owner.deepcopy(sw_ver)
    a_exit_delivered = bool(
        (root_path / "scripts/python/_b_route_a_exit_gate.py").is_file()
        and (root_path / "scripts/python/check_b_route_a_exit_gate.py").is_file()
        and eg.get("ok") is True
    )
    return sub_diags, bundle_res, dp_ver, ca_ver, sw_ver, a_exit_delivered


def _assemble_live_closeout_state(
    _owner, pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_raw, sw_rec_doc, sw_com_raw,
    sw_com_doc, ev_raw, ev_doc, base_raw, base_doc, adr_raw, master_raw, master_doc, snapshot_present,
    eg, s510, obs, sprint, sdk_info, sub_diags, bundle_res, dp_ver, ca_ver, sw_ver, a_exit_delivered,
):
    return {
        "pol_raw": pol_raw,
        "pol_doc": pol_doc,
        "orig_raw": orig_raw,
        "orig_doc": orig_doc,
        "cat_raw": cat_raw,
        "cat_doc": cat_doc,
        "sw_rec_raw": sw_rec_raw,
        "sw_rec_doc": sw_rec_doc,
        "sw_com_raw": sw_com_raw,
        "sw_com_doc": sw_com_doc,
        "ev_raw": ev_raw,
        "ev_doc": ev_doc,
        "base_raw": base_raw,
        "base_doc": base_doc,
        "adr_raw": adr_raw,
        "master_raw": master_raw,
        "master_doc": master_doc,
        "snapshot_present": snapshot_present,
        "eg": eg,
        "s510": s510,
        "obs": obs,
        "sprint": sprint,
        "sdk_info": sdk_info,
        "bundle_res": bundle_res,
        "sw_ver": sw_ver,
        "dp_ver": dp_ver,
        "ca_ver": ca_ver,
        "sub_diags": sub_diags,
        "a_exit_gate_delivered": a_exit_delivered,
    }


def _collect_live_closeout_state(_owner, root_path: Path) -> dict[str, Any]:
    """Read live governance, Story 5.7-5.10 records, observability invariants, and sprint status."""
    pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_raw, sw_rec_doc, sw_com_raw, sw_com_doc, ev_raw, ev_doc, base_raw, base_doc, adr_raw, master_raw, master_doc, back_raw, gp_raw, snap_raw, snapshot_present, eg, s510, obs, sprint, sdk_info = _observe_live_closeout_inputs(
        _owner, root_path,
    )

    sub_diags, bundle_res, dp_ver, ca_ver, sw_ver, a_exit_delivered = _read_published_story_owner_results(
        _owner, pol_raw, root_path, orig_raw, cat_raw, sw_rec_raw, sw_com_raw, ev_raw, base_raw, adr_raw,
        master_raw, back_raw, gp_raw, snap_raw, eg,
    )

    return _assemble_live_closeout_state(
        _owner, pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_raw, sw_rec_doc,
        sw_com_raw, sw_com_doc, ev_raw, ev_doc, base_raw, base_doc, adr_raw, master_raw, master_doc,
        snapshot_present, eg, s510, obs, sprint, sdk_info, sub_diags, bundle_res, dp_ver, ca_ver, sw_ver,
        a_exit_delivered,
    )
