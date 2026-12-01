"""Read-only Story 5.7 Windows real-input Reward dual-path evidence verifier.

Verifies all seven Story 5.7 acceptance criteria from committed formal B-route
records, docs/planning/b-route/reward-dual-path-evidence.v1.json, tracked
Reward gameplay/scene/contract/test/manifest files, and optional local Windows
VerificationScope and coverage-receipt.json artifacts without mutating any
repository file.
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True

import _b_route_codec as codec
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_reward_continue_recovery as reward_continue
import _b_route_reward_core_commands as reward_core
import _b_route_reward_thin_adapter as reward_adapter

SCHEMA_VERSION = "newrouge.b-route-reward-dual-path-verify.v1"
EVIDENCE_SCHEMA_VERSION = "newrouge.b-route-reward-dual-path-evidence.v1"
STORY_KEY_ID = "5-7"

DEFAULT_PLAN_ID = reward_core.DEFAULT_PLAN_ID
EXPECTED_PRODUCER_TASK_ID = reward_core.EXPECTED_PRODUCER_TASK_ID
EXPECTED_CONSUMER_TASK_ID = reward_core.EXPECTED_CONSUMER_TASK_ID
EXPECTED_FLOW_ID = reward_core.EXPECTED_FLOW_ID
EXPECTED_LOGICAL_FLOW_KEY = reward_core.EXPECTED_LOGICAL_FLOW_KEY
EXPECTED_LEGACY_REFERENCE_TASKS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
EXPECTED_EVIDENCE_PATH = "docs/planning/b-route/reward-dual-path-evidence.v1.json"
MANUAL_SIGNOFF_ID = "manual:reward-visual-and-feel-signoff"
POST_58_SWITCH_COMMIT_REL = "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"

REQUIRED_AC_BR_IDS: tuple[str, ...] = tuple(f"AC-BR-{idx:02d}" for idx in range(1, 24))
MANUAL_PENDING_AC_BR_IDS: frozenset[str] = frozenset({"AC-BR-10", "AC-BR-13", "AC-BR-18", "AC-BR-21"})

REQUIRED_SEVEN_DIMENSIONS: tuple[str, ...] = (
    "preparation_mode",
    "input_mode",
    "production_command_and_observed_outcome",
    "runtime_environment",
    "relevant_inputs_and_snapshot",
    "raw_reports",
    "stability_and_tier_classification",
)

REQUIRED_STABILITY_CLASSES: tuple[str, ...] = (
    "planning_stability",
    "apply_idempotency",
    "reward_business_idempotency",
)

REQUIRED_SIX_EVIDENCE_CLASSES: tuple[str, ...] = (
    "fixture_setup",
    "static_wiring_and_compile",
    "scene_method",
    "engine_action_input",
    "os_mouse_uncovered",
    "human_visual_and_feel_pending",
)

REQUIRED_LINEAGE_COMMITS: tuple[str, ...] = (
    "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json",
    "docs/planning/b-route/commits/OP-reward-53-3c-20261128.json",
    "docs/planning/b-route/commits/OP-reward-53-ch4-20261128.json",
    "docs/planning/b-route/commits/OP-reward-53-s5-20261128.json",
    "docs/planning/b-route/commits/OP-reward-57-ch4-20261130.json",
    "docs/planning/b-route/commits/OP-reward-57-s5-20261130.json",
)

REQUIRED_BINDING_REVISIONS: tuple[int, ...] = (1, 2, 3, 4, 5)

REQUIRED_TRACKED_SEALED_FILES: tuple[str, ...] = (
    "Game.Core/Services/Reward/RewardProductionStateOwner.cs",
    "Game.Core/Services/Reward/RewardPresentationSnapshot.cs",
    "Game.Core/Services/Reward/RewardProductionCommandService.cs",
    "Game.Godot/Scenes/Reward.tscn",
    "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs",
    "Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs",
    "Game.Godot/Scripts/RewardScene.gd",
    "Game.Godot/Scripts/Main.gd",
    "Game.Godot/Scripts/UI/MainMenu.cs",
    "docs/testing/mvg/m1-critical.json",
    "docs/testing/mvg/m1-full.json",
    "docs/testing/mvg/reward-pilot.json",
    f"docs/planning/b-route/plans/{DEFAULT_PLAN_ID}/1.json",
    f"docs/planning/b-route/bindings/{DEFAULT_PLAN_ID}/5.json",
)

REQUIRED_RECOVERY_LOCATOR_KEYS: tuple[str, ...] = (
    "policy",
    "catalog",
    "task_origins",
    "active_plan",
    "active_stage5_binding",
    "verification_scope",
    "run1_receipt",
    "run2_receipt",
    "chapter7_slice",
    "flow_verdict",
    "observability_report",
)

_TRIVIAL_APPLICABILITY_TOKENS: frozenset[str] = frozenset({
    "n/a",
    "na",
    "none",
    "null",
    "skip",
    "skipped",
    "todo",
    "tbd",
    "waive",
    "waived",
    "pass",
    "ok",
})

_FORBIDDEN_BLANKET_CLAIM_RE = re.compile(
    r"(?:\b302\s+script\s+tests?\b|\b302\s+tests?\b|302项|\bprotocol\s+fixture\s+proves\s+runtime\b|\bfake\s+runner\s+proves\s+runtime\b)",
    re.IGNORECASE,
)

_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

STATIC_INVARIANTS: dict[str, bool] = {
    "protocol_fixture_only": False,
    "windows_os_proves_os_mouse_input": False,
    "manual_pending": True,
    "flow_completed": False,
    "cumulative_full_mvg_completed": False,
    "publish_pointer_mutated": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _is_nonempty_str(val: Any) -> bool:
    return type(val) is str and bool(val.strip())


def _is_strict_hex64(val: Any) -> bool:
    return type(val) is str and (_HEX64_RE.fullmatch(val) is not None or _SHA256_RE.fullmatch(val) is not None)


def _strip_hash_anchor(rel: str) -> str:
    return rel.split("#", 1)[0].replace("\\", "/")


def _check_path_ancestors_no_reparse(path: Path) -> None:
    cur = path.absolute()
    chain: list[Path] = []
    while True:
        chain.append(cur)
        if cur.parent == cur:
            break
        cur = cur.parent
    for node in reversed(chain):
        if os.path.lexists(node):
            inventory.no_reparse(node)


def _resolve_optional_log_json(
    root: Path,
    rel: str,
    arg_name: str,
    diagnostics: list[dict[str, Any]],
) -> tuple[str, dict[str, Any] | None]:
    try:
        norm, _ = reward_continue._validate_optional_report_path(
            root,
            rel,
            arg_name,
            allowed_suffixes=(".json",),
        )
    except codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = str(rel)
        if d.get("resume_ref") is None:
            d["resume_ref"] = str(rel)
        diagnostics.append(d)
        return str(rel), None
    except (OSError, ValueError) as exc:
        diagnostics.append(_diag(
            reward_core._classify_read_exc(exc),
            codec.Stage.PATH,
            str(rel),
            "readable non-reparse logs/**/*.json report",
            str(exc)[:200],
            str(rel),
        ))
        return str(rel), None
    parsed = reward_core._safe_read_json(root, norm, diagnostics, allow_logs=True)
    if parsed is not None and type(parsed) is not dict:
        diagnostics.append(_diag(
            codec.ReasonCode.INVALID_TYPE,
            codec.Stage.SCHEMA,
            norm,
            "JSON object",
            type(parsed).__name__,
            norm,
        ))
        return norm, None
    return norm, parsed


def _normalize_report_path_to_rel(
    root: Path,
    raw_path: Any,
    diagnostics: list[dict[str, Any]],
    entity_id: str,
    *,
    receipt_dir_rel: str | None = None,
) -> str | None:
    if not _is_nonempty_str(raw_path):
        diagnostics.append(_diag(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            entity_id,
            "nonempty safe path under logs/**",
            raw_path,
            entity_id,
        ))
        return None
    text = str(raw_path).strip()
    try:
        candidate = Path(text)
        if candidate.is_absolute():
            if ".." in candidate.parts:
                raise ValueError(f"parent traversal not allowed: {text}")
            _check_path_ancestors_no_reparse(candidate)
            rel_posix = candidate.resolve(strict=False).relative_to(root.resolve()).as_posix()
        else:
            norm = text.replace("\\", "/")
            if norm.startswith("/") or any(part == ".." for part in norm.split("/")):
                raise ValueError(f"unsafe relative report path: {text}")
            while norm.startswith("./"):
                norm = norm.removeprefix("./")
            if not norm.startswith("logs/") and receipt_dir_rel:
                norm = f"{receipt_dir_rel.rstrip('/')}/{norm}"
            rel_posix = norm
        if not rel_posix.startswith("logs/"):
            raise ValueError(f"report path escapes logs/**: {rel_posix}")
        target = reward_core._safe_path(root, rel_posix, allow_logs=True)
        resolved_rel = target.resolve(strict=False).relative_to(root.resolve()).as_posix()
        if not resolved_rel.startswith("logs/"):
            raise ValueError(f"resolved report path escapes logs/**: {resolved_rel}")
        return resolved_rel
    except (OSError, ValueError, codec.CodecError) as exc:
        if isinstance(exc, codec.CodecError):
            d = exc.diagnostic.to_dict()
            if d.get("entity_id") is None:
                d["entity_id"] = entity_id
            diagnostics.append(d)
        else:
            diagnostics.append(_diag(
                codec.ReasonCode.UNSAFE_PATH,
                codec.Stage.PATH,
                entity_id,
                "contained non-reparse report path under logs/**",
                str(exc)[:200],
                text,
            ))
        return None


def _reverify_xml_or_trx_under_logs(
    root: Path,
    rel: str,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        target = reward_core._safe_path(root, rel, allow_logs=True)
        if not os.path.lexists(target) or not target.is_file():
            diagnostics.append(_diag(
                codec.ReasonCode.FILE_NOT_FOUND,
                codec.Stage.PATH,
                rel,
                "existing regular raw .trx/.xml test report referenced by coverage-receipt.json",
                "missing",
                rel,
            ))
            return {"path": rel, "ok": False}
        info = reward_continue._parse_optional_test_report(
            root,
            rel,
            "raw_test_report",
            allowed_suffixes=(".trx", ".xml"),
            required_suite_name=None,
            diagnostics=diagnostics,
        )
    except codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = rel
        diagnostics.append(d)
        return {"path": rel, "ok": False}
    except (OSError, ValueError) as exc:
        diagnostics.append(_diag(
            reward_core._classify_read_exc(exc),
            codec.Stage.PATH,
            rel,
            "readable non-reparse .trx/.xml test report",
            str(exc)[:200],
            rel,
        ))
        return {"path": rel, "ok": False}
    tests_count = int(info.get("tests") or 0)
    passed = info.get("status") == "passed" and tests_count > 0
    if not passed and info.get("status") == "passed":
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            rel,
            "nonempty raw .trx/.xml test report with tests > 0",
            {"tests": tests_count},
            rel,
        ))
    return {"path": rel, "ok": passed, "tests": tests_count}


def _inspect_live_policy_and_switch_boundary(
    root: Path,
    policy_doc: dict[str, Any] | None,
    catalog_doc: dict[str, Any] | None,
    diagnostics: list[dict[str, Any]],
) -> tuple[bool, dict[str, Any]]:
    default_route = None
    a_write_allowed = None
    if isinstance(policy_doc, dict) and isinstance(policy_doc.get("switch_boundary"), dict):
        sb = policy_doc["switch_boundary"]
        default_route = sb.get("default_route")
        a_write_allowed = sb.get("a_write_allowed")

    policy_raw_digest: str | None = None
    try:
        policy_raw = reward_core._safe_read_bytes(root, "docs/planning/b-route/policy.v1.json", allow_logs=False)
        policy_raw_digest = codec.raw_digest(policy_raw)
    except (OSError, ValueError):
        policy_raw_digest = None

    switch_commit_valid = False
    switch_commit_digest: str | None = None
    try:
        commit_path = reward_core._safe_path(root, POST_58_SWITCH_COMMIT_REL, allow_logs=False)
        if os.path.lexists(commit_path):
            if not commit_path.is_file():
                diagnostics.append(_diag(
                    codec.ReasonCode.UNSAFE_PATH,
                    codec.Stage.PATH,
                    POST_58_SWITCH_COMMIT_REL,
                    "regular non-reparse Story 5.8 switch commit JSON",
                    "not_a_regular_file",
                    POST_58_SWITCH_COMMIT_REL,
                ))
            else:
                commit_raw = commit_path.read_bytes()
                commit_doc = codec.strict_json_loads(commit_raw)
                if isinstance(commit_doc, dict) and commit_doc.get("operation_id") == "OP-b-route-default-switch-58":
                    switch_commit_valid = True
                    switch_commit_digest = codec.raw_digest(commit_raw)
                else:
                    diagnostics.append(_diag(
                        codec.ReasonCode.SCHEMA_MISMATCH,
                        codec.Stage.CONTENT,
                        POST_58_SWITCH_COMMIT_REL,
                        "JSON object with operation_id='OP-b-route-default-switch-58'",
                        commit_doc.get("operation_id") if isinstance(commit_doc, dict) else type(commit_doc).__name__,
                        POST_58_SWITCH_COMMIT_REL,
                    ))
    except (OSError, ValueError, codec.CodecError) as exc:
        if isinstance(exc, codec.CodecError):
            diagnostics.append(exc.diagnostic.to_dict())
        else:
            diagnostics.append(_diag(
                reward_core._classify_read_exc(exc),
                codec.Stage.PATH,
                POST_58_SWITCH_COMMIT_REL,
                "readable non-reparse Story 5.8 switch commit JSON",
                str(exc)[:200],
                POST_58_SWITCH_COMMIT_REL,
            ))

    policy_ref_digest_matches = False
    scope_head_matches = False
    if isinstance(catalog_doc, dict):
        pref = catalog_doc.get("policy_ref")
        if (
            isinstance(pref, dict)
            and policy_raw_digest is not None
            and pref.get("digest") == policy_raw_digest
        ):
            policy_ref_digest_matches = True
        for sh in catalog_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            if sh.get("scope_id") != "policy:default":
                continue
            rref = sh.get("receipt_ref")
            if (
                isinstance(rref, dict)
                and rref.get("path") == POST_58_SWITCH_COMMIT_REL
                and switch_commit_digest is not None
                and rref.get("digest") == switch_commit_digest
            ):
                scope_head_matches = True
                break

    governed_switch_valid = switch_commit_valid and policy_ref_digest_matches and scope_head_matches

    if default_route == "A":
        default_b_enabled = False
    elif default_route == "B":
        if governed_switch_valid:
            default_b_enabled = True
        else:
            default_b_enabled = False
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "docs/planning/b-route/policy.v1.json",
                "default_route='A' pre-5.8 or governed post-5.8 OP-b-route-default-switch-58 commit matching catalog policy_ref.digest and policy:default scope_head receipt_ref.digest",
                {
                    "default_route": default_route,
                    "switch_commit_valid": switch_commit_valid,
                    "policy_ref_digest_matches": policy_ref_digest_matches,
                    "scope_head_matches": scope_head_matches,
                },
                "docs/planning/b-route/policy.v1.json",
            ))
    else:
        default_b_enabled = False
        diagnostics.append(_diag(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.CONTENT,
            "docs/planning/b-route/policy.v1.json",
            "switch_boundary.default_route in {'A', 'B'}",
            default_route,
            "docs/planning/b-route/policy.v1.json",
        ))

    return default_b_enabled, {
        "default_route": default_route,
        "a_write_allowed": a_write_allowed,
        "default_b_enabled": default_b_enabled,
        "post_58_switch_commit_present": governed_switch_valid,
    }


def _verify_tracked_digests(
    root: Path,
    env_doc: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    sealed = env_doc.get("tracked_file_digests")
    if not isinstance(sealed, dict) or not sealed:
        diagnostics.append(_diag(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.CONTENT,
            "tracked_file_digests",
            "nonempty map of repo-relative tracked paths to sha256 raw digests",
            type(sealed).__name__,
            EXPECTED_EVIDENCE_PATH,
        ))
        return {"verified_count": 0, "mismatches": ["missing_tracked_file_digests"], "ok": False}

    missing_required = [p for p in REQUIRED_TRACKED_SEALED_FILES if p not in sealed]
    if missing_required:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            "tracked_file_digests",
            list(REQUIRED_TRACKED_SEALED_FILES),
            {"missing_required": missing_required},
            EXPECTED_EVIDENCE_PATH,
        ))

    mismatches: list[str] = []
    verified_count = 0
    for rel, expected_digest in sorted(sealed.items()):
        if not _is_nonempty_str(rel) or rel.startswith("logs/") or not _is_nonempty_str(expected_digest) or not _SHA256_RE.fullmatch(expected_digest):
            mismatches.append(f"invalid_entry:{rel}")
            diagnostics.append(_diag(
                codec.ReasonCode.SCHEMA_MISMATCH,
                codec.Stage.CONTENT,
                str(rel),
                "non-logs repo-relative path with sha256:<64-hex> digest",
                expected_digest,
                EXPECTED_EVIDENCE_PATH,
            ))
            continue
        try:
            raw = reward_core._safe_read_bytes(root, rel, allow_logs=False)
            actual = codec.raw_digest(raw)
        except (OSError, ValueError) as exc:
            mismatches.append(f"unreadable:{rel}")
            diagnostics.append(_diag(
                reward_core._classify_read_exc(exc),
                codec.Stage.PATH,
                rel,
                expected_digest,
                str(exc)[:200],
                rel,
            ))
            continue
        if actual != expected_digest:
            mismatches.append(f"digest_mismatch:{rel}")
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                rel,
                expected_digest,
                actual,
                rel,
            ))
            continue
        verified_count += 1

    return {
        "verified_count": verified_count,
        "sealed_count": len(sealed),
        "missing_required": missing_required,
        "mismatches": mismatches,
        "ok": (not missing_required) and (not mismatches),
    }


def _verify_ac1(
    root: Path,
    evidence: dict[str, Any],
    loaded_receipts: list[tuple[str, dict[str, Any]]],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    env = evidence.get("environment_and_snapshot")
    if not isinstance(env, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "environment_and_snapshot", "object", type(env).__name__, EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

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
        "snapshot_digest_valid": _is_strict_hex64(env.get("snapshot_digest")),
    }
    failed_env = [k for k, v in env_checks.items() if not v]
    if failed_env:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "environment_and_snapshot",
            "genuine Windows + Godot 4.5.1 Mono + .NET SDK real runtime with --challenge-input proof",
            {"failed_checks": failed_env, "os_platform": os_platform, "godot_version": godot_ver, "protocol_fixture_only": env.get("protocol_fixture_only")},
            EXPECTED_EVIDENCE_PATH,
        ))

    digest_info = _verify_tracked_digests(root, env, diagnostics)

    # Verify zero production *ForTest backdoor in RewardScene.gd, Main.gd, RewardSceneThinAdapter.cs
    prod_hits: dict[str, list[str]] = {}
    main_gd = reward_core._safe_read_text(root, reward_adapter.MAIN_GD_PATH, diagnostics)
    reward_gd = reward_core._safe_read_text(root, reward_adapter.REWARD_GD_PATH, diagnostics)
    adapter_cs = reward_core._safe_read_text(root, reward_adapter.THIN_ADAPTER_PATH, diagnostics)
    if main_gd is not None:
        h = reward_adapter._find_gd_production_forbidden_hits(main_gd, allow_snapshot_def=True)
        if h:
            prod_hits[reward_adapter.MAIN_GD_PATH] = h
    if reward_gd is not None:
        h = reward_adapter._find_gd_production_forbidden_hits(reward_gd, allow_snapshot_def=False)
        if h:
            prod_hits[reward_adapter.REWARD_GD_PATH] = h
    if adapter_cs is not None:
        clean_adapter = reward_continue._strip_cs_comments_safe(adapter_cs)
        h = reward_continue._find_cs_production_forbidden_hits(clean_adapter, allow_fortest_decls=False)
        if h:
            prod_hits[reward_adapter.THIN_ADAPTER_PATH] = h
    if prod_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "reward_production_decoupling",
            "zero production *ForTest or mutable dictionary backdoors",
            prod_hits,
            reward_adapter.REWARD_GD_PATH,
        ))

    receipt_runtime_checks: list[dict[str, Any]] = []
    raw_report_reverified_count = 0
    total_engine_input_tests = 0
    challenge_verified_in_receipt = False
    for rec_rel, rec_doc in loaded_receipts:
        rec_dir_rel = rec_rel.rsplit("/", 1)[0] if "/" in rec_rel else ""
        r_env = rec_doc.get("environment") if isinstance(rec_doc.get("environment"), dict) else {}
        r_pf = r_env.get("protocol_fixture_only")
        r_rt = rec_doc.get("runtime_verified")
        r_auth = r_env.get("evidence_authenticity")
        r_status = rec_doc.get("status")
        r_auto = rec_doc.get("automated_scope_passed")
        r_si = rec_doc.get("state_isolation") if isinstance(rec_doc.get("state_isolation"), dict) else {}
        if r_pf is True and r_rt is True:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                rec_rel,
                "protocol_fixture_only=true must NEVER claim runtime_verified=true",
                {"protocol_fixture_only": r_pf, "runtime_verified": r_rt},
                rec_rel,
            ))
        if (
            r_status != "passed"
            or r_auto is not True
            or r_pf is not False
            or r_rt is not True
            or r_auth != "real_runtime"
            or r_si.get("pollution_detected") is not False
            or r_si.get("per_test_dirs_isolated") is not True
            or r_env.get("godot_genuine") is not True
            or r_env.get("dotnet_genuine") is not True
            or "windows" not in str(r_env.get("os_platform") or "").lower()
            or not str(r_env.get("godot_version") or "").startswith("4.5.1")
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                rec_rel,
                "passed real Windows + Godot 4.5.1 + .NET receipt with automated_scope_passed=true, runtime_verified=true, pollution_detected=false",
                {
                    "status": r_status,
                    "automated_scope_passed": r_auto,
                    "protocol_fixture_only": r_pf,
                    "runtime_verified": r_rt,
                    "evidence_authenticity": r_auth,
                    "state_isolation": r_si,
                    "godot_version": r_env.get("godot_version"),
                },
                rec_rel,
            ))

        exec_tests = rec_doc.get("executed_tests")
        if not isinstance(exec_tests, list) or not exec_tests:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                f"{rec_rel}:executed_tests",
                "nonempty executed_tests list in coverage-receipt.json",
                exec_tests,
                rec_rel,
            ))
            exec_tests = []

        engine_input_tests = 0
        for idx_t, test_entry in enumerate(exec_tests):
            if not isinstance(test_entry, dict):
                diagnostics.append(_diag(
                    codec.ReasonCode.SCHEMA_MISMATCH,
                    codec.Stage.CONTENT,
                    f"{rec_rel}:executed_tests[{idx_t}]",
                    "dict test entry",
                    type(test_entry).__name__,
                    rec_rel,
                ))
                continue
            tid = str(test_entry.get("id") or "")
            status = test_entry.get("status")
            failed_c = test_entry.get("failed_cases", 0)
            skipped_c = test_entry.get("skipped_cases", 0)
            passed_c = test_entry.get("passed_cases", 0)
            if status != "passed" or failed_c != 0 or skipped_c != 0 or (type(passed_c) is not int or passed_c <= 0):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{rec_rel}:{tid}",
                    "passed test entry with passed_cases>0, failed_cases=0, skipped_cases=0",
                    {"status": status, "passed_cases": passed_c, "failed_cases": failed_c, "skipped_cases": skipped_c},
                    rec_rel,
                ))
            if test_entry.get("evidence_level") == "engine-input":
                engine_input_tests += 1
                total_engine_input_tests += 1
                ia = test_entry.get("input_authenticity")
                if not isinstance(ia, dict) or ia.get("valid") is not True or ia.get("player_action_input_detected") is not True:
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.CONTENT,
                        f"{rec_rel}:{tid}",
                        "engine-input test with input_authenticity.valid=true and player_action_input_detected=true",
                        ia,
                        rec_rel,
                    ))
            rpaths = test_entry.get("report_paths")
            if not isinstance(rpaths, list) or not rpaths:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{rec_rel}:{tid}:report_paths",
                    "nonempty report_paths referencing raw test reports",
                    rpaths,
                    rec_rel,
                ))
                continue
            trx_xml_reverified_for_test = 0
            for rp in rpaths:
                rel_rp = _normalize_report_path_to_rel(
                    root, rp, diagnostics, f"{rec_rel}:{tid}:report_paths", receipt_dir_rel=rec_dir_rel
                )
                if not rel_rp:
                    continue
                if rel_rp.endswith((".trx", ".xml")):
                    rev = _reverify_xml_or_trx_under_logs(root, rel_rp, diagnostics)
                    if rev.get("ok"):
                        raw_report_reverified_count += 1
                        trx_xml_reverified_for_test += 1
                else:
                    try:
                        rp_target = reward_core._safe_path(root, rel_rp, allow_logs=True)
                        if not os.path.lexists(rp_target) or not rp_target.is_file():
                            diagnostics.append(_diag(
                                codec.ReasonCode.FILE_NOT_FOUND,
                                codec.Stage.PATH,
                                rel_rp,
                                "existing regular report file referenced by coverage-receipt.json",
                                "missing",
                                rel_rp,
                            ))
                    except (OSError, ValueError) as exc:
                        diagnostics.append(_diag(
                            reward_core._classify_read_exc(exc),
                            codec.Stage.PATH,
                            rel_rp,
                            "safe non-reparse report path",
                            str(exc)[:200],
                            rel_rp,
                        ))
            needs_trx_or_xml = (
                test_entry.get("kind") in {"dotnet", "gdunit"}
                or test_entry.get("evidence_level") in {"domain-xunit", "domain-integration", "engine-input", "scene-method", "godot-gdunit"}
            )
            if needs_trx_or_xml and trx_xml_reverified_for_test == 0:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{rec_rel}:{tid}:report_paths",
                    "at least one passing re-verified .trx/.xml report for dotnet/gdunit test",
                    rpaths,
                    rec_rel,
                ))

        challenges = rec_doc.get("challenges")
        if isinstance(challenges, list) and challenges:
            if all(isinstance(c, dict) and c.get("defect_detected") is True for c in challenges):
                challenge_verified_in_receipt = True
            else:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{rec_rel}:challenges",
                    "passing --challenge-input disconnected-binding negative proof with defect_detected=true",
                    challenges,
                    rec_rel,
                ))

        receipt_runtime_checks.append({
            "receipt_path": rec_rel,
            "manifest": rec_doc.get("manifest"),
            "engine_input_tests": engine_input_tests,
            "runtime_verified": r_rt,
            "protocol_fixture_only": r_pf,
        })

    if loaded_receipts and total_engine_input_tests == 0:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "receipts:engine_input",
            "at least one passed engine-input test across supplied receipts",
            0,
            loaded_receipts[0][0],
        ))
    if loaded_receipts and not challenge_verified_in_receipt:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "receipts:challenges",
            "at least one supplied receipt containing --challenge-input negative probe with defect_detected=true",
            "missing_challenge_input_proof",
            loaded_receipts[0][0],
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "environment_checks": env_checks,
        "tracked_digests": digest_info,
        "production_forbidden_hits": prod_hits,
        "supplied_receipt_checks": receipt_runtime_checks,
        "raw_trx_xml_reverified_count": raw_report_reverified_count,
    }


def _verify_ac2(
    root: Path,
    plan_id: str,
    evidence: dict[str, Any],
    catalog_doc: dict[str, Any] | None,
    origins_doc: dict[str, Any] | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    lineage = evidence.get("dual_path_lineage")
    if not isinstance(lineage, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "dual_path_lineage", "object", type(lineage).__name__, EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    if lineage.get("plan_id") != plan_id or lineage.get("single_flow_id") != EXPECTED_FLOW_ID or lineage.get("logical_flow_key") != EXPECTED_LOGICAL_FLOW_KEY:
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.CONTENT,
            "dual_path_lineage",
            {"plan_id": plan_id, "single_flow_id": EXPECTED_FLOW_ID, "logical_flow_key": EXPECTED_LOGICAL_FLOW_KEY},
            {"plan_id": lineage.get("plan_id"), "single_flow_id": lineage.get("single_flow_id"), "logical_flow_key": lineage.get("logical_flow_key")},
            EXPECTED_EVIDENCE_PATH,
        ))

    for flag_name, expected_val in (
        ("old_done_covers_new_obligations", False),
        ("synonymous_duplicate_tasks_created", False),
        ("duplicate_apply_used_to_prove_two_paths", False),
    ):
        if lineage.get(flag_name) is not expected_val:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"dual_path_lineage.{flag_name}", expected_val, lineage.get(flag_name), EXPECTED_EVIDENCE_PATH))

    p1 = lineage.get("path_1_zero_task_formal_adoption")
    if not isinstance(p1, dict) or p1.get("operation_id") != "OP-reward-52-adopt-20261126" or p1.get("change_tasks_present_at_adoption") != 0 or p1.get("change_readiness_present_at_adoption") is not False or p1.get("fake_witness_tasks_created") is not False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "path_1_zero_task_formal_adoption",
            "Story 5.2 OP-reward-52-adopt-20261126 with 0 change Tasks, readiness=false, fake_witness_tasks_created=false",
            p1,
            EXPECTED_EVIDENCE_PATH,
        ))

    p2 = lineage.get("path_2_mature_flow_incremental_undertaking")
    ops = p2.get("governed_operations") if isinstance(p2, dict) else None
    recorded_ops = {o.get("operation_id") for o in (ops or []) if isinstance(o, dict)}
    required_p2_ops = {
        "OP-reward-53-3c-20261128",
        "OP-reward-53-ch4-20261128",
        "OP-reward-53-s5-20261128",
        "OP-reward-57-ch4-20261130",
        "OP-reward-57-s5-20261130",
    }
    if not required_p2_ops.issubset(recorded_ops):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            "path_2_mature_flow_incremental_undertaking",
            sorted(required_p2_ops),
            sorted(recorded_ops),
            EXPECTED_EVIDENCE_PATH,
        ))

    # Verify committed formal records on disk
    commits_verified: list[str] = []
    for c_rel in REQUIRED_LINEAGE_COMMITS:
        cdoc = reward_core._safe_read_json(root, c_rel, diagnostics)
        expected_op_id = Path(c_rel).stem
        if not isinstance(cdoc, dict):
            continue
        if cdoc.get("operation_id") != expected_op_id:
            diagnostics.append(_diag(
                codec.ReasonCode.MAPPING_MISMATCH,
                codec.Stage.CONTENT,
                c_rel,
                expected_op_id,
                cdoc.get("operation_id"),
                c_rel,
            ))
            continue
        commits_verified.append(c_rel)

    plan_doc = reward_core._safe_read_json(root, f"docs/planning/b-route/plans/{plan_id}/1.json", diagnostics)
    plan_flows = (((plan_doc or {}).get("definitions") or {}).get("flows") or []) if isinstance(plan_doc, dict) else []
    plan_flow_ids = [f.get("id") for f in plan_flows if isinstance(f, dict)]
    if plan_flow_ids != [EXPECTED_FLOW_ID]:
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.CONTENT,
            f"docs/planning/b-route/plans/{plan_id}/1.json",
            [EXPECTED_FLOW_ID],
            plan_flow_ids,
            f"docs/planning/b-route/plans/{plan_id}/1.json",
        ))

    bindings_verified: list[int] = []
    for rev in REQUIRED_BINDING_REVISIONS:
        b_rel = f"docs/planning/b-route/bindings/{plan_id}/{rev}.json"
        bdoc = reward_core._safe_read_json(root, b_rel, diagnostics)
        if not isinstance(bdoc, dict):
            continue
        if bdoc.get("binding_revision") != rev:
            diagnostics.append(_diag(
                codec.ReasonCode.MAPPING_MISMATCH,
                codec.Stage.CONTENT,
                b_rel,
                rev,
                bdoc.get("binding_revision"),
                b_rel,
            ))
            continue
        bindings_verified.append(rev)

    # Verify catalog points to active binding rev >= 5
    catalog_active_revs: list[int] = []
    if isinstance(catalog_doc, dict):
        for sh in catalog_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            for bref in sh.get("binding_refs") or []:
                if isinstance(bref, dict) and bref.get("entity_id") == plan_id and type(bref.get("revision")) is int:
                    catalog_active_revs.append(bref["revision"])
    if not catalog_active_revs or max(catalog_active_revs) < 5:
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.CONTENT,
            "docs/planning/b-route/catalog.v1.json",
            f"active binding revision >= 5 for {plan_id}",
            catalog_active_revs,
            "docs/planning/b-route/catalog.v1.json",
        ))

    # Verify task-origins.v1.json binds 134/135 to plan_id & rev >= 5
    origins_by_id: dict[int, dict[str, Any]] = {}
    if isinstance(origins_doc, dict):
        for rec in origins_doc.get("tasks") or []:
            if isinstance(rec, dict) and type(rec.get("task_id")) is int:
                origins_by_id[rec["task_id"]] = rec
    for tid in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
        rec = origins_by_id.get(tid)
        prefs = [r.get("entity_id") for r in (rec.get("plan_refs") or []) if isinstance(r, dict)] if isinstance(rec, dict) else []
        brevs = [r.get("revision") for r in (rec.get("binding_refs") or []) if isinstance(r, dict) and r.get("entity_id") == plan_id] if isinstance(rec, dict) else []
        if not (isinstance(rec, dict) and plan_id in prefs and any(type(rv) is int and rv >= 5 for rv in brevs)):
            diagnostics.append(_diag(
                codec.ReasonCode.MAPPING_MISMATCH,
                codec.Stage.CONTENT,
                f"task_{tid}_origin",
                f"B-route origin for {plan_id} with binding revision >= 5",
                rec,
                "docs/planning/b-route/task-origins.v1.json",
            ))

    # Verify tasks.json preserves legacy tasks and 134/135 without fake witness tasks
    tasks_doc = reward_core._safe_read_json(root, ".taskmaster/tasks/tasks.json", diagnostics)
    master_tasks = ((tasks_doc or {}).get("master") or {}).get("tasks") if isinstance(tasks_doc, dict) else None
    master_ids: set[int] = set()
    witness_hits: list[int] = []
    if isinstance(master_tasks, list):
        for t in master_tasks:
            if not isinstance(t, dict):
                continue
            raw_id = t.get("id")
            tid = raw_id if type(raw_id) is int else (int(raw_id) if type(raw_id) is str and raw_id.isdigit() else None)
            if tid is not None:
                master_ids.add(tid)
                if tid >= EXPECTED_PRODUCER_TASK_ID:
                    title_lower = str(t.get("title") or "").lower()
                    if "witness" in title_lower or "placeholder" in title_lower:
                        witness_hits.append(tid)
    missing_tasks = [t for t in (*EXPECTED_LEGACY_REFERENCE_TASKS, EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID) if t not in master_ids]
    if missing_tasks or witness_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            ".taskmaster/tasks/tasks.json",
            "preserved legacy [61,83,84,85,114,115,128] + B tasks [134,135] with zero fake witness tasks",
            {"missing_tasks": missing_tasks, "witness_hits": witness_hits},
            ".taskmaster/tasks/tasks.json",
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "commits_verified": commits_verified,
        "bindings_verified": bindings_verified,
        "single_flow_id": EXPECTED_FLOW_ID,
        "preserved_legacy_reference_task_ids": list(EXPECTED_LEGACY_REFERENCE_TASKS),
        "governed_b_task_ids": [EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID],
    }


def _verify_ac3(
    evidence: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    verdicts = evidence.get("completion_verdicts_summary")
    invariants = evidence.get("invariants")
    if not isinstance(verdicts, dict) or not isinstance(invariants, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "completion_verdicts_summary", "dict with invariants", type(verdicts).__name__, EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    t134 = verdicts.get("task_134") if isinstance(verdicts.get("task_134"), dict) else {}
    t135 = verdicts.get("task_135") if isinstance(verdicts.get("task_135"), dict) else {}
    f_reward = verdicts.get("flow_combat_reward_return") if isinstance(verdicts.get("flow_combat_reward_return"), dict) else {}
    f_plan = verdicts.get("flow_plan_id") if isinstance(verdicts.get("flow_plan_id"), dict) else {}

    if t134.get("task_local_satisfied") is not True or t134.get("flow_completed") is not False:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "verdicts.task_134", {"task_local_satisfied": True, "flow_completed": False}, t134, EXPECTED_EVIDENCE_PATH))
    if t135.get("manual_pending") is not True or t135.get("flow_completed") is not False:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "verdicts.task_135", {"manual_pending": True, "flow_completed": False}, t135, EXPECTED_EVIDENCE_PATH))

    for label, fdoc in (("flow_combat_reward_return", f_reward), ("flow_plan_id", f_plan)):
        if (
            fdoc.get("automated_flow_passed") is not True
            or fdoc.get("runtime_verified") is not True
            or fdoc.get("manual_pending") is not True
            or fdoc.get("flow_completed") is not False
            or fdoc.get("verdict_status") != "manual_pending"
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                f"verdicts.{label}",
                {"verdict_status": "manual_pending", "automated_flow_passed": True, "runtime_verified": True, "manual_pending": True, "flow_completed": False},
                fdoc,
                EXPECTED_EVIDENCE_PATH,
            ))

    if invariants.get("manual_pending") is not True or invariants.get("flow_completed") is not False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "invariants.flow_completed",
            {"manual_pending": True, "flow_completed": False},
            {"manual_pending": invariants.get("manual_pending"), "flow_completed": invariants.get("flow_completed")},
            EXPECTED_EVIDENCE_PATH,
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "automated_flow_passed": f_reward.get("automated_flow_passed") is True and f_plan.get("automated_flow_passed") is True,
        "manual_signoff_id": MANUAL_SIGNOFF_ID,
        "manual_pending": True,
        "flow_completed": False,
    }


def _verify_ac4(
    evidence: dict[str, Any],
    loaded_scope: tuple[str, dict[str, Any]] | None,
    loaded_receipts: list[tuple[str, dict[str, Any]]],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    env = evidence.get("environment_and_snapshot") if isinstance(evidence.get("environment_and_snapshot"), dict) else {}
    verdicts = evidence.get("completion_verdicts_summary") if isinstance(evidence.get("completion_verdicts_summary"), dict) else {}
    invariants = evidence.get("invariants") if isinstance(evidence.get("invariants"), dict) else {}

    ms_crit = verdicts.get("milestone_m1_critical") if isinstance(verdicts.get("milestone_m1_critical"), dict) else {}
    ms_full = verdicts.get("milestone_m1_full") if isinstance(verdicts.get("milestone_m1_full"), dict) else {}

    if (
        ms_crit.get("verified_scope") != "critical"
        or ms_crit.get("cumulative_full_mvg_completed") is not False
        or ms_crit.get("milestone_completed") is not False
    ):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "verdicts.milestone_m1_critical",
            {"verified_scope": "critical", "cumulative_full_mvg_completed": False, "milestone_completed": False},
            ms_crit,
            EXPECTED_EVIDENCE_PATH,
        ))
    if ms_full.get("cumulative_full_mvg_completed") is not False or ms_full.get("milestone_completed") is not False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "verdicts.milestone_m1_full",
            {"cumulative_full_mvg_completed": False, "milestone_completed": False},
            ms_full,
            EXPECTED_EVIDENCE_PATH,
        ))
    if invariants.get("cumulative_full_mvg_completed") is not False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "invariants.cumulative_full_mvg_completed",
            False,
            invariants.get("cumulative_full_mvg_completed"),
            EXPECTED_EVIDENCE_PATH,
        ))
    if env.get("same_snapshot_digest_across_runs") is not True or env.get("run2_per_test_dirs_isolated") is not True or env.get("run2_pollution_detected") is not False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "environment_and_snapshot.isolation_and_snapshot",
            {"same_snapshot_digest_across_runs": True, "run2_per_test_dirs_isolated": True, "run2_pollution_detected": False},
            {
                "same_snapshot_digest_across_runs": env.get("same_snapshot_digest_across_runs"),
                "run2_per_test_dirs_isolated": env.get("run2_per_test_dirs_isolated"),
                "run2_pollution_detected": env.get("run2_pollution_detected"),
            },
            EXPECTED_EVIDENCE_PATH,
        ))

    ts_list = env.get("run2_executed_tests_timestamps")
    if not isinstance(ts_list, list) or not ts_list or not all(isinstance(t, dict) and _is_nonempty_str(t.get("original_executed_at")) for t in ts_list):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "environment_and_snapshot.run2_executed_tests_timestamps",
            "nonempty list of executed/reused test records preserving original_executed_at",
            ts_list,
            EXPECTED_EVIDENCE_PATH,
        ))

    scope_tiers_found: set[str] = set()
    if loaded_scope is not None:
        sc_rel, sc_doc = loaded_scope
        if sc_doc.get("schema_version") != "newrouge.b-route-verification-scope.v1" or sc_doc.get("ok") is not True:
            diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.SCHEMA, sc_rel, "valid VerificationScope with ok=true", sc_doc.get("schema_version"), sc_rel))
        if sc_doc.get("scope_id") != env.get("scope_id") or sc_doc.get("input_set_digest") != env.get("scope_input_set_digest"):
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                sc_rel,
                {"scope_id": env.get("scope_id"), "input_set_digest": env.get("scope_input_set_digest")},
                {"scope_id": sc_doc.get("scope_id"), "input_set_digest": sc_doc.get("input_set_digest")},
                sc_rel,
            ))
        valid_tiers = {"existing_required", "current_new", "out_of_scope_future"}
        invalid_tiers: list[str] = []
        for obl in sc_doc.get("obligations") or []:
            if isinstance(obl, dict) and _is_nonempty_str(obl.get("tier")):
                tier_val = obl["tier"]
                if tier_val not in valid_tiers:
                    invalid_tiers.append(tier_val)
                else:
                    scope_tiers_found.add(tier_val)
        fcs = sc_doc.get("flow_classifications")
        ep = sc_doc.get("execution_plan")
        fc_three_tier_ok = isinstance(fcs, list) and bool(fcs) and all(
            isinstance(fc, dict)
            and all(k in fc for k in ("has_existing_required", "has_current_new", "has_out_of_scope_future", "in_current_delivery_scope"))
            for fc in fcs
        )
        ep_buckets_ok = isinstance(ep, dict) and all(
            k in ep for k in ("executable_tests", "pending_obligations", "manual_obligations", "other_verification_obligations")
        )
        if invalid_tiers or not {"existing_required", "current_new"}.issubset(scope_tiers_found) or not fc_three_tier_ok or not ep_buckets_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                sc_rel,
                "valid 3-tier VerificationScope (existing_required, current_new, out_of_scope_future schema + 4 execution_plan buckets)",
                {"tiers_found": sorted(scope_tiers_found), "invalid_tiers": invalid_tiers, "fc_three_tier_ok": fc_three_tier_ok, "ep_buckets_ok": ep_buckets_ok},
                sc_rel,
            ))

    # Cross-snapshot splicing check across all supplied receipts and sealed evidence snapshot_digest
    expected_snap = env.get("snapshot_digest")
    seen_snaps: dict[str, str] = {}
    for rec_rel, rec_doc in loaded_receipts:
        if rec_doc.get("schema_version") != "newrouge.b-route-execution-receipt.v1":
            diagnostics.append(_diag(codec.ReasonCode.UNKNOWN_SCHEMA, codec.Stage.SCHEMA, rec_rel, "newrouge.b-route-execution-receipt.v1", rec_doc.get("schema_version"), rec_rel))
        snap = rec_doc.get("snapshot_digest")
        seen_snaps[rec_rel] = str(snap)
        if not _is_strict_hex64(snap) or snap != expected_snap:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                rec_rel,
                {"snapshot_digest": expected_snap, "cross_snapshot_splicing_forbidden": True},
                {"snapshot_digest": snap},
                rec_rel,
            ))
        if rec_doc.get("scope_id") != env.get("scope_id") or rec_doc.get("input_set_digest") != env.get("scope_input_set_digest"):
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                rec_rel,
                {"scope_id": env.get("scope_id"), "input_set_digest": env.get("scope_input_set_digest")},
                {"scope_id": rec_doc.get("scope_id"), "input_set_digest": rec_doc.get("input_set_digest")},
                rec_rel,
            ))
        if rec_doc.get("flow_completed") is not False or rec_doc.get("milestone_completed") is not False or rec_doc.get("authorizes_task_status_write") is not False:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                rec_rel,
                {"flow_completed": False, "milestone_completed": False, "authorizes_task_status_write": False},
                {"flow_completed": rec_doc.get("flow_completed"), "milestone_completed": rec_doc.get("milestone_completed"), "authorizes_task_status_write": rec_doc.get("authorizes_task_status_write")},
                rec_rel,
            ))
        si = rec_doc.get("state_isolation") if isinstance(rec_doc.get("state_isolation"), dict) else {}
        if si.get("per_test_dirs_isolated") is not True or si.get("pollution_detected") is not False:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"{rec_rel}:state_isolation", {"per_test_dirs_isolated": True, "pollution_detected": False}, si, rec_rel))
        cov = rec_doc.get("coverage_summary") if isinstance(rec_doc.get("coverage_summary"), dict) else {}
        if cov.get("flow_count_inflation_prevented") is not True:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"{rec_rel}:coverage_summary", {"flow_count_inflation_prevented": True}, cov, rec_rel))
        for t in rec_doc.get("executed_tests") or []:
            if isinstance(t, dict) and not _is_nonempty_str(t.get("original_executed_at")):
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"{rec_rel}:{t.get('id')}", "nonempty original_executed_at", t.get("original_executed_at"), rec_rel))

    if len(set(seen_snaps.values())) > 1:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "receipts:snapshot_digest",
            "identical snapshot_digest across all receipts (no cross-snapshot splicing)",
            seen_snaps,
            EXPECTED_EVIDENCE_PATH,
        ))

    if len(loaded_receipts) >= 2:
        # When Run 1 + Run 2 receipts are supplied together, require >= 1 reused test
        # on a reuse receipt preserving original_executed_at matching Run 1!
        fresh_ts_by_test: dict[str, set[str]] = {}
        for _rec_rel, rec_doc in loaded_receipts:
            for t in rec_doc.get("executed_tests") or []:
                if isinstance(t, dict) and t.get("reused") is not True and _is_nonempty_str(t.get("id")) and _is_nonempty_str(t.get("original_executed_at")):
                    fresh_ts_by_test.setdefault(str(t["id"]), set()).add(str(t["original_executed_at"]))
        reuse_receipt_verified = False
        reused_ts_mismatches: list[dict[str, Any]] = []
        for rec_rel, rec_doc in loaded_receipts:
            rs = rec_doc.get("reuse_summary") if isinstance(rec_doc.get("reuse_summary"), dict) else {}
            r_cnt = rs.get("reused_test_count")
            reused_entries = [
                t for t in (rec_doc.get("executed_tests") or [])
                if isinstance(t, dict) and t.get("reused") is True
            ]
            if type(r_cnt) is int and r_cnt >= 1 and len(reused_entries) >= 1:
                all_ts_matched = True
                for rt in reused_entries:
                    rt_id = str(rt.get("id") or "")
                    rt_ts = str(rt.get("original_executed_at") or "")
                    expected_ts = fresh_ts_by_test.get(rt_id, set())
                    if not rt_ts or (expected_ts and rt_ts not in expected_ts) or not expected_ts:
                        all_ts_matched = False
                        reused_ts_mismatches.append({
                            "receipt": rec_rel,
                            "test_id": rt_id,
                            "reused_original_executed_at": rt_ts,
                            "run1_original_executed_at": sorted(expected_ts),
                        })
                if all_ts_matched:
                    reuse_receipt_verified = True
        if not reuse_receipt_verified or reused_ts_mismatches:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "receipts:test_reuse",
                "when >=2 receipts are supplied, reuse receipt must have reused_test_count >= 1 with original_executed_at matching Run 1",
                {"reuse_receipt_verified": reuse_receipt_verified, "timestamp_mismatches": reused_ts_mismatches},
                loaded_receipts[-1][0],
            ))

    return {
        "ok": len(diagnostics) == start_len,
        "scope_tiers_verified": sorted(scope_tiers_found),
        "receipts_snapshot_digests": seen_snaps,
        "cumulative_full_mvg_completed": False,
    }


def _verify_ac5(
    root: Path,
    evidence: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    items = evidence.get("ac_br_audit")
    if not isinstance(items, list):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "ac_br_audit", "list of 23 AC-BR items", type(items).__name__, EXPECTED_EVIDENCE_PATH))
        return {"ok": False, "item_count": 0}

    seen_ids: list[str] = []
    tracked_refs_checked = 0
    for idx, entry in enumerate(items):
        if not isinstance(entry, dict):
            diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, f"ac_br_audit[{idx}]", "dict", type(entry).__name__, EXPECTED_EVIDENCE_PATH))
            continue
        ac_id = entry.get("ac_id")
        if not _is_nonempty_str(ac_id):
            diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, f"ac_br_audit[{idx}]", "nonempty ac_id", ac_id, EXPECTED_EVIDENCE_PATH))
            continue
        seen_ids.append(ac_id)

        source_ref = entry.get("source_ref")
        if not _is_nonempty_str(source_ref):
            diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, ac_id, "nonempty source_ref", source_ref, EXPECTED_EVIDENCE_PATH))
        else:
            clean_src = _strip_hash_anchor(source_ref)
            if clean_src == "logs" or clean_src.startswith("logs/"):
                diagnostics.append(_diag(codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH, ac_id, "tracked non-logs/** source_ref path", clean_src, EXPECTED_EVIDENCE_PATH))
            else:
                try:
                    tpath = reward_core._safe_path(root, clean_src, allow_logs=False)
                    if not tpath.is_file():
                        diagnostics.append(_diag(codec.ReasonCode.FILE_NOT_FOUND, codec.Stage.PATH, ac_id, "existing source_ref file", clean_src, EXPECTED_EVIDENCE_PATH))
                except (OSError, ValueError) as exc:
                    diagnostics.append(_diag(reward_core._classify_read_exc(exc), codec.Stage.PATH, ac_id, "safe non-reparse source_ref", str(exc)[:200], EXPECTED_EVIDENCE_PATH))

        appl = entry.get("applicability")
        if not _is_nonempty_str(appl) or appl.strip().lower() in _TRIVIAL_APPLICABILITY_TOKENS or len(appl.strip()) < 8:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                f"{ac_id}.applicability",
                "substantive applicability statement (never N/A or blank)",
                appl,
                EXPECTED_EVIDENCE_PATH,
            ))

        for field_name in ("observed_evidence_summary", "limitations"):
            val = entry.get(field_name)
            if not _is_nonempty_str(val) or len(val.strip()) < 16 or val.strip().lower() in _TRIVIAL_APPLICABILITY_TOKENS:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{ac_id}.{field_name}",
                    "substantive explanation (>=16 chars, never N/A)",
                    val,
                    EXPECTED_EVIDENCE_PATH,
                ))
            elif _FORBIDDEN_BLANKET_CLAIM_RE.search(val):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{ac_id}.{field_name}",
                    "no blanket 302-script-test or fake-runner claims",
                    val[:160],
                    EXPECTED_EVIDENCE_PATH,
                ))

        for ref_field in ("positive_evidence_refs", "negative_or_boundary_evidence_refs"):
            refs = entry.get(ref_field)
            if not isinstance(refs, list) or not refs or not all(_is_nonempty_str(r) for r in refs):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"{ac_id}.{ref_field}",
                    "nonempty list of repo-relative evidence references",
                    refs,
                    EXPECTED_EVIDENCE_PATH,
                ))
                continue
            tracked_count = 0
            for r in refs:
                if _FORBIDDEN_BLANKET_CLAIM_RE.search(r) or r.strip().lower() in _TRIVIAL_APPLICABILITY_TOKENS:
                    diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"{ac_id}.{ref_field}", "concrete file path evidence", r, EXPECTED_EVIDENCE_PATH))
                    continue
                clean_r = _strip_hash_anchor(r)
                if clean_r == "logs" or clean_r.startswith("logs/"):
                    if any(part == ".." for part in clean_r.split("/")):
                        diagnostics.append(_diag(codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH, f"{ac_id}.{ref_field}", "safe logs/** path without parent traversal", clean_r, EXPECTED_EVIDENCE_PATH))
                        continue
                    try:
                        lpath = reward_core._safe_path(root, clean_r, allow_logs=True)
                        if os.path.lexists(lpath) and not lpath.is_file():
                            diagnostics.append(_diag(codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH, f"{ac_id}.{ref_field}", "regular file when logs/** evidence ref exists on disk", clean_r, EXPECTED_EVIDENCE_PATH))
                    except (OSError, ValueError) as exc:
                        diagnostics.append(_diag(reward_core._classify_read_exc(exc), codec.Stage.PATH, f"{ac_id}.{ref_field}", "safe non-reparse logs/** path", str(exc)[:200], EXPECTED_EVIDENCE_PATH))
                    continue
                tracked_count += 1
                try:
                    tpath = reward_core._safe_path(root, clean_r, allow_logs=False)
                    if not tpath.is_file():
                        diagnostics.append(_diag(codec.ReasonCode.FILE_NOT_FOUND, codec.Stage.PATH, f"{ac_id}.{ref_field}", "existing tracked repo-relative file", clean_r, EXPECTED_EVIDENCE_PATH))
                    else:
                        tracked_refs_checked += 1
                except (OSError, ValueError) as exc:
                    diagnostics.append(_diag(reward_core._classify_read_exc(exc), codec.Stage.PATH, f"{ac_id}.{ref_field}", "safe tracked repo-relative path", str(exc)[:200], EXPECTED_EVIDENCE_PATH))
            if tracked_count == 0:
                diagnostics.append(_diag(
                    codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                    codec.Stage.CONTENT,
                    f"{ac_id}.{ref_field}",
                    "at least one tracked (non-logs/) repo-relative file for clean-clone verification",
                    refs,
                    EXPECTED_EVIDENCE_PATH,
                ))

        unmet = entry.get("unmet_or_pending_items")
        if not isinstance(unmet, list) or not all(_is_nonempty_str(u) for u in unmet):
            diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, f"{ac_id}.unmet_or_pending_items", "list of strings", unmet, EXPECTED_EVIDENCE_PATH))
        elif ac_id in MANUAL_PENDING_AC_BR_IDS and MANUAL_SIGNOFF_ID not in unmet:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"{ac_id}.unmet_or_pending_items", f"must retain pending {MANUAL_SIGNOFF_ID}", unmet, EXPECTED_EVIDENCE_PATH))
        elif ac_id == "AC-BR-22" and not unmet:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "AC-BR-22.unmet_or_pending_items", "must retain pending m1-full cumulative obligations", unmet, EXPECTED_EVIDENCE_PATH))

    if tuple(seen_ids) != REQUIRED_AC_BR_IDS:
        missing_ac = [x for x in REQUIRED_AC_BR_IDS if x not in seen_ids]
        extra_ac = [x for x in seen_ids if x not in REQUIRED_AC_BR_IDS]
        dups_ac = sorted({x for x in seen_ids if seen_ids.count(x) > 1})
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "ac_br_audit",
            "exact ordered AC-BR-01..AC-BR-23 coverage",
            {"missing": missing_ac, "extra": extra_ac, "duplicates": dups_ac},
            EXPECTED_EVIDENCE_PATH,
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "item_count": len(seen_ids),
        "tracked_refs_checked": tracked_refs_checked,
    }


def _verify_ac6(
    root: Path,
    evidence: dict[str, Any],
    policy_doc: dict[str, Any] | None,
    catalog_doc: dict[str, Any] | None,
    before_knowledge: dict[str, str | None],
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], bool]:
    start_len = len(diagnostics)
    summary = evidence.get("pre_switch_review_summary")
    if not isinstance(summary, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "pre_switch_review_summary", "dict", type(summary).__name__, EXPECTED_EVIDENCE_PATH))
        return {"ok": False}, False

    timing = summary.get("timing_and_dispatches") if isinstance(summary.get("timing_and_dispatches"), dict) else {}
    gates = summary.get("quality_and_verdict_gates") if isinstance(summary.get("quality_and_verdict_gates"), dict) else {}
    remaining = summary.get("remaining_obligations_before_flow_or_milestone_completion")
    locators = summary.get("recovery_locators")

    if timing.get("billed_cost") != "unknown" or timing.get("speed_or_cost_gate_used") is not False:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "pre_switch_review_summary.timing_and_dispatches",
            {"billed_cost": "unknown", "speed_or_cost_gate_used": False},
            {"billed_cost": timing.get("billed_cost"), "speed_or_cost_gate_used": timing.get("speed_or_cost_gate_used")},
            EXPECTED_EVIDENCE_PATH,
        ))

    for gkey, gexp in (
        ("quality_floor_violated", False),
        ("automated_flow_passed", True),
        ("manual_pending", True),
        ("flow_completed", False),
        ("cumulative_full_mvg_completed", False),
        ("milestone_completed", False),
        ("publish_pointer_mutated", False),
        ("speed_or_cost_gate_used", False),
    ):
        if gates.get(gkey) is not gexp:
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"pre_switch_review_summary.quality_and_verdict_gates.{gkey}", gexp, gates.get(gkey), EXPECTED_EVIDENCE_PATH))

    rem_ids = {r.get("id") for r in (remaining or []) if isinstance(r, dict) and _is_nonempty_str(r.get("id"))} if isinstance(remaining, list) else set()
    if MANUAL_SIGNOFF_ID not in rem_ids or not any("m1-full" in rid for rid in rem_ids):
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            "pre_switch_review_summary.remaining_obligations",
            f"must list {MANUAL_SIGNOFF_ID} and m1-full cumulative obligations",
            sorted(rem_ids),
            EXPECTED_EVIDENCE_PATH,
        ))

    if not isinstance(locators, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "pre_switch_review_summary.recovery_locators", "dict", type(locators).__name__, EXPECTED_EVIDENCE_PATH))
    else:
        missing_loc = [k for k in REQUIRED_RECOVERY_LOCATOR_KEYS if not _is_nonempty_str(locators.get(k))]
        if missing_loc:
            diagnostics.append(_diag(codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, codec.Stage.CONTENT, "pre_switch_review_summary.recovery_locators", list(REQUIRED_RECOVERY_LOCATOR_KEYS), {"missing": missing_loc}, EXPECTED_EVIDENCE_PATH))

    default_b_enabled, policy_state = _inspect_live_policy_and_switch_boundary(root, policy_doc, catalog_doc, diagnostics)

    after_knowledge = reward_core._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "knowledge_pointers", before_knowledge, after_knowledge, None))

    return {
        "ok": len(diagnostics) == start_len,
        "billed_cost": timing.get("billed_cost"),
        "policy_state": policy_state,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "remaining_obligation_ids": sorted(rem_ids),
    }, default_b_enabled


def _verify_ac7(
    evidence: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    matrix = evidence.get("seven_dimension_evidence_matrix")
    env = evidence.get("environment_and_snapshot") if isinstance(evidence.get("environment_and_snapshot"), dict) else {}
    invariants = evidence.get("invariants") if isinstance(evidence.get("invariants"), dict) else {}
    if not isinstance(matrix, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "seven_dimension_evidence_matrix", "dict", type(matrix).__name__, EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    dims = matrix.get("dimensions_schema")
    if not isinstance(dims, list) or tuple(dims) != REQUIRED_SEVEN_DIMENSIONS:
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "seven_dimension_evidence_matrix.dimensions_schema", list(REQUIRED_SEVEN_DIMENSIONS), dims, EXPECTED_EVIDENCE_PATH))

    win_mouse = matrix.get("windows_os_does_not_prove_os_mouse_input")
    if (
        not isinstance(win_mouse, dict)
        or win_mouse.get("windows_host_verified") is not True
        or win_mouse.get("os_mouse_input_proven") is not False
        or win_mouse.get("new_os_mouse_automation_added") is not False
        or not _is_nonempty_str(win_mouse.get("rationale"))
        or env.get("windows_os_proves_os_mouse_input") is not False
        or invariants.get("windows_os_proves_os_mouse_input") is not False
    ):
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "windows_os_does_not_prove_os_mouse_input",
            "Windows OS does NOT prove OS mouse input (os_mouse_input_proven=false, windows_os_proves_os_mouse_input=false)",
            {"win_mouse": win_mouse, "env_flag": env.get("windows_os_proves_os_mouse_input"), "inv_flag": invariants.get("windows_os_proves_os_mouse_input")},
            EXPECTED_EVIDENCE_PATH,
        ))

    stab = matrix.get("three_stability_classes")
    if not isinstance(stab, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "three_stability_classes", list(REQUIRED_STABILITY_CLASSES), type(stab).__name__, EXPECTED_EVIDENCE_PATH))
    else:
        for sname in REQUIRED_STABILITY_CLASSES:
            sdoc = stab.get(sname)
            if not isinstance(sdoc, dict) or not _is_nonempty_str(sdoc.get("definition")) or not isinstance(sdoc.get("evidence_refs"), list) or not sdoc["evidence_refs"]:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"three_stability_classes.{sname}", "definition + nonempty evidence_refs", sdoc, EXPECTED_EVIDENCE_PATH))

    six = matrix.get("six_evidence_and_input_classes")
    if not isinstance(six, dict):
        diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, "six_evidence_and_input_classes", list(REQUIRED_SIX_EVIDENCE_CLASSES), type(six).__name__, EXPECTED_EVIDENCE_PATH))
    else:
        missing_six = [k for k in REQUIRED_SIX_EVIDENCE_CLASSES if not isinstance(six.get(k), dict)]
        if missing_six:
            diagnostics.append(_diag(codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, codec.Stage.CONTENT, "six_evidence_and_input_classes", list(REQUIRED_SIX_EVIDENCE_CLASSES), {"missing": missing_six}, EXPECTED_EVIDENCE_PATH))
        else:
            if six["fixture_setup"].get("satisfies_flow_handoff_alone") is not False:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "six_evidence_and_input_classes.fixture_setup", False, six["fixture_setup"], EXPECTED_EVIDENCE_PATH))
            if six["static_wiring_and_compile"].get("satisfies_runtime_alone") is not False:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "six_evidence_and_input_classes.static_wiring_and_compile", False, six["static_wiring_and_compile"], EXPECTED_EVIDENCE_PATH))
            if six["scene_method"].get("satisfies_engine_input") is not False:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "six_evidence_and_input_classes.scene_method", False, six["scene_method"], EXPECTED_EVIDENCE_PATH))
            if six["engine_action_input"].get("covered") is not True or six["engine_action_input"].get("disconnected_binding_negative_proof") is not True:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "six_evidence_and_input_classes.engine_action_input", {"covered": True, "disconnected_binding_negative_proof": True}, six["engine_action_input"], EXPECTED_EVIDENCE_PATH))
            if six["os_mouse_uncovered"].get("covered") is not False or six["os_mouse_uncovered"].get("windows_os_proves_os_mouse_input") is not False:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "six_evidence_and_input_classes.os_mouse_uncovered", {"covered": False, "windows_os_proves_os_mouse_input": False}, six["os_mouse_uncovered"], EXPECTED_EVIDENCE_PATH))
            hv = six["human_visual_and_feel_pending"]
            if hv.get("covered") is not False or hv.get("status") != "manual_pending" or MANUAL_SIGNOFF_ID not in (hv.get("items") or []):
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "six_evidence_and_input_classes.human_visual_and_feel_pending", {"covered": False, "status": "manual_pending", "contains": MANUAL_SIGNOFF_ID}, hv, EXPECTED_EVIDENCE_PATH))

    entries = matrix.get("entries")
    if not isinstance(entries, list) or len(entries) < 4:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "seven_dimension_evidence_matrix.entries", "at least 4 complete 7-dimension entries", len(entries) if isinstance(entries, list) else type(entries).__name__, EXPECTED_EVIDENCE_PATH))
    else:
        for idx, row in enumerate(entries):
            if not isinstance(row, dict):
                diagnostics.append(_diag(codec.ReasonCode.SCHEMA_MISMATCH, codec.Stage.CONTENT, f"seven_dimension_evidence_matrix.entries[{idx}]", "dict", type(row).__name__, EXPECTED_EVIDENCE_PATH))
                continue
            missing_cols = [d for d in REQUIRED_SEVEN_DIMENSIONS if not row.get(d)]
            if missing_cols:
                diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, f"seven_dimension_evidence_matrix.entries[{idx}]", list(REQUIRED_SEVEN_DIMENSIONS), {"missing_dimensions": missing_cols}, EXPECTED_EVIDENCE_PATH))

    return {
        "ok": len(diagnostics) == start_len,
        "dimensions_count": len(dims) if isinstance(dims, list) else 0,
        "entries_count": len(entries) if isinstance(entries, list) else 0,
        "windows_os_proves_os_mouse_input": False,
    }


def validate_dual_path_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return alignment.validate_alignment_report_path(root, report_rel)


def write_dual_path_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return alignment.write_alignment_report(root, report_rel, payload)


def verify_reward_dual_path_evidence(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    evidence_path: str = EXPECTED_EVIDENCE_PATH,
    scope_report: str | None = None,
    receipts: tuple[str, ...] | list[str] = (),
) -> dict[str, Any]:
    """Execute fast read-only Story 5.7 verification covering AC-1 through AC-7."""
    root_resolved = observability._validate_root(root)
    pl_id = reward_core.validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, Any]] = []

    if not _is_nonempty_str(evidence_path) or evidence_path != evidence_path.strip():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.PATH,
            "evidence_path",
            "nonempty repository-relative path to reward-dual-path-evidence.v1.json",
            evidence_path,
            None,
        ))
    norm_ev = evidence_path.replace("\\", "/")
    if norm_ev.startswith("logs/"):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            "evidence_path",
            "tracked repository-relative path (not logs/**)",
            evidence_path,
            None,
        ))

    before_knowledge = reward_core._snapshot_knowledge_pointers(root_resolved)
    evidence_doc = reward_core._safe_read_json(root_resolved, norm_ev, diagnostics)
    if isinstance(evidence_doc, dict) and evidence_doc.get("schema_version") != EVIDENCE_SCHEMA_VERSION:
        diagnostics.append(_diag(
            codec.ReasonCode.UNKNOWN_SCHEMA,
            codec.Stage.SCHEMA,
            norm_ev,
            EVIDENCE_SCHEMA_VERSION,
            evidence_doc.get("schema_version"),
            norm_ev,
        ))

    catalog_doc = reward_core._safe_read_json(root_resolved, "docs/planning/b-route/catalog.v1.json", diagnostics)
    policy_doc = reward_core._safe_read_json(root_resolved, "docs/planning/b-route/policy.v1.json", diagnostics)
    origins_doc = reward_core._safe_read_json(root_resolved, "docs/planning/b-route/task-origins.v1.json", diagnostics)

    loaded_scope: tuple[str, dict[str, Any]] | None = None
    if scope_report is not None:
        sc_norm, sc_doc = _resolve_optional_log_json(root_resolved, scope_report, "scope_report", diagnostics)
        if isinstance(sc_doc, dict):
            loaded_scope = (sc_norm, sc_doc)

    loaded_receipts: list[tuple[str, dict[str, Any]]] = []
    for idx, rec_arg in enumerate(receipts):
        rec_norm, rec_doc = _resolve_optional_log_json(root_resolved, rec_arg, f"receipt[{idx}]", diagnostics)
        if isinstance(rec_doc, dict):
            loaded_receipts.append((rec_norm, rec_doc))

    ev_safe = evidence_doc if isinstance(evidence_doc, dict) else {}
    ev_invariants = ev_safe.get("invariants")
    if not isinstance(ev_invariants, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.CONTENT,
            "invariants",
            "dict of required Story 5.7 invariant flags",
            type(ev_invariants).__name__,
            norm_ev,
        ))
    else:
        for inv_key, inv_exp in (
            ("publish_pointer_mutated", False),
            ("protocol_fixture_only", False),
            ("windows_os_proves_os_mouse_input", False),
            ("runtime_verified", True),
            ("automated_flow_passed", True),
            ("manual_pending", True),
            ("flow_completed", False),
            ("cumulative_full_mvg_completed", False),
            ("a_write_compatibility_retired", False),
            ("second_state_machine_created", False),
            ("speed_or_cost_gate_used", False),
        ):
            if ev_invariants.get(inv_key) is not inv_exp:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    f"invariants.{inv_key}",
                    inv_exp,
                    ev_invariants.get(inv_key),
                    norm_ev,
                ))
        if "speedup_or_cost_gate_enforced" in ev_invariants and ev_invariants.get("speedup_or_cost_gate_enforced") is not False:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "invariants.speedup_or_cost_gate_enforced",
                False,
                ev_invariants.get("speedup_or_cost_gate_enforced"),
                norm_ev,
            ))

    ac1 = _verify_ac1(root_resolved, ev_safe, loaded_receipts, diagnostics)
    ac2 = _verify_ac2(root_resolved, pl_id, ev_safe, catalog_doc, origins_doc, diagnostics)
    ac3 = _verify_ac3(ev_safe, diagnostics)
    ac4 = _verify_ac4(ev_safe, loaded_scope, loaded_receipts, diagnostics)
    ac5 = _verify_ac5(root_resolved, ev_safe, diagnostics)
    ac6, default_b_enabled = _verify_ac6(root_resolved, ev_safe, policy_doc, catalog_doc, before_knowledge, diagnostics)
    ac7 = _verify_ac7(ev_safe, diagnostics)

    ok = len(diagnostics) == 0
    clean_clone_mode = (scope_report is None) and (not receipts) and (not (root_resolved / "logs" / "ci").exists())
    invariants_out = {
        "dual_path_evidence_verified": bool(ok),
        "automated_flow_passed": bool(ac3.get("automated_flow_passed")) and ok,
        "runtime_verified": bool(ok and isinstance(ev_invariants, dict) and ev_invariants.get("runtime_verified") is True),
        "default_b_enabled": default_b_enabled,
        **STATIC_INVARIANTS,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "evidence_path": norm_ev,
        "clean_clone_mode": clean_clone_mode,
        "producer_task_id": EXPECTED_PRODUCER_TASK_ID,
        "consumer_task_id": EXPECTED_CONSUMER_TASK_ID,
        "flow_id": EXPECTED_FLOW_ID,
        "logical_flow_key": EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_real_windows_godot_csharp_runtime_and_challenge_proof": ac1,
        "ac2_dual_path_lineage_and_single_flow_identity": ac2,
        "ac3_reward_behaviors_and_manual_boundary_preservation": ac3,
        "ac4_verification_scope_reuse_isolation_and_milestone_boundary": ac4,
        "ac5_twenty_three_ac_br_item_audit": ac5,
        "ac6_pre_switch_review_summary_and_policy_boundary": ac6,
        "ac7_seven_dimension_evidence_matrix_and_class_separation": ac7,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
