"""Deterministic tests for Story 5.1 Reward scope, reuse, and pre-Task boundary inventory."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

SCRIPTS_PY = Path(__file__).resolve().parents[1]
SCRIPTS_SC = SCRIPTS_PY.parent / "sc"
REPO_ROOT = SCRIPTS_PY.parents[1]
for p in (str(SCRIPTS_PY), str(SCRIPTS_SC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import _b_route_codec as codec
import _b_route_reward_scope_inventory as scope_inv
import dev_cli
import dev_cli_builders
import inventory_b_route_reward_scope as scope_cli


DIAG_KEYS = {"reason_code", "stage", "entity_id", "expected", "actual", "resume_ref"}


def _create_dir_reparse(link_path: Path, target_path: Path) -> None:
    """Create a real directory junction on Windows or symlink on POSIX without skipping."""
    link_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise AssertionError(f"mklink /J failed: {proc.stdout} {proc.stderr}")
    else:
        os.symlink(target_path, link_path, target_is_directory=True)


def _remove_dir_reparse(link_path: Path) -> None:
    if not os.path.lexists(link_path):
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "rmdir", str(link_path)], capture_output=True, check=False)
    else:
        link_path.unlink(missing_ok=True)


def _materialize_isolated_repo(dst_root: Path, *, include_b_route_governance: bool = True) -> None:
    """Copy tracked Reward scope inventory files, mapped tests, and baseline into a temp workspace."""
    m1_doc = codec.strict_json_loads((REPO_ROOT / "docs/testing/mvg/m1-full.json").read_bytes())
    target_flow = next(
        f for f in m1_doc["flows"] if isinstance(f, dict) and f.get("id") == scope_inv.TARGET_FLOW_ID
    )
    tests_by_id = {
        t["id"]: t["path"]
        for t in m1_doc["tests"]
        if isinstance(t, dict) and isinstance(t.get("id"), str) and isinstance(t.get("path"), str)
    }
    mapped_test_paths = [
        tests_by_id[tid] for tid in target_flow.get("test_ids", []) if tid in tests_by_id
    ]
    gov_rels: list[str] = []
    if include_b_route_governance:
        for grel in (scope_inv.CATALOG_PATH, scope_inv.ORIGINS_PATH, scope_inv.ADOPTION_RECEIPT_PATH):
            if (REPO_ROOT / grel).is_file():
                gov_rels.append(grel)
    rels = (
        *scope_inv.TRACKED_INVENTORY_FILES,
        scope_inv.DEFAULT_BASELINE_PATH,
        *mapped_test_paths,
        *gov_rels,
    )
    for rel in dict.fromkeys(rels):
        src = REPO_ROOT / rel
        target = dst_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)


class RewardScopeInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.live = scope_inv.run_reward_scope_inventory(REPO_ROOT, verify_committed=True)

    def _assert_diag_shape(self, diag: dict) -> None:
        self.assertEqual(set(diag.keys()), DIAG_KEYS)
        self.assertIn(diag["reason_code"], {c.value for c in codec.ReasonCode})
        if diag["stage"] is not None:
            self.assertIn(diag["stage"], {s.value for s in codec.Stage})

    def test_ac1_live_reuse_gap_map_digests_and_reference_tasks_only(self) -> None:
        res = self.live
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertEqual(res["schema_version"], scope_inv.SCHEMA_VERSION)
        self.assertEqual(res["status"], "passed")
        self.assertTrue(res["git_live"]["git_available"])
        self.assertTrue(res["git_live"]["head"])
        self.assertTrue(res["source_set_audit"]["cumulative_sources_valid"])
        self.assertIn(scope_inv.TASK_BASELINE_SOURCE_PATH, res["source_set_audit"]["active_sources"])
        self.assertIn(scope_inv.INCREMENTAL_SOURCE_PATH, res["source_set_audit"]["active_sources"])
        self.assertEqual(res["source_set_audit"]["retirements_count"], 3)

        gap_map = res["reuse_gap_map"]
        self.assertEqual(gap_map["target_flow_id"], "combat-reward-return")
        self.assertTrue(gap_map["critical_manifest_contains_target_flow"])
        mapped_test_ids = {t["test_id"] for t in gap_map["mapped_tests"]}
        self.assertTrue({"reward-core", "reward-input", "reward-idempotency", "reward-route"} <= mapped_test_ids)
        for mt in gap_map["mapped_tests"]:
            self.assertTrue(mt["verified_on_disk"], mt)
        self.assertGreaterEqual(len(gap_map["flow_handoffs"]), 4)
        self.assertEqual(
            gap_map["requirement_ids"],
            ["FR-T0061", "FR-T0083", "FR-T0084", "FR-T0085", "FR-T0114", "FR-T0115", "FR-T0128"],
        )

        refs = gap_map["inspection_reference_tasks"]
        self.assertEqual(refs["task_ids"], [61, 83, 84, 85, 114, 115, 128])
        self.assertEqual(refs["role"], "inspection_reference_only")
        self.assertFalse(refs["is_new_task_allocation"])
        self.assertIsNone(refs["mandatory_rebuild_or_rerun_count"])
        self.assertEqual(len(refs["entries"]), 7)
        for entry in refs["entries"]:
            self.assertTrue(entry["present_in_master"])
            self.assertEqual(entry["role"], "inspection_reference_only")
            self.assertFalse(entry["is_new_task_allocation"])
            self.assertIsNone(entry["mandatory_rebuild_or_rerun_count"])

        digests = {item["path"]: item for item in gap_map["tracked_file_digests"]}
        self.assertEqual(len(digests), len(scope_inv.TRACKED_INVENTORY_FILES))
        self.assertEqual(len(digests), 31)
        for item in digests.values():
            self.assertIn("size_bytes", item)
            self.assertTrue(str(item["raw_digest"]).startswith("sha256:"))
            self.assertTrue(str(item["normalized_digest"]).startswith("sha256:"))

        committed = codec.strict_json_loads((REPO_ROOT / scope_inv.DEFAULT_BASELINE_PATH).read_bytes())
        self.assertEqual(committed["story_key"], scope_inv.STORY_KEY_ID)
        self.assertTrue(committed["story_key"].isascii())
        for item in committed["reuse_gap_map"]["tracked_file_digests"]:
            self.assertEqual(set(item.keys()), {"path", "normalized_digest"})

    def test_ac1_negative_rejects_reference_tasks_as_new_allocation_or_rebuild_count(self) -> None:
        bad_new_alloc = scope_inv.run_reward_scope_inventory(
            REPO_ROOT,
            proposal={
                "inspection_reference_tasks": {
                    "role": "new_task_allocation",
                    "is_new_task_allocation": True,
                    "mandatory_rebuild_or_rerun_count": 7,
                },
            },
        )
        self.assertFalse(bad_new_alloc["ok"])
        codes = [d["reason_code"] for d in bad_new_alloc["diagnostics"]]
        self.assertIn(codec.ReasonCode.CONFLICT.value, codes)
        for d in bad_new_alloc["diagnostics"]:
            self._assert_diag_shape(d)

    def test_ac2_replacement_boundary_coupling_evidence_and_no_prefreeze_or_naming_failure(self) -> None:
        rb = self.live["replacement_boundary"]
        pce = rb["production_coupling_evidence"]
        self.assertEqual(
            set(pce.keys()),
            {
                "resolve_reward_for_test",
                "skip_remaining_rewards_for_test",
                "ui_for_test_hooks",
                "mutable_dictionary_snapshot_reads",
                "internal_selection_state_access",
            },
        )
        resolve_ev = pce["resolve_reward_for_test"]
        skip_ev = pce["skip_remaining_rewards_for_test"]
        ui_ev = pce["ui_for_test_hooks"]
        snap_ev = pce["mutable_dictionary_snapshot_reads"]
        state_ev = pce["internal_selection_state_access"]
        thin_adapter_present = (REPO_ROOT / "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs").is_file()
        if thin_adapter_present:
            # Post-Story 5.5: production scripts are decoupled (only test-isolated *ForTest declarations remain),
            # while committed baseline preserves full historical pre-adoption coupling evidence.
            import _b_route_reward_thin_adapter as reward_adapter

            self.assertEqual(
                reward_adapter._find_gd_production_forbidden_hits(
                    (REPO_ROOT / "Game.Godot/Scripts/RewardScene.gd").read_text(encoding="utf-8")
                ),
                [],
            )
            self.assertEqual(
                reward_adapter._find_gd_production_forbidden_hits(
                    (REPO_ROOT / "Game.Godot/Scripts/Main.gd").read_text(encoding="utf-8"),
                    allow_snapshot_def=True,
                ),
                [],
            )
            self.assertEqual(len(resolve_ev["Game.Godot/Scripts/RewardScene.gd"]), 0)
            self.assertTrue(
                all(h["snippet"].startswith("func ResolveRewardForTest(") for h in resolve_ev["Game.Godot/Scripts/Main.gd"])
            )
            self.assertEqual(len(skip_ev["Game.Godot/Scripts/RewardScene.gd"]), 0)
            self.assertTrue(
                all(
                    h["snippet"].startswith(("func SkipRemainingRewardsForTest(", "return SkipRemainingRewardsForTest("))
                    for h in skip_ev["Game.Godot/Scripts/Main.gd"]
                )
            )
            self.assertTrue(
                all(
                    h["snippet"].startswith("func ") or "GetOfferedCardIdsForTest()" in h["snippet"]
                    for h in ui_ev["Game.Godot/Scripts/RewardScene.gd"]
                )
            )
            self.assertEqual(len(snap_ev["Game.Godot/Scripts/RewardScene.gd"]), 0)
            self.assertTrue(
                all(
                    h["snippet"].startswith("func GetRewardOfferSnapshotForScene(")
                    for h in snap_ev["Game.Godot/Scripts/Main.gd"]
                )
            )
            self.assertEqual(len(state_ev["Game.Godot/Scripts/RewardScene.gd"]), 0)
            self.assertEqual(len(state_ev["Game.Godot/Scripts/Main.gd"]), 0)
            committed_doc = codec.strict_json_loads(
                (REPO_ROOT / scope_inv.DEFAULT_BASELINE_PATH).read_bytes()
            )
            hist_pce = committed_doc["replacement_boundary"]["production_coupling_evidence"]
            self.assertGreaterEqual(len(hist_pce["resolve_reward_for_test"]["Game.Godot/Scripts/RewardScene.gd"]), 4)
            self.assertGreaterEqual(len(hist_pce["resolve_reward_for_test"]["Game.Godot/Scripts/Main.gd"]), 1)
            self.assertGreaterEqual(len(hist_pce["skip_remaining_rewards_for_test"]["Game.Godot/Scripts/RewardScene.gd"]), 1)
            self.assertGreaterEqual(len(hist_pce["skip_remaining_rewards_for_test"]["Game.Godot/Scripts/Main.gd"]), 1)
            self.assertGreaterEqual(len(hist_pce["ui_for_test_hooks"]["Game.Godot/Scripts/RewardScene.gd"]), 5)
            self.assertGreaterEqual(len(hist_pce["mutable_dictionary_snapshot_reads"]["Game.Godot/Scripts/RewardScene.gd"]), 1)
            self.assertGreaterEqual(len(hist_pce["mutable_dictionary_snapshot_reads"]["Game.Godot/Scripts/Main.gd"]), 1)
            self.assertGreaterEqual(len(hist_pce["internal_selection_state_access"]["Game.Godot/Scripts/RewardScene.gd"]), 1)
            self.assertGreaterEqual(len(hist_pce["internal_selection_state_access"]["Game.Godot/Scripts/Main.gd"]), 1)
        else:
            self.assertGreaterEqual(len(resolve_ev["Game.Godot/Scripts/RewardScene.gd"]), 4)
            self.assertGreaterEqual(len(resolve_ev["Game.Godot/Scripts/Main.gd"]), 1)
            self.assertGreaterEqual(len(skip_ev["Game.Godot/Scripts/RewardScene.gd"]), 1)
            self.assertGreaterEqual(len(skip_ev["Game.Godot/Scripts/Main.gd"]), 1)
            self.assertGreaterEqual(len(ui_ev["Game.Godot/Scripts/RewardScene.gd"]), 5)
            self.assertGreaterEqual(len(snap_ev["Game.Godot/Scripts/RewardScene.gd"]), 1)
            self.assertGreaterEqual(len(snap_ev["Game.Godot/Scripts/Main.gd"]), 1)
            self.assertGreaterEqual(len(state_ev["Game.Godot/Scripts/RewardScene.gd"]), 1)
            self.assertGreaterEqual(len(state_ev["Game.Godot/Scripts/Main.gd"]), 1)

        resp = rb["replacement_responsibilities"]
        self.assertEqual(
            set(resp.keys()),
            {"controlled_production_command", "immutable_readonly_state", "thin_csharp_scene_adapter"},
        )
        self.assertEqual(len(rb["preserved_domain_and_route_owners"]), 4)
        self.assertTrue(rb["existing_domain_and_route_owners_preserved"])
        self.assertFalse(rb["existing_flow_declared_failed_by_naming_alone"])
        self.assertFalse(rb["future_api_class_or_node_names_prefrozen"])

    def test_ac2_negative_rejects_prefrozen_api_names_or_naming_only_flow_failure(self) -> None:
        prefreeze = scope_inv.run_reward_scope_inventory(
            REPO_ROOT,
            proposal={
                "future_api_class_or_node_names_prefrozen": True,
                "frozen_future_class_names": ["RewardCommandDispatcherV2"],
                "frozen_future_node_paths": ["RootMargin/VBox/NewHardcodedButton"],
                "conditional_public_boundary_updates": [{"candidate_id": "x", "names_prefrozen": True}],
                "replacement_responsibilities": {"thin_csharp_scene_adapter": {"names_prefrozen": True}},
            },
        )
        self.assertFalse(prefreeze["ok"])
        self.assertGreaterEqual(len(prefreeze["diagnostics"]), 5)
        self.assertTrue(all(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in prefreeze["diagnostics"]))

        naming_fail = scope_inv.run_reward_scope_inventory(
            REPO_ROOT,
            proposal={"existing_flow_declared_failed_by_naming_alone": True},
        )
        self.assertFalse(naming_fail["ok"])
        self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in naming_fail["diagnostics"]))

    def test_ac3_scope_guardrails_and_negative_expansion_or_synonymous_flow_rejection(self) -> None:
        sg = self.live["scope_guardrails"]
        self.assertEqual(sg["target_flow_id"], "combat-reward-return")
        self.assertEqual(sg["standalone_route_owned_scene"], "Game.Godot/Scenes/Reward.tscn")
        self.assertTrue(sg["standalone_scene_verified"])
        self.assertTrue(sg["save_boundary_preserved"])
        self.assertTrue(sg["map_return_ownership_preserved"])
        self.assertTrue(sg["offer_lock_and_order_preserved"])
        self.assertTrue(sg["ui_rng_non_advancement_preserved"])
        self.assertTrue(sg["manual_scene_zones_preserved"])
        self.assertEqual(
            sg["out_of_scope_expansions_rejected"],
            [
                "combat_or_map_full_refactor",
                "whole_repo_gdscript_migration",
                "gameplay_or_balance_or_art_redesign",
                "second_synonymous_reward_flow",
            ],
        )

        # Negative proposal: false preservation flags and non-standalone scene override.
        bad_preserve = scope_inv.run_reward_scope_inventory(
            REPO_ROOT,
            proposal={
                "existing_domain_and_route_owners_preserved": False,
                "map_return_ownership_preserved": False,
                "offer_lock_and_order_preserved": False,
                "ui_rng_non_advancement_preserved": False,
                "manual_scene_zones_preserved": False,
                "save_boundary_preserved": False,
                "standalone_route_owned_scene": "Game.Godot/Scenes/Combat.tscn",
            },
        )
        self.assertFalse(bad_preserve["ok"])
        self.assertEqual(len(bad_preserve["diagnostics"]), 7)
        self.assertTrue(all(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in bad_preserve["diagnostics"]))

        # Negative proposal: out-of-scope expansion and second synonymous flow.
        bad_prop = scope_inv.run_reward_scope_inventory(
            REPO_ROOT,
            proposal={
                "requested_expansions": ["combat_or_map_full_refactor", "whole_repo_gdscript_migration"],
                "second_synonymous_reward_flow": True,
            },
        )
        self.assertFalse(bad_prop["ok"])
        self.assertGreaterEqual(len(bad_prop["diagnostics"]), 2)
        self.assertTrue(all(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in bad_prop["diagnostics"]))

        # Negative fixture: injecting a second synonymous Reward flow into m1-full.json.
        with tempfile.TemporaryDirectory(prefix="nr-5-1-synflow-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            m1_path = ws / "docs/testing/mvg/m1-full.json"
            m1_doc = codec.strict_json_loads(m1_path.read_bytes())
            m1_doc["flows"].append({
                "id": "reward-adapter-v2-flow",
                "outcome": "Duplicate synonymous reward flow.",
                "task_ids": [61],
                "test_ids": ["reward-core"],
            })
            m1_path.write_text(json.dumps(m1_doc, indent=2) + "\n", encoding="utf-8")
            syn_res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(syn_res["ok"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in syn_res["diagnostics"]))

    def test_ac4_pre_task_proof_and_negative_deleted_mature_tasks_or_fake_witness_rejection(self) -> None:
        proof = self.live["pre_task_proof"]
        if proof.get("post_adoption_mode"):
            gov_ids = proof.get("post_adoption_governed_b_task_ids", [])
            self.assertEqual(proof["master_task_count"], 133 + len(gov_ids))
            self.assertGreaterEqual(proof["master_status_counts"].get("done", 0), 127)
            self.assertGreaterEqual(proof["master_status_counts"].get("cancelled", 0), 6)
            self.assertTrue(proof.get("historical_zero_task_receipt_verified"))
        else:
            self.assertEqual(proof["master_task_count"], 133)
            self.assertEqual(proof["master_status_counts"], {"cancelled": 6, "done": 127})
        self.assertEqual(proof["reference_task_ids_preserved"], [61, 83, 84, 85, 114, 115, 128])
        self.assertTrue(proof["reference_tasks_preserved"])
        self.assertFalse(proof["mature_tasks_deleted"])
        self.assertFalse(proof["dedicated_change_task_exists"])
        self.assertFalse(proof["dedicated_change_readiness_exists"])
        self.assertFalse(proof["fake_witness_task_created"])
        self.assertTrue(proof["pre_planning_zero_change_task_proven"])

        # Negative fixture 1: deleting mature tasks to fake a zero-task repo.
        with tempfile.TemporaryDirectory(prefix="nr-5-1-deltask-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            tpath = ws / ".taskmaster/tasks/tasks.json"
            tdoc = codec.strict_json_loads(tpath.read_bytes())
            tdoc["master"]["tasks"] = []
            tpath.write_text(json.dumps(tdoc, indent=2) + "\n", encoding="utf-8")
            del_res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(del_res["ok"])
            self.assertTrue(del_res["pre_task_proof"]["mature_tasks_deleted"])
            self.assertFalse(del_res["pre_task_proof"]["pre_planning_zero_change_task_proven"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in del_res["diagnostics"]))

        # Negative fixture 2: creating a fake witness task and premature Chapter 5 readiness before planning.
        with tempfile.TemporaryDirectory(prefix="nr-5-1-witness-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws, include_b_route_governance=False)
            tpath = ws / ".taskmaster/tasks/tasks.json"
            tdoc = codec.strict_json_loads(tpath.read_bytes())
            witness_id = max(r["id"] for r in tdoc["master"]["tasks"]) + 1
            tdoc["master"]["tasks"].append({
                "id": witness_id,
                "title": "Fake witness task for GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1",
                "status": "pending",
                "is_witness_task": True,
            })
            tpath.write_text(json.dumps(tdoc, indent=2) + "\n", encoding="utf-8")
            ch5_file = ws / f"logs/ci/chapter5/readiness/task-{witness_id}.json"
            ch5_file.parent.mkdir(parents=True, exist_ok=True)
            ch5_file.write_text(
                json.dumps({"task_id": witness_id, "source": "GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"}) + "\n",
                encoding="utf-8",
            )
            wit_res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(wit_res["ok"])
            self.assertTrue(wit_res["pre_task_proof"]["fake_witness_task_created"])
            self.assertTrue(wit_res["pre_task_proof"]["dedicated_change_task_exists"])
            self.assertTrue(wit_res["pre_task_proof"]["dedicated_change_readiness_exists"])
            self.assertFalse(wit_res["pre_task_proof"]["pre_planning_zero_change_task_proven"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in wit_res["diagnostics"]))

    def test_ac5_contract_reuse_committed_baseline_verify_no_overwrite_and_junction_rejection(self) -> None:
        ca = self.live["contract_reuse_audit"]
        self.assertTrue(ca["all_reusable_contracts_bcl_only"])
        self.assertTrue(ca["all_reusable_contracts_in_m1_overlay"])
        self.assertEqual(len(ca["reusable_contracts"]), 9)
        self.assertTrue(ca["public_boundary_proposal"]["gratuitous_dto_or_event_creation_rejected"])
        self.assertTrue(self.live["committed_baseline_verification"]["matched"])

        # Negative proposal: gratuitous DTO/event creation.
        bad_dto = scope_inv.run_reward_scope_inventory(
            REPO_ROOT,
            proposal={
                "gratuitous_dto_or_event_creation_rejected": False,
                "unjustified_new_dtos": ["RewardButtonColorDto"],
                "unjustified_new_events": ["core.reward.ui.hovered"],
            },
        )
        self.assertFalse(bad_dto["ok"])
        self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in bad_dto["diagnostics"]))

        # Negative fixture: committed baseline drift detection, report no-overwrite, and Windows junction rejection.
        with tempfile.TemporaryDirectory(prefix="nr-5-1-ac5-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)

            # 1. Tamper committed baseline -> DIGEST_MISMATCH
            base_path = ws / scope_inv.DEFAULT_BASELINE_PATH
            base_doc = codec.strict_json_loads(base_path.read_bytes())
            base_doc["content_digest"] = "sha256:" + ("0" * 64)
            base_path.write_text(json.dumps(base_doc, indent=2) + "\n", encoding="utf-8")
            drift_res = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertFalse(drift_res["ok"])
            self.assertFalse(drift_res["committed_baseline_verification"]["matched"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.DIGEST_MISMATCH.value for d in drift_res["diagnostics"]))

            # 2. Write report once succeeds; second write to same report path blocks with CONFLICT (no overwrite).
            report_rel = "logs/ci/2026-11-26/b-route-reward-scope/test-run/report.json"
            clean_res = scope_inv.run_reward_scope_inventory(ws, verify_committed=False)
            written = scope_inv.write_scope_report(ws, report_rel, clean_res)
            self.assertTrue(written.is_file())
            with self.assertRaises(codec.CodecError) as ctx:
                scope_inv.write_scope_report(ws, report_rel, clean_res)
            self.assertEqual(ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)

            # 3. Windows junction / POSIX symlink in --report parent is rejected with UNSAFE_PATH.
            outside_target = Path(tmp) / "outside_logs"
            junction_dir = ws / "logs/ci/2026-11-26/b-route-reward-scope/junc"
            _create_dir_reparse(junction_dir, outside_target)
            try:
                with self.assertRaises(codec.CodecError) as ctx_j:
                    scope_inv.validate_scope_report_path(
                        ws, "logs/ci/2026-11-26/b-route-reward-scope/junc/report.json",
                    )
                self.assertEqual(ctx_j.exception.diagnostic.reason_code, codec.ReasonCode.UNSAFE_PATH)
            finally:
                _remove_dir_reparse(junction_dir)

    def test_cli_forbids_mutation_flags_and_verifies_committed_baseline_read_only(self) -> None:
        for flag in scope_cli.FORBIDDEN_MUTATION_FLAGS:
            with self.subTest(flag=flag):
                rc = scope_cli.main(["--root", str(REPO_ROOT), flag])
                self.assertEqual(rc, 2)

        with self.assertRaises(ValueError):
            dev_cli_builders.build_b_route_reward_scope_cmd(SimpleNamespace(root=".", write_tasks=True))

        parser = dev_cli.build_parser()
        parsed = parser.parse_args(["b-route-reward-scope", "--root", str(REPO_ROOT), "--verify-committed"])
        self.assertEqual(parsed.cmd, "b-route-reward-scope")

        proc = subprocess.run(
            [
                sys.executable, "-B", str(REPO_ROOT / "scripts/python/dev_cli.py"),
                "b-route-reward-scope", "--root", str(REPO_ROOT), "--verify-committed",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = codec.strict_json_loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["committed_baseline_verification"]["matched"])
        self.assertTrue(payload["read_only"])
        self.assertFalse(payload["taskmaster_mutated"])
        self.assertFalse(payload["gameplay_code_mutated"])
        self.assertFalse(payload["runtime_verified"])
        self.assertFalse(payload["default_b_enabled"])

    def test_p01_eol_invariance_crlf_vs_lf_passes_verify_committed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-5-1-eol-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            text_files = [
                ws / rel
                for rel in scope_inv.TRACKED_INVENTORY_FILES
                if rel.endswith((".md", ".json"))
            ]
            for fpath in text_files:
                raw = fpath.read_bytes()
                fpath.write_bytes(raw.replace(b"\r\n", b"\n"))
            lf_res = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertTrue(lf_res["ok"], lf_res.get("diagnostics"))
            self.assertTrue(lf_res["committed_baseline_verification"]["matched"])

            for fpath in text_files:
                raw = fpath.read_bytes()
                fpath.write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            crlf_res = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertTrue(crlf_res["ok"], crlf_res.get("diagnostics"))
            self.assertTrue(crlf_res["committed_baseline_verification"]["matched"])

    def test_p04_root_junction_and_broken_junction_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-5-1-rootjunc-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            junc = Path(tmp) / "repo_junc"
            _create_dir_reparse(junc, ws)
            try:
                proc = subprocess.run(
                    [
                        sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                        "--root", str(junc),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                payload = codec.strict_json_loads(proc.stdout)
                self.assertEqual(payload["reason_code"], codec.ReasonCode.UNSAFE_PATH.value)
            finally:
                _remove_dir_reparse(junc)

            broken_target = Path(tmp) / "ephemeral_target"
            broken_junc = Path(tmp) / "broken_junc"
            _create_dir_reparse(broken_junc, broken_target)
            shutil.rmtree(broken_target)
            try:
                proc_b = subprocess.run(
                    [
                        sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                        "--root", str(broken_junc),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(proc_b.returncode, 2, proc_b.stdout + proc_b.stderr)
                payload_b = codec.strict_json_loads(proc_b.stdout)
                self.assertEqual(payload_b["reason_code"], codec.ReasonCode.UNSAFE_PATH.value)
            finally:
                _remove_dir_reparse(broken_junc)

    def test_p04_two_level_bindings_and_readiness_blocked_while_3b_plans_stay_separate(self) -> None:
        # 1. Standalone 2-level binding under docs/planning/b-route/bindings/BIND-1/1.json -> blocked
        with tempfile.TemporaryDirectory(prefix="nr-5-1-bind2-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            bind_file = ws / "docs/planning/b-route/bindings/BIND-1/1.json"
            bind_file.parent.mkdir(parents=True, exist_ok=True)
            bind_file.write_text(
                json.dumps({"source": "GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"}) + "\n",
                encoding="utf-8",
            )
            res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(res["ok"])
            self.assertTrue(res["pre_task_proof"]["dedicated_change_readiness_exists"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in res["diagnostics"]))

        # 2. Standalone dated readiness under logs/ci/2026-11-26/b-route-chapter5-readiness/r1.json -> blocked
        with tempfile.TemporaryDirectory(prefix="nr-5-1-dated-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            r_file = ws / "logs/ci/2026-11-26/b-route-chapter5-readiness/r1.json"
            r_file.parent.mkdir(parents=True, exist_ok=True)
            r_file.write_text(
                json.dumps({"delta": "reward-production-adapter"}) + "\n",
                encoding="utf-8",
            )
            res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(res["ok"])
            self.assertTrue(res["pre_task_proof"]["dedicated_change_readiness_exists"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in res["diagnostics"]))

        # 3. 2-level Task-free 3B plan under docs/planning/b-route/plans/PLAN-1/1.json -> NOT readiness, ok & verify_committed stay green
        with tempfile.TemporaryDirectory(prefix="nr-5-1-3bplan-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            plan_file = ws / "docs/planning/b-route/plans/PLAN-1/1.json"
            plan_file.parent.mkdir(parents=True, exist_ok=True)
            plan_file.write_text(
                json.dumps({"plan_id": "PLAN-1", "source": "GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"}) + "\n",
                encoding="utf-8",
            )
            res = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertTrue(res["ok"], res.get("diagnostics"))
            self.assertFalse(res["pre_task_proof"]["dedicated_change_readiness_exists"])
            self.assertTrue(res["committed_baseline_verification"]["matched"])
            self.assertEqual(len(res["adopted_3b_plan_hits"]), 1)
            self.assertEqual(res["adopted_3b_plan_hits"][0]["path"], "docs/planning/b-route/plans/PLAN-1/1.json")

    def test_p04_view_deletion_ref_status_broken_join_and_non_reward_id_134_rejected(self) -> None:
        # 1. Emptying tasks_back.json -> mature_tasks_deleted CONFLICT
        with tempfile.TemporaryDirectory(prefix="nr-5-1-viewdel-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            (ws / ".taskmaster/tasks/tasks_back.json").write_text("[]\n", encoding="utf-8")
            res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(res["ok"])
            self.assertTrue(res["pre_task_proof"]["mature_tasks_deleted"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in res["diagnostics"]))

        # 2. Setting ref task 61 to pending -> reference_tasks_preserved False + CONFLICT
        with tempfile.TemporaryDirectory(prefix="nr-5-1-refpend-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            tpath = ws / ".taskmaster/tasks/tasks.json"
            tdoc = codec.strict_json_loads(tpath.read_bytes())
            for row in tdoc["master"]["tasks"]:
                if row.get("id") == 61:
                    row["status"] = "pending"
            tpath.write_text(json.dumps(tdoc, indent=2) + "\n", encoding="utf-8")
            res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(res["ok"])
            self.assertFalse(res["pre_task_proof"]["reference_tasks_preserved"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in res["diagnostics"]))

        # 3. Broken view join for ref task 83 in tasks_back.json -> reference_tasks_preserved False + CONFLICT
        with tempfile.TemporaryDirectory(prefix="nr-5-1-refjoin-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            bpath = ws / ".taskmaster/tasks/tasks_back.json"
            bdoc = codec.strict_json_loads(bpath.read_bytes())
            for row in bdoc:
                if row.get("taskmaster_id") == 83:
                    row["taskmaster_id"] = 999
            bpath.write_text(json.dumps(bdoc, indent=2) + "\n", encoding="utf-8")
            res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(res["ok"])
            self.assertFalse(res["pre_task_proof"]["reference_tasks_preserved"])
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in res["diagnostics"]))

        # 4. Master task id > 133 without governance or "reward" in title -> premature_task_hits CONFLICT
        with tempfile.TemporaryDirectory(prefix="nr-5-1-id134-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)
            tpath = ws / ".taskmaster/tasks/tasks.json"
            tdoc = codec.strict_json_loads(tpath.read_bytes())
            unreg_id = max(r["id"] for r in tdoc["master"]["tasks"]) + 1
            tdoc["master"]["tasks"].append({
                "id": unreg_id,
                "title": "Unrelated silent task addition",
                "status": "pending",
            })
            tpath.write_text(json.dumps(tdoc, indent=2) + "\n", encoding="utf-8")
            res = scope_inv.run_reward_scope_inventory(ws)
            self.assertFalse(res["ok"])
            self.assertTrue(res["pre_task_proof"]["dedicated_change_task_exists"])
            self.assertTrue(any(h["task_id"] == unreg_id for h in res["pre_task_proof"]["premature_task_hits"]))
            self.assertTrue(any(d["reason_code"] == codec.ReasonCode.CONFLICT.value for d in res["diagnostics"]))

    def test_p05_corrupt_utf8_in_gd_and_cs_returns_invalid_utf8(self) -> None:
        for corrupt_rel in (
            "Game.Godot/Scripts/RewardScene.gd",
            "Game.Core/Contracts/Offers/OfferItem.cs",
        ):
            with self.subTest(corrupt_rel=corrupt_rel):
                with tempfile.TemporaryDirectory(prefix="nr-5-1-utf8-") as tmp:
                    ws = Path(tmp) / "repo"
                    _materialize_isolated_repo(ws)
                    (ws / corrupt_rel).write_bytes(b"\xff\xfe")
                    res = scope_inv.run_reward_scope_inventory(ws)
                    self.assertFalse(res["ok"])
                    self.assertEqual(res["reason_code"], codec.ReasonCode.INVALID_UTF8.value)
                    self.assertTrue(
                        any(d["reason_code"] == codec.ReasonCode.INVALID_UTF8.value for d in res["diagnostics"])
                    )
                    proc = subprocess.run(
                        [
                            sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                            "--root", str(ws),
                        ],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        check=False,
                    )
                    self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                    cli_payload = codec.strict_json_loads(proc.stdout)
                    self.assertFalse(cli_payload["ok"])
                    self.assertEqual(cli_payload["reason_code"], codec.ReasonCode.INVALID_UTF8.value)

    def test_p06_cli_edge_cases_flags_report_proposal_and_padded_baseline(self) -> None:
        # 1. --apply=1 rejected directly
        self.assertEqual(scope_cli.main(["--root", str(REPO_ROOT), "--apply=1"]), 2)

        # 2. dev_cli.py b-route-reward-scope --apply subprocess -> rc=2, reason_code=conflict
        proc_apply = subprocess.run(
            [
                sys.executable, "-B", str(REPO_ROOT / "scripts/python/dev_cli.py"),
                "b-route-reward-scope", "--root", str(REPO_ROOT), "--apply",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc_apply.returncode, 2, proc_apply.stdout + proc_apply.stderr)
        apply_payload = codec.strict_json_loads(proc_apply.stdout)
        self.assertEqual(apply_payload["reason_code"], codec.ReasonCode.CONFLICT.value)

        with tempfile.TemporaryDirectory(prefix="nr-5-1-cli-") as tmp:
            ws = Path(tmp) / "repo"
            _materialize_isolated_repo(ws)

            # 3. CLI --report overwrite -> CONFLICT
            rep_rel = "logs/ci/2026-11-26/b-route-reward-scope/cli-run/report.json"
            proc_r1 = subprocess.run(
                [
                    sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                    "--root", str(ws), "--report", rep_rel,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc_r1.returncode, 0, proc_r1.stdout + proc_r1.stderr)
            proc_r2 = subprocess.run(
                [
                    sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                    "--root", str(ws), "--report", rep_rel,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc_r2.returncode, 2, proc_r2.stdout + proc_r2.stderr)
            r2_payload = codec.strict_json_loads(proc_r2.stdout)
            self.assertEqual(r2_payload["reason_code"], codec.ReasonCode.CONFLICT.value)

            # 4. Reserved-dir --report rejection -> UNSAFE_PATH
            proc_resv = subprocess.run(
                [
                    sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                    "--root", str(ws), "--report", "logs/ci/chapter5/readiness/bad.json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc_resv.returncode, 2, proc_resv.stdout + proc_resv.stderr)
            resv_payload = codec.strict_json_loads(proc_resv.stdout)
            self.assertEqual(resv_payload["reason_code"], codec.ReasonCode.UNSAFE_PATH.value)

            # 5. --proposal ./logs/... accepted when valid and rejected when violating redlines
            prop_path = ws / "logs/ci/2026-11-26/proposal-ok.json"
            prop_path.parent.mkdir(parents=True, exist_ok=True)
            prop_path.write_text(json.dumps({"target_flow_id": "combat-reward-return"}) + "\n", encoding="utf-8")
            proc_pok = subprocess.run(
                [
                    sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                    "--root", str(ws), "--proposal", "./logs/ci/2026-11-26/proposal-ok.json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc_pok.returncode, 0, proc_pok.stdout + proc_pok.stderr)

            prop_bad = ws / "logs/ci/2026-11-26/proposal-bad.json"
            prop_bad.write_text(json.dumps({"save_boundary_preserved": False}) + "\n", encoding="utf-8")
            proc_pbad = subprocess.run(
                [
                    sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                    "--root", str(ws), "--proposal", "./logs/ci/2026-11-26/proposal-bad.json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc_pbad.returncode, 2, proc_pbad.stdout + proc_pbad.stderr)
            pbad_payload = codec.strict_json_loads(proc_pbad.stdout)
            self.assertEqual(pbad_payload["reason_code"], codec.ReasonCode.CONFLICT.value)

            # 6. Padded --baseline " foo " -> INVALID_ARGUMENT
            proc_pad = subprocess.run(
                [
                    sys.executable, "-B", str(REPO_ROOT / "scripts/python/inventory_b_route_reward_scope.py"),
                    "--root", str(ws), "--verify-committed", "--baseline", " foo ",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc_pad.returncode, 2, proc_pad.stdout + proc_pad.stderr)
            pad_payload = codec.strict_json_loads(proc_pad.stdout)
            self.assertEqual(pad_payload["reason_code"], codec.ReasonCode.INVALID_ARGUMENT.value)

            direct_pad = scope_inv.run_reward_scope_inventory(ws, verify_committed=True, baseline_rel=" foo ")
            self.assertFalse(direct_pad["ok"])
            self.assertEqual(direct_pad["reason_code"], codec.ReasonCode.INVALID_ARGUMENT.value)

    def test_post_adoption_string_task_id_reconciliation_latest_and_decoupled_scripts(self) -> None:
        # (a) Post-adoption mode accepts string task_id in reconciliation/latest.json for governed B task 135
        #     and still rejects non-governed string task_id "999".
        with tempfile.TemporaryDirectory(prefix="reward_scope_str_tid_") as td:
            ws = Path(td)
            _materialize_isolated_repo(ws, include_b_route_governance=True)
            cat_doc = codec.strict_json_loads((ws / scope_inv.CATALOG_PATH).read_bytes())
            cat_doc["revision"] = max(int(cat_doc.get("revision", 1)), 4)
            (ws / scope_inv.CATALOG_PATH).write_text(
                json.dumps(cat_doc, ensure_ascii=True, indent=2) + "\n", encoding="utf-8"
            )
            origins_doc = codec.strict_json_loads((ws / scope_inv.ORIGINS_PATH).read_bytes())
            existing_origin_tids = {
                r.get("task_id") for r in (origins_doc.get("tasks") or []) if isinstance(r, dict)
            }
            for gov_tid in (134, 135):
                if gov_tid not in existing_origin_tids:
                    origins_doc.setdefault("tasks", []).append(
                        {
                            "task_id": gov_tid,
                            "origin": "B",
                            "plan_refs": [{"entity_id": scope_inv.EXPECTED_PLAN_ID}],
                        }
                    )
            (ws / scope_inv.ORIGINS_PATH).write_text(
                json.dumps(origins_doc, ensure_ascii=True, indent=2) + "\n", encoding="utf-8"
            )
            rec_latest = ws / "logs/ci/chapter5/reconciliation/latest.json"
            rec_latest.parent.mkdir(parents=True, exist_ok=True)
            rec_latest.write_text(
                json.dumps(
                    {
                        "task_id": "135",
                        "route": "B",
                        "source": scope_inv.INCREMENTAL_SOURCE_PATH,
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            res_ok = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertTrue(res_ok["ok"], res_ok.get("diagnostics"))
            self.assertTrue(res_ok["committed_baseline_verification"]["matched"])

            # Non-governed string task_id must still fail closed.
            rec_latest.write_text(
                json.dumps(
                    {
                        "task_id": "999",
                        "route": "B",
                        "source": scope_inv.INCREMENTAL_SOURCE_PATH,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            res_bad_tid = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertFalse(res_bad_tid["ok"])

            # Restore governed latest.json, then decouple RewardScene.gd & Main.gd as in Story 5.5+.
            rec_latest.write_text(
                json.dumps(
                    {
                        "task_id": "135",
                        "route": "B",
                        "source": scope_inv.INCREMENTAL_SOURCE_PATH,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            (ws / "Game.Godot/Scripts/RewardScene.gd").write_text(
                "extends Control\nfunc _ready() -> void:\n\tpass\n", encoding="utf-8"
            )
            (ws / "Game.Godot/Scripts/Main.gd").write_text(
                "extends Node\nfunc _ready() -> void:\n\tpass\n", encoding="utf-8"
            )
            res_decoupled = scope_inv.run_reward_scope_inventory(ws, verify_committed=True)
            self.assertTrue(res_decoupled["ok"], res_decoupled.get("diagnostics"))
            self.assertTrue(res_decoupled["committed_baseline_verification"]["matched"])
            self.assertEqual(
                res_decoupled["committed_baseline_verification"]["verification_mode"],
                "post_adoption_governed_evolution",
            )

        # (b) Pre-adoption mode (no governed B tasks) MUST still fail closed when scripts are decoupled.
        with tempfile.TemporaryDirectory(prefix="reward_scope_pre_decouple_") as td_pre:
            ws_pre = Path(td_pre)
            _materialize_isolated_repo(ws_pre, include_b_route_governance=False)
            (ws_pre / "Game.Godot/Scripts/RewardScene.gd").write_text(
                "extends Control\nfunc _ready() -> void:\n\tpass\n", encoding="utf-8"
            )
            (ws_pre / "Game.Godot/Scripts/Main.gd").write_text(
                "extends Node\nfunc _ready() -> void:\n\tpass\n", encoding="utf-8"
            )
            res_pre = scope_inv.run_reward_scope_inventory(ws_pre, verify_committed=True)
            self.assertFalse(res_pre["ok"])
            self.assertEqual(res_pre["reason_code"], codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING.value)


if __name__ == "__main__":
    unittest.main()
