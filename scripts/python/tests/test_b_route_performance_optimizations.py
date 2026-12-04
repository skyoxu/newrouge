"""Regression, fail-closed invalidation, and bounded concurrency tests for B-route optimizations.

Covers:
- Track 1 deterministic SHA-256 / stat caches (_b_route_fast_cache, pass_cache_scope)
  including cache hit speedup and 100% fail-closed invalidation on same-size 1-byte
  tamper, file deletion, unindexed contract additions, and caller mutation.
- Track 2 bounded concurrency (resolve_3b_max_workers, thread-safe worker Mailbox,
  max_workers=3 parallel 3B candidate lineages, parallel Stage-5 segmented admission
  review, and parallel Stage-6b segmented adoption runner via _b_route_segmented_runner
  and b_route_adoption --stage review-execute).
"""
from __future__ import annotations

import ast
import contextlib
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import threading
import time
from typing import Any
import unittest
from unittest.mock import patch

NEWROUGE_ROOT = Path(__file__).resolve().parents[3]
NEWROUGE_PYTHON = (NEWROUGE_ROOT / "scripts/python").resolve()
NEWROUGE_TESTS = (NEWROUGE_PYTHON / "tests").resolve()
NEWROUGE_SC = (NEWROUGE_ROOT / "scripts/sc").resolve()

for _entry in (str(NEWROUGE_PYTHON), str(NEWROUGE_TESTS), str(NEWROUGE_SC)):
    if _entry in sys.path:
        sys.path.remove(_entry)
sys.path[:0] = [str(NEWROUGE_PYTHON), str(NEWROUGE_TESTS), str(NEWROUGE_SC)]

import _b_route_3b_segmented_input as seg_input
import _b_route_3b_segmented_runtime as seg_runtime
import _b_route_adoption as adoption
import _b_route_adoption_review as adoption_review
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_consumer_alignment as alignment
import _b_route_fast_cache as fast_cache
import _b_route_planning_input as planning
import _b_route_planning_runtime as runtime
import _b_route_planning_wire as wire
import _b_route_records as records
import _b_route_schema_resources as schema_res
import _b_route_segmented_runner as seg_runner
import _mvg_capability_selection as selection
import _mvg_capability_worker as worker
import _planning_skill_common as common
import b_route_adoption as adoption_cli
import codex_isolated_model_runner as official
import dev_cli
import dev_cli_builders as builders
from test_b_route_3b_70k_segmented import FAKE_CODEX_SCRIPT
import test_b_route_planning_runtime as rt_mod
from test_b_route_records import ORIGINS, POLICY, encoded


def _same_size_single_byte_tamper(raw: bytes, needle: bytes, replacement: bytes) -> bytes:
    assert len(needle) == len(replacement) and needle != replacement
    idx = raw.find(needle)
    if idx < 0:
        raise AssertionError(f"Needle {needle!r} not found in payload")
    mutated = raw[:idx] + replacement + raw[idx + len(needle) :]
    assert len(mutated) == len(raw)
    assert mutated != raw
    return mutated


class BRoutePerformanceAndConcurrencyTests(unittest.TestCase):
    """Verify Track 1 deterministic caches and Track 2 bounded concurrency."""

    @classmethod
    def setUpClass(cls) -> None:
        fast_cache.install(commit.pass_cache_scope)
        cls.env_temp = tempfile.TemporaryDirectory(prefix="nr-perf-env-")
        env_root = Path(cls.env_temp.name)
        cls.bin_dir = env_root / "bin"
        cls.bin_dir.mkdir()
        cls.codex_home = env_root / "codex_home"
        cls.codex_home.mkdir()
        cls.boot_dir = env_root / "boot"
        cls.boot_dir.mkdir()
        cls.state_dir = env_root / "codex_state"
        cls.state_dir.mkdir()

        cls.fake_provider_py = cls.bin_dir / "fake_provider_cli.py"
        # Add optional sleep support to FAKE_CODEX_SCRIPT so Stage-6b subprocess turns
        # deterministically overlap in wall-clock time when max_workers > 1.
        sleep_hook = (
            "def main() -> int:\n"
            "    _slp = float(os.environ.get('FAKE_TURN_SLEEP_SEC', '0') or '0')\n"
            "    if _slp > 0 and '--version' not in sys.argv:\n"
            "        import time as _t\n"
            "        _t.sleep(_slp)\n"
        )
        provider_src = FAKE_CODEX_SCRIPT.replace("def main() -> int:\n", sleep_hook, 1)
        cls.fake_provider_py.write_text(provider_src, encoding="utf-8")

        (cls.boot_dir / "sitecustomize.py").write_text(
            "import os, subprocess, sys\n"
            "from pathlib import Path\n"
            "sys.dont_write_bytecode = True\n"
            f"_FAKE_PROVIDER = {str(cls.fake_provider_py)!r}\n"
            "_ORIG_POPEN = subprocess.Popen\n"
            "class _CodexRedirectPopen(_ORIG_POPEN):\n"
            "    def __init__(self, args, *a, **kw):\n"
            "        if isinstance(args, (list, tuple)) and args and Path(str(args[0])).stem.lower() == 'codex':\n"
            "            args = [sys.executable, '-B', _FAKE_PROVIDER, *list(args[1:])]\n"
            "        super().__init__(args, *a, **kw)\n"
            "subprocess.Popen = _CodexRedirectPopen\n",
            encoding="utf-8",
        )
        (cls.codex_home / "models_cache.json").write_text(
            json.dumps({"models": [{"slug": "gpt-5.4"}]}),
            encoding="utf-8",
        )
        if os.name == "nt":
            (cls.bin_dir / "codex.cmd").write_text("@echo off\r\n", encoding="utf-8")
        else:
            codex_bin = cls.bin_dir / "codex"
            codex_bin.write_text(f"#!{sys.executable} -B\n" + provider_src, encoding="utf-8")
            codex_bin.chmod(codex_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        cls._rt_template = rt_mod.RuntimeTests("test_profiles_preserve_cardinality_defaults_and_no_legacy_objects")
        cls._rt_template.setUp()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._rt_template.doCleanups()
        cls.env_temp.cleanup()

    def _clone_rt_workspace(self) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        tmp = tempfile.TemporaryDirectory(prefix="p")
        dst = Path(tmp.name)
        shutil.copytree(self._rt_template.root, dst, dirs_exist_ok=True)
        return tmp, dst

    def _build_clean_committed_clone(self, root: Path) -> records.TaskJoinContext:
        (root / "logs").mkdir(exist_ok=True)
        alignment._build_minimal_committed_b_repo(
            root,
            NEWROUGE_ROOT,
            include_task_bindings=True,
            multi_plan_shared_task=True,
            include_non_flow_req=True,
        )
        m_raw = (root / ".taskmaster/tasks/tasks.json").read_bytes()
        b_raw = (root / ".taskmaster/tasks/tasks_back.json").read_bytes()
        g_raw = (root / ".taskmaster/tasks/tasks_gameplay.json").read_bytes()
        _docs, _mt, _vw, join_ctx = fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=True)
        return join_ctx

    _CONTRACT_PROBE_SOURCES = (
        "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
        "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
    )

    def _build_contract_committed_clone(self, root: Path) -> records.TaskJoinContext:
        """Build a committed clone whose published policy resolves a real `contract` OwnedRef.

        The minimal committed repo carries no contract owner, so `_Bytes.contracts()` would
        never be listed. Copy real contract sources into the temp clone, pin one of them as a
        `contract` OwnedRef inside `policy.switch_boundary.authority_refs`, and re-seal the
        policy digest in the commit receipt and catalog so the bundle stays schema-valid.
        """
        tj = self._build_clean_committed_clone(root)
        import _chapter5_contract_bindings as contract_bindings

        for rel in self._CONTRACT_PROBE_SOURCES:
            alignment._put_file(root, rel, (NEWROUGE_ROOT / rel).read_bytes())
        contract_rel = self._CONTRACT_PROBE_SOURCES[0]
        sources = records._Bytes({}, root).contracts()
        bound = contract_bindings.resolve_contract(Path("."), contract_rel, sources=sources)
        self.assertIsNotNone(bound, "probe contract must resolve in temp clone")
        bound_paths = sorted({r["path"] for r in bound.get("bindings", []) if isinstance(r, dict) and r.get("path")})
        self.assertTrue(bound_paths)
        contract_ref = {
            "owner": "contract",
            "ref": contract_rel,
            "files": [{"path": p, "raw_digest": codec.raw_digest(sources[p])} for p in bound_paths],
        }

        base = "docs/planning/b-route"
        policy_rel = f"{base}/policy.v1.json"
        catalog_rel = f"{base}/catalog.v1.json"
        policy_doc = codec.strict_json_loads((root / policy_rel).read_bytes())
        old_policy_dg = codec.raw_digest((root / policy_rel).read_bytes())
        policy_doc["switch_boundary"]["authority_refs"].append(contract_ref)
        policy_raw = alignment._put_file(root, policy_rel, alignment._encoded_json(policy_doc))
        new_policy_dg = codec.raw_digest(policy_raw)

        catalog_doc = codec.strict_json_loads((root / catalog_rel).read_bytes())
        catalog_doc["policy_ref"]["digest"] = new_policy_dg
        for head in catalog_doc["scope_heads"]:
            receipt_ref = head["receipt_ref"]
            receipt_rel = receipt_ref["path"]
            receipt_doc = codec.strict_json_loads((root / receipt_rel).read_bytes())
            for target in receipt_doc["targets"]:
                if target["path"] == policy_rel:
                    self.assertEqual(target["after_digest"], old_policy_dg)
                    target["after_digest"] = new_policy_dg
                    target["projection_digest"] = new_policy_dg
            receipt_raw = alignment._put_file(root, receipt_rel, alignment._encoded_json(receipt_doc))
            receipt_ref["digest"] = codec.raw_digest(receipt_raw)
        alignment._put_file(root, catalog_rel, alignment._encoded_json(catalog_doc))
        return tj

    # ------------------------------------------------------------------
    # Track 1: Deterministic Fast Cache Hit + Fail-Closed Invalidation
    # ------------------------------------------------------------------

    def test_01_fast_cache_schema_and_record_validation_hit_and_1byte_tamper_rejection(self) -> None:
        fast_cache._clear_schema_caches()
        fast_cache._VALIDATE_RECORD_CACHE.clear()

        policy_rel = "docs/planning/b-route/policy.v1.json"
        catalog_rel = "docs/planning/b-route/catalog.v1.json"
        policy_raw = (NEWROUGE_ROOT / policy_rel).read_bytes()
        catalog_raw = (NEWROUGE_ROOT / catalog_rel).read_bytes()

        t0 = time.perf_counter()
        cold_pol = records.validate_record(policy_raw, path=policy_rel)
        cold_cat = records.validate_record(catalog_raw, path=catalog_rel)
        cold_elapsed = time.perf_counter() - t0

        self.assertTrue(cold_pol.ok, cold_pol.diagnostic)
        self.assertTrue(cold_cat.ok, cold_cat.diagnostic)
        self.assertGreaterEqual(len(fast_cache._VALIDATE_RECORD_CACHE), 2)
        self.assertGreaterEqual(len(fast_cache._VALIDATOR_INSTANCE_CACHE), 2)

        t1 = time.perf_counter()
        for _ in range(25):
            warm_pol = records.validate_record(policy_raw, path=policy_rel)
            warm_cat = records.validate_record(catalog_raw, path=catalog_rel)
        warm_avg = (time.perf_counter() - t1) / 25.0

        self.assertIs(warm_pol, cold_pol)
        self.assertIs(warm_cat, cold_cat)
        self.assertLess(warm_avg, cold_elapsed)

        # Same-size 1-byte tamper on schema_version must immediately fail closed
        tampered_policy = _same_size_single_byte_tamper(
            policy_raw,
            b"newrouge.b-route-policy.v1",
            b"newrouge.b-route-policy.v9",
        )
        tampered_res = records.validate_record(tampered_policy, path=policy_rel)
        self.assertFalse(tampered_res.ok)

    def test_02_fast_cache_published_bundle_hit_speedup_and_same_size_tamper_invalidation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-perf-t02-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = self._build_clean_committed_clone(clone_root)
            fast_cache._PUB_BUNDLE_CACHE.clear()

            t0 = time.perf_counter()
            cold_bundle = records.published_bundle(clone_root, task_join=tj)
            cold_sec = time.perf_counter() - t0
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 1)

            t1 = time.perf_counter()
            for _ in range(10):
                warm_bundle = records.published_bundle(clone_root, task_join=tj)
            warm_avg = (time.perf_counter() - t1) / 10.0

            self.assertEqual(warm_bundle, cold_bundle)
            self.assertLess(warm_avg, cold_sec * 0.9)

            # Mutating returned bundle must never poison cached copy
            warm_bundle["_caller_mutated_probe"] = "POISONED"
            fresh_bundle = records.published_bundle(clone_root, task_join=tj)
            self.assertNotIn("_caller_mutated_probe", fresh_bundle)
            self.assertEqual(fresh_bundle, cold_bundle)

            # Same-size 1-byte tamper inside a committed plan file must fail closed
            plan_file = sorted((clone_root / "docs/planning/b-route/plans").rglob("*.json"))[0]
            orig_bytes = plan_file.read_bytes()
            marker = b'"statement": "'
            pos = orig_bytes.find(marker)
            if pos < 0:
                marker = b'"rationale": "'
                pos = orig_bytes.find(marker)
            self.assertGreaterEqual(pos, 0)
            flip_at = pos + len(marker)
            new_byte = b"Z" if orig_bytes[flip_at : flip_at + 1] != b"Z" else b"Y"
            tampered_bytes = orig_bytes[:flip_at] + new_byte + orig_bytes[flip_at + 1 :]
            plan_file.write_bytes(tampered_bytes)
            self.assertEqual(len(plan_file.read_bytes()), len(orig_bytes))

            with self.assertRaises(codec.CodecError) as ctx:
                records.published_bundle(clone_root, task_join=tj)
            self.assertEqual(ctx.exception.diagnostic.reason_code, codec.ReasonCode.DIGEST_MISMATCH)
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 0)

    def test_03_fast_cache_published_bundle_file_deletion_and_contract_listing_invalidation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-perf-t03-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = self._build_contract_committed_clone(clone_root)
            fast_cache._PUB_BUNDLE_CACHE.clear()

            baseline = records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 1)
            self.assertTrue(baseline)

            # 1. Delete a committed plan file -> immediate fail-closed FILE_NOT_FOUND + cache eviction
            plan_file = sorted((clone_root / "docs/planning/b-route/plans").rglob("*.json"))[0]
            saved_plan = plan_file.read_bytes()
            plan_file.unlink()
            with self.assertRaises(codec.CodecError) as del_ctx:
                records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(del_ctx.exception.diagnostic.reason_code, codec.ReasonCode.FILE_NOT_FOUND)
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 0)

            # 2. Restore plan, re-warm cache, then delete policy.v1.json -> immediate fail-closed FILE_NOT_FOUND
            plan_file.write_bytes(saved_plan)
            rewarmed = records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(rewarmed, baseline)
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 1)

            policy_file = clone_root / "docs/planning/b-route/policy.v1.json"
            saved_policy = policy_file.read_bytes()
            policy_file.unlink()
            with self.assertRaises(codec.CodecError) as pol_del_ctx:
                records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(pol_del_ctx.exception.diagnostic.reason_code, codec.ReasonCode.FILE_NOT_FOUND)
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 0)

            policy_file.write_bytes(saved_policy)
            final_bundle = records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(final_bundle, baseline)

            # 3. Add then delete an unindexed .cs contract under Game.Core/Contracts/ (temp clone only):
            #    probe.contracts() listing drift must invalidate the cached bundle entry.
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 1)
            warm_key, warm_entry = next(iter(fast_cache._PUB_BUNDLE_CACHE.items()))
            self.assertIsNotNone(warm_entry[1], "bundle must record its contract listing")
            self.assertEqual(warm_entry[1], tuple(sorted(self._CONTRACT_PROBE_SOURCES)))
            self.assertTrue(all(p.startswith("Game.Core/Contracts/") and p.endswith(".cs") for p in warm_entry[1]))
            probe_rel = "Game.Core/Contracts/PerfProbeUnindexedContract.cs"
            probe_cs = clone_root / probe_rel
            probe_cs.write_text("namespace Game.Core.Contracts { public sealed record PerfProbe; }\n", encoding="utf-8")
            added_result = records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(added_result, baseline)
            new_entry = fast_cache._PUB_BUNDLE_CACHE.get(warm_key)
            self.assertIsNotNone(new_entry)
            self.assertIsNot(new_entry, warm_entry, "contract addition must invalidate cached bundle")
            self.assertNotEqual(new_entry[1], warm_entry[1])
            self.assertIn(probe_rel, new_entry[1])

            probe_cs.unlink()
            restored = records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(restored, baseline)
            restored_entry = fast_cache._PUB_BUNDLE_CACHE.get(warm_key)
            self.assertIsNotNone(restored_entry)
            self.assertIsNot(restored_entry, new_entry, "contract deletion must invalidate cached bundle")
            self.assertEqual(restored_entry[1], warm_entry[1])

    def test_04_pass_cache_scope_isolation_and_cached_document_triplet_immutability(self) -> None:
        self.assertIsNone(commit._PASS_CACHE.get())
        with commit.pass_cache_scope() as outer_cache:
            outer_cache["probe_key"] = "outer_val"
            with commit.pass_cache_scope() as shared_inner:
                self.assertIs(shared_inner, outer_cache)
                self.assertEqual(shared_inner["probe_key"], "outer_val")
            with commit.pass_cache_scope(fresh=True) as fresh_inner:
                self.assertIsNot(fresh_inner, outer_cache)
                self.assertNotIn("probe_key", fresh_inner)
                fresh_inner["probe_key"] = "fresh_val"
            self.assertEqual(outer_cache["probe_key"], "outer_val")
        self.assertIsNone(commit._PASS_CACHE.get())

        doc_bytes = b'{"alpha": [1, 2, 3], "nested": {"ok": true}}\n'
        doc_mut = fast_cache.cached_json_document(doc_bytes, readonly=False)
        doc_mut["alpha"].append(99)
        doc_clean = fast_cache.cached_json_document(doc_bytes, readonly=False)
        self.assertEqual(doc_clean["alpha"], [1, 2, 3])
        doc_ro_1 = fast_cache.cached_json_document(doc_bytes, readonly=True)
        doc_ro_2 = fast_cache.cached_json_document(doc_bytes, readonly=True)
        self.assertIs(doc_ro_1, doc_ro_2)

        m_raw = encoded({"master": {"tasks": [{"id": 1, "title": "T1", "status": "done", "dependencies": []}]}})
        b_raw = encoded([{"id": "GM-0001", "taskmaster_id": 1, "title": "T1", "status": "done"}])
        g_raw = encoded([])
        docs_rw, tasks_rw, _views_rw, _join_rw = fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=False)
        docs_rw["master"]["master"]["tasks"][0]["title"] = "CORRUPTED"
        tasks_rw[1]["title"] = "CORRUPTED"
        docs_clean, tasks_clean, _, _ = fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=True)
        self.assertEqual(docs_clean["master"]["master"]["tasks"][0]["title"], "T1")
        self.assertEqual(tasks_clean[1]["title"], "T1")

    # ------------------------------------------------------------------
    # Track 2: Bounded Concurrency Config & Worker Mailbox Thread Safety
    # ------------------------------------------------------------------

    def test_05_resolve_3b_max_workers_validation_and_cli_guards(self) -> None:
        resolvers = (
            selection.resolve_3b_max_workers,
            seg_runtime.resolve_3b_max_workers,
            seg_runner.resolve_3b_max_workers,
        )
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NEWROGUE_3B_MAX_WORKERS", None)
            for fn in resolvers:
                self.assertEqual(fn(), 1)
                self.assertEqual(fn(None), 1)
                for valid_n in (1, 2, 3, 8):
                    self.assertEqual(fn(valid_n), valid_n)
                for invalid_val in (0, 9, -1, True, False, 1.5, "3"):  # type: ignore[arg-type]
                    with self.assertRaisesRegex(ValueError, "invalid_max_workers"):
                        fn(invalid_val)  # type: ignore[arg-type]

        with patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": "4"}):
            for fn in resolvers:
                self.assertEqual(fn(), 4)
                self.assertEqual(fn(2), 2)

        for bad_env in ("0", "9", "-1", "abc", "2.0"):
            with patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": bad_env}):
                for fn in resolvers:
                    with self.assertRaisesRegex(ValueError, "invalid_max_workers"):
                        fn()

        # Runtime CLI stage guard rejects --max-workers outside generate
        bad_runtime_args = type(
            "Args",
            (),
            {
                "repo_root": str(NEWROUGE_ROOT),
                "command": "review",
                "input_stage": "3b",
                "planning_profile": "3b-mvg-v1",
                "prepared_ref": "logs/ci/prep.json",
                "run_id": "r1",
                "max_new_dispatches": None,
                "pause_after_sec": None,
                "max_workers": 2,
            },
        )()
        with self.assertRaisesRegex(ValueError, "b_route_runtime_max_workers_requires_generate"):
            runtime.cli_stage(bad_runtime_args, planner="mvg")

        # dev_cli + builders forward --max-workers on 3b generate
        parsed = dev_cli.build_parser().parse_args(
            [
                "plan-mvg",
                "--stage",
                "generate",
                "--run-id",
                "r1",
                "--input-stage",
                "3b",
                "--planning-profile",
                "3b-mvg-v1",
                "--prepared-ref",
                "logs/ci/prep.json",
                "--max-workers",
                "3",
            ]
        )
        built_cmd = builders.build_plan_mvg_cmd(parsed)
        self.assertIn("--max-workers", built_cmd)
        self.assertEqual(built_cmd[built_cmd.index("--max-workers") + 1], "3")

        # b_route_adoption rejects --max-workers outside review-execute
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = adoption_cli.main(["--stage", "review-complete", "--operation-id", "OP-1", "--max-workers", "2"])
        self.assertEqual(rc, 2)
        out = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
        self.assertEqual(out["diagnostics"][0]["reason_code"], "invalid_argument")

    def test_06_worker_mailbox_thread_safety_and_per_thread_reservation_isolation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-perf-mbox-") as tmp:
            mbox_dir = Path(tmp) / "mailbox"
            mbox_dir.mkdir()
            identity = "worker-threadsafe-identity"
            mbox = worker.Mailbox(mbox_dir, identity, timeout=15)

            stop_coord = threading.Event()
            observed_requests: list[dict] = []

            def _coordinator_loop() -> None:
                seq = 1
                reserve_counter = 0
                while not stop_coord.is_set() or (mbox_dir / f"{seq}.request.json").is_file():
                    req_path = mbox_dir / f"{seq}.request.json"
                    if req_path.is_file():
                        req = common.load_json(req_path)
                        observed_requests.append(req)
                        if req["kind"] == "reserve":
                            reserve_counter += 1
                            val = {
                                "number": reserve_counter,
                                "reservation_id": f"run:dispatch:{reserve_counter}",
                                "slot_tag": req["slot_tag"],
                                "request_identity": {"timeout_sec": 30},
                            }
                        else:
                            val = True
                        common.atomic_json(
                            mbox_dir / f"{seq}.response.json",
                            {"identity": identity, "sequence": seq, "value": val},
                        )
                        seq += 1
                        continue
                    time.sleep(0.005)

            coord_thread = threading.Thread(target=_coordinator_loop, daemon=True)
            coord_thread.start()
            try:
                barrier = threading.Barrier(4)

                def _segment_worker(slot_idx: int) -> tuple[str, str]:
                    barrier.wait(timeout=10)
                    prev_res = getattr(mbox._local, "reservation", None)
                    self.assertIsNone(prev_res)
                    returned = mbox.request("reserve", phase="semantic", slot_tag=f"seg-{slot_idx}")
                    # Hold while sibling threads also call reserve and overwrite mbox.reservation
                    time.sleep(0.06)
                    local_res = getattr(mbox._local, "reservation", None)
                    self.assertIsInstance(local_res, dict)
                    self.assertEqual(local_res["reservation_id"], returned["reservation_id"])
                    self.assertEqual(local_res["slot_tag"], f"seg-{slot_idx}")
                    mbox.request("outcome", reservation_id=local_res["reservation_id"], outcome={"status": "completed"})
                    return local_res["slot_tag"], local_res["reservation_id"]

                import concurrent.futures

                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    results = [f.result() for f in [pool.submit(_segment_worker, i) for i in range(4)]]
            finally:
                stop_coord.set()
                coord_thread.join(timeout=5)

            self.assertEqual(len(observed_requests), 8)
            self.assertEqual([r["sequence"] for r in observed_requests], list(range(1, 9)))
            res_ids = {rid for _tag, rid in results}
            self.assertEqual(res_ids, {f"run:dispatch:{i}" for i in range(1, 5)})

    # ------------------------------------------------------------------
    # Track 2: Concurrent 3B Candidate Lineages (max_workers=3 vs 1)
    # ------------------------------------------------------------------

    def _run_3b_candidate_selection_trial(
        self,
        max_workers: int,
        *,
        turn_sleep_sec: float = 0.18,
        fail_candidate: str | None = None,
        pause_candidate: str | None = None,
        max_new_dispatches: int | None = None,
    ) -> dict:
        tmp_handle, case_root = self._clone_rt_workspace()
        frozen = self._rt_template.frozen
        ref = self._rt_template.ref
        base_val = self._rt_template.value
        try:
            with patch.object(planning, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)), patch.object(
                seg_input, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ):
                run_dir = runtime.run_location(case_root, "mvg", "r1")
                state = runtime.create_run(case_root, run_dir, "r1", ref, "3b-mvg-v1")
                state.pop("b_route_output_schema_policy", None)
                state.pop("b_route_machine_business_policy", None)
                state["planning_runtime"].pop("wire_delivery", None)
                state["runtime_identity"] = common.canonical_sha(state["planning_runtime"])
                common.atomic_json(run_dir / "run.json", state)

                active_lock = threading.Lock()
                active_now = [0]
                max_concurrent = [0]
                cand_turn_intervals: list[tuple[float, float]] = []

                def _make_invoke(workspace: Path, *, candidate_label: str | None = None, outcome_cb=None):
                    def invoke(prompt, number, *, output_name, output_schema_path, output_schema, before_dispatch):
                        workspace.mkdir(parents=True, exist_ok=True)
                        common.atomic_json(output_schema_path, output_schema)
                        prompt_path = workspace / f"prompt-{number}.txt"
                        prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
                        output = workspace / output_name
                        request = {
                            "runtime_identity": state["runtime_identity"],
                            "planning_profile": "3b-mvg-v1",
                            "requested_timeout_sec": 30,
                        }
                        if pause_candidate is not None and candidate_label == pause_candidate:
                            from _mvg_capability_append import SlicePauseRequested

                            raise SlicePauseRequested("b_route_slice_pause_requested")
                        ret = before_dispatch(request_identity=request)
                        with active_lock:
                            if isinstance(ret, dict):
                                reserved = ret
                            else:
                                matching = [
                                    row
                                    for row in state["capability_selection"]["calls"]
                                    if row.get("candidate") == candidate_label
                                ]
                                reserved = matching[-1]
                            active_now[0] += 1
                            if active_now[0] > max_concurrent[0]:
                                max_concurrent[0] = active_now[0]
                        try:
                            if candidate_label is not None and turn_sleep_sec > 0:
                                extra = 0.06 if (fail_candidate and candidate_label == fail_candidate) else 0.0
                                ts0 = time.perf_counter()
                                time.sleep(turn_sleep_sec + extra)
                                ts1 = time.perf_counter()
                                with active_lock:
                                    cand_turn_intervals.append((ts0, ts1))
                            if "selected" in output_schema.get("properties", {}):
                                aliases = list("ABC"[: len(runtime.labels(state))])
                                order = ["B", *[a for a in aliases if a != "B"]]
                                value = {
                                    "status": "selected",
                                    "selected": "B",
                                    "candidate_reviews": [
                                        {
                                            "candidate": alias,
                                            "rank": order.index(alias) + 1,
                                            "verdict": "viable",
                                            "rationale": f"Deterministic comparative review for {alias}",
                                        }
                                        for alias in aliases
                                    ],
                                }
                            else:
                                payload = codec.strict_json_loads(prompt.split("\n", 1)[1].encode("utf-8"))
                                if payload["phase"] == "generation":
                                    original = payload["root_request"]["input"]
                                    cand_content = deepcopy(base_val["content"])
                                    draft_val = {
                                        "schema_version": planning.DRAFT,
                                        "input_identity": frozen["input_identity"],
                                        "stage": original["stage"],
                                        "ordinal": original["ordinal"],
                                        "parent_draft_identities": [row["identity"] for row in original["prior_drafts"]],
                                        "content": cand_content,
                                    }
                                    value = rt_mod.carrier(draft_val)
                                else:
                                    if fail_candidate and candidate_label == fail_candidate:
                                        raise ValueError(f"injected_failure_on_{candidate_label}")
                                    rev_val = {
                                        "schema_version": runtime.REVIEW,
                                        "input_identity": frozen["input_identity"],
                                        "runtime_identity": state["runtime_identity"],
                                        "proposal_sha256": common.canonical_sha(payload["proposal"]),
                                        "verdict": "approved",
                                        "findings": [],
                                        "checks": [
                                            {
                                                "id": row["id"],
                                                "verdict": "approved",
                                                "rationale": f"Approved semantic obligation for {candidate_label}.",
                                                "source_block_ids": row["source_block_ids"][:1],
                                            }
                                            for row in payload["obligations"]
                                        ],
                                    }
                                    value = rt_mod.fixture_review_carrier(rev_val, payload)
                            common.atomic_json(output, value)
                            outcome = {
                                "status": "completed",
                                "completed_at_utc": "2026-12-03T00:00:00Z",
                                "error_type": None,
                                "output_sha256": common.file_sha(output),
                            }
                            if outcome_cb is not None:
                                outcome_cb(reserved["reservation_id"], outcome)
                            else:
                                # The reservation is a private deep copy; never race the
                                # coordinator's own run.json persistence from worker threads.
                                with active_lock:
                                    reserved["outcome"] = outcome
                            return output, {
                                "backend_info": official.description(),
                                "receipt": {"model": "fixture-runtime-model", "model_tools": []},
                                "execution_binding": {
                                    "output_path": str(output),
                                    "prompt_path": str(prompt_path),
                                    "schema_path": str(output_schema_path),
                                },
                            }
                        finally:
                            with active_lock:
                                active_now[0] -= 1

                    return invoke

                with patch.object(
                    runtime, "_frozen_input_owned", side_effect=lambda *_a, **_k: deepcopy(frozen)
                ), patch.object(
                    runtime, "verify_call", side_effect=lambda b: common.load_json(Path(b["output_path"]))
                ), patch.object(runtime, "verify_reserved_call", return_value=None), patch.object(
                    runtime, "verify_proof_reservations", return_value=None
                ), patch.object(
                    runtime, "verify_selector_reservation", return_value=None
                ):
                    t0 = time.perf_counter()
                    err = None
                    res = None
                    try:
                        res = selection.select_capabilities(
                            case_root,
                            run_dir,
                            state,
                            backend="offline-assembly-seam",
                            invoke_factory=lambda _budget, ws, lbl: _make_invoke(ws, candidate_label=lbl),
                            selector_factory=lambda ws, **kw: _make_invoke(ws, candidate_label=None, outcome_cb=kw.get("outcome")),
                            max_workers=max_workers,
                            max_new_dispatches=max_new_dispatches,
                        )
                        if res is not None and state.get("selection_status") == "selected":
                            selection.verified_prefix(case_root, run_dir, state)
                            selection.verify_published_chain(case_root, run_dir, state)
                    except Exception as exc:
                        err = exc
                    elapsed = time.perf_counter() - t0

            cand_proposals = {}
            for lbl in ("candidate-1", "candidate-2", "candidate-3"):
                p_file = run_dir / f"candidates/{lbl}/scope-1/proposal.json"
                if p_file.is_file():
                    cand_proposals[lbl] = p_file.read_bytes()
            selected_bytes = (run_dir / "proposal.json").read_bytes() if (run_dir / "proposal.json").is_file() else None
            cand_wall_span = (
                (max(t1 for _t0, t1 in cand_turn_intervals) - min(t0 for t0, _t1 in cand_turn_intervals))
                if cand_turn_intervals
                else 0.0
            )
            return {
                "result": res,
                "error": err,
                "elapsed": elapsed,
                "cand_wall_span": cand_wall_span,
                "max_concurrent": max_concurrent[0],
                "state": deepcopy(state),
                "selected_bytes": selected_bytes,
                "cand_proposals": cand_proposals,
            }
        finally:
            tmp_handle.cleanup()

    def test_07_parallel_3b_candidates_wall_clock_overlap_monotonic_reservations_and_deterministic_selection(self) -> None:
        seq = self._run_3b_candidate_selection_trial(max_workers=1, turn_sleep_sec=1.20)
        par = self._run_3b_candidate_selection_trial(max_workers=3, turn_sleep_sec=1.20)

        self.assertIsNone(seq["error"], repr(seq["state"].get("candidate_admissions")))
        self.assertIsNone(par["error"], repr(par["state"].get("candidate_admissions")))
        self.assertEqual(seq["max_concurrent"], 1)
        self.assertEqual(par["max_concurrent"], 3)
        self.assertLess(
            par["elapsed"],
            seq["elapsed"] * 0.92,
            f"Expected overall parallel 3B candidates speedup: par={par['elapsed']:.3f}s vs seq={seq['elapsed']:.3f}s",
        )
        self.assertLess(
            par["cand_wall_span"],
            seq["cand_wall_span"] * 0.72,
            f"Expected candidate turn wall-clock overlap speedup: par={par['cand_wall_span']:.3f}s vs seq={seq['cand_wall_span']:.3f}s",
        )

        # Monotonic gap-free reservation numbers & lineage counts
        par_calls = par["state"]["capability_selection"]["calls"]
        self.assertEqual([c["number"] for c in par_calls], list(range(1, len(par_calls) + 1)))
        self.assertEqual(
            [c["reservation_id"] for c in par_calls],
            [f"r1:dispatch:{i}" for i in range(1, len(par_calls) + 1)],
        )
        self.assertEqual(
            par["state"]["capability_selection"]["lineage_invocations"],
            seq["state"]["capability_selection"]["lineage_invocations"],
        )

        # Byte-identical candidate proposals and deterministic winner selection
        self.assertEqual(par["cand_proposals"], seq["cand_proposals"])
        self.assertEqual(par["result"]["selected"], seq["result"]["selected"])
        self.assertEqual(par["result"]["proposal_sha256"], seq["result"]["proposal_sha256"])
        self.assertEqual(par["selected_bytes"], seq["selected_bytes"])

    def test_08_parallel_3b_candidates_canonical_error_and_admission_ordering(self) -> None:
        seq = self._run_3b_candidate_selection_trial(
            max_workers=1, turn_sleep_sec=0.05, fail_candidate="candidate-2"
        )
        par = self._run_3b_candidate_selection_trial(
            max_workers=3, turn_sleep_sec=0.05, fail_candidate="candidate-2"
        )
        self.assertIsInstance(seq["error"], ValueError)
        self.assertIsInstance(par["error"], ValueError)
        self.assertIn("selection_blocked_insufficient_admitted_candidates", str(par["error"]))
        self.assertEqual(par["state"]["selection_status"], "blocked")
        par_adm = par["state"]["capability_selection"]["current"]["admissions"]
        self.assertEqual(par_adm["candidate-1"]["status"], "admitted")
        self.assertNotEqual(par_adm["candidate-2"]["status"], "admitted")
        # In parallel mode all 3 pending candidates ran; candidate-1 and candidate-3 admitted cleanly
        self.assertEqual(par_adm["candidate-3"]["status"], "admitted")

    # ------------------------------------------------------------------
    # Track 2: Concurrent Stage-5 Segmented Admission Review
    # ------------------------------------------------------------------

    def _run_stage5_segmented_review_trial(
        self,
        workers_env: str,
        *,
        turn_sleep_sec: float = 0.20,
        fail_segment_call_no: int | None = None,
        fail_before_dispatch: bool = False,
        budget_fail_call_no: int | None = None,
        pause_after_reservations: int | None = None,
        nested_cap: int | None = None,
    ) -> dict:
        tmp_handle, case_root = self._clone_rt_workspace()
        frozen = deepcopy(self._rt_template.frozen)
        frozen["transport"] = seg_input.plan_segmented_batches(frozen["inputs"])
        ref = self._rt_template.ref
        base_val = self._rt_template.value
        try:
            with patch.object(planning, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)), patch.object(
                seg_input, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ), patch.object(
                runtime, "_frozen_input_owned", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ):
                run_dir = runtime.run_location(case_root, "mvg", "s5")
                state = runtime.create_run(case_root, run_dir, "s5", ref, "3b-mvg-v1")
                state["b_route_segmented_runtime_policy"] = seg_runtime.SEGMENTED_RUNTIME_POLICY
                state["runtime_slot"] = "candidate-1"
                state["runtime_execution"] = 1
                common.atomic_json(run_dir / "run.json", state)

                ws = run_dir / "candidates/candidate-1/scope-1"
                (ws / "analysis-input").mkdir(parents=True, exist_ok=True)
                shutil.copytree(run_dir / "analysis-input", ws / "analysis-input", dirs_exist_ok=True)

                scopes_list = runtime.scopes(state, ws / "analysis-input")
                seed_val = runtime.seed(state, ws / "analysis-input")
                d0 = {
                    "schema_version": planning.DRAFT,
                    "input_identity": frozen["input_identity"],
                    "stage": "synthesis",
                    "ordinal": 1,
                    "parent_draft_identities": [],
                    "content": deepcopy(base_val["content"]),
                }
                cand_prop = deepcopy(base_val)
                cand_prop["provenance"] = {
                    "kind": "model_draft",
                    "declaration": "Complete original model draft chain; execution separately replayed",
                    "upstream_model_history": "declared_model",
                    "draft_chain": [d0],
                    "final_draft_identity": codec.canonical_digest(d0),
                }
                delta_val = {
                    "candidate": cand_prop,
                    "generation_calls": [],
                    "lineage": {
                        "context": 1,
                        "identity": runtime.lineage_identity(state, seed_val, "candidate-1", 1),
                        "slot": "candidate-1",
                        "generation": 1,
                        "execution": 1,
                    },
                }
                prop_val = runtime.merge(seed_val, delta_val, scopes_list[0])
                ledger_binding = common.canonical_sha(
                    {"identity": state["runtime_identity"], "scopes": scopes_list, "seed": seed_val}
                )
                common.atomic_json(
                    ws / "capability-append/append-ledger.json",
                    {
                        "binding": ledger_binding,
                        "status": "generating",
                        "order": [s["capability_id"] for s in scopes_list],
                        "completed": [],
                        "records": [],
                        "restarts": [],
                        "total_invocations": 0,
                        "accepted": deepcopy(seed_val),
                        "current": {
                            "capability_id": scopes_list[0]["capability_id"],
                            "context": 1,
                            "issue": None,
                            "issue_attempts": {},
                            "proposal": None,
                            "delta": None,
                            "pending_semantic": {
                                "proposal": deepcopy(prop_val),
                                "delta": deepcopy(delta_val),
                                "rejection": [],
                                "prior_proposal": None,
                                "repaired_issue": None,
                                "semantic_start_call": 0,
                            },
                        },
                    },
                )
                base_cand = deepcopy(base_val["content"])
            # Split Stage-5 obligations across 3 genuine review segments via _plan_review_segments wrapper
            orig_plan_fn = seg_runtime._plan_review_segments

            def _three_slice_plan(st, frz, *, base_seed, proposal, slot, generation_no, execution_no, lineage_id, context, prior_projection=None, issue=None):
                single = orig_plan_fn(
                    st,
                    frz,
                    base_seed=base_seed,
                    proposal=proposal,
                    slot=slot,
                    generation_no=generation_no,
                    execution_no=execution_no,
                    lineage_id=lineage_id,
                    context=context,
                    prior_projection=prior_projection,
                    issue=issue,
                )
                self.assertEqual(len(single), 1)
                full_mat, _full_sch, _full_prm, full_obs, full_srcs = single[0]
                self.assertGreaterEqual(len(full_obs), 3)
                k = len(full_obs)
                bounds = [(0, max(1, k // 3)), (max(1, k // 3), max(2, (2 * k) // 3)), (max(2, (2 * k) // 3), k)]
                out_slices = []
                prop_sha = common.canonical_sha(proposal)
                for seg_no, (s_i, e_i) in enumerate(bounds, start=1):
                    seg_obs = deepcopy(full_obs[s_i:e_i])
                    needed_ids = {sid for ob in seg_obs for sid in ob.get("source_block_ids", [])}
                    seg_srcs = [deepcopy(s) for s in full_srcs if s["id"] in needed_ids] or deepcopy(full_srcs[:1])
                    mat = deepcopy(full_mat)
                    mat.pop("materials_identity", None)
                    mat.pop("actual_output_schema", None)
                    mat["obligations"] = seg_obs
                    mat["qualified_sources"] = seg_srcs
                    mat["segmented_review"] = {
                        "policy": seg_runtime.SEGMENTED_RUNTIME_POLICY,
                        "segment_ordinal": seg_no,
                        "total_obligations": k,
                        "obligation_range": [s_i, e_i],
                        "projection_level": 0,
                    }
                    if seg_no > 1:
                        mat.pop("reopen_context", None)
                    seg_directive = mat.get("reopen_context") if seg_no == 1 else None
                    sch = seg_runtime.segmented_indexed_review_schema(
                        st,
                        frz,
                        proposal_sha256=prop_sha,
                        seg_obligations=seg_obs,
                        seg_sources=seg_srcs,
                        directive=seg_directive,
                    )
                    sealed, prm, _ws_b = seg_runtime._finalize_materials_and_measure(
                        st, frz, mat, sch, compact_schema_file=True
                    )
                    out_slices.append((sealed, sch, prm, seg_obs, seg_srcs))
                return out_slices

            lock = threading.Lock()
            active_segs = [0]
            max_active_segs = [0]
            reserved_order: list[tuple[int, int]] = []
            res_seq = [0]

            def _before_call(phase: str, request_identity=None):
                with lock:
                    if (
                        budget_fail_call_no is not None
                        and isinstance(request_identity, dict)
                        and request_identity.get("call_no") == budget_fail_call_no
                    ):
                        from _mvg_capability_append import RunBudgetExhausted

                        raise RunBudgetExhausted("run_blocked_budget_exhausted")
                    res_seq[0] += 1
                    r_no = res_seq[0]
                    return {"number": r_no, "reservation_id": f"seg5:dispatch:{r_no}"}

            def _invoke_factory(call_dir: Path):
                call_dir.mkdir(parents=True, exist_ok=True)

                def invoke(prompt_text, call_no, *, output_name, output_schema_path, output_schema, before_dispatch):
                    if fail_segment_call_no == call_no and fail_before_dispatch:
                        raise RuntimeError(f"preflight_abort_on_call_{call_no}")
                    materials = wire.read_prompt(prompt_text, wire.CURRENT_SCHEMA)
                    compact_flag = materials["phase"] != "generation"
                    ws_text = seg_input._runner_wrapper_text(
                        prompt_text, output_schema, compact_schema_file=compact_flag
                    )
                    local_num = before_dispatch(
                        {"runtime_identity": state["runtime_identity"], "call_no": call_no}
                    )
                    if materials["phase"] != "generation":
                        with lock:
                            reserved_order.append((call_no, local_num))
                            active_segs[0] += 1
                            if active_segs[0] > max_active_segs[0]:
                                max_active_segs[0] = active_segs[0]
                    try:
                        if materials["phase"] != "generation" and turn_sleep_sec > 0:
                            time.sleep(turn_sleep_sec)
                        if fail_segment_call_no == call_no and not fail_before_dispatch:
                            raise ValueError(f"semantic_segment_failed_{call_no}")
                        props = output_schema["properties"]
                        if materials["phase"] == "generation":
                            req = materials["root_request"]
                            stage_c = props["stage"].get("const") or props["stage"]["enum"][0]
                            ord_c = props["ordinal"].get("const") or props["ordinal"]["enum"][0]
                            content_obj = {"batch": ord_c} if stage_c == "batch" else deepcopy(base_cand)
                            out_obj = {
                                "schema_version": props["schema_version"]["const"],
                                "producer_schema_version": props["producer_schema_version"]["const"],
                                "input_identity": props["input_identity"]["const"],
                                "stage": stage_c,
                                "ordinal": ord_c,
                                "parent_draft_identities": list(req["parent_draft_identities"]),
                                "content_json": json.dumps(content_obj, ensure_ascii=False, separators=(",", ":")),
                            }
                        else:
                            seg_obs = materials["obligations"]
                            src_idx = {row["id"]: i for i, row in enumerate(materials["qualified_sources"])}
                            checks = [
                                {
                                    "id": i,
                                    "verdict": "approved",
                                    "rationale": f"Verified {ob['id']} in parallel Stage-5.",
                                    "source_block_ids": [
                                        next((src_idx[sid] for sid in ob["source_block_ids"] if sid in src_idx), 0)
                                    ],
                                }
                                for i, ob in enumerate(seg_obs)
                            ]
                            out_obj = {
                                "schema_version": props["schema_version"]["const"],
                                "input_identity": props["input_identity"]["const"],
                                "runtime_identity": props["runtime_identity"]["const"],
                                "proposal_sha256": props["proposal_sha256"]["const"],
                                "verdict": "approved",
                                "findings": [],
                                "checks": checks,
                            }
                        out_path = call_dir / output_name
                        out_path.write_bytes(encoded(out_obj))
                        output_schema_path.write_bytes(encoded(output_schema))
                        return out_path, {
                            "execution_binding": {
                                "workspace": call_dir.relative_to(case_root).as_posix(),
                                "output_path": out_path.relative_to(case_root).as_posix(),
                                "request_payload": ws_text,
                            }
                        }
                    finally:
                        if materials["phase"] != "generation":
                            with lock:
                                active_segs[0] -= 1

                return invoke

            with patch.object(planning, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)), patch.object(
                seg_input, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ), patch.object(
                runtime, "_frozen_input_owned", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ), patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": workers_env}), patch.object(
                seg_runtime, "_plan_review_segments", side_effect=_three_slice_plan
            ), patch.object(
                seg_runtime, "_segmented_append_machine", return_value=[]
            ), patch.object(
                runtime, "admission_machine", return_value=[]
            ), patch.object(
                runtime, "verify_call", side_effect=lambda b: common.load_json(case_root / b["output_path"])
            ), patch.object(
                runtime, "aggregate_execution", side_effect=lambda _s, _p, _pr, total_inv: {"total_invocations": total_inv}
            ):
                t0 = time.perf_counter()
                pause_kwargs = (
                    {"should_pause": lambda: res_seq[0] >= pause_after_reservations}
                    if pause_after_reservations is not None
                    else {}
                )
                cap_ctx = (
                    seg_runtime.stage5_worker_cap(nested_cap) if nested_cap is not None else contextlib.nullcontext()
                )
                with cap_ctx:
                    res = seg_runtime.generate_segmented_append(
                        case_root,
                        state,
                        ws,
                        invoke_factory=_invoke_factory,
                        before_call=_before_call,
                        checkpoint=lambda _l: None,
                        **pause_kwargs,
                    )
                elapsed = time.perf_counter() - t0

            review_path = ws / "admission-review.json"
            review_doc = common.load_json(review_path) if review_path.is_file() else None
            raw_review_bytes = review_path.read_bytes() if review_path.is_file() else None
            aggregated_review_bytes = (
                encoded(review_doc["records"][-1]["proof"]["review"])
                if isinstance(review_doc, dict) and review_doc.get("records")
                else None
            )
            return {
                "result": res,
                "elapsed": elapsed,
                "max_active_segs": max_active_segs[0],
                "reserved_order": reserved_order,
                "review_bytes": raw_review_bytes,
                "aggregated_review_bytes": aggregated_review_bytes,
            }
        finally:
            tmp_handle.cleanup()

    def test_09_parallel_stage5_segmented_review_overlap_order_and_byte_identical_aggregation(self) -> None:
        seq = self._run_stage5_segmented_review_trial("1", turn_sleep_sec=0.65)
        par = self._run_stage5_segmented_review_trial("3", turn_sleep_sec=0.65)

        self.assertEqual(seq["result"]["status"], "admitted", seq["result"])
        self.assertEqual(par["result"]["status"], "admitted", par["result"])
        self.assertEqual(seq["max_active_segs"], 1)
        self.assertEqual(par["max_active_segs"], 3)
        self.assertLess(
            par["elapsed"],
            seq["elapsed"] * 0.75,
            f"Expected Stage-5 parallel speedup: par={par['elapsed']:.3f}s vs seq={seq['elapsed']:.3f}s",
        )
        # Reservation order across the 3 semantic segments must match seg_idx 0..2 identically
        self.assertEqual(par["reserved_order"], seq["reserved_order"])
        self.assertEqual(len(par["reserved_order"]), 3)
        # Aggregated review and root-normalized admission-review.json must be byte-identical
        self.assertIsNotNone(par["aggregated_review_bytes"])
        self.assertEqual(par["aggregated_review_bytes"], seq["aggregated_review_bytes"])
        self.assertEqual(par["review_bytes"], seq["review_bytes"])

    def test_10_parallel_stage5_segmented_review_fail_closed_error_propagation(self) -> None:
        # Pending semantic starts directly at call 0, so Stage-5 segments are calls 1, 2, 3.
        # Test both post-dispatch failure on middle segment (call 2) and pre-dispatch abort on first segment (call 1).
        post_fail = self._run_stage5_segmented_review_trial(
            "3", turn_sleep_sec=0.05, fail_segment_call_no=2, fail_before_dispatch=False
        )
        self.assertEqual(post_fail["result"]["status"], "blocked", post_fail["result"])
        self.assertIn("semantic_segment_failed_2", json.dumps(post_fail["result"]["errors"]))

        pre_fail = self._run_stage5_segmented_review_trial(
            "3", turn_sleep_sec=0.05, fail_segment_call_no=1, fail_before_dispatch=True
        )
        self.assertEqual(pre_fail["result"]["status"], "blocked", pre_fail["result"])
        self.assertIn("preflight_abort_on_call_1", json.dumps(pre_fail["result"]["errors"]))

    # ------------------------------------------------------------------
    # Track 2: Concurrent Stage-6b Segmented Adoption Runner
    # ------------------------------------------------------------------

    def _prepare_oversized_stage6b_operation(self, fx_comp: Any, operation_id: str) -> tuple[Path, str, dict]:
        from _b_route_adoption_projection import project_content

        comp_root = fx_comp.root
        for rel, val in (
            (".taskmaster/tasks/tasks.json", {"master": {"tasks": []}}),
            (".taskmaster/tasks/tasks_back.json", []),
            (".taskmaster/tasks/tasks_gameplay.json", []),
        ):
            p = comp_root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(encoded(val))

        commit_helper = __import__("test_b_route_commit").CommitFixture()
        commit_helper.fx = fx_comp
        commit_helper.root = comp_root
        big_req = commit_helper.relocate_proofs(deepcopy(fx_comp.request))
        big_req["operation_id"] = operation_id

        fixture_one, base_cand_content = fx_comp.cases["one"]
        cand_content = deepcopy(base_cand_content)
        handoff_rel = f"logs/proof/handoff-{operation_id}.json"
        req_id = cand_content["requirements"][0]["requirement_id"]
        base_flow = deepcopy(cand_content["definitions"]["flows"][0])
        for idx in range(2, 10):
            nf = deepcopy(base_flow)
            fid = f"FLOW-PERF-{idx:02d}"
            nf["id"] = fid
            nf["proposed_owner_key"] = f"owner-perf-{idx:02d}"
            nf["entry_condition"] = " ".join(
                f"Flow-{idx:02d}-entry-clause-{k:03d}-invariant-{idx * 1000 + k}" for k in range(165)
            )
            nf["observable_result"] = " ".join(
                f"Flow-{idx:02d}-outcome-clause-{k:03d}-assertion-{idx * 2000 + k}" for k in range(165)
            )
            for node in nf["graph"]["nodes"]:
                node["owner"]["definition_id"] = fid
                node["owner"]["proposed_owner_key"] = nf["proposed_owner_key"]
            for edge in nf["graph"]["edges"]:
                edge["from"]["flow_id"] = fid
                edge["to"]["flow_id"] = fid
                edge["owner"]["definition_id"] = fid
                edge["owner"]["proposed_owner_key"] = nf["proposed_owner_key"]
            for bnd in nf["graph"]["boundaries"]:
                bnd["node"]["flow_id"] = fid
            for lp in nf["graph"]["loops"]:
                for anc in lp["anchors"]:
                    anc["flow_id"] = fid
            nf["ui"]["owner"]["definition_id"] = fid
            nf["ui"]["owner"]["proposed_owner_key"] = nf["proposed_owner_key"]
            nf["human_verification"]["owner"]["definition_id"] = fid
            nf["human_verification"]["owner"]["proposed_owner_key"] = nf["proposed_owner_key"]
            cand_content["definitions"]["flows"].append(nf)
            cand_content["requirement_route_memberships"].append(
                {
                    "requirement_id": req_id,
                    "flow_id": fid,
                    "observable_role": f"Observe governed outcome {idx:02d}",
                }
            )
            big_req["material"]["identity_alignment"]["flows"].append(
                {
                    "candidate_id": fid,
                    "mode": "allocate",
                    "rationale": f"Allocate governed flow {fid}",
                }
            )

        flow_map = {f["id"]: f"FLOW-TPL-{i}" for i, f in enumerate(cand_content["definitions"]["flows"], 1)}
        placeholder = {
            "plan_id": "PLAN-TEMPLATE",
            "plan_revision": 123,
            "requirements": {req_id: "RQ-TEMPLATE"},
            "flows": flow_map,
        }
        new_handoff_bytes = encoded({"schema_version": "synthetic.handoff.v1", "proposal": {"content": cand_content}})
        (comp_root / handoff_rel).parent.mkdir(parents=True, exist_ok=True)
        (comp_root / handoff_rel).write_bytes(new_handoff_bytes)
        fixture_one.artifacts[handoff_rel] = new_handoff_bytes
        big_req["material"]["handoff_ref"] = {
            "path": handoff_rel,
            "schema_version": "synthetic.handoff.v1",
            "raw_digest": codec.raw_digest(new_handoff_bytes),
        }

        projected_big = project_content(cand_content, placeholder)
        inv_flow_map = {v: k for k, v in flow_map.items()}

        def _tpl_big(val, key=None):
            if isinstance(val, dict):
                return {k: _tpl_big(v, k) for k, v in val.items()}
            if isinstance(val, list):
                return [_tpl_big(v, key) for v in val]
            if val == "PLAN-TEMPLATE":
                return {"$allocation": "plan_id"}
            if key in ("revision", "owner_revision") and val == 123:
                return {"$allocation": "plan_revision"}
            if val == "RQ-TEMPLATE":
                return {"$allocation": "requirement:" + req_id}
            if isinstance(val, str) and val in inv_flow_map:
                return {"$allocation": "flow:" + inv_flow_map[val]}
            return val

        raw_plan_base = deepcopy(fixture_one.models[next(iter(fixture_one.models))])
        adm_rel = big_req["review_ref"]["path"]
        target_big_plan = {
            **raw_plan_base,
            **projected_big,
            "plan_id": "PLAN-TEMPLATE",
            "revision": 123,
            "adoption_proof_refs": [
                {
                    "owner": "planning_proof",
                    "ref": adm_rel,
                    "files": [{"path": adm_rel, "raw_digest": big_req["review_ref"]["raw_digest"]}],
                }
            ],
            "native_candidate_ref": {
                "owner": "planning_proof",
                "ref": handoff_rel + "#/proposal/content",
                "files": [{"path": handoff_rel, "raw_digest": codec.raw_digest(new_handoff_bytes)}],
            },
        }
        big_req["material"]["target_templates"] = [
            {
                "path_template": "docs/planning/b-route/plans/{plan_id}/{plan_revision}.json",
                "schema_version": adoption.PLAN,
                "before_raw_digest": None,
                "after_payload": _tpl_big(target_big_plan),
                "verification_mode": "immutable_bytes",
            },
            {
                "path_template": POLICY,
                "schema_version": fixture_one.policy["schema_version"],
                "before_raw_digest": None,
                "after_payload": deepcopy(fixture_one.policy),
                "verification_mode": "immutable_bytes",
            },
            {
                "path_template": ORIGINS,
                "schema_version": "newrouge.b-route-origins.v1",
                "before_raw_digest": None,
                "after_payload": {
                    "schema_version": "newrouge.b-route-origins.v1",
                    "origins_id": "task-origins",
                    "revision": 1,
                    "tasks": [],
                    "frozen_legacy_refs": [],
                },
                "verification_mode": "immutable_bytes",
            },
        ]
        req_rel = fx_comp.request_ref(big_req)
        with patch.object(adoption, "capture_completed", fx_comp.synthetic_capture):
            prep = adoption.prepare_review(comp_root, operation_id=operation_id, request_ref=req_rel)
        return comp_root, req_rel, prep

    def _stage6b_env(self, sleep_sec: float = 0.25) -> dict[str, str]:
        return {
            "PATH": os.pathsep.join([str(self.bin_dir), os.environ.get("PATH", "")]),
            "PYTHONPATH": os.pathsep.join(
                [str(self.boot_dir), str(NEWROUGE_PYTHON), str(NEWROUGE_TESTS), str(NEWROUGE_ROOT)]
            ),
            "PYTHONDONTWRITEBYTECODE": "1",
            "CODEX_HOME": str(self.codex_home),
            "NEWROGUE_CODEX_REASONING_EFFORT": "high",
            "FAKE_CODEX_STATE_DIR": str(self.state_dir),
            "FAKE_NEWROUGE_PYTHON": str(NEWROUGE_PYTHON),
            "FAKE_TURN_SLEEP_SEC": str(sleep_sec),
        }

    def test_11_parallel_stage6b_segmented_adoption_runner_overlap_and_semantic_verification(self) -> None:
        # Guardrail check: _b_route_adoption_review.py must remain 100% free of subprocess
        review_ast = ast.parse((NEWROUGE_PYTHON / "_b_route_adoption_review.py").read_text(encoding="utf-8"))
        for node in ast.walk(review_ast):
            if isinstance(node, ast.Import):
                self.assertNotIn("subprocess", [a.name for a in node.names])
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, "subprocess")

        fx_seq = __import__("test_b_route_adoption").AdoptionCompositionTests(
            "test_prepare_replay_reserve_freezes_allocations_and_writes_no_formal_target"
        )
        fx_par = __import__("test_b_route_adoption").AdoptionCompositionTests(
            "test_prepare_replay_reserve_freezes_allocations_and_writes_no_formal_target"
        )
        fx_seq.setUp()
        fx_par.setUp()
        try:
            seq_root, _req_seq_rel, prep_seq = self._prepare_oversized_stage6b_operation(fx_seq, "OP-perf-s6b-seq")
            par_root, _req_par_rel, prep_par = self._prepare_oversized_stage6b_operation(fx_par, "OP-perf-s6b-par")
            self.assertTrue(prep_seq.get("segmented_review"))
            self.assertGreaterEqual(prep_seq["segment_count"], 3)
            self.assertEqual(prep_seq["segment_count"], prep_par["segment_count"])

            with patch.dict(os.environ, self._stage6b_env(sleep_sec=0.32)):
                t0 = time.perf_counter()
                res_seq = seg_runner.run_prepared_adoption_segments(
                    seq_root, "OP-perf-s6b-seq", runner="codex", max_workers=1, timeout_sec=120
                )
                seq_elapsed = time.perf_counter() - t0

                buf = io.StringIO()
                t1 = time.perf_counter()
                with contextlib.redirect_stdout(buf):
                    rc_par = adoption_cli.main(
                        [
                            "--root",
                            str(par_root),
                            "--stage",
                            "review-execute",
                            "--operation-id",
                            "OP-perf-s6b-par",
                            "--runner",
                            "codex",
                            "--max-workers",
                            "3",
                        ]
                    )
                par_elapsed = time.perf_counter() - t1
                res_par = codec.strict_json_loads(buf.getvalue().encode("utf-8"))

                self.assertEqual(rc_par, 0, res_par)
                self.assertEqual(res_seq["status"], "review_executed")
                self.assertEqual(res_par["status"], "review_executed")
                self.assertEqual(res_par["executed_segments"], res_seq["executed_segments"])
                self.assertEqual(len(res_par["executed_segments"]), prep_par["segment_count"])
                self.assertLess(
                    par_elapsed,
                    seq_elapsed * 0.78,
                    f"Expected Stage-6b parallel speedup: par={par_elapsed:.3f}s vs seq={seq_elapsed:.3f}s",
                )

                # Both sequential and parallel runs must pass _verify_segmented_adoption_semantic and review-complete
                subj_seq = adoption_review.read_subject(seq_root, "OP-perf-s6b-seq")
                subj_par = adoption_review.read_subject(par_root, "OP-perf-s6b-par")
                ver_seq = adoption_review._verify_segmented_adoption_semantic(seq_root, subj_seq)
                ver_par = adoption_review._verify_segmented_adoption_semantic(par_root, subj_par)
                self.assertEqual(ver_seq["segment_count"], ver_par["segment_count"])
                self.assertEqual(ver_seq["delivery"], ver_par["delivery"])

                with patch.object(adoption, "capture_completed", fx_seq.synthetic_capture):
                    done_seq = adoption.complete_review(seq_root, operation_id="OP-perf-s6b-seq")
                with patch.object(adoption, "capture_completed", fx_par.synthetic_capture):
                    done_par = adoption.complete_review(par_root, operation_id="OP-perf-s6b-par")
                self.assertEqual(done_seq["status"], "reviewed")
                self.assertEqual(done_par["status"], "reviewed")
        finally:
            shutil.rmtree(fx_seq.root, ignore_errors=True)
            shutil.rmtree(fx_par.root, ignore_errors=True)

    def test_12_parallel_stage6b_segmented_runner_resume_and_tamper_fail_closed(self) -> None:
        fx_comp = __import__("test_b_route_adoption").AdoptionCompositionTests(
            "test_prepare_replay_reserve_freezes_allocations_and_writes_no_formal_target"
        )
        fx_comp.setUp()
        try:
            comp_root, _req_rel, prep = self._prepare_oversized_stage6b_operation(fx_comp, "OP-perf-s6b-res")
            seg_ids = [s["segment_id"] for s in prep["segments"]]
            self.assertGreaterEqual(len(seg_ids), 3)

            with patch.dict(os.environ, self._stage6b_env(sleep_sec=0.0)):
                first = seg_runner.run_prepared_adoption_segments(
                    comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, timeout_sec=120
                )
                self.assertEqual(first["executed_segments"], seg_ids)
                self.assertEqual(first["reused_segments"], [])

                # Re-running without resume=True must fail closed with CONFLICT
                with self.assertRaises(codec.CodecError) as conflict_ctx:
                    seg_runner.run_prepared_adoption_segments(
                        comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=False
                    )
                self.assertEqual(conflict_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)

                # Delete only the middle segment's capture and resume -> reuses others, executes only missing segment
                mid_sid = seg_ids[1]
                home = adoption_review.location("OP-perf-s6b-res")
                (comp_root / f"{home}/s/{mid_sid}/exec.json").unlink()
                (comp_root / f"{home}/s/{mid_sid}/w/o.json").unlink()

                resumed = seg_runner.run_prepared_adoption_segments(
                    comp_root, "OP-perf-s6b-res", runner="codex", max_workers=2, resume=True
                )
                self.assertEqual(resumed["executed_segments"], [mid_sid])
                self.assertEqual(resumed["reused_segments"], [sid for sid in seg_ids if sid != mid_sid])

                # ADR-0039: tampered/corrupt/partial evidence under resume=True fails closed with the
                # original CodecError (never rewritten to INVALID_ARGUMENT) and is never deleted.
                last_sid = seg_ids[-1]
                seg_home = f"{home}/s/{last_sid}"
                tamper_cases = (
                    (f"{seg_home}/exec.json", codec.ReasonCode.CONFLICT),
                    (f"{seg_home}/w/o.json", codec.ReasonCode.CONFLICT),
                    (f"{seg_home}/w/p.txt", codec.ReasonCode.INPUT_STALE),
                    (f"{seg_home}/w/s.json", codec.ReasonCode.INPUT_STALE),
                    (f"{seg_home}/req.txt", codec.ReasonCode.INPUT_STALE),
                )
                for rel, expected_code in tamper_cases:
                    with self.subTest(tampered=rel):
                        target = comp_root / rel
                        original = target.read_bytes()
                        tampered = original[:-3] if len(original) > 8 else original + b"#"
                        target.write_bytes(tampered)
                        try:
                            with self.assertRaises(codec.CodecError) as t_ctx:
                                seg_runner.run_prepared_adoption_segments(
                                    comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True
                                )
                            self.assertEqual(t_ctx.exception.diagnostic.reason_code, expected_code)
                            self.assertEqual(target.read_bytes(), tampered)
                            buf = io.StringIO()
                            with contextlib.redirect_stdout(buf):
                                rc_t = adoption_cli.main(
                                    [
                                        "--root",
                                        str(comp_root),
                                        "--stage",
                                        "review-execute",
                                        "--operation-id",
                                        "OP-perf-s6b-res",
                                        "--runner",
                                        "codex",
                                        "--max-workers",
                                        "3",
                                        "--resume-segments",
                                    ]
                                )
                            self.assertEqual(rc_t, 2)
                            cli_out = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
                            self.assertEqual(cli_out["diagnostics"][0]["reason_code"], expected_code.value)
                            self.assertNotEqual(cli_out["diagnostics"][0]["reason_code"], "invalid_argument")
                            self.assertEqual(target.read_bytes(), tampered)
                        finally:
                            target.write_bytes(original)

                # Partial orphan capture (o.json without exec.json) is preserved, never deleted.
                orphan_exec = comp_root / f"{seg_home}/exec.json"
                orphan_out = comp_root / f"{seg_home}/w/o.json"
                saved_exec = orphan_exec.read_bytes()
                saved_out = orphan_out.read_bytes()
                orphan_exec.unlink()
                try:
                    with self.assertRaises(codec.CodecError) as orphan_ctx:
                        seg_runner.run_prepared_adoption_segments(
                            comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True
                        )
                    self.assertEqual(orphan_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                    self.assertEqual(orphan_out.read_bytes(), saved_out)
                    self.assertFalse(orphan_exec.exists())
                finally:
                    orphan_exec.write_bytes(saved_exec)

                # Fully restored evidence is reusable again without any new dispatch.
                again = seg_runner.run_prepared_adoption_segments(
                    comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True
                )
                self.assertEqual(again["executed_segments"], [])
                self.assertEqual(again["reused_segments"], seg_ids)

                # P0-5: held coordinator lock or business scope lease -> CONFLICT, no dispatch.
                from _mvg_capability_checkpoint import coordinator_lock
                import _b_route_operation_scope as op_scope

                with coordinator_lock(comp_root / home):
                    with self.assertRaises(codec.CodecError) as lock_ctx:
                        seg_runner.run_prepared_adoption_segments(
                            comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True
                        )
                    self.assertEqual(lock_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                subject = adoption_review.read_subject(comp_root, "OP-perf-s6b-res")
                with patch.object(
                    op_scope.leases,
                    "operation_leases",
                    side_effect=ValueError("capability_coordinator_busy"),
                ):
                    with self.assertRaises(codec.CodecError) as lease_ctx:
                        seg_runner.run_prepared_adoption_segments(
                            comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True
                        )
                    self.assertEqual(lease_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                self.assertTrue(subject["preview"]["scope_ids"])
                with patch.object(seg_runner, "coordinator_lock", side_effect=PermissionError("locked")):
                    with self.assertRaises(codec.CodecError) as perm_ctx:
                        seg_runner.run_prepared_adoption_segments(
                            comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True
                        )
                    self.assertEqual(perm_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)

                # Tamper segmented-plan.json -> immediate fail-closed DIGEST_MISMATCH
                plan_path = comp_root / prep["plan_ref"]
                orig_plan = plan_path.read_bytes()
                tampered_plan = _same_size_single_byte_tamper(orig_plan, b'"001"', b'"999"')
                plan_path.write_bytes(tampered_plan)
                with self.assertRaises(codec.CodecError) as tamper_ctx:
                    seg_runner.run_prepared_adoption_segments(
                        comp_root, "OP-perf-s6b-res", runner="codex", max_workers=2, resume=True
                    )
                self.assertEqual(tamper_ctx.exception.diagnostic.reason_code, codec.ReasonCode.DIGEST_MISMATCH)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc_plan = adoption_cli.main(
                        ["--root", str(comp_root), "--stage", "review-execute", "--operation-id",
                         "OP-perf-s6b-res", "--runner", "codex", "--resume-segments"]
                    )
                self.assertEqual(rc_plan, 2)
                plan_out = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
                self.assertEqual(plan_out["diagnostics"][0]["reason_code"], "digest_mismatch")
                self.assertEqual(plan_path.read_bytes(), tampered_plan)
        finally:
            shutil.rmtree(fx_comp.root, ignore_errors=True)

    # ------------------------------------------------------------------
    # Track 2 review fix-through focused regressions
    # ------------------------------------------------------------------

    def test_13_receipt_serialization_cache_binds_exact_receipt_and_absent_candidate_invalidation(self) -> None:
        # P0-3: different or tampered receipts for the same operation/frozen pair never share bytes.
        receipt_a = {"operation_id": "OP-perf-r", "revision": 1, "catalog_before": "sha256:" + "a" * 64}
        receipt_b = deepcopy(receipt_a)
        receipt_b["catalog_before"] = "sha256:" + "b" * 64
        raw_a = commit._serialized_receipt_cached("OP-perf-r", "sha256:" + "f" * 64, receipt_a)
        raw_b = commit._serialized_receipt_cached("OP-perf-r", "sha256:" + "f" * 64, receipt_b)
        self.assertNotEqual(raw_a, raw_b)
        self.assertEqual(raw_a, commit.projection.serialized(receipt_a))
        self.assertEqual(raw_b, commit.projection.serialized(receipt_b))
        receipt_a["revision"] = 2  # caller-side tamper after caching
        raw_tampered = commit._serialized_receipt_cached("OP-perf-r", "sha256:" + "f" * 64, receipt_a)
        self.assertEqual(raw_tampered, commit.projection.serialized(receipt_a))
        self.assertNotEqual(raw_tampered, raw_a)

        # P0-2: a previously absent primary operation candidate that appears invalidates the bundle.
        with tempfile.TemporaryDirectory(prefix="nr-perf-t13-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = self._build_clean_committed_clone(clone_root)
            fast_cache._PUB_BUNDLE_CACHE.clear()
            baseline = records.published_bundle(clone_root, task_join=tj)
            key, entry = next(iter(fast_cache._PUB_BUNDLE_CACHE.items()))
            absent_rel = "logs/ci/b-route-operations/operations/perf-probe/operation.json"
            injected = (entry[0], entry[1], (absent_rel,), entry[3])
            fast_cache._PUB_BUNDLE_CACHE[key] = injected
            self.assertEqual(records.published_bundle(clone_root, task_join=tj), baseline)
            self.assertIs(fast_cache._PUB_BUNDLE_CACHE.get(key), injected)
            created = clone_root / absent_rel
            created.parent.mkdir(parents=True, exist_ok=True)
            created.write_bytes(b"{}\n")
            try:
                self.assertEqual(records.published_bundle(clone_root, task_join=tj), baseline)
                self.assertIsNot(fast_cache._PUB_BUNDLE_CACHE.get(key), injected)
            finally:
                shutil.rmtree(clone_root / "logs/ci/b-route-operations/operations/perf-probe", ignore_errors=True)

    def test_14_concurrent_slice_limit_zero_overshoot_and_nested_worker_cap(self) -> None:
        # P0-6: max_new_dispatches=1 with max_workers=3 never reserves more than one dispatch.
        trial = self._run_3b_candidate_selection_trial(max_workers=3, turn_sleep_sec=0.05, max_new_dispatches=1)
        self.assertIsNone(trial["error"], repr(trial["error"]))
        self.assertEqual(trial["result"]["status"], "paused", trial["result"])
        calls = trial["state"]["capability_selection"].get("calls", [])
        self.assertLessEqual(len(calls), 1)
        self.assertLessEqual(trial["result"]["new_dispatches"], 1)
        self.assertLessEqual(trial["max_concurrent"], 1)

        # Stage-5: ordered per-segment reservation re-checks the slice predicate atomically.
        paused = self._run_stage5_segmented_review_trial("3", turn_sleep_sec=0.05, pause_after_reservations=1)
        self.assertEqual(paused["result"]["status"], "paused", paused["result"])
        self.assertEqual(len(paused["reserved_order"]), 1)

        # Nested Stage-5 inside a concurrent candidate is capped to a single worker.
        capped = self._run_stage5_segmented_review_trial("3", turn_sleep_sec=0.25, nested_cap=1)
        self.assertEqual(capped["result"]["status"], "admitted", capped["result"])
        self.assertEqual(capped["max_active_segs"], 1)

        # Concurrent candidate children receive NEWROGUE_3B_MAX_WORKERS="1" without global mutation.
        captured: dict[str, Any] = {}

        def _capture_popen(*_a, **kw):
            captured.update(kw.get("env") or {})
            raise RuntimeError("captured_child_env")

        with tempfile.TemporaryDirectory(prefix="nr-perf-env-") as tmp, patch.dict(
            os.environ, {"NEWROGUE_3B_MAX_WORKERS": "8"}
        ), patch.object(worker.subprocess, "Popen", side_effect=_capture_popen):
            with self.assertRaisesRegex(RuntimeError, "captured_child_env"):
                worker.run_candidate(
                    Path(tmp) / "job",
                    {"workspace": tmp},
                    reserve=None,
                    cost_budget=None,
                    outcome=None,
                    child_env={"NEWROGUE_3B_MAX_WORKERS": "1"},
                )
            self.assertEqual(os.environ["NEWROGUE_3B_MAX_WORKERS"], "8")
        self.assertEqual(captured["NEWROGUE_3B_MAX_WORKERS"], "1")
        selection_src = (NEWROUGE_PYTHON / "_mvg_capability_selection.py").read_text(encoding="utf-8")
        self.assertIn('child_env={"NEWROGUE_3B_MAX_WORKERS": "1"}', selection_src)
        runtime_tree = ast.parse((NEWROUGE_PYTHON / "_b_route_planning_runtime.py").read_text(encoding="utf-8"))
        for node in ast.walk(runtime_tree):
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                self.assertNotIn("NEWROGUE_3B_MAX_WORKERS", ast.unparse(node))

    def test_15_parallel_terminal_failure_beats_pause_and_stage5_budget_priority(self) -> None:
        # P0-7: candidate-1 terminal failure + candidate-2 pause -> terminal blocked, never paused.
        trial = self._run_3b_candidate_selection_trial(
            max_workers=3, turn_sleep_sec=0.05, fail_candidate="candidate-1", pause_candidate="candidate-2"
        )
        self.assertIsInstance(trial["error"], ValueError)
        self.assertIn("selection_blocked_insufficient_admitted_candidates", str(trial["error"]))
        self.assertEqual(trial["state"]["selection_status"], "blocked")
        self.assertIs(trial["state"]["capability_selection"].get("terminal"), True)

        # Stage-5: sibling RunBudgetExhausted wins over a generic ValueError from an earlier segment.
        from _mvg_capability_append import RunBudgetExhausted

        with self.assertRaises(RunBudgetExhausted):
            self._run_stage5_segmented_review_trial(
                "3", turn_sleep_sec=0.15, fail_segment_call_no=1, budget_fail_call_no=2
            )

        # Worker runner_invoke never falls back to a sibling's shared mailbox reservation.
        src = (NEWROUGE_PYTHON / "_mvg_capability_worker.py").read_text(encoding="utf-8")
        self.assertNotIn('getattr(local_state, "reservation", mailbox.reservation)', src)

    def test_16_multithread_cache_and_journal_public_deepcopy_isolation(self) -> None:
        # P0-8: concurrent cached readers/writers never observe caller mutation.
        import concurrent.futures
        import _planning_apply_journal as journal

        doc_bytes = b'{"alpha": [1, 2, 3], "nested": {"ok": true}}\n'
        m_raw = encoded({"master": {"tasks": [{"id": 1, "title": "T1", "status": "done", "dependencies": []}]}})
        b_raw = encoded([{"id": "GM-0001", "taskmaster_id": 1, "title": "T1", "status": "done"}])
        g_raw = encoded([])
        fast_cache._JSON_DOC_CACHE.clear()

        def _stress(i: int) -> bool:
            for _ in range(40):
                doc = fast_cache.cached_json_document(doc_bytes, readonly=False)
                if doc["alpha"] != [1, 2, 3]:
                    return False
                doc["alpha"].append(i)
                docs, tasks, _v, _j = fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=False)
                if tasks[1]["title"] != "T1":
                    return False
                tasks[1]["title"] = f"MUTATED-{i}"
                docs["master"]["master"]["tasks"].clear()
            return True

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertTrue(all(pool.map(_stress, range(8))))
        self.assertEqual(fast_cache.cached_json_document(doc_bytes, readonly=True)["alpha"], [1, 2, 3])

        with tempfile.TemporaryDirectory(prefix="nr-perf-t16-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            self._build_clean_committed_clone(clone_root)

            def _graph(_i: int) -> dict:
                g = journal.operation_state_graph(clone_root)
                g["operations"].append({"operation_id": "POISON"})
                g["terminals"].add("POISON")
                return g

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(_graph, range(8)))
            fresh = journal.operation_state_graph(clone_root)
            self.assertNotIn("POISON", fresh["terminals"])
            self.assertFalse(any(row.get("operation_id") == "POISON" for row in fresh["operations"]))
            inventory = journal.operation_inventory(clone_root)
            inventory.append({"operation_id": "POISON"})
            self.assertFalse(
                any(row.get("operation_id") == "POISON" for row in journal.operation_inventory(clone_root))
            )

    def test_17_invalid_max_workers_rejected_in_legacy_and_non_generate_entrypoints(self) -> None:
        # P0-10: --max-workers 999/0/-1 rejected consistently.
        import plan_capabilities

        with tempfile.TemporaryDirectory(prefix="nr-perf-t17-") as tmp:
            for bad in ("999", "0", "-1"):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = plan_capabilities.main(
                        ["--repo-root", tmp, "generate", "--run-id", "r1", "--max-workers", bad]
                    )
                self.assertEqual(rc, 2)
                self.assertIn("invalid_max_workers", buf.getvalue())
        bad_legacy = type(
            "Args",
            (),
            {"command": "generate", "input_stage": "legacy", "max_new_dispatches": None,
             "pause_after_sec": None, "max_workers": 999},
        )()
        with self.assertRaisesRegex(ValueError, "invalid_max_workers"):
            runtime.cli_stage(bad_legacy, planner="mvg")
        parser = dev_cli.build_parser()
        for argv, pattern in (
            (["plan-mvg", "--stage", "review", "--run-id", "r1", "--max-workers", "2"], "limited to the generate stage"),
            (["plan-mvg", "--stage", "generate", "--run-id", "r1", "--max-workers", "999"], "invalid_max_workers"),
            (["plan-capabilities", "--stage", "review", "--run-id", "r1", "--max-workers", "2"], "limited to the generate stage"),
            (["plan-capabilities", "--stage", "generate", "--run-id", "r1", "--max-workers", "0"], "invalid_max_workers"),
        ):
            with self.subTest(argv=argv):
                parsed = parser.parse_args(argv)
                builder = builders.build_plan_mvg_cmd if argv[0] == "plan-mvg" else builders.build_plan_capabilities_cmd
                with self.assertRaisesRegex(ValueError, pattern):
                    builder(parsed)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = adoption_cli.main(["--stage", "review-execute", "--operation-id", "OP-1", "--max-workers", "999"])
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
