#!/usr/bin/env python3
"""Unit and integration tests for Story 5.2 pre-Task Reward formal adoption."""
from __future__ import annotations

import ast
import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PYTHON = REPO_ROOT / "scripts" / "python"
if str(SCRIPTS_PYTHON) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PYTHON))

import _b_route_codec as codec
import _b_route_commit_projection as commit_projection
import _b_route_knowledge_projection as projection
import _b_route_planning_page as planning_page
import _b_route_reward_no_task_adoption as reward_adopt
import _b_route_reward_scope_inventory as reward_scope
import dev_cli
import dev_cli_builders
import verify_b_route_reward_no_task_adoption as verify_cli

STORY_5_1_COMMIT = "9a061e4d"
REV1_POLICY_DOC = {
    "schema_version": "newrouge.b-route-policy.v1",
    "policy_id": "newrouge-b-route-policy",
    "policy_revision": 1,
    "switch_boundary": {
        "default_route": "A",
        "a_write_allowed": True,
        "allowed_a_operations": [
            "resume-task",
            "chapter6-route",
            "run-single-task-chapter6",
        ],
        "authority_refs": [
            {
                "owner": "adr",
                "ref": "docs/adr/ADR-0040-b-route-stages-authority-and-activation.md",
                "files": [
                    {
                        "path": "docs/adr/ADR-0040-b-route-stages-authority-and-activation.md",
                        "raw_digest": "sha256:d278528aed4e02d21e0abe0d19470d8cceccb728e9b97d4254400aa41a6ed027",
                    }
                ],
            }
        ],
    },
    "frozen_a_refs": [
        {
            "owner": "frozen_a_inventory",
            "ref": "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json#/frozen_a/candidates",
            "files": [
                {
                    "path": "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json",
                    "raw_digest": "sha256:ded83f2cfeb0ca721d2c454b1b959008a83060a79865efdb893f14abe2142ffa",
                }
            ],
        }
    ],
}
REV1_ORIGINS_DOC = {
    "schema_version": "newrouge.b-route-origins.v1",
    "origins_id": "task-origins",
    "revision": 1,
    "tasks": [],
    "frozen_legacy_refs": [
        {
            "owner": "frozen_a_inventory",
            "ref": "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json#/tasks",
            "files": [
                {
                    "path": "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json",
                    "raw_digest": "sha256:ded83f2cfeb0ca721d2c454b1b959008a83060a79865efdb893f14abe2142ffa",
                }
            ],
        }
    ],
}


def _encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _build_rev1_or_updated_catalog(
    base_cat: dict,
    *,
    revision: int,
    policy_raw: bytes,
    policy_rev: int,
    origins_raw: bytes,
    origins_rev: int,
    receipt_rel: str,
    receipt_id: str,
    receipt_rev: int,
    receipt_raw: bytes,
    binding_refs: list[dict] | None = None,
    task_index: list[dict] | None = None,
) -> bytes:
    cat = copy.deepcopy(base_cat)
    cat["revision"] = revision
    cat["policy_ref"]["revision"] = policy_rev
    cat["policy_ref"]["digest"] = codec.raw_digest(policy_raw)
    cat["origins_ref"]["revision"] = origins_rev
    cat["origins_ref"]["digest"] = codec.raw_digest(origins_raw)
    if task_index is not None:
        cat["task_index"] = task_index
    rcpt_dg = codec.raw_digest(receipt_raw)
    for sh in cat["scope_heads"]:
        if any(pr.get("entity_id") == reward_adopt.DEFAULT_PLAN_ID for pr in sh.get("plan_refs", [])):
            if binding_refs is not None:
                sh["binding_refs"] = binding_refs
            sh["receipt_ref"] = {
                "path": receipt_rel,
                "schema_version": "newrouge.b-route-commit.v1",
                "entity_id": receipt_id,
                "revision": receipt_rev,
                "digest": rcpt_dg,
                "verification_mode": "raw",
                "codec_version": None,
            }
    return commit_projection.serialized(cat)


def _write_bytes(dest: Path, rel: str, raw: bytes) -> None:
    target = dest.joinpath(*rel.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)


def _copy_clean_clone_repo(dest: Path, *, rev1_only: bool = False, compact_receipt: bool = False) -> None:
    """Create a minimal clean-clone copy of committed Story 5.2 authorities with zero logs/."""
    plan_rel = f"docs/planning/b-route/plans/{reward_adopt.DEFAULT_PLAN_ID}/1.json"
    commit_rel = f"docs/planning/b-route/commits/{reward_adopt.DEFAULT_OPERATION_ID}.json"
    base_rels = (
        plan_rel,
        commit_rel,
        reward_adopt.REWARD_SCOPE_BASELINE_PATH,
        reward_adopt.CUMULATIVE_SOURCE_SET_PATH,
        reward_adopt.REWARD_SOURCE_SET_PATH,
        reward_adopt.BASELINE_GDD_PATH,
        reward_adopt.INCREMENTAL_GDD_PATH,
        reward_adopt.MVG_CRITICAL_PATH,
        reward_adopt.MVG_FULL_PATH,
        reward_adopt.MVG_PILOT_PATH,
        "docs/adr/ADR-0040-b-route-stages-authority-and-activation.md",
        "_bmad-output/gdd.md",
        "docs/gdd/GDD-NEWROUGE-V1.md",
        "docs/gdd/ui-gdd-flow.md",
        "knowledge/policies/source-exclusions.v1.json",
        "knowledge/policies/consumer-policies.v1.json",
        *reward_scope.OVERLAY_PATHS,
    )
    for rel in base_rels:
        src = REPO_ROOT.joinpath(*rel.split("/"))
        if src.is_file():
            _write_bytes(dest, rel, src.read_bytes())

    # Copy schemas
    schemas_dir = REPO_ROOT / "docs/planning/b-route/schemas"
    if schemas_dir.is_dir():
        for sf in sorted(schemas_dir.glob("*.schema.json")):
            _write_bytes(dest, f"docs/planning/b-route/schemas/{sf.name}", sf.read_bytes())

    # Copy baseline Game.Core/** and Game.Godot/** files (restoring rev-1 bytes from git if modified in Story 5.6+)
    baseline_doc = codec.strict_json_loads((REPO_ROOT / reward_adopt.REWARD_SCOPE_BASELINE_PATH).read_bytes())
    expected_norm_by_path = {
        row["path"]: row["normalized_digest"]
        for row in baseline_doc["reuse_gap_map"]["tracked_file_digests"]
    }
    for rel in (*reward_scope.REUSABLE_CONTRACT_PATHS, *reward_scope.CORE_REWARD_SERVICE_PATHS,
                *reward_scope.GODOT_REWARD_PATHS, *reward_scope.SAVE_BOUNDARY_PATHS):
        src = REPO_ROOT.joinpath(*rel.split("/"))
        raw = src.read_bytes()
        if rev1_only and rel in expected_norm_by_path:
            if reward_adopt._normalized_digest(rel, raw) != expected_norm_by_path[rel]:
                raw = subprocess.check_output(
                    ["git", "show", f"{STORY_5_1_COMMIT}:{rel}"], cwd=str(REPO_ROOT)
                )
        _write_bytes(dest, rel, raw)

    # Copy or filter Taskmaster triplet
    if not rev1_only:
        for trel in (reward_adopt.TASKS_MASTER_PATH, reward_adopt.TASKS_BACK_PATH, reward_adopt.TASKS_GAMEPLAY_PATH):
            _write_bytes(dest, trel, (REPO_ROOT / trel).read_bytes())
        for sub in ("catalog.v1.json", "policy.v1.json", "task-origins.v1.json"):
            _write_bytes(dest, f"docs/planning/b-route/{sub}", (REPO_ROOT / "docs/planning/b-route" / sub).read_bytes())
        for sub_dir in ("plans", "bindings", "commits"):
            dpath = REPO_ROOT / "docs/planning/b-route" / sub_dir
            if dpath.is_dir():
                for jf in sorted(dpath.rglob("*.json")):
                    rel_jf = jf.relative_to(REPO_ROOT).as_posix()
                    _write_bytes(dest, rel_jf, jf.read_bytes())
        referenced_non_logs: set[str] = set()

        def _collect_ref_paths(node: object) -> None:
            if isinstance(node, dict):
                for k, v in node.items():
                    if k in ("files", "authority", "targets") and isinstance(v, list):
                        for item in v:
                            if isinstance(item, dict) and type(item.get("path")) is str:
                                p_norm = item["path"].replace("\\", "/").lstrip("./")
                                if p_norm and not p_norm.startswith("logs/"):
                                    referenced_non_logs.add(p_norm)
                    _collect_ref_paths(v)
            elif isinstance(node, list):
                for item in node:
                    _collect_ref_paths(item)

        for ref_sub in ("bindings", "commits"):
            ref_dir = REPO_ROOT / "docs/planning/b-route" / ref_sub
            if ref_dir.is_dir():
                for jf in sorted(ref_dir.rglob("*.json")):
                    try:
                        _collect_ref_paths(codec.strict_json_loads(jf.read_bytes()))
                    except (OSError, codec.CodecError):
                        pass
        for mrel in (reward_adopt.MVG_CRITICAL_PATH, reward_adopt.MVG_FULL_PATH, reward_adopt.MVG_PILOT_PATH):
            mp = REPO_ROOT.joinpath(*mrel.split("/"))
            if mp.is_file():
                try:
                    mdoc = codec.strict_json_loads(mp.read_bytes())
                    if isinstance(mdoc, dict):
                        for trow in mdoc.get("tests") or []:
                            if isinstance(trow, dict) and type(trow.get("path")) is str:
                                referenced_non_logs.add(trow["path"].replace("\\", "/").lstrip("./"))
                        for frow in mdoc.get("flows") or []:
                            if isinstance(frow, dict):
                                for sp in frow.get("source_paths") or []:
                                    if type(sp) is str:
                                        referenced_non_logs.add(sp.replace("\\", "/").lstrip("./"))
                                for hrow in frow.get("handoffs") or []:
                                    if isinstance(hrow, dict) and type(hrow.get("contract_ref")) is str:
                                        referenced_non_logs.add(hrow["contract_ref"].replace("\\", "/").lstrip("./"))
                except (OSError, codec.CodecError):
                    pass
        for rel_p in sorted(referenced_non_logs):
            dst_p = dest.joinpath(*rel_p.split("/"))
            if dst_p.exists():
                continue
            src_p = REPO_ROOT.joinpath(*rel_p.split("/"))
            if src_p.is_file():
                _write_bytes(dest, rel_p, src_p.read_bytes())
    else:
        t_master = codec.strict_json_loads((REPO_ROOT / reward_adopt.TASKS_MASTER_PATH).read_bytes())
        if len(t_master["master"]["tasks"]) == 133:
            _write_bytes(dest, reward_adopt.TASKS_MASTER_PATH, (REPO_ROOT / reward_adopt.TASKS_MASTER_PATH).read_bytes())
        else:
            t_master["master"]["tasks"] = [
                t for t in t_master["master"]["tasks"]
                if type(t.get("id")) is int and 1 <= t["id"] <= 133
            ]
            _write_bytes(dest, reward_adopt.TASKS_MASTER_PATH, _encode(t_master))

        for vrel, expected_len in (
            (reward_adopt.TASKS_BACK_PATH, 89),
            (reward_adopt.TASKS_GAMEPLAY_PATH, 124),
        ):
            v_raw = (REPO_ROOT / vrel).read_bytes()
            v_doc = codec.strict_json_loads(v_raw)
            if len(v_doc) == expected_len:
                _write_bytes(dest, vrel, v_raw)
            else:
                filtered = [
                    r for r in v_doc
                    if type(r.get("taskmaster_id")) is int and 1 <= r["taskmaster_id"] <= 133
                ]
                _write_bytes(dest, vrel, _encode(filtered))

        live_cat_raw = (REPO_ROOT / reward_adopt.CATALOG_PATH).read_bytes()
        live_cat = codec.strict_json_loads(live_cat_raw)
        if live_cat.get("revision") == 1 and not compact_receipt:
            _write_bytes(dest, reward_adopt.POLICY_PATH, (REPO_ROOT / reward_adopt.POLICY_PATH).read_bytes())
            _write_bytes(dest, reward_adopt.ORIGINS_PATH, (REPO_ROOT / reward_adopt.ORIGINS_PATH).read_bytes())
            _write_bytes(dest, reward_adopt.CATALOG_PATH, live_cat_raw)
        else:
            pol_raw = (
                (REPO_ROOT / reward_adopt.POLICY_PATH).read_bytes()
                if live_cat.get("revision") == 1
                else commit_projection.serialized(REV1_POLICY_DOC)
            )
            orig_raw = (
                (REPO_ROOT / reward_adopt.ORIGINS_PATH).read_bytes()
                if live_cat.get("revision") == 1
                else commit_projection.serialized(REV1_ORIGINS_DOC)
            )
            _write_bytes(dest, reward_adopt.POLICY_PATH, pol_raw)
            _write_bytes(dest, reward_adopt.ORIGINS_PATH, orig_raw)
            receipt_doc = codec.strict_json_loads((dest / commit_rel).read_bytes())
            if compact_receipt:
                ref_logs: set[str] = set()
                for f_rel in (plan_rel, reward_adopt.POLICY_PATH, reward_adopt.ORIGINS_PATH):
                    reward_adopt._collect_log_refs_recursive(
                        codec.strict_json_loads((dest / f_rel).read_bytes()), ref_logs
                    )
                receipt_doc["authority"] = [
                    pin for pin in receipt_doc["authority"]
                    if not str(pin.get("path", "")).startswith("logs/") or pin.get("path") in ref_logs
                ]
                _write_bytes(dest, commit_rel, commit_projection.serialized(receipt_doc))
            rcpt_raw = (dest / commit_rel).read_bytes()
            base_rev1_cat = {
                "schema_version": "newrouge.b-route-catalog.v1",
                "catalog_id": "catalog",
                "revision": 1,
                "policy_ref": {
                    "path": reward_adopt.POLICY_PATH,
                    "schema_version": "newrouge.b-route-policy.v1",
                    "entity_id": "newrouge-b-route-policy",
                    "revision": 1,
                    "digest": codec.raw_digest(pol_raw),
                    "verification_mode": "raw",
                    "codec_version": None,
                },
                "origins_ref": {
                    "path": reward_adopt.ORIGINS_PATH,
                    "schema_version": "newrouge.b-route-origins.v1",
                    "entity_id": "task-origins",
                    "revision": 1,
                    "digest": codec.raw_digest(orig_raw),
                    "verification_mode": "raw",
                    "codec_version": None,
                },
                "scope_heads": [
                    {
                        "scope_id": sc_id,
                        "plan_refs": receipt_doc["plan_refs"],
                        "binding_refs": [],
                        "receipt_ref": {
                            "path": commit_rel,
                            "schema_version": "newrouge.b-route-commit.v1",
                            "entity_id": reward_adopt.DEFAULT_OPERATION_ID,
                            "revision": 1,
                            "digest": codec.raw_digest(rcpt_raw),
                            "verification_mode": "raw",
                            "codec_version": None,
                        },
                    }
                    for sc_id in receipt_doc["scopes"]
                ],
                "definition_owners": receipt_doc["resolved_definitions"],
                "task_index": [],
            }
            _write_bytes(dest, reward_adopt.CATALOG_PATH, commit_projection.serialized(base_rev1_cat))


class RewardNoTaskAdoptionTests(unittest.TestCase):
    """Verify AC-1..AC-6, clean-clone, Story 5.3..5.8 compatibility, projection crash safety, and CLI guardrails."""

    _live_pointers_before: dict[str, object]
    _live_pointers_after: dict[str, object]
    _live_result: dict[str, object]

    @classmethod
    def setUpClass(cls) -> None:
        cls._live_pointers_before = planning_page.snapshot_pointers(REPO_ROOT)
        cls._live_result = reward_adopt.verify_reward_no_task_adoption(
            REPO_ROOT,
            strict_pre_3c=False,
            include_contract_probes=True,
        )
        cls._live_pointers_after = planning_page.snapshot_pointers(REPO_ROOT)

    def test_live_repo_strict_pre_3c_passes_all_six_acs(self) -> None:
        # 1) Live REPO_ROOT forward-compatible check (strict_pre_3c=False, cached once in setUpClass)
        result = self._live_result
        self.assertEqual(self._live_pointers_before, self._live_pointers_after)
        self.assertEqual(reward_adopt.SCHEMA_VERSION, result["schema_version"])
        self.assertTrue(result["ok"], msg=json.dumps(result["diagnostics"], indent=2))
        self.assertEqual("passed", result["status"])
        self.assertIsNone(result["reason_code"])
        self.assertTrue(result["formal_adoption"])
        self.assertFalse(result["readiness"])
        self.assertFalse(result["runtime_verified"])
        self.assertFalse(result["default_b_enabled"])
        self.assertFalse(result["a_write_compatibility_retired"])
        self.assertFalse(result["second_state_machine_created"])
        self.assertFalse(result["speed_or_cost_gate_used"])

        ac1 = result["ac1_source_accounting_and_audit"]
        self.assertTrue(ac1["ok"])
        self.assertEqual(9, ac1["requirement_count"])
        self.assertEqual(14, ac1["recomputed_source_block_count"])
        self.assertEqual(reward_adopt.EXPECTED_SOURCE_MANIFEST_DIGEST, ac1["source_manifest_digest"])
        self.assertEqual(reward_adopt.EXPECTED_SOURCE_MANIFEST_DIGEST, ac1["recomputed_source_manifest_digest"])
        self.assertEqual(0, ac1["pre_created_task_or_readiness_count"])

        ac2 = result["ac2_native_3b_semantic_admission"]
        self.assertTrue(ac2["ok"])
        self.assertEqual([reward_adopt.EXPECTED_FLOW_ID], ac2["flow_ids"])
        self.assertTrue(ac2["graph_valid"])
        self.assertFalse(ac2["draft_or_allow_unready_used"])
        self.assertFalse(ac2["fake_interface_used"])
        self.assertFalse(ac2["internal_names_prefrozen"])

        ac3 = result["ac3_shared_publication_and_identity"]
        self.assertTrue(ac3["ok"])
        self.assertTrue(ac3["pre_task_temporal_proof"])

        self.assertTrue(result["ac4_cross_session_replay_replan_and_drift"]["ok"])
        self.assertTrue(result["ac4_cross_session_replay_replan_and_drift"]["live_read_unchanged"])

        ac5 = result["ac5_cli_page_observability_parity"]
        self.assertTrue(ac5["ok"])
        self.assertTrue(ac5["canonical_pointers_untouched"])
        self.assertTrue(ac5["logs_excluded_from_global_search"])
        self.assertTrue(ac5["surfaces_agree"])
        self.assertTrue(ac5["follow_up_and_resume_ref_aligned"])
        self.assertEqual("unknown", ac5["observability"]["billed_cost"])
        self.assertTrue(ac5["observability"]["isolated_stage_probe"]["ok"])

        ac6 = result["ac6_stage_3b_closure_and_gate_matrix"]
        self.assertTrue(ac6["ok"])
        for ctrl_name in (
            "positive_missing_change_task_and_readiness",
            "negative_missing_source_file",
            "negative_missing_or_ineligible_3a_audit",
            "negative_governance_draft_bypass_or_injected_task_id",
            "negative_stolen_cross_input_proof",
            "negative_emptied_taskmaster_or_deleted_governance",
        ):
            self.assertTrue(ac6["controls"][ctrl_name]["ok"], msg=ctrl_name)

        # 2) Strict pre-3C verification against deterministic rev-1 pre-3C fixture (< 1s, stays green after 5.3..5.11)
        with tempfile.TemporaryDirectory(prefix="b_route_s52_rev1_strict_") as td:
            rev1_root = Path(td).resolve()
            _copy_clean_clone_repo(rev1_root, rev1_only=True)
            strict_res = reward_adopt.verify_reward_no_task_adoption(
                rev1_root,
                strict_pre_3c=True,
                include_contract_probes=True,
            )
            self.assertTrue(strict_res["ok"], msg=json.dumps(strict_res["diagnostics"], indent=2))
            s_ac3 = strict_res["ac3_shared_publication_and_identity"]
            self.assertEqual("A", s_ac3["policy_default_route"])
            self.assertTrue(s_ac3["a_write_allowed"])
            self.assertEqual(133, s_ac3["master_task_count"])
            self.assertEqual(89, s_ac3["back_task_count"])
            self.assertEqual(124, s_ac3["gameplay_task_count"])
            self.assertEqual(1, s_ac3["catalog_revision"])
            self.assertTrue(s_ac3["gameplay_baseline_verified"])
            self.assertEqual(
                "3b_adopted_awaiting_3c",
                strict_res["ac5_cli_page_observability_parity"]["knowledge_projection"]["flow_planning_state"],
            )

    def test_clean_clone_logless_mode_passes_without_gitignored_logs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="b_route_s52_clean_") as td:
            clean_root = Path(td).resolve()
            _copy_clean_clone_repo(clean_root, rev1_only=False)
            self.assertFalse((clean_root / "logs").exists())

            res = reward_adopt.verify_reward_no_task_adoption(
                clean_root,
                strict_pre_3c=False,
                include_contract_probes=True,
            )
            self.assertTrue(res["ok"], msg=json.dumps(res["diagnostics"], indent=2))
            self.assertEqual(
                "clean_clone_formal_only",
                res["ac1_source_accounting_and_audit"]["log_retention_mode"],
            )
            self.assertEqual(
                "clean_clone_formal_only",
                res["ac2_native_3b_semantic_admission"]["log_retention_mode"],
            )
            self.assertTrue(res["ac5_cli_page_observability_parity"]["planning_page"]["stage_3c_allowed"])
            self.assertTrue(res["ac5_cli_page_observability_parity"]["logs_excluded_from_global_search"])
            self.assertTrue(res["ac5_cli_page_observability_parity"]["surfaces_agree"])
            non_lock_logs = (
                [
                    p.relative_to(clean_root).as_posix()
                    for p in (clean_root / "logs").rglob("*")
                    if p.is_file()
                    and not p.relative_to(clean_root).as_posix().startswith("logs/ci/b-route-operations/locks/")
                ]
                if (clean_root / "logs").exists()
                else []
            )
            self.assertEqual([], non_lock_logs)

    def test_post_story_5_3_and_5_8_forward_compatibility_and_strict_pre_3c_guard(self) -> None:
        with tempfile.TemporaryDirectory(prefix="b_route_s52_post53_") as td:
            tmp_root = Path(td).resolve()
            _copy_clean_clone_repo(tmp_root, rev1_only=True, compact_receipt=True)

            tasks_path = tmp_root / reward_adopt.TASKS_MASTER_PATH
            tasks_doc = codec.strict_json_loads(tasks_path.read_bytes())
            tasks_doc["master"]["tasks"].append({
                "id": 134,
                "title": "Governed B-route Reward production command",
                "status": "pending",
                "dependencies": [114],
            })
            tasks_path.write_bytes(_encode(tasks_doc))

            # Un-governed id > 133 task MUST fail in default mode!
            diags_ungov: list[dict] = []
            reward_adopt._verify_ac3_shared_publication_and_identity(
                tmp_root,
                reward_adopt.DEFAULT_OPERATION_ID,
                reward_adopt.DEFAULT_PLAN_ID,
                strict_pre_3c=False,
                diagnostics=diags_ungov,
            )
            self.assertTrue(
                any(d.get("entity_id") == reward_adopt.ORIGINS_PATH for d in diags_ungov),
                msg=f"expected ungoverned task rejection, got {diags_ungov}",
            )

            # Register task 134 in tasks_back + Stage-3C binding + origins rev 2 + Story 5.8 policy rev 2
            back_path = tmp_root / reward_adopt.TASKS_BACK_PATH
            back_doc = codec.strict_json_loads(back_path.read_bytes())
            back_doc.append({"id": "NG-0134", "taskmaster_id": 134, "title": "Governed Reward cmd", "status": "pending"})
            back_path.write_bytes(_encode(back_doc))

            plan_rel = f"docs/planning/b-route/plans/{reward_adopt.DEFAULT_PLAN_ID}/1.json"
            plan_raw = (tmp_root / plan_rel).read_bytes()
            plan_doc = codec.strict_json_loads(plan_raw)
            plan_dg = codec.raw_digest(plan_raw)
            plan_ref_obj = {
                "path": plan_rel,
                "schema_version": "newrouge.b-route-plan.v1",
                "entity_id": reward_adopt.DEFAULT_PLAN_ID,
                "revision": 1,
                "digest": plan_dg,
                "verification_mode": "raw",
                "codec_version": None,
            }
            binding_rel = f"docs/planning/b-route/bindings/{reward_adopt.DEFAULT_PLAN_ID}/1.json"
            binding_doc = {
                "schema_version": "newrouge.b-route-binding.v1",
                "plan_id": reward_adopt.DEFAULT_PLAN_ID,
                "binding_revision": 1,
                "plan_ref": plan_ref_obj,
                "stage": "3C",
                "task_mappings": [
                    {
                        "task_id": 134,
                        "view_refs": [{"view": "back", "business_id": "NG-0134"}],
                        "requirement_ids": [plan_doc["requirements"][1]["requirement_id"]],
                        "flow_ids": [reward_adopt.EXPECTED_FLOW_ID],
                        "part_kinds": ["domain_rules"],
                        "roles": ["producer"],
                        "obligation_ids": [],
                    }
                ],
                "parts": plan_doc["definitions"]["flows"][0]["parts"],
                "implementation_objects": [],
                "obligations": [],
                "manifest_refs": [],
                "other_verification_refs": [],
            }
            binding_bytes = commit_projection.serialized(binding_doc)
            _write_bytes(tmp_root, binding_rel, binding_bytes)
            binding_ref_obj = {
                "path": binding_rel,
                "schema_version": "newrouge.b-route-binding.v1",
                "entity_id": reward_adopt.DEFAULT_PLAN_ID,
                "revision": 1,
                "digest": codec.raw_digest(binding_bytes),
                "verification_mode": "raw",
                "codec_version": None,
            }

            origins_path = tmp_root / reward_adopt.ORIGINS_PATH
            before_origins_raw = origins_path.read_bytes()
            origins_doc = codec.strict_json_loads(before_origins_raw)
            origins_doc["revision"] = 2
            origins_doc["tasks"] = [
                {
                    "task_id": 134,
                    "source_refs": [],
                    "plan_refs": [plan_ref_obj],
                    "binding_refs": [binding_ref_obj],
                }
            ]
            origins_bytes = commit_projection.serialized(origins_doc)
            origins_path.write_bytes(origins_bytes)

            pol_path = tmp_root / reward_adopt.POLICY_PATH
            before_pol_raw = pol_path.read_bytes()
            pol_doc = codec.strict_json_loads(before_pol_raw)
            pol_doc["policy_revision"] = 2
            pol_doc["switch_boundary"]["default_route"] = "B"
            pol_doc["switch_boundary"]["a_write_allowed"] = False
            pol_doc["switch_boundary"]["allowed_a_operations"] = []
            pol_bytes = commit_projection.serialized(pol_doc)
            pol_path.write_bytes(pol_bytes)

            # Advance scope_head to OP-reward-53-compile sealing predecessor OP-reward-52-adopt-20261126.json
            old_commit_rel = f"docs/planning/b-route/commits/{reward_adopt.DEFAULT_OPERATION_ID}.json"
            old_commit_raw = (tmp_root / old_commit_rel).read_bytes()
            old_commit_doc = codec.strict_json_loads(old_commit_raw)
            new_op_id = "OP-reward-53-compile-20261127"
            new_commit_rel = f"docs/planning/b-route/commits/{new_op_id}.json"
            new_commit_doc = copy.deepcopy(old_commit_doc)
            new_commit_doc["operation_id"] = new_op_id
            new_commit_doc["revision"] = 1
            new_commit_doc["binding_refs"] = [binding_ref_obj]
            new_commit_doc["authority"] = [
                *old_commit_doc["authority"],
                {
                    "path": old_commit_rel,
                    "before_digest": codec.raw_digest(old_commit_raw),
                    "after_digest": codec.raw_digest(old_commit_raw),
                },
                {
                    "path": plan_rel,
                    "before_digest": plan_dg,
                    "after_digest": plan_dg,
                },
            ]
            new_commit_doc["targets"] = [
                {
                    "path": binding_rel,
                    "before_digest": None,
                    "after_digest": codec.raw_digest(binding_bytes),
                    "verification_mode": "immutable_bytes",
                    "codec_version": None,
                    "projection_digest": codec.raw_digest(binding_bytes),
                },
                {
                    "path": reward_adopt.POLICY_PATH,
                    "before_digest": codec.raw_digest(before_pol_raw),
                    "after_digest": codec.raw_digest(pol_bytes),
                    "verification_mode": "immutable_bytes",
                    "codec_version": None,
                    "projection_digest": codec.raw_digest(pol_bytes),
                },
                {
                    "path": reward_adopt.ORIGINS_PATH,
                    "before_digest": codec.raw_digest(before_origins_raw),
                    "after_digest": codec.raw_digest(origins_bytes),
                    "verification_mode": "immutable_bytes",
                    "codec_version": None,
                    "projection_digest": codec.raw_digest(origins_bytes),
                },
            ]
            new_commit_doc["result"]["target_paths"] = [binding_rel, reward_adopt.POLICY_PATH, reward_adopt.ORIGINS_PATH]
            new_commit_bytes = commit_projection.serialized(new_commit_doc)
            _write_bytes(tmp_root, new_commit_rel, new_commit_bytes)

            base_cat = codec.strict_json_loads((tmp_root / reward_adopt.CATALOG_PATH).read_bytes())
            (tmp_root / reward_adopt.CATALOG_PATH).write_bytes(
                _build_rev1_or_updated_catalog(
                    base_cat,
                    revision=2,
                    policy_raw=pol_bytes,
                    policy_rev=2,
                    origins_raw=origins_bytes,
                    origins_rev=2,
                    receipt_rel=new_commit_rel,
                    receipt_id=new_op_id,
                    receipt_rev=1,
                    receipt_raw=new_commit_bytes,
                    binding_refs=[binding_ref_obj],
                    task_index=[{"task_id": 134, "plan_refs": [plan_ref_obj], "binding_refs": [binding_ref_obj]}],
                )
            )

            # Under strict_pre_3c=True, post-5.3/5.8 state MUST fail closed!
            strict_post = reward_adopt.verify_reward_no_task_adoption(
                tmp_root, strict_pre_3c=True, include_contract_probes=True
            )
            self.assertFalse(strict_post["ok"])

            # Under default strict_pre_3c=False, post-5.3/5.8 state (including AC-4 policy tamper probe!) MUST pass 100%!
            default_post = reward_adopt.verify_reward_no_task_adoption(
                tmp_root, strict_pre_3c=False, include_contract_probes=True
            )
            self.assertTrue(default_post["ok"], msg=json.dumps(default_post["diagnostics"], indent=2))
            self.assertEqual(
                "post_adoption_governed_3c",
                default_post["ac3_shared_publication_and_identity"]["downstream_mode"],
            )
            self.assertEqual(
                new_op_id,
                default_post["ac3_shared_publication_and_identity"]["read_target_operation_id"],
            )
            self.assertEqual("B", default_post["ac3_shared_publication_and_identity"]["policy_default_route"])

    def test_ac4_tamper_drift_and_ac6_negative_controls_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="b_route_s52_neg_") as td:
            tmp_root = Path(td).resolve()
            _copy_clean_clone_repo(tmp_root, rev1_only=True, compact_receipt=True)

            # Tamper incremental GDD -> AC-1 receipt authority & recomputed manifest must fail closed with digest_mismatch
            gdd_path = tmp_root / reward_adopt.INCREMENTAL_GDD_PATH
            gdd_path.write_bytes(gdd_path.read_bytes() + b"\n# tampered\n")
            res_drift = reward_adopt.verify_reward_no_task_adoption(
                tmp_root, strict_pre_3c=True, include_contract_probes=True
            )
            self.assertFalse(res_drift["ok"])
            self.assertFalse(res_drift["formal_adoption"])
            self.assertTrue(
                any(
                    d.get("reason_code") == codec.ReasonCode.DIGEST_MISMATCH.value
                    and d.get("entity_id") == reward_adopt.INCREMENTAL_GDD_PATH
                    for d in res_drift["diagnostics"]
                )
            )

            # Restore GDD, then delete a legacy task (id=61) -> AC-3 must fail closed
            shutil.copyfile(REPO_ROOT / reward_adopt.INCREMENTAL_GDD_PATH, gdd_path)
            tasks_path = tmp_root / reward_adopt.TASKS_MASTER_PATH
            tasks_doc = codec.strict_json_loads(tasks_path.read_bytes())
            tasks_doc["master"]["tasks"] = [
                t for t in tasks_doc["master"]["tasks"] if t.get("id") != 61
            ]
            tasks_path.write_bytes(_encode(tasks_doc))
            res_deleted = reward_adopt.verify_reward_no_task_adoption(
                tmp_root, strict_pre_3c=False, include_contract_probes=True
            )
            self.assertFalse(res_deleted["ok"])
            self.assertTrue(
                any(d.get("entity_id") == reward_adopt.TASKS_MASTER_PATH for d in res_deleted["diagnostics"])
            )

            # Inject *ForTest identifier into 1.json definitions -> AC-2 fake_interface_used dynamic check fails closed
            _copy_clean_clone_repo(tmp_root, rev1_only=True, compact_receipt=True)
            plan_rel = f"docs/planning/b-route/plans/{reward_adopt.DEFAULT_PLAN_ID}/1.json"
            plan_doc = codec.strict_json_loads((tmp_root / plan_rel).read_bytes())
            plan_doc["definitions"]["commands"][0]["id"] = "reward-ResolveRewardForTest-cmd"
            ac2_diags: list[dict] = []
            ac2_res = reward_adopt._verify_ac2_native_3b_semantic_admission(
                tmp_root, plan_doc, reward_adopt.DEFAULT_PLAN_ID, ac2_diags
            )
            self.assertFalse(ac2_res["ok"])
            self.assertTrue(ac2_res["fake_interface_used"])

    def test_knowledge_projection_pending_crash_safety_and_predecessor_receipt_freshness(self) -> None:
        with tempfile.TemporaryDirectory(prefix="b_route_s52_proj_") as td:
            p_root = Path(td).resolve()
            _copy_clean_clone_repo(p_root, rev1_only=True, compact_receipt=True)
            commit_rel = f"docs/planning/b-route/commits/{reward_adopt.DEFAULT_OPERATION_ID}.json"
            commit_doc = codec.strict_json_loads((p_root / commit_rel).read_bytes())
            op_dg = commit_doc["operation_digest"]
            op_dir = "logs/ci/b-route-operations/operations/dir1"

            # Case 1: commit.json complete + reserved 3C operation.json matching (op_id, frozen_digest) -> OK
            _write_bytes(p_root, f"{op_dir}/commit.json", _encode({
                "schema_version": "newrouge.b-route-commit-intent.v1",
                "operation_id": reward_adopt.DEFAULT_OPERATION_ID,
                "frozen_digest": op_dg,
                "phase": "complete",
            }))
            _write_bytes(p_root, f"{op_dir}/operation.json", _encode({
                "schema_version": "newrouge.b-route-task-compilation-operation.v1",
                "operation_id": reward_adopt.DEFAULT_OPERATION_ID,
                "frozen_digest": op_dg,
                "state": "reserved",
            }))
            proj_ok = projection.build_b_route_knowledge_projection(
                p_root, mode="workspace_preview", flow_id=reward_adopt.EXPECTED_FLOW_ID, compute_impact=False
            )
            self.assertTrue(proj_ok["ok"], msg=json.dumps(proj_ok["issues"], indent=2))
            self.assertEqual([], proj_ok["pending_operations"])

            # Case 2: Leftover commit.pending.json (crash at before_pending_cleanup) -> BLOCKED!
            pending_marker = p_root / f"{op_dir}/commit.pending.json"
            _write_bytes(p_root, f"{op_dir}/commit.pending.json", _encode({
                "schema_version": "newrouge.b-route-commit.v1.pending",
                "operation_id": reward_adopt.DEFAULT_OPERATION_ID,
                "frozen_digest": op_dg,
            }))
            proj_crash = projection.build_b_route_knowledge_projection(
                p_root, mode="workspace_preview", flow_id=reward_adopt.EXPECTED_FLOW_ID, compute_impact=False
            )
            self.assertFalse(proj_crash["ok"])
            self.assertEqual("blocked", proj_crash["status"])
            flagged_paths = {row["path"] for row in proj_crash["pending_operations"]}
            self.assertIn(f"{op_dir}/commit.pending.json", flagged_paths)
            self.assertIn(f"{op_dir}/operation.json", flagged_paths)
            pending_marker.unlink()

            # Case 3: frozen_digest mismatch on operation.json -> BLOCKED!
            _write_bytes(p_root, f"{op_dir}/operation.json", _encode({
                "schema_version": "newrouge.b-route-adoption-operation.v1",
                "operation_id": reward_adopt.DEFAULT_OPERATION_ID,
                "frozen_digest": "sha256:" + ("0" * 64),
                "state": "reserved",
            }))
            proj_mismatch = projection.build_b_route_knowledge_projection(
                p_root, mode="workspace_preview", flow_id=reward_adopt.EXPECTED_FLOW_ID, compute_impact=False
            )
            self.assertFalse(proj_mismatch["ok"])
            self.assertIn(f"{op_dir}/operation.json", {r["path"] for r in proj_mismatch["pending_operations"]})

            # Restore matching operation.json, advance scope_head to successor receipt sealing predecessor commit_rel:
            # verify predecessor committed_ops + predecessor sealed logs (not stale when absent, stale when tampered!)
            _write_bytes(p_root, f"{op_dir}/operation.json", _encode({
                "schema_version": "newrouge.b-route-adoption-operation.v1",
                "operation_id": reward_adopt.DEFAULT_OPERATION_ID,
                "frozen_digest": op_dg,
                "state": "reserved",
            }))
            plan_rel = f"docs/planning/b-route/plans/{reward_adopt.DEFAULT_PLAN_ID}/1.json"
            plan_dg = codec.raw_digest((p_root / plan_rel).read_bytes())
            old_commit_raw = (p_root / commit_rel).read_bytes()
            succ_id = "OP-succ-20261127"
            succ_rel = f"docs/planning/b-route/commits/{succ_id}.json"
            orig_bytes_p = (p_root / reward_adopt.ORIGINS_PATH).read_bytes()
            orig_doc_p = codec.strict_json_loads(orig_bytes_p)
            succ_doc = copy.deepcopy(commit_doc)
            succ_doc["operation_id"] = succ_id
            succ_doc["revision"] = 1
            succ_doc["authority"] = [
                *[r for r in commit_doc["authority"] if not str(r.get("path", "")).startswith("logs/")],
                {"path": commit_rel, "before_digest": codec.raw_digest(old_commit_raw),
                 "after_digest": codec.raw_digest(old_commit_raw)},
                {"path": plan_rel, "before_digest": plan_dg, "after_digest": plan_dg},
            ]
            succ_doc["targets"] = [
                {"path": reward_adopt.ORIGINS_PATH, "verification_mode": "immutable_bytes",
                 "before_digest": codec.raw_digest(orig_bytes_p),
                 "after_digest": codec.raw_digest(orig_bytes_p),
                 "codec_version": None,
                 "projection_digest": codec.raw_digest(orig_bytes_p)},
            ]
            succ_doc["result"]["target_paths"] = [reward_adopt.ORIGINS_PATH]
            succ_raw = commit_projection.serialized(succ_doc)
            _write_bytes(p_root, succ_rel, succ_raw)
            base_cat_p = codec.strict_json_loads((p_root / reward_adopt.CATALOG_PATH).read_bytes())
            (p_root / reward_adopt.CATALOG_PATH).write_bytes(
                _build_rev1_or_updated_catalog(
                    base_cat_p,
                    revision=2,
                    policy_raw=(p_root / reward_adopt.POLICY_PATH).read_bytes(),
                    policy_rev=1,
                    origins_raw=orig_bytes_p,
                    origins_rev=1,
                    receipt_rel=succ_rel,
                    receipt_id=succ_id,
                    receipt_rev=1,
                    receipt_raw=succ_raw,
                )
            )

            proj_pred = projection.build_b_route_knowledge_projection(
                p_root, mode="workspace_preview", flow_id=reward_adopt.EXPECTED_FLOW_ID, compute_impact=False
            )
            self.assertTrue(proj_pred["ok"], msg=json.dumps(proj_pred["issues"], indent=2))
            self.assertEqual("ok", proj_pred["status"])
            self.assertEqual([], proj_pred["pending_operations"])
            self.assertEqual(0, proj_pred["summary"]["stale"])

            # Tamper a log file referenced in 1.json on disk -> must fail closed as stale!
            _write_bytes(p_root, reward_adopt.RETAINED_3B_ADMISSION, b"{\"tampered\": true}\n")
            proj_tampered_log = projection.build_b_route_knowledge_projection(
                p_root, mode="workspace_preview", flow_id=reward_adopt.EXPECTED_FLOW_ID, compute_impact=False
            )
            self.assertGreater(proj_tampered_log["summary"]["stale"], 0)

    def test_cli_forbids_mutation_draft_flags_and_skip_contract_probes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="b_route_s52_cli_") as td:
            tmp_root = Path(td).resolve()
            _copy_clean_clone_repo(tmp_root, rev1_only=True, compact_receipt=True)

            for flag in verify_cli.FORBIDDEN_MUTATION_FLAGS:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = verify_cli.main(["--root", str(tmp_root), flag])
                payload = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
                self.assertEqual(2, rc, msg=f"expected exit 2 for forbidden flag {flag}")
                self.assertFalse(payload["ok"])
                self.assertFalse(payload["formal_adoption"])
                self.assertEqual(codec.ReasonCode.CONFLICT.value, payload["reason_code"])

            # --skip-contract-probes MUST fail closed with exit 2
            buf_skip = io.StringIO()
            with contextlib.redirect_stdout(buf_skip):
                rc_skip = verify_cli.main(["--root", str(tmp_root), "--skip-contract-probes"])
            payload_skip = codec.strict_json_loads(buf_skip.getvalue().encode("utf-8"))
            self.assertEqual(2, rc_skip)
            self.assertFalse(payload_skip["ok"])
            self.assertFalse(payload_skip["formal_adoption"])

            # dev_cli_builders must reject forbidden flags too
            class _DummyArgs:
                root = str(tmp_root)
                draft = True

            with self.assertRaises(ValueError):
                dev_cli_builders.build_b_route_reward_adoption_verify_cmd(_DummyArgs())

            # dev_cli dispatch + exclusive report creation & no-overwrite
            report_rel = "logs/ci/story-5-2-test/verify-report.json"
            buf_ok = io.StringIO()
            with contextlib.redirect_stdout(buf_ok):
                rc_ok = dev_cli.main([
                    "b-route-reward-adoption-verify",
                    "--root", str(tmp_root),
                    "--strict-pre-3c",
                    "--report", report_rel,
                ])
            out_ok = codec.strict_json_loads(buf_ok.getvalue().encode("utf-8"))
            self.assertEqual(0, rc_ok, msg=json.dumps(out_ok.get("diagnostics"), indent=2))
            self.assertTrue(out_ok["ok"])
            self.assertTrue((tmp_root / report_rel).is_file())

            buf_dup = io.StringIO()
            with contextlib.redirect_stdout(buf_dup):
                rc_dup = verify_cli.main([
                    "--root", str(tmp_root),
                    "--strict-pre-3c",
                    "--report", report_rel,
                ])
            self.assertEqual(2, rc_dup)

    def test_zero_json_loads_in_new_b_route_modules(self) -> None:
        for rel in (
            "scripts/python/_b_route_reward_no_task_adoption.py",
            "scripts/python/verify_b_route_reward_no_task_adoption.py",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "loads"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "json"
                ):
                    self.fail(f"Forbidden json.loads found in {rel}:{node.lineno}")


if __name__ == "__main__":
    unittest.main()
