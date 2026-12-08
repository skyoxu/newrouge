"""Dual real runtime environment."""

from __future__ import annotations

def _verify_dual_runtime_environment(_owner, diagnostics, env, root):
    os_platform = str(env.get("os_platform") or "")
    godot_ver = str(env.get("godot_version") or "")
    dotnet_ver = str(env.get("dotnet_version") or "")
    env_checks = {
        "windows_os": "windows" in os_platform.lower(),
        "godot_4_5_1": godot_ver.startswith("4.5.1") and env.get("godot_genuine") is True and env.get("godot_bin_kind") == "real_godot",
        "dotnet_genuine": bool(dotnet_ver.strip()) and env.get("dotnet_genuine") is True,
        "real_runtime_not_protocol_fixture": env.get("protocol_fixture_only") is False and env.get("evidence_authenticity") == "real_runtime",
        "run1_passed_and_runtime_verified": env.get("run1_automated_scope_passed") is True and env.get("run1_runtime_verified") is True,
        "run2_passed_and_runtime_verified": env.get("run2_automated_scope_passed") is True and env.get("run2_runtime_verified") is True,
        "challenge_input_disconnect_proof": env.get("run1_challenge_input_passed") is True,
        "snapshot_digest_valid": _owner._is_strict_hex64(env.get("snapshot_digest")),
    }
    failed_env = [k for k, v in env_checks.items() if not v]
    if failed_env:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "environment_and_snapshot",
            "genuine Windows + Godot 4.5.1 Mono + .NET SDK real runtime with --challenge-input proof",
            {"failed_checks": failed_env, "os_platform": os_platform, "godot_version": godot_ver, "protocol_fixture_only": env.get("protocol_fixture_only")},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    digest_info = _owner._verify_tracked_digests(root, env, diagnostics)
    return env_checks, digest_info


def _detect_dual_path_production_hooks(_owner, diagnostics, root):
    prod_hits: dict[str, list[str]] = {}
    main_gd = _owner.reward_core._safe_read_text(root, _owner.reward_adapter.MAIN_GD_PATH, diagnostics)
    reward_gd = _owner.reward_core._safe_read_text(root, _owner.reward_adapter.REWARD_GD_PATH, diagnostics)
    adapter_cs = _owner.reward_core._safe_read_text(root, _owner.reward_adapter.THIN_ADAPTER_PATH, diagnostics)
    if main_gd is not None:
        h = _owner.reward_adapter._find_gd_production_forbidden_hits(main_gd, allow_snapshot_def=True)
        if h:
            prod_hits[_owner.reward_adapter.MAIN_GD_PATH] = h
    if reward_gd is not None:
        h = _owner.reward_adapter._find_gd_production_forbidden_hits(reward_gd, allow_snapshot_def=False)
        if h:
            prod_hits[_owner.reward_adapter.REWARD_GD_PATH] = h
    if adapter_cs is not None:
        clean_adapter = _owner.reward_continue._strip_cs_comments_safe(adapter_cs)
        h = _owner.reward_continue._find_cs_production_forbidden_hits(clean_adapter, allow_fortest_decls=False)
        if h:
            prod_hits[_owner.reward_adapter.THIN_ADAPTER_PATH] = h
    if prod_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "reward_production_decoupling",
            "zero production *ForTest or mutable dictionary backdoors",
            prod_hits,
            _owner.reward_adapter.REWARD_GD_PATH,
        ))
    return prod_hits
