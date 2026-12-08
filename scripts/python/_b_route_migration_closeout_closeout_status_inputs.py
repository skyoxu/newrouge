"""Closeout status inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _parse_sprint_status(_owner, root: Path) -> dict[str, Any]:
    """Parse _bmad-output/implementation-artifacts/b-route/sprint-status.yaml development_status deterministically."""
    raw = _owner._read_bytes(root, _owner.SPRINT_STATUS_PATH, optional=True)
    if raw is None:
        return {
            "present": False,
            "raw_digest": None,
            "statuses": {},
        }
    text = raw.decode("utf-8-sig")
    statuses: dict[str, str] = {}
    in_dev = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "development_status:":
            in_dev = True
            continue
        if in_dev:
            if not line.startswith((" ", "\t")):
                in_dev = False
                continue
            if ":" in stripped:
                key, val = stripped.split(":", 1)
                statuses[key.strip()] = val.strip().strip("'\"")
    return {
        "present": True,
        "raw_digest": _owner.codec.raw_digest(raw),
        "statuses": statuses,
    }


def _check_godot_dotnet_sdk_target(_owner, root: Path) -> dict[str, Any]:
    """Inspect NewRouge.csproj (or GodotGame.csproj / Game.Godot/GodotGame.csproj) for Godot.NET.Sdk/4.5.1."""
    csproj_rel = "NewRouge.csproj"
    raw = _owner._read_bytes(root, csproj_rel, optional=True)
    if raw is None:
        for cand in ("GodotGame.csproj", "Game.Godot/GodotGame.csproj"):
            raw = _owner._read_bytes(root, cand, optional=True)
            if raw is not None:
                csproj_rel = cand
                break
    if raw is None:
        return {
            "csproj_path": None,
            "sdk_4_5_1_declared": False,
            "raw_digest": None,
        }
    text = raw.decode("utf-8-sig", errors="replace")
    return {
        "csproj_path": csproj_rel,
        "sdk_4_5_1_declared": "Godot.NET.Sdk/4.5.1" in text,
        "raw_digest": _owner.codec.raw_digest(raw),
    }


def _extract_ac_br_locators(_owner, evidence_doc: dict[str, Any]) -> tuple[list[str], dict[str, dict[str, Any]], list[str]]:
    """Verify all 23 AC-BR-01..23 entries exist with non-empty source and positive/negative locators."""
    expected_ids = [f"AC-BR-{idx:02d}" for idx in range(1, 24)]
    by_id: dict[str, dict[str, _owner.Any]] = {}
    issues: list[str] = []
    entries = evidence_doc.get("ac_br_audit")
    if not isinstance(entries, list):
        return expected_ids, {}, ["ac_br_audit_not_list"]
    for item in entries:
        if not isinstance(item, dict):
            continue
        ac_id = item.get("ac_id")
        if type(ac_id) is str:
            by_id[ac_id] = item

    locators: dict[str, dict[str, _owner.Any]] = {}
    for ac_id in expected_ids:
        item = by_id.get(ac_id)
        if item is None:
            issues.append(f"missing:{ac_id}")
            continue
        src_ref = item.get("source_ref")
        pos_refs = item.get("positive_evidence_refs")
        neg_refs = item.get("negative_or_boundary_evidence_refs")
        if type(src_ref) is not str or not src_ref.strip():
            issues.append(f"empty_source_ref:{ac_id}")
        if not isinstance(pos_refs, list) or not pos_refs:
            issues.append(f"empty_positive_refs:{ac_id}")
        if not isinstance(neg_refs, list) or not neg_refs:
            issues.append(f"empty_negative_refs:{ac_id}")
        locators[ac_id] = {
            "source_ref": src_ref,
            "applicability": item.get("applicability"),
            "positive_count": len(pos_refs) if isinstance(pos_refs, list) else 0,
            "negative_count": len(neg_refs) if isinstance(neg_refs, list) else 0,
            "primary_positive_ref": pos_refs[0] if isinstance(pos_refs, list) and pos_refs else None,
        }
    return expected_ids, locators, issues


def _story_evidence_refs(_owner) -> dict[str, list[str]]:
    return {
        "4.9": [
            "docs/workflows/b-route-consumer-alignment.md",
            "scripts/python/_b_route_consumer_alignment.py",
            "scripts/python/audit_b_route_consumer_alignment.py",
        ],
        "4.10": [
            "docs/workflows/b-route-e2e-fault-matrix.md",
            "scripts/python/_b_route_e2e_fault_matrix.py",
            "scripts/python/verify_b_route_e2e_fault_matrix.py",
        ],
        "5.1": [
            "docs/workflows/b-route-reward-scope-inventory.md",
            "docs/planning/b-route/reward-scope-baseline.v1.json",
            "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md",
        ],
        "5.2": [
            "docs/workflows/b-route-reward-no-task-adoption.md",
            "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json",
            _owner.PLAN_1_REL,
        ],
        "5.3": [
            "docs/workflows/b-route-reward-incremental-binding.md",
            "docs/planning/b-route/commits/OP-reward-53-3c-20261128.json",
            "docs/planning/b-route/commits/OP-reward-53-ch4-20261128.json",
            "docs/planning/b-route/commits/OP-reward-53-s5-20261128.json",
        ],
        "5.4": [
            "docs/workflows/b-route-reward-core-commands.md",
            "Game.Core/Services/Reward/RewardProductionStateOwner.cs",
            "Game.Core/Services/Reward/RewardPresentationSnapshot.cs",
            "Game.Core/Services/Reward/RewardProductionCommandService.cs",
        ],
        "5.5": [
            "docs/workflows/b-route-reward-thin-adapter.md",
            "Game.Godot/Scenes/Reward.tscn",
            "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs",
            "Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs",
        ],
        "5.6": [
            "docs/workflows/b-route-reward-continue-recovery.md",
            "Game.Core.Tests/Services/Reward/RewardContinueBoundaryRecoveryTests.cs",
            "Tests.Godot/tests/Scenes/Reward/test_reward_continue_and_reentry_boundary.gd",
        ],
        "5.7": [
            "docs/workflows/b-route-reward-dual-path-evidence.md",
            _owner.REWARD_EVIDENCE_PATH,
            _owner.BINDING_5_REL,
        ],
        "5.8": [
            "docs/workflows/b-route-default-switch.md",
            _owner.SWITCH_RECORD_PATH,
            _owner.SWITCH_COMMIT_PATH,
            _owner.POLICY_PATH,
        ],
        "5.9": [
            "docs/workflows/b-route-a-exit-gate.md",
            "scripts/python/_b_route_a_exit_gate.py",
            "scripts/python/check_b_route_a_exit_gate.py",
        ],
        "5.10": [
            "docs/workflows/b-route-a-revocation.md",
            "scripts/python/_b_route_a_revocation.py",
            "scripts/python/revoke_b_route_a_compatibility.py",
        ],
        "5.11": [
            _owner.OWNING_DOC_PATH,
            _owner.CLOSEOUT_SUMMARY_PATH,
            "scripts/python/_b_route_migration_closeout.py",
            "scripts/python/verify_b_route_migration_closeout.py",
        ],
    }
