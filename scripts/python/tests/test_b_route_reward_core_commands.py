#!/usr/bin/env python3
"""Deterministic unit tests for Story 5.4 Reward controlled production commands verifier."""
from __future__ import annotations

import argparse
import ast
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts" / "python"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import _b_route_codec as codec
import _b_route_reward_core_commands as reward_core
import _b_route_source_audit as source_audit
import dev_cli
import dev_cli_builders
import verify_b_route_reward_core_commands as verify_cli


def _copy_minimal_story54_workspace(dest: Path) -> None:
    copy_files = [
        "docs/planning/b-route/catalog.v1.json",
        "docs/planning/b-route/policy.v1.json",
        "docs/planning/b-route/task-origins.v1.json",
        "docs/planning/b-route/reward-scope-baseline.v1.json",
        f"docs/planning/b-route/plans/{reward_core.DEFAULT_PLAN_ID}/1.json",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
        reward_core.CORE_CSPROJ_PATH,
        reward_core.OVERLAY_CONTRACTS_PATH,
        reward_core.REWARD_STATE_OWNER_PATH,
        reward_core.REWARD_SNAPSHOT_PATH,
        reward_core.REWARD_COMMAND_SERVICE_PATH,
        reward_core.REWARD_CORE_TESTS_PATH,
        *reward_core.M1_PRESERVED_CONTRACTS,
        *reward_core.PRESERVED_STABLE_TESTS,
        *reward_core.STORY_55_UNTOUCHED_FILES,
    ]
    for dir_rel in (
        f"docs/planning/b-route/bindings/{reward_core.DEFAULT_PLAN_ID}",
        "docs/planning/b-route/commits",
    ):
        src_dir = REPO_ROOT / dir_rel
        if src_dir.is_dir():
            for json_src in sorted(src_dir.glob("*.json")):
                copy_files.append(json_src.relative_to(REPO_ROOT).as_posix())
    for rel in copy_files:
        src = REPO_ROOT / rel
        dst = dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    adapter_src = REPO_ROOT / reward_core.STORY_55_THIN_ADAPTER_PATH
    if adapter_src.is_file():
        adapter_dst = dest / reward_core.STORY_55_THIN_ADAPTER_PATH
        adapter_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adapter_src, adapter_dst)


class RewardCoreCommandsTests(unittest.TestCase):
    def test_live_repo_passes_all_five_acs_fast(self) -> None:
        t0 = time.monotonic()
        res = reward_core.verify_reward_core_commands(REPO_ROOT)
        elapsed = time.monotonic() - t0

        self.assertTrue(res["ok"], msg=f"Unexpected diagnostics: {res.get('diagnostics')}")
        self.assertEqual("passed", res["status"])
        self.assertIsNone(res["reason_code"])
        self.assertLess(elapsed, 3.0, msg=f"Verifier took too long: {elapsed:.2f}s")

        self.assertTrue(res["ac1_task134_origin_bcl_purity_and_stage4_types"]["ok"])
        self.assertTrue(res["ac1_task134_origin_bcl_purity_and_stage4_types"]["csproj_bcl_only"])
        self.assertEqual([], res["ac1_task134_origin_bcl_purity_and_stage4_types"]["godot_violations"])
        self.assertTrue(res["ac2_immutable_readonly_state_and_controlled_commands"]["ok"])
        self.assertTrue(res["ac3_m1_contract_reuse_and_no_gratuitous_dtos"]["ok"])
        self.assertTrue(res["ac4_xunit_coverage_and_stable_tests_preserved"]["ok"])
        self.assertGreaterEqual(res["ac4_xunit_coverage_and_stable_tests_preserved"]["fact_count"], 14)
        self.assertEqual([], res["ac4_xunit_coverage_and_stable_tests_preserved"]["strict_naming_violations"])
        ac5 = res["ac5_local_handoff_boundaries_and_story55_untouched"]
        self.assertTrue(ac5["ok"])

        pending_ids = {item["id"] for item in ac5["pending_downstream_obligations"]}
        implemented_ids = {item["id"] for item in ac5["implemented_downstream_obligations"]}
        self.assertIn("manual:reward-visual-and-feel-signoff", pending_ids)
        if ac5["story_5_5_thin_adapter_present"]:
            self.assertEqual("story_5_5_plus_adapter_present", ac5["handoff_mode"])
            self.assertIn("ADP-REWARD-THIN-SCENE", implemented_ids)
            self.assertNotIn("ADP-REWARD-THIN-SCENE", pending_ids)
        else:
            self.assertEqual("story_5_4_pre_adapter", ac5["handoff_mode"])
            self.assertIn("ADP-REWARD-THIN-SCENE", pending_ids)
            self.assertNotIn("ADP-REWARD-THIN-SCENE", implemented_ids)

        self.assertTrue(res["local_command_scope_only"])
        self.assertFalse(res["runtime_verified"])
        self.assertFalse(res["flow_completed"])
        self.assertFalse(res["default_b_enabled"])

    def test_negative_tamper_godot_using_fortest_dto_and_reward_tscn_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test_s54_tamper_") as td:
            fx = Path(td).resolve()
            _copy_minimal_story54_workspace(fx)

            # Baseline minimal copy passes first.
            base = reward_core.verify_reward_core_commands(fx)
            self.assertTrue(base["ok"], msg=f"Minimal copy failed unexpectedly: {base.get('diagnostics')}")

            # 1. Injecting `using Godot;` in Game.Core must fail closed in AC-1.
            cmd_path = fx / reward_core.REWARD_COMMAND_SERVICE_PATH
            orig_cmd = cmd_path.read_bytes()
            cmd_path.write_text("using Godot;\n" + orig_cmd.decode("utf-8"), encoding="utf-8")
            res_godot = reward_core.verify_reward_core_commands(fx)
            self.assertFalse(res_godot["ok"])
            self.assertFalse(res_godot["ac1_task134_origin_bcl_purity_and_stage4_types"]["ok"])
            self.assertIn(
                reward_core.REWARD_COMMAND_SERVICE_PATH,
                res_godot["ac1_task134_origin_bcl_purity_and_stage4_types"]["godot_violations"],
            )
            cmd_path.write_bytes(orig_cmd)

            # 2. Adding a public ResolveForTest() backdoor must fail closed in AC-2.
            injected_for_test = orig_cmd.decode("utf-8").replace(
                "public RewardProductionStateOwner StateOwner => _stateOwner;",
                "public RewardProductionStateOwner StateOwner => _stateOwner;\n    public void ResolveForTest() {}",
            )
            cmd_path.write_text(injected_for_test, encoding="utf-8")
            res_ft = reward_core.verify_reward_core_commands(fx)
            self.assertFalse(res_ft["ok"])
            self.assertFalse(res_ft["ac2_immutable_readonly_state_and_controlled_commands"]["ok"])
            self.assertIn(
                reward_core.REWARD_COMMAND_SERVICE_PATH,
                res_ft["ac2_immutable_readonly_state_and_controlled_commands"]["public_for_test_hits"],
            )
            cmd_path.write_bytes(orig_cmd)

            # 3. Adding an unreviewed DTO under Game.Core/Contracts/Offers/ must fail closed in AC-3.
            rogue_dto = fx / "Game.Core/Contracts/Offers/GratuitousRewardDto.cs"
            rogue_dto.write_text(
                "namespace Game.Core.Contracts.Offers;\npublic sealed record GratuitousRewardDto(string Id);\n",
                encoding="utf-8",
            )
            res_dto = reward_core.verify_reward_core_commands(fx)
            self.assertFalse(res_dto["ok"])
            self.assertFalse(res_dto["ac3_m1_contract_reuse_and_no_gratuitous_dtos"]["ok"])
            self.assertIn(
                "Game.Core/Contracts/Offers/GratuitousRewardDto.cs",
                res_dto["ac3_m1_contract_reuse_and_no_gratuitous_dtos"]["unexpected_contract_files"],
            )
            rogue_dto.unlink()

            # 4. Mutating Reward.tscn prematurely (without Story 5.5 thin adapter) must fail closed in AC-5.
            tscn_path = fx / "Game.Godot/Scenes/Reward.tscn"
            orig_tscn = tscn_path.read_bytes()
            adapter_path = fx / reward_core.STORY_55_THIN_ADAPTER_PATH
            orig_adapter = adapter_path.read_bytes() if adapter_path.is_file() else None
            if orig_adapter is not None:
                adapter_path.unlink()
            tscn_path.write_bytes(orig_tscn + b"\n; premature Story 5.5 edit\n")
            res_tscn = reward_core.verify_reward_core_commands(fx)
            self.assertFalse(res_tscn["ok"])
            self.assertFalse(res_tscn["ac5_local_handoff_boundaries_and_story55_untouched"]["ok"])
            tscn_path.write_bytes(orig_tscn)
            if orig_adapter is not None:
                adapter_path.write_bytes(orig_adapter)

            # 5. Valid and failing --dotnet-summary handling.
            sum_rel = "logs/ci/2026-11-29/story-5-4/unit-dotnet-summary.json"
            sum_path = fx / sum_rel
            sum_path.parent.mkdir(parents=True, exist_ok=True)
            sum_path.write_text(
                json.dumps({"exit_code": 0, "passed": 15, "failed": 0, "skipped": 0}),
                encoding="utf-8",
            )
            res_sum_ok = reward_core.verify_reward_core_commands(fx, dotnet_summary=sum_rel)
            self.assertTrue(res_sum_ok["ok"])
            self.assertTrue(res_sum_ok["ac4_xunit_coverage_and_stable_tests_preserved"]["dotnet_summary"]["ok"])

            sum_path.write_text(
                json.dumps({"exit_code": 1, "passed": 14, "failed": 1, "skipped": 0}),
                encoding="utf-8",
            )
            res_sum_bad = reward_core.verify_reward_core_commands(fx, dotnet_summary=sum_rel)
            self.assertFalse(res_sum_bad["ok"])
            self.assertFalse(res_sum_bad["ac4_xunit_coverage_and_stable_tests_preserved"]["ok"])

    def test_cli_forbids_mutation_draft_flags_skip_probes_and_ast_purity(self) -> None:
        for flag in verify_cli.FORBIDDEN_MUTATION_FLAGS:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = verify_cli.main(["--root", str(REPO_ROOT), flag])
            self.assertEqual(2, rc, msg=f"Flag {flag} must exit 2")
            out = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
            self.assertFalse(out["ok"])
            self.assertEqual("conflict", out["reason_code"])

        buf_skip = io.StringIO()
        with contextlib.redirect_stdout(buf_skip):
            rc_skip = verify_cli.main(["--root", str(REPO_ROOT), "--skip-contract-probes"])
        self.assertEqual(2, rc_skip)

        for attr in dev_cli_builders.REWARD_CORE_VERIFY_FORBIDDEN_FLAGS:
            ns = argparse.Namespace(root=str(REPO_ROOT), **{attr: True})
            with self.assertRaises(ValueError):
                dev_cli_builders.build_b_route_reward_core_verify_cmd(ns)

        # Exclusive report path checks.
        with tempfile.TemporaryDirectory(prefix="test_s54_rep_") as td_rep:
            rroot = Path(td_rep).resolve()
            with self.assertRaises(codec.CodecError):
                reward_core.validate_core_report_path(rroot, "docs/bad-report.json")
            with self.assertRaises(codec.CodecError):
                reward_core.validate_core_report_path(rroot, "logs/ci/b-route-operations/reserved.json")
            valid_rel = "logs/ci/2026-11-29/b-route-reward-core/unit-report.json"
            written = reward_core.write_core_report(rroot, valid_rel, {"ok": True})
            self.assertTrue(written.is_file())
            with self.assertRaises(codec.CodecError):
                reward_core.validate_core_report_path(rroot, valid_rel)

        # AST purity: zero json.loads in Story 5.4 modules, and zero transitive import from _b_route_source_audit.
        for mod_rel in (
            "scripts/python/_b_route_reward_core_commands.py",
            "scripts/python/verify_b_route_reward_core_commands.py",
        ):
            src = (REPO_ROOT / mod_rel).read_text(encoding="utf-8")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    self.assertFalse(
                        node.value.id == "json" and node.attr == "loads",
                        msg=f"Forbidden json.loads found in {mod_rel}",
                    )

        ident = source_audit.tool_identity(
            REPO_ROOT,
            REPO_ROOT / "scripts/python/gemini_isolated_model_runner.py",
            "google/gemini-4-carbon-high",
            "full-block",
        )
        self.assertNotIn("scripts/python/_b_route_reward_core_commands.py", ident["tools"])
        self.assertNotIn("scripts/python/verify_b_route_reward_core_commands.py", ident["tools"])

        # dev_cli parser integration.
        parser = dev_cli.build_parser()
        parsed = parser.parse_args(["b-route-reward-core-verify", "--root", str(REPO_ROOT)])
        self.assertEqual("b-route-reward-core-verify", parsed.cmd)

    def test_story55_plus_forward_compat_and_block_comment_stripping(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test_s54_s55_compat_") as td:
            fx = Path(td).resolve()
            _copy_minimal_story54_workspace(fx)

            # 1. Block-commented `using Godot;` in Game.Core must not false-positive.
            cmd_path = fx / reward_core.REWARD_COMMAND_SERVICE_PATH
            orig_cmd = cmd_path.read_text(encoding="utf-8")
            cmd_path.write_text("/* using Godot; Godot.Node */\n" + orig_cmd, encoding="utf-8")
            res_comment = reward_core.verify_reward_core_commands(fx)
            self.assertTrue(res_comment["ok"], msg=f"Block comment caused false positive: {res_comment.get('diagnostics')}")
            cmd_path.write_text(orig_cmd, encoding="utf-8")

            # 2. Story 5.5+ mode: RewardSceneThinAdapter.cs present + updated RewardScene.gd/Main.gd passes ok=True.
            adapter_path = fx / reward_core.STORY_55_THIN_ADAPTER_PATH
            adapter_path.parent.mkdir(parents=True, exist_ok=True)
            adapter_path.write_text(
                "namespace Game.Godot.Scripts.Reward;\npublic partial class RewardSceneThinAdapter {}\n",
                encoding="utf-8",
            )
            for rel in ("Game.Godot/Scripts/RewardScene.gd", "Game.Godot/Scripts/Main.gd"):
                p = fx / rel
                p.write_text(p.read_text(encoding="utf-8") + "\n# Story 5.5 thin adapter wiring\n", encoding="utf-8")

            res_s55 = reward_core.verify_reward_core_commands(fx)
            self.assertTrue(res_s55["ok"], msg=f"Story 5.5+ mode failed: {res_s55.get('diagnostics')}")
            ac5 = res_s55["ac5_local_handoff_boundaries_and_story55_untouched"]
            self.assertEqual("story_5_5_plus_adapter_present", ac5["handoff_mode"])
            self.assertTrue(ac5["story_5_5_thin_adapter_present"])
            self.assertIn("ADP-REWARD-THIN-SCENE", {i["id"] for i in ac5["implemented_downstream_obligations"]})
            self.assertEqual(["manual:reward-visual-and-feel-signoff"], [i["id"] for i in ac5["pending_downstream_obligations"]])
            self.assertFalse(res_s55["runtime_verified"])
            self.assertFalse(res_s55["flow_completed"])
            self.assertFalse(res_s55["default_b_enabled"])

            # 3. Comment-only class declaration in RewardSceneThinAdapter.cs must fail closed.
            adapter_path.write_text("/* public class RewardSceneThinAdapter {} */\n", encoding="utf-8")
            res_bad_adapter = reward_core.verify_reward_core_commands(fx)
            self.assertFalse(res_bad_adapter["ok"])
            self.assertFalse(res_bad_adapter["ac5_local_handoff_boundaries_and_story55_untouched"]["ok"])


if __name__ == "__main__":
    unittest.main()
