"""Deterministic unit & integration tests for Story 5.8 governed default-B policy switch."""
from __future__ import annotations

import ast
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PY = ROOT / "scripts/python"
if str(SCRIPTS_PY) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PY))

import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_consumer_alignment as alignment
import _b_route_default_switch as default_switch
import _b_route_migration_closeout as closeout
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_schema_resources as schema_resources
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal
import dev_cli
import dev_cli_builders
import verify_b_route_default_switch as switch_cli


def _rewind_clone_to_pre_switch(dst: Path) -> None:
    """Rewind an isolated governance workspace to pre-5.8 rev 1 default_route='A'."""
    pol_path = dst / default_switch.POLICY_PATH
    pol_doc = codec.strict_json_loads(pol_path.read_bytes())
    # Rewind isolated clone back to pre-5.8 rev 1 default_route='A'
    pol_doc["policy_revision"] = 1
    pol_doc["switch_boundary"]["default_route"] = "A"
    pol_doc["switch_boundary"]["a_write_allowed"] = True
    pol_doc["switch_boundary"]["allowed_a_operations"] = list(default_switch.ALLOWED_A_OPERATIONS)
    pol_doc["switch_boundary"]["authority_refs"] = [
        ref for ref in pol_doc["switch_boundary"]["authority_refs"]
        if ref.get("owner") == "adr"
    ]
    pol_raw = projection.serialized(pol_doc)
    pol_path.write_bytes(pol_raw)

    # Remove post-5.8 commit receipt & switch record from isolated pre-switch clone
    sw_commit = dst / default_switch.SWITCH_COMMIT_PATH
    if sw_commit.exists():
        sw_commit.unlink()
    sw_rec = dst / default_switch.SWITCH_RECORD_PATH
    if sw_rec.exists():
        sw_rec.unlink()

    # Rebuild catalog_ref policy_ref and drop policy:default head pointing to OP-b-route-default-switch-58
    cat_path = dst / default_switch.CATALOG_PATH
    cat_doc = codec.strict_json_loads(cat_path.read_bytes())
    cat_doc["revision"] = 6
    cat_doc["policy_ref"] = projection.reference(default_switch.POLICY_PATH, pol_raw)
    pol_file_scope = default_switch.op_scope.resource_scopes(target_paths=[default_switch.POLICY_PATH])[0]
    op53_path = dst / "docs/planning/b-route/commits/OP-reward-53-3c-20261128.json"
    op53_ref = projection.reference("docs/planning/b-route/commits/OP-reward-53-3c-20261128.json", op53_path.read_bytes())
    new_heads = []
    for sh in cat_doc["scope_heads"]:
        if sh.get("scope_id") == default_switch.TARGET_SCOPE:
            continue
        if sh.get("scope_id") == pol_file_scope:
            sh = {"scope_id": pol_file_scope, "plan_refs": [], "binding_refs": [], "receipt_ref": op53_ref}
        new_heads.append(sh)
    cat_doc["scope_heads"] = new_heads
    cat_path.write_bytes(projection.serialized(cat_doc))

    # Ensure OP-reward-52-adopt-20261126.json matches rev 1 policy digest for clean pre-switch bundle validation
    op52_path = dst / "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json"
    if op52_path.is_file():
        op52_doc = codec.strict_json_loads(op52_path.read_bytes())
        changed = False
        for t in op52_doc.get("targets", []):
            if t.get("path") == default_switch.POLICY_PATH:
                t["after_digest"] = codec.raw_digest(pol_raw)
                t["projection_digest"] = codec.raw_digest(pol_raw)
                changed = True
        if changed:
            op52_raw = projection.serialized(op52_doc)
            op52_path.write_bytes(op52_raw)
            op52_ref = projection.reference("docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json", op52_raw)
            for sh in cat_doc["scope_heads"]:
                if (sh.get("receipt_ref") or {}).get("entity_id") == "OP-reward-52-adopt-20261126":
                    sh["receipt_ref"] = op52_ref
            cat_path.write_bytes(projection.serialized(cat_doc))
    if not (dst / closeout.SNAPSHOT_REL).is_file():
        closeout._compact_clean_clone_commits_in_isolated_ws(dst)


def _materialize_pre_switch_clone(dst: Path) -> None:
    """Create an isolated pre-5.8 workspace (policy_revision=1, default_route='A') from live repo."""
    default_switch._materialize_isolated_governance_workspace(ROOT, dst)
    _rewind_clone_to_pre_switch(dst)


class DefaultSwitchTests(unittest.TestCase):
    SHARED_REHEARSAL_LOG_REL = "logs/ci/2026-12-01/story-5-8-test/shared-rehearsal.json"

    @classmethod
    def setUpClass(cls) -> None:
        cls._tpl_td = tempfile.TemporaryDirectory(prefix="nr-58-tpl-")
        tpl_root = Path(cls._tpl_td.name)

        cls._post_switch_tpl = tpl_root / "post_switch"
        cls._post_switch_tpl.mkdir()
        default_switch._materialize_isolated_governance_workspace(ROOT, cls._post_switch_tpl)

        cls._pre_switch_tpl = tpl_root / "pre_switch"
        shutil.copytree(cls._post_switch_tpl, cls._pre_switch_tpl)
        _rewind_clone_to_pre_switch(cls._pre_switch_tpl)

        cls._rehearsed_tpl = tpl_root / "rehearsed"
        shutil.copytree(cls._pre_switch_tpl, cls._rehearsed_tpl)
        cls._rehearsal_before_snap = default_switch._governance_snapshot(cls._rehearsed_tpl)
        cls._rehearsal_res = default_switch.run_isolated_rehearsal(
            cls._rehearsed_tpl,
            operation_id=default_switch.DEFAULT_OPERATION_ID,
            rehearsal_log_path=cls.SHARED_REHEARSAL_LOG_REL,
        )
        cls._rehearsal_after_snap = default_switch._governance_snapshot(cls._rehearsed_tpl)

    @classmethod
    def tearDownClass(cls) -> None:
        tpl_td = getattr(cls, "_tpl_td", None)
        if tpl_td is not None:
            tpl_td.cleanup()

    def _assert_six_field_diag(self, diag: dict) -> None:
        self.assertEqual(
            {"reason_code", "stage", "entity_id", "expected", "actual", "resume_ref"},
            set(diag.keys()),
        )

    def test_01_schema_registry_keeps_formal_untouched_and_registers_auxiliary(self) -> None:
        self.assertEqual(
            ("common", "policy", "plan", "binding", "origins", "commit", "catalog"),
            schema_resources.FORMAL,
        )
        self.assertNotIn("policy-switch-operation", schema_resources.FORMAL)
        self.assertIn("policy-switch-operation", journal.EXTRA_OPERATION_SCHEMAS)
        schema_path = ROOT / "docs/planning/b-route/schemas/policy-switch-operation.schema.json"
        self.assertTrue(schema_path.is_file())
        validator = journal.operation_validator(default_switch.OPERATION_SCHEMA)
        self.assertIsNotNone(validator)

    def test_02_zero_private_json_loads_in_default_switch_modules(self) -> None:
        for rel in (
            "scripts/python/_b_route_default_switch.py",
            "scripts/python/verify_b_route_default_switch.py",
        ):
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "loads"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "json"
                ):
                    self.fail(f"Forbidden json.loads found in {rel} at line {node.lineno}")

    def test_03_prerequisites_reject_protocol_fixture_or_non_windows_or_doc_only_evidence(self) -> None:
        ev_doc = codec.strict_json_loads((ROOT / default_switch.REWARD_DUAL_PATH_EVIDENCE_PATH).read_bytes())

        for label, mutator in (
            ("protocol_fixture_true", lambda d: d["environment_and_snapshot"].__setitem__("protocol_fixture_only", True)),
            ("doc_only_authenticity", lambda d: d["environment_and_snapshot"].__setitem__("evidence_authenticity", "doc_only")),
            ("non_windows_platform", lambda d: d["environment_and_snapshot"].__setitem__("os_platform", "Linux-6.1")),
            ("fake_godot_binary", lambda d: d["environment_and_snapshot"].__setitem__("godot_genuine", False)),
            ("missing_challenge_probe", lambda d: d["environment_and_snapshot"].__setitem__("run1_challenge_input_passed", False)),
        ):
            with self.subTest(case=label):
                mut = deepcopy(ev_doc)
                mutator(mut)
                diags: list[dict] = []
                res = default_switch._check_real_windows_godot_evidence(mut, diags)
                self.assertFalse(res["ok"])
                self.assertTrue(diags)
                self._assert_six_field_diag(diags[0])

    def test_04_frozen_a_and_b_origin_boundary_forbids_stripping_b_or_frozen_a(self) -> None:
        live_boundary = default_switch.verify_frozen_a_and_b_origin_boundary(ROOT)
        self.assertTrue(live_boundary["ok"], live_boundary["diagnostics"])
        self.assertEqual([134, 135], live_boundary["preserved_b_task_ids"])
        self.assertEqual({"134": "done", "135": "done"}, live_boundary["b_task_statuses"])

        # Candidate stripping frozen_a_refs or setting a_write_allowed=False must fail
        _, cur_pol = default_switch._read_json(ROOT, default_switch.POLICY_PATH)
        bad_pol_1 = deepcopy(cur_pol)
        bad_pol_1["frozen_a_refs"] = []
        res_1 = default_switch.verify_frozen_a_and_b_origin_boundary(ROOT, candidate_policy=bad_pol_1)
        self.assertFalse(res_1["ok"])

        bad_pol_2 = deepcopy(cur_pol)
        bad_pol_2["switch_boundary"]["a_write_allowed"] = False
        res_2 = default_switch.verify_frozen_a_and_b_origin_boundary(ROOT, candidate_policy=bad_pol_2)
        self.assertFalse(res_2["ok"])

        # Stripping B task 134 from origins.tasks in an isolated copy must fail
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "iso"
            shutil.copytree(self._pre_switch_tpl, iso)
            orig_p = iso / default_switch.ORIGINS_PATH
            orig_d = codec.strict_json_loads(orig_p.read_bytes())
            orig_d["tasks"] = [r for r in orig_d["tasks"] if r.get("task_id") != 134]
            orig_p.write_bytes(projection.serialized(orig_d))
            res_3 = default_switch.verify_frozen_a_and_b_origin_boundary(iso)
            self.assertFalse(res_3["ok"])

    def test_05_isolated_rehearsal_proves_switch_compensation_post_edit_status_b_origins_and_zero_live_write(self) -> None:
        reh = self._rehearsal_res
        self.assertTrue(reh["ok"], reh.get("diagnostics"))
        self.assertFalse(reh["is_formal_commit"])
        self.assertFalse(reh["live_catalog_mutated"])
        self.assertFalse(reh["publish_pointer_mutated"])
        self.assertEqual(self._rehearsal_before_snap, self._rehearsal_after_snap)
        self.assertEqual(2, reh["rehearsal_switch_policy_revision"])
        self.assertEqual(3, reh["rehearsal_compensation_policy_revision"])
        self.assertTrue(reh["switch_apply_ok"])
        self.assertTrue(reh["idempotent_noop_ok"])
        self.assertTrue(reh["compensation_apply_ok"])
        self.assertTrue(reh["compensation_preserved_post_edits"])
        self.assertTrue(reh["compensation_preserved_task_status"])
        self.assertTrue(reh["compensation_preserved_b_origins"])
        self.assertTrue(reh["drift_invalidates_binding"])
        self.assertTrue((self._rehearsed_tpl / self.SHARED_REHEARSAL_LOG_REL).is_file())

    def test_06_candidate_or_contract_drift_invalidates_rehearsal_binding_before_commit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "pre_switch"
            shutil.copytree(self._rehearsed_tpl, iso)
            log_rel = self.SHARED_REHEARSAL_LOG_REL
            reh = self._rehearsal_res
            self.assertTrue(reh["ok"])

            # Mutate candidate policy (e.g., alter authority_refs order/content) so it no longer matches rehearsal_binding_digest
            _, cur_pol = default_switch._read_json(iso, default_switch.POLICY_PATH)
            drifted_cand = default_switch.build_candidate_policy(iso, current_policy_doc=cur_pol, target_default_route="B")
            drifted_cand["switch_boundary"]["authority_refs"] = [drifted_cand["switch_boundary"]["authority_refs"][0]]
            req = default_switch.build_switch_request(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                action="switch_default_to_b",
                candidate_policy=drifted_cand,
                rehearsal_receipt_ref=log_rel,
                rehearsal_receipt_digest=reh["rehearsal_log_raw_digest"],
            )
            with self.assertRaises(codec.CodecError) as ctx:
                default_switch.prepare(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, request=req)
            self.assertEqual(codec.ReasonCode.INPUT_STALE, ctx.exception.diagnostic.reason_code)

    def test_07_governed_live_commit_on_pre_switch_clone_and_idempotent_noop_replay(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "pre_switch"
            shutil.copytree(self._rehearsed_tpl, iso)
            log_rel = self.SHARED_REHEARSAL_LOG_REL
            reh = self._rehearsal_res
            self.assertTrue(reh["ok"])
            req = default_switch.build_switch_request(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                action="switch_default_to_b",
                rehearsal_receipt_ref=log_rel,
                rehearsal_receipt_digest=reh["rehearsal_log_raw_digest"],
            )
            lc = default_switch._execute_commit_lifecycle(iso, default_switch.DEFAULT_OPERATION_ID, req)
            self.assertTrue(lc["publish"]["published"])
            self.assertFalse(lc["publish"]["noop"])

            _, after_pol = default_switch._read_json(iso, default_switch.POLICY_PATH)
            _, after_cat = default_switch._read_json(iso, default_switch.CATALOG_PATH)
            self.assertEqual(2, after_pol["policy_revision"])
            self.assertEqual("B", after_pol["switch_boundary"]["default_route"])
            self.assertTrue(after_pol["switch_boundary"]["a_write_allowed"])
            self.assertEqual(7, after_cat["revision"])
            self.assertTrue((iso / default_switch.SWITCH_COMMIT_PATH).is_file())

            # Idempotent repeat returns noop=True
            repeat = commit.execute(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, stage="publish")
            self.assertTrue(repeat["published"])
            self.assertTrue(repeat["noop"])

    def test_08_same_operation_id_different_content_and_unknown_post_edit_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "pre_switch"
            shutil.copytree(self._rehearsed_tpl, iso)
            # Non-rehearsal switch_default_to_b without rehearsal_receipt_ref MUST fail closed
            req_no_reh = default_switch.build_switch_request(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                action="switch_default_to_b",
            )
            with self.assertRaises(codec.CodecError) as ctx_no_reh:
                default_switch.prepare(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, request=req_no_reh)
            self.assertEqual(codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, ctx_no_reh.exception.diagnostic.reason_code)

            log_rel = self.SHARED_REHEARSAL_LOG_REL
            reh = self._rehearsal_res
            self.assertTrue(reh["ok"])
            req1 = default_switch.build_switch_request(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                action="switch_default_to_b",
                rehearsal_receipt_ref=log_rel,
                rehearsal_receipt_digest=reh["rehearsal_log_raw_digest"],
            )
            default_switch.prepare(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, request=req1)

            req2 = deepcopy(req1)
            req2["candidate_policy"]["switch_boundary"]["authority_refs"] = [req2["candidate_policy"]["switch_boundary"]["authority_refs"][0]]
            req2["candidate_policy_digest"] = codec.canonical_digest(req2["candidate_policy"])
            with self.assertRaises(codec.CodecError) as ctx_conflict:
                default_switch.prepare(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, request=req2)
            self.assertEqual(codec.ReasonCode.CONFLICT, ctx_conflict.exception.diagnostic.reason_code)

            # Unknown post-edit on policy.v1.json before reserve blocks fail-closed
            pol_file = iso / default_switch.POLICY_PATH
            pol_file.write_bytes(pol_file.read_bytes() + b"\n")
            with self.assertRaises(codec.CodecError) as ctx_stale:
                default_switch.reserve(iso, operation_id=default_switch.DEFAULT_OPERATION_ID)
            self.assertIn(
                ctx_stale.exception.diagnostic.reason_code,
                (codec.ReasonCode.INPUT_STALE, codec.ReasonCode.CONFLICT),
            )

    def test_09_interrupted_commit_recovery_after_policy_write_before_catalog_publish(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "recover_clone"
            shutil.copytree(self._rehearsed_tpl, iso)
            log_rel = self.SHARED_REHEARSAL_LOG_REL
            reh = self._rehearsal_res
            self.assertTrue(reh["ok"])
            req = default_switch.build_switch_request(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                action="switch_default_to_b",
                rehearsal_receipt_ref=log_rel,
                rehearsal_receipt_digest=reh["rehearsal_log_raw_digest"],
            )
            default_switch.prepare(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, request=req)
            default_switch.reserve(iso, operation_id=default_switch.DEFAULT_OPERATION_ID)
            # Simulate interruption right after apply (policy written, catalog not yet published)
            app = commit.execute(iso, operation_id=default_switch.DEFAULT_OPERATION_ID, stage="apply")
            self.assertFalse(app["published"])
            insp = commit.inspect_recovery(iso, operation_id=default_switch.DEFAULT_OPERATION_ID)
            self.assertEqual("targets_after_unpublished", insp["physical_state"])
            self.assertEqual("verify", insp["next_stage"])

            rec = commit.recover(iso, operation_id=default_switch.DEFAULT_OPERATION_ID)
            self.assertTrue(rec["published"])
            _, cat_after = default_switch._read_json(iso, default_switch.CATALOG_PATH)
            self.assertEqual(7, cat_after["revision"])

    def test_10_post_switch_unmapped_new_task_999_and_na_labels_blocked_across_entrypoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "post_switch"
            shutil.copytree(self._post_switch_tpl, iso)
            m_path = iso / task_resolver.TRIPLET["master"]
            b_path = iso / task_resolver.TRIPLET["back"]
            m_doc = codec.strict_json_loads(m_path.read_bytes())
            b_doc = codec.strict_json_loads(b_path.read_bytes())
            m_doc["master"]["tasks"].append({
                "id": 999,
                "title": "New Unmapped Task",
                "description": "Added after Story 5.8 default-B switch",
                "status": "pending",
                "priority": "medium",
                "dependencies": [],
                "labels": ["N/A", "mvg:N/A"],
            })
            b_doc.append({
                "id": "NG-0999",
                "taskmaster_id": 999,
                "title": "New Unmapped Task",
                "status": "pending",
                "labels": ["N/A", "mvg:N/A"],
            })
            m_path.write_bytes(projection.serialized(m_doc))
            b_path.write_bytes(projection.serialized(b_doc))

            origin = task_resolver.resolve_task_origin(iso, 999, operation="run-single-task-chapter6")
            self.assertFalse(origin["ok"])
            self.assertEqual("blocked", origin["route"])
            self.assertEqual("B", origin["route_required"])

            gate = ch6_gate.evaluate_chapter6_gate(iso, 999, operation="run-single-task-chapter6")
            self.assertFalse(gate["ok"])
            self.assertFalse(gate["execution_allowed"])

            rec = ch6_recovery.evaluate_chapter6_recovery(
                iso,
                999,
                operation="resume",
                recommendation_only=True,
                consumer="resume_task",
            )
            self.assertFalse(rec["ok"])

            page = planning_page.execute_planning_page_action(
                iso,
                {
                    "action": "chapter6",
                    "sub_action": "gate",
                    "mode": "workspace_preview",
                    "task_id": 999,
                    "recommendation_only": True,
                },
            )
            self.assertFalse(page["ok"])

    def test_11_post_switch_b_task_missing_source_or_binding_blocked_and_frozen_a_bounded_operable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "post_switch_b_broken"
            shutil.copytree(self._post_switch_tpl, iso)
            orig_p = iso / default_switch.ORIGINS_PATH
            orig_d = codec.strict_json_loads(orig_p.read_bytes())
            for row in orig_d["tasks"]:
                if row.get("task_id") == 134:
                    row["source_refs"] = []
                    row["binding_refs"] = []
            orig_p.write_bytes(projection.serialized(orig_d))

            origin = task_resolver.resolve_task_origin(iso, 134)
            self.assertFalse(origin["ok"])
            self.assertEqual("blocked", origin["route"])

            gate = ch6_gate.evaluate_chapter6_gate(iso, 134, operation="run-single-task-chapter6")
            self.assertFalse(gate["ok"])
            self.assertFalse(gate["execution_allowed"])

        # Proven frozen legacy task 128 bounded operability & unproven task 84 fail-closed (when local protection snapshot exists)
        if (ROOT / "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json").is_file():
            r128_ok = task_resolver.resolve_task_origin(ROOT, 128, operation="resume-task")
            self.assertTrue(r128_ok["ok"], r128_ok.get("diagnostics"))
            self.assertEqual("A", r128_ok["route"])
            self.assertTrue(r128_ok["frozen_a_boundary"]["a_write_allowed"])
            r128_bad = task_resolver.resolve_task_origin(ROOT, 128, operation="compile-triplet")
            self.assertFalse(r128_bad["ok"])
            self.assertEqual("blocked", r128_bad["route"])
            self.assertEqual("B", r128_bad["route_required"])
            r84_unproven = task_resolver.resolve_task_origin(ROOT, 84, operation="resume-task")
            self.assertFalse(r84_unproven["ok"])
            self.assertEqual("blocked", r84_unproven["route"])
            self.assertEqual("B", r84_unproven["route_required"])

    def test_12_post_switch_legal_non_flow_and_dedicated_integration_owner_no_self_lock(self) -> None:
        res = default_switch._verify_post_switch_enforcement_probes(ROOT, run_isolated_probes=False)
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertTrue(res["checks"]["legal_non_flow_other_verification_preserved"])
        self.assertTrue(res["checks"]["dedicated_integration_owner_no_self_lock"])

    def test_13_live_repo_committed_switch_verified_end_to_end(self) -> None:
        res = default_switch.verify_default_switch(ROOT, run_isolated_probes=True)
        self.assertTrue(res["ok"], res.get("diagnostics"))
        self.assertEqual("passed", res["status"])
        self.assertTrue(res["formal_chain_ok"])
        self.assertTrue(res["switch_record_ok"])
        self.assertTrue(res["consumer_alignment_post_switch_ok"])
        self.assertTrue(res["reward_dual_path_post_switch_ok"])
        self.assertTrue(res["default_b_enabled"])
        self.assertFalse(res["a_write_compatibility_retired"])
        self.assertTrue(res["a_exit_blocked"])
        self.assertFalse(res["runtime_verified"])
        self.assertFalse(res["whole_game_accepted"])
        self.assertFalse(res["publish_pointer_mutated"])
        self.assertFalse(res["workflow_md_mutated"])

    def test_14_clean_clone_without_logs_passes_default_switch_verify(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-b-58-clean-") as td:
            clone = Path(td) / "clone"
            clone.mkdir()
            (clone / "logs").mkdir()
            for rel in (
                "AGENTS.md",
                "geminiuse.md",
                "workflow.md",
                "docs/planning/b-route",
                "docs/adr",
                "docs/architecture/ADR_INDEX_GODOT.md",
                "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08",
                "docs/workflows",
                "docs/testing",
                "docs/gdd",
                "docs/prd",
                "_bmad-output/gdd.md",
                "_bmad-output/planning-artifacts",
                "_bmad-output/implementation-artifacts",
                "knowledge/policies",
                ".agents/skills",
                ".github/workflows",
                ".taskmaster/tasks",
                "scripts/python",
                "scripts/sc",
                "Game.Core",
                "Game.Core.Tests",
                "Game.Godot",
                "Tests.Godot",
            ):
                src = ROOT / rel
                dst = clone / rel
                if src.is_dir():
                    shutil.copytree(
                        src,
                        dst,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "bin", "obj", ".godot", ".mono", "TestResults", ".vs"),
                    )
                elif src.is_file():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)
            self.assertEqual(0, sum(1 for p in (clone / "logs").rglob("*") if p.is_file()))
            res = default_switch.verify_default_switch(clone, run_isolated_probes=True)
            self.assertTrue(res["ok"], res.get("diagnostics"))
            self.assertTrue(res["default_b_enabled"])
            self.assertFalse(res["a_write_compatibility_retired"])

    def test_15_cli_forbids_mutation_switch_retire_draft_skip_flags_and_builders_enforce(self) -> None:
        for flag in (*switch_cli.VERIFY_FORBIDDEN_FLAGS, "--skip-probes", "--skip-live-probes"):
            with self.subTest(verify_flag=flag):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = switch_cli.main(["--root", str(ROOT), flag])
                self.assertEqual(2, rc)
                payload = codec.strict_json_loads(buf.getvalue())
                self.assertFalse(payload["ok"])
                self.assertEqual("conflict", payload["reason_code"])
                self._assert_six_field_diag(payload["diagnostics"][0])

        for flag in (*switch_cli.SWITCH_FORBIDDEN_FLAGS, "--skip-rehearsal"):
            with self.subTest(switch_flag=flag):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = switch_cli.switch_main(["--root", str(ROOT), flag])
                self.assertEqual(2, rc)
                payload = codec.strict_json_loads(buf.getvalue())
                self.assertFalse(payload["ok"])
                self.assertEqual("conflict", payload["reason_code"])
                self._assert_six_field_diag(payload["diagnostics"][0])

        for argv in (
            ["b-route-default-switch-verify", "--root", str(ROOT), "--apply"],
            ["b-route-default-switch", "--root", str(ROOT), "--retire-a"],
        ):
            with self.subTest(dev_cli_parity=argv[0], flag=argv[-1]):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = dev_cli.main(argv)
                self.assertEqual(2, rc)
                payload = codec.strict_json_loads(buf.getvalue())
                self.assertFalse(payload["ok"])
                self.assertEqual("conflict", payload["reason_code"])
                self._assert_six_field_diag(payload["diagnostics"][0])

        with self.assertRaises(ValueError):
            dev_cli_builders.build_verify_b_route_default_switch_cmd(SimpleNamespace(root=".", skip_probes=True))
        with self.assertRaises(ValueError):
            dev_cli_builders.build_verify_b_route_default_switch_cmd(SimpleNamespace(root=".", switch_default_b=True))
        with self.assertRaises(ValueError):
            dev_cli_builders.build_b_route_default_switch_cmd(SimpleNamespace(root=".", stage="switch", retire_a=True))
        with self.assertRaises(ValueError):
            dev_cli_builders.build_b_route_default_switch_cmd(SimpleNamespace(root=".", stage="switch", skip_rehearsal=True))

    def test_16_report_path_confinement_and_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "logs").mkdir()
            for bad_rel, expected_code in (
                ("docs/planning/b-route/report.json", codec.ReasonCode.INVALID_ARGUMENT),
                ("logs/ci/b-route-operations/report.json", codec.ReasonCode.UNSAFE_PATH),
                ("logs/ci/chapter5/report.json", codec.ReasonCode.UNSAFE_PATH),
            ):
                with self.assertRaises(codec.CodecError) as ctx:
                    default_switch.validate_switch_report_path(tmp, bad_rel)
                self.assertEqual(expected_code, ctx.exception.diagnostic.reason_code)

            good_rel = "logs/ci/2026-12-01/story-5-8-unit/report.json"
            written = default_switch.write_switch_report(tmp, good_rel, {"schema_version": default_switch.VERIFY_REPORT_SCHEMA, "ok": True})
            self.assertTrue(written.is_file())
            with self.assertRaises(codec.CodecError) as ctx_dup:
                default_switch.write_switch_report(tmp, good_rel, {"ok": True})
            self.assertEqual(codec.ReasonCode.CONFLICT, ctx_dup.exception.diagnostic.reason_code)

    def test_17_cross_type_operation_id_collision_and_fake_compensation_digest_rejected(self) -> None:
        # Cross-type committed operation ID (adoption/compilation commit, not policy_switch) MUST be rejected with CONFLICT
        with self.assertRaises(codec.CodecError) as ctx_cross:
            default_switch.apply_default_switch(
                ROOT,
                operation_id="OP-reward-57-s5-20261130",
                write_record=False,
            )
        self.assertEqual(codec.ReasonCode.CONFLICT, ctx_cross.exception.diagnostic.reason_code)

        # Fake compensation digest MUST be rejected fail-closed against commits/{op_id}.json
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "fake_comp"
            shutil.copytree(self._post_switch_tpl, iso)
            _, cur_pol = default_switch._read_json(iso, default_switch.POLICY_PATH)
            comp_cand = default_switch.build_candidate_policy(
                iso, current_policy_doc=cur_pol, target_default_route="A", a_write_allowed=True,
            )
            fake_req = default_switch.build_switch_request(
                iso,
                operation_id="OP-b-route-fake-comp-probe",
                action="compensate_policy_switch",
                candidate_policy=comp_cand,
                compensates={
                    "operation_id": default_switch.DEFAULT_OPERATION_ID,
                    "frozen_digest": "sha256:" + "a" * 64,
                    "request_raw_digest": "sha256:" + "b" * 64,
                    "effects_digest": "sha256:" + "c" * 64,
                },
            )
            with self.assertRaises(codec.CodecError) as ctx_fake:
                default_switch.prepare(iso, operation_id="OP-b-route-fake-comp-probe", request=fake_req)
            self.assertEqual(codec.ReasonCode.DIGEST_MISMATCH, ctx_fake.exception.diagnostic.reason_code)

    def test_18_clean_clone_idempotent_noop_and_missing_switch_record_crash_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            iso = Path(td) / "clean_recovery"
            shutil.copytree(self._post_switch_tpl, iso)
            rec_file = iso / default_switch.SWITCH_RECORD_PATH
            self.assertTrue(rec_file.is_file())
            rec_file.unlink()
            self.assertFalse(rec_file.exists())

            res = default_switch.apply_default_switch(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                write_record=True,
                include_alignment_probes=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual("committed_noop", res["status"])
            self.assertTrue(res["published"])
            self.assertTrue(res["noop"])
            self.assertTrue(res["switch_record_recovered"])
            self.assertTrue(rec_file.is_file())

            # Re-running apply once record exists is a pure zero-write noop
            res2 = default_switch.apply_default_switch(
                iso,
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                write_record=True,
                include_alignment_probes=False,
            )
            self.assertTrue(res2["ok"])
            self.assertTrue(res2["noop"])
            self.assertFalse(res2["switch_record_recovered"])

    def test_19_dev_cli_default_switch_builder_and_command_mode_dispatch(self) -> None:
        import subprocess
        cmd = dev_cli_builders.build_b_route_default_switch_cmd(
            SimpleNamespace(
                root=str(ROOT),
                stage="apply",
                operation_id=default_switch.DEFAULT_OPERATION_ID,
                rehearsal_log=None,
                report=None,
            )
        )
        self.assertIn("--command-mode", cmd)
        self.assertIn("switch", cmd)
        self.assertIn("--stage", cmd)
        self.assertIn("apply", cmd)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
        self.assertEqual(0, proc.returncode, proc.stderr or proc.stdout)
        payload = codec.strict_json_loads(proc.stdout.strip())
        self.assertTrue(payload["ok"])
        self.assertEqual("committed_noop", payload["status"])
        self.assertTrue(payload["noop"])
        self.assertTrue(payload["default_b_enabled"])
        self.assertFalse(payload["a_write_compatibility_retired"])


if __name__ == "__main__":
    unittest.main()
