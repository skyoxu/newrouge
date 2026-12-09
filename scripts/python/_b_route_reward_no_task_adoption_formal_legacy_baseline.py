"""Formal legacy baseline."""

from __future__ import annotations

def _verify_unchanged_gameplay_baseline(_owner, diagnostics, root, strict_pre_3c):
    gameplay_baseline_verified = True
    if strict_pre_3c:
        base_doc, _, _ = _owner._safe_read_json(root, _owner.REWARD_SCOPE_BASELINE_PATH, diagnostics)
        if not isinstance(base_doc, dict):
            gameplay_baseline_verified = False
        else:
            tracked_rows = ((base_doc.get("reuse_gap_map") or {}).get("tracked_file_digests")) or []
            checked_code_files = 0
            for row in tracked_rows:
                if not isinstance(row, dict):
                    continue
                rpath = row.get("path")
                exp_norm = row.get("normalized_digest")
                if type(rpath) is not str or not rpath.startswith(("Game.Core/", "Game.Godot/")):
                    continue
                try:
                    raw_c = _owner._safe_read_bytes(root, rpath, allow_logs=False)
                    act_norm = _owner._normalized_digest(rpath, raw_c)
                    if act_norm != exp_norm:
                        gameplay_baseline_verified = False
                        diagnostics.append(_owner._diag(
                            _owner.codec.ReasonCode.DIGEST_MISMATCH,
                            _owner.codec.Stage.CONTENT,
                            rpath,
                            exp_norm,
                            act_norm,
                            _owner.REWARD_SCOPE_BASELINE_PATH,
                        ))
                    else:
                        checked_code_files += 1
                except (OSError, ValueError, _owner.codec.CodecError) as exc:
                    gameplay_baseline_verified = False
                    diagnostics.append(_owner._diag(
                        _owner._classify_read_exc(exc) if not isinstance(exc, _owner.codec.CodecError) else exc.diagnostic.reason_code,
                        _owner.codec.Stage.PATH,
                        rpath,
                        exp_norm,
                        str(exc)[:200],
                        _owner.REWARD_SCOPE_BASELINE_PATH,
                    ))
            if checked_code_files == 0:
                gameplay_baseline_verified = False
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                    _owner.codec.Stage.CONTENT,
                    _owner.REWARD_SCOPE_BASELINE_PATH,
                    "nonempty Game.Core/** and Game.Godot/** baseline digests",
                    0,
                    _owner.REWARD_SCOPE_BASELINE_PATH,
                ))
    return gameplay_baseline_verified


def _verify_cumulative_manifest_preservation(_owner, diagnostics, root):
    mvg_checks: dict[str, bool] = {}
    for mpath, expected_flow in (
        (_owner.MVG_CRITICAL_PATH, _owner.EXPECTED_LOGICAL_FLOW_KEY),
        (_owner.MVG_FULL_PATH, _owner.EXPECTED_LOGICAL_FLOW_KEY),
        (_owner.MVG_PILOT_PATH, "reward-claim-and-return"),
    ):
        mdoc, _, _ = _owner._safe_read_json(root, mpath, diagnostics)
        found = False
        synonymous_reward_flows: list[str] = []
        if isinstance(mdoc, dict):
            m_flows = [fl for fl in (mdoc.get("flows") or []) if isinstance(fl, dict)]
            found = any(fl.get("id") == expected_flow for fl in m_flows)
            synonymous_reward_flows = [
                str(fl.get("id"))
                for fl in m_flows
                if "reward" in str(fl.get("id") or "").lower() and fl.get("id") != expected_flow
            ]
        mvg_ok = found and not synonymous_reward_flows
        mvg_checks[mpath] = mvg_ok
        if not mvg_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                mpath,
                f"cumulative MVG baseline preserving exact single reward flow '{expected_flow}'",
                {"found": found, "extra_reward_flows": synonymous_reward_flows},
                mpath,
            ))
    return mvg_checks
