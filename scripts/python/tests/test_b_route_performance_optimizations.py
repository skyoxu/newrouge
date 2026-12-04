"""Track 1 deterministic fast-cache and thread-safety tests for B-route optimizations."""
from __future__ import annotations

import concurrent.futures
from copy import deepcopy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from _perf_opt_test_support import (
    CONTRACT_PROBE_SOURCES,
    NEWROUGE_ROOT,
    _same_size_single_byte_tamper,
    build_clean_committed_clone,
    build_contract_committed_clone,
)
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_consumer_alignment as alignment
import _b_route_fast_cache as fast_cache
import _b_route_records as records
import _b_route_schema_resources as schema_res
import _planning_apply_journal as journal
from test_b_route_records import encoded


def _wire_superseded_master_receipt(clone_root: Path) -> tuple[Path, Path]:
    """Add a second current receipt superseding tasks.json so fallback op-payload runs."""
    base, master_rel = "docs/planning/b-route", ".taskmaster/tasks/tasks.json"
    master_raw = (clone_root / master_rel).read_bytes()
    live_master = codec.strict_json_loads(master_raw)
    live_proj = records.task_document_digest(master_rel, master_raw)
    old_master = deepcopy(live_master)
    old_master["master"]["tasks"].append({"id": 999, "title": "Superseded Probe", "status": "pending", "dependencies": []})
    old_bytes = alignment._encoded_json(old_master)
    old_proj = records.task_document_digest(master_rel, old_bytes)
    assert old_proj != live_proj

    op1_id, op2_id = "op-probe-alignment-001", "op-probe-alignment-002"
    r1_rel, r2_rel = f"{base}/commits/{op1_id}.json", f"{base}/commits/{op2_id}.json"
    r1_doc = codec.strict_json_loads((clone_root / r1_rel).read_bytes())
    r1_doc["targets"].append({"path": master_rel, "before_digest": None, "after_digest": codec.raw_digest(old_bytes),
                              "projection_digest": old_proj, "verification_mode": "task_definition_projection", "codec_version": codec.PROJECTION_CODEC})
    r1_doc["result"]["target_paths"] = list(dict.fromkeys(t["path"] for t in r1_doc["targets"]))
    r1_raw = alignment._put_file(clone_root, r1_rel, alignment._encoded_json(r1_doc))
    r2_doc = {
        "schema_version": "newrouge.b-route-commit.v1", "operation_id": op2_id, "revision": 1,
        "operation_digest": codec.canonical_digest({"op": op2_id}), "scopes": ["scope-probe-2"], "authority": deepcopy(r1_doc["authority"]),
        "targets": [{"path": master_rel, "before_digest": None, "after_digest": codec.raw_digest(master_raw),
                     "projection_digest": live_proj, "verification_mode": "task_definition_projection", "codec_version": codec.PROJECTION_CODEC}],
        "plan_refs": [], "binding_refs": [], "resolved_definitions": [], "result": {"target_paths": [master_rel], "scope_ids": ["scope-probe-2"]},
    }
    r2_raw = alignment._put_file(clone_root, r2_rel, alignment._encoded_json(r2_doc))

    cat_rel = f"{base}/catalog.v1.json"
    cat_doc = codec.strict_json_loads((clone_root / cat_rel).read_bytes())
    cat_doc["scope_heads"][0]["receipt_ref"]["digest"] = codec.raw_digest(r1_raw)
    cat_doc["scope_heads"].append({"scope_id": "scope-probe-2", "plan_refs": [], "binding_refs": [],
                                   "receipt_ref": alignment._typed_ref(r2_rel, "newrouge.b-route-commit.v1", op2_id, 1, r2_raw)})
    alignment._put_file(clone_root, cat_rel, alignment._encoded_json(cat_doc))
    fallback_rel = f"{base}/operations/{op1_id}.json"
    alignment._put_file(clone_root, fallback_rel, alignment._encoded_json({
        "frozen": {"targets": [{"path": master_rel, "verification_mode": "task_definition_projection", "after_payload": old_master}]}
    }))
    return clone_root / journal._operation_ref(op1_id), clone_root / fallback_rel


class BRouteFastCacheTests(unittest.TestCase):
    """Verify Track 1 deterministic SHA-256 / stat caches and fail-closed invariants."""

    @classmethod
    def setUpClass(cls) -> None:
        fast_cache.install(commit.pass_cache_scope)

    def test_01_fast_cache_schema_and_record_validation_hit_and_1byte_tamper_rejection(self) -> None:
        fast_cache._clear_schema_caches()
        fast_cache._VALIDATE_RECORD_CACHE.clear()
        policy_rel, catalog_rel = "docs/planning/b-route/policy.v1.json", "docs/planning/b-route/catalog.v1.json"
        policy_raw, catalog_raw = (NEWROUGE_ROOT / policy_rel).read_bytes(), (NEWROUGE_ROOT / catalog_rel).read_bytes()

        with patch.object(records, "_validate_schema", wraps=records._validate_schema) as spy:
            cold_pol = records.validate_record(policy_raw, path=policy_rel)
            cold_cat = records.validate_record(catalog_raw, path=catalog_rel)
            self.assertTrue(cold_pol.ok and cold_cat.ok)
            self.assertEqual(spy.call_count, 2)
            self.assertGreaterEqual(len(fast_cache._VALIDATE_RECORD_CACHE), 2)
            self.assertGreaterEqual(len(fast_cache._VALIDATOR_INSTANCE_CACHE), 2)
            for _ in range(10):
                warm_pol = records.validate_record(policy_raw, path=policy_rel)
                warm_cat = records.validate_record(catalog_raw, path=catalog_rel)
            self.assertEqual(spy.call_count, 2)
            self.assertIs(warm_pol, cold_pol)
            self.assertIs(warm_cat, cold_cat)

        tampered = _same_size_single_byte_tamper(policy_raw, b"newrouge.b-route-policy.v1", b"newrouge.b-route-policy.v9")
        self.assertFalse(records.validate_record(tampered, path=policy_rel).ok)

    def test_02_fast_cache_published_bundle_hit_and_same_size_tamper_invalidation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-perf-t02-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = build_clean_committed_clone(clone_root)
            fast_cache._PUB_BUNDLE_CACHE.clear()

            with patch.object(records._PublishedBundle, "select", wraps=records._PublishedBundle.select, autospec=True) as spy:
                cold_bundle = records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(spy.call_count, 1)
                self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 1)
                for _ in range(10):
                    warm_bundle = records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(spy.call_count, 1)
                self.assertEqual(warm_bundle, cold_bundle)

                warm_bundle["_caller_mutated_probe"] = "POISONED"
                fresh_bundle = records.published_bundle(clone_root, task_join=tj)
                self.assertNotIn("_caller_mutated_probe", fresh_bundle)
                self.assertEqual(fresh_bundle, cold_bundle)
                self.assertEqual(spy.call_count, 1)

                plan_file = sorted((clone_root / "docs/planning/b-route/plans").rglob("*.json"))[0]
                orig = plan_file.read_bytes()
                marker = b'"statement": "' if b'"statement": "' in orig else b'"rationale": "'
                flip_at = orig.find(marker) + len(marker)
                self.assertGreaterEqual(orig.find(marker), 0)
                new_byte = b"Z" if orig[flip_at : flip_at + 1] != b"Z" else b"Y"
                plan_file.write_bytes(orig[:flip_at] + new_byte + orig[flip_at + 1 :])
                self.assertEqual(len(plan_file.read_bytes()), len(orig))

                with self.assertRaises(codec.CodecError) as ctx:
                    records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(ctx.exception.diagnostic.reason_code, codec.ReasonCode.DIGEST_MISMATCH)
                self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 0)
                self.assertEqual(spy.call_count, 2)

    def test_03_fast_cache_published_bundle_file_deletion_and_contract_listing_invalidation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-perf-t03-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = build_contract_committed_clone(clone_root)
            fast_cache._PUB_BUNDLE_CACHE.clear()

            baseline = records.published_bundle(clone_root, task_join=tj, _protection=True)
            self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 1)
            for target_file in (sorted((clone_root / "docs/planning/b-route/plans").rglob("*.json"))[0], clone_root / "docs/planning/b-route/policy.v1.json"):
                saved = target_file.read_bytes()
                target_file.unlink()
                with self.assertRaises(codec.CodecError) as ctx:
                    records.published_bundle(clone_root, task_join=tj, _protection=True)
                self.assertEqual(ctx.exception.diagnostic.reason_code, codec.ReasonCode.FILE_NOT_FOUND)
                self.assertEqual(len(fast_cache._PUB_BUNDLE_CACHE), 0)
                target_file.write_bytes(saved)
                self.assertEqual(records.published_bundle(clone_root, task_join=tj, _protection=True), baseline)

            warm_key, warm_entry = next(iter(fast_cache._PUB_BUNDLE_CACHE.items()))
            self.assertEqual(warm_entry[1], tuple(sorted(CONTRACT_PROBE_SOURCES)))
            probe_rel = "Game.Core/Contracts/PerfProbeUnindexedContract.cs"
            probe_cs = clone_root / probe_rel
            probe_cs.write_text("namespace Game.Core.Contracts { public sealed record PerfProbe; }\n", encoding="utf-8")
            self.assertEqual(records.published_bundle(clone_root, task_join=tj, _protection=True), baseline)
            new_entry = fast_cache._PUB_BUNDLE_CACHE.get(warm_key)
            self.assertIsNot(new_entry, warm_entry)
            self.assertIn(probe_rel, new_entry[1])
            probe_cs.unlink()
            self.assertEqual(records.published_bundle(clone_root, task_join=tj, _protection=True), baseline)
            restored_entry = fast_cache._PUB_BUNDLE_CACHE.get(warm_key)
            self.assertIsNot(restored_entry, new_entry)
            self.assertEqual(restored_entry[1], warm_entry[1])

    def test_04_pass_cache_scope_isolation_and_cached_document_triplet_immutability(self) -> None:
        self.assertIsNone(commit._PASS_CACHE.get())
        with commit.pass_cache_scope() as outer:
            outer["probe_key"] = "outer_val"
            with commit.pass_cache_scope() as shared:
                self.assertIs(shared, outer)
            with commit.pass_cache_scope(fresh=True) as fresh:
                self.assertIsNot(fresh, outer)
                fresh["probe_key"] = "fresh_val"
            self.assertEqual(outer["probe_key"], "outer_val")
        self.assertIsNone(commit._PASS_CACHE.get())

        doc_bytes = b'{"alpha": [1, 2, 3], "nested": {"ok": true}}\n'
        doc_mut = fast_cache.cached_json_document(doc_bytes, readonly=False)
        doc_mut["alpha"].append(99)
        self.assertEqual(fast_cache.cached_json_document(doc_bytes, readonly=False)["alpha"], [1, 2, 3])
        self.assertIs(fast_cache.cached_json_document(doc_bytes, readonly=True), fast_cache.cached_json_document(doc_bytes, readonly=True))

        m_raw = encoded({"master": {"tasks": [{"id": 1, "title": "T1", "status": "done", "dependencies": []}]}})
        b_raw = encoded([{"id": "GM-0001", "taskmaster_id": 1, "title": "T1", "status": "done"}])
        g_raw = encoded([])
        docs_rw, tasks_rw, _, _ = fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=False)
        docs_rw["master"]["master"]["tasks"][0]["title"] = tasks_rw[1]["title"] = "CORRUPTED"
        docs_clean, tasks_clean, _, _ = fast_cache.cached_triplet_join(m_raw, b_raw, g_raw, readonly=True)
        self.assertEqual(docs_clean["master"]["master"]["tasks"][0]["title"], "T1")
        self.assertEqual(tasks_clean[1]["title"], "T1")

        # P4: nested pass_cache_scope inside operation_state_graph observes post-mutation disk state.
        with tempfile.TemporaryDirectory(prefix="nr-perf-t04-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            build_clean_committed_clone(clone_root)
            cat_path = clone_root / "docs/planning/b-route/catalog.v1.json"
            orig_cat, orig_read, mutated = cat_path.read_bytes(), codec.read_reference_bytes, [False]

            def _mutate_once(root_arg, rel_arg, *a, **kw):
                data = orig_read(root_arg, rel_arg, *a, **kw)
                if not mutated[0] and str(rel_arg).endswith("catalog.v1.json"):
                    mutated[0] = True
                    cat_path.write_bytes(orig_cat + b"\n")
                return data

            with commit.pass_cache_scope(), patch.object(codec, "read_reference_bytes", side_effect=_mutate_once):
                with self.assertRaises(codec.CodecError) as stale_ctx:
                    journal.operation_state_graph(clone_root)
            self.assertEqual(stale_ctx.exception.diagnostic.reason_code, codec.ReasonCode.INPUT_STALE)

    def test_13_receipt_serialization_cache_binds_exact_receipt_and_absent_candidate_invalidation(self) -> None:
        receipt_a = {"operation_id": "OP-perf-r", "revision": 1, "catalog_before": "sha256:" + "a" * 64}
        receipt_b = {**receipt_a, "catalog_before": "sha256:" + "b" * 64}
        raw_a = commit._serialized_receipt_cached("OP-perf-r", "sha256:" + "f" * 64, receipt_a)
        raw_b = commit._serialized_receipt_cached("OP-perf-r", "sha256:" + "f" * 64, receipt_b)
        self.assertNotEqual(raw_a, raw_b)
        self.assertEqual(raw_a, commit.projection.serialized(receipt_a))
        self.assertEqual(raw_b, commit.projection.serialized(receipt_b))
        receipt_a["revision"] = 2
        raw_tampered = commit._serialized_receipt_cached("OP-perf-r", "sha256:" + "f" * 64, receipt_a)
        self.assertEqual(raw_tampered, commit.projection.serialized(receipt_a))
        self.assertNotEqual(raw_tampered, raw_a)

        with tempfile.TemporaryDirectory(prefix="nr-perf-t13-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = build_clean_committed_clone(clone_root)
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
            self.assertEqual(records.published_bundle(clone_root, task_join=tj), baseline)
            self.assertIsNot(fast_cache._PUB_BUNDLE_CACHE.get(key), injected)

    def test_16_multithread_cache_and_journal_public_deepcopy_isolation(self) -> None:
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
            build_clean_committed_clone(clone_root)
            def _graph(_i: int) -> dict:
                g = journal.operation_state_graph(clone_root)
                g["operations"].append({"operation_id": "POISON"})
                g["terminals"].add("POISON")
                return g
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(_graph, range(8)))
            fresh = journal.operation_state_graph(clone_root)
            self.assertNotIn("POISON", fresh["terminals"])
            self.assertFalse(any(r.get("operation_id") == "POISON" for r in fresh["operations"]))
            inv = journal.operation_inventory(clone_root)
            inv.append({"operation_id": "POISON"})
            self.assertFalse(any(r.get("operation_id") == "POISON" for r in journal.operation_inventory(clone_root)))

    def test_18_real_tracked_load_op_payload_fallback_invalidation(self) -> None:
        # Verification Gap #1: real tracked_load_op_payload fallback records absent primary
        # candidate without manual cache injection and invalidates on primary/fallback mutation.
        with tempfile.TemporaryDirectory(prefix="nr-perf-t18-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = build_clean_committed_clone(clone_root)
            primary_path, fallback_path = _wire_superseded_master_receipt(clone_root)
            self.assertFalse(primary_path.exists())
            self.assertTrue(fallback_path.is_file())
            fast_cache._PUB_BUNDLE_CACHE.clear()

            with patch.object(records._PublishedBundle, "select", wraps=records._PublishedBundle.select, autospec=True) as spy:
                cold = records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(spy.call_count, 1)
                _k, entry = next(iter(fast_cache._PUB_BUNDLE_CACHE.items()))
                self.assertIn(journal._operation_ref("op-probe-alignment-001"), entry[2])
                self.assertEqual(records.published_bundle(clone_root, task_join=tj), cold)
                self.assertEqual(spy.call_count, 1)

                primary_path.parent.mkdir(parents=True, exist_ok=True)
                primary_path.write_bytes(b'{"frozen":{"targets":[]}}\n')
                with self.assertRaises(codec.CodecError) as primary_ctx:
                    records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(primary_ctx.exception.diagnostic.reason_code, codec.ReasonCode.INPUT_STALE)
                self.assertEqual(spy.call_count, 2)

                primary_path.unlink()
                self.assertEqual(records.published_bundle(clone_root, task_join=tj), cold)
                self.assertEqual(spy.call_count, 3)
                fallback_path.write_bytes(b'{"frozen":{"targets":[]}}\n')
                with self.assertRaises(codec.CodecError) as fb_ctx:
                    records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(fb_ctx.exception.diagnostic.reason_code, codec.ReasonCode.INPUT_STALE)
                self.assertEqual(spy.call_count, 4)

    def test_19_warm_cache_dependency_unavailable_and_optional_flow_graph_schema_invalidation(self) -> None:
        # Verification Gap #2: warm cache without patching SCHEMA_DIRECTORY reports
        # DEPENDENCY_UNAVAILABLE if jsonschema disappears, and P1 flow-graph digest invalidates.
        policy_rel = "docs/planning/b-route/policy.v1.json"
        policy_raw = (NEWROUGE_ROOT / policy_rel).read_bytes()
        with tempfile.TemporaryDirectory(prefix="nr-perf-t19-") as tmp:
            clone_root = Path(tmp) / "repo"
            clone_root.mkdir()
            tj = build_clean_committed_clone(clone_root)
            fast_cache._clear_schema_caches()
            fast_cache._VALIDATE_RECORD_CACHE.clear()
            fast_cache._PUB_BUNDLE_CACHE.clear()

            self.assertTrue(records.validate_record(policy_raw, path=policy_rel).ok)
            self.assertTrue(records.published_bundle(clone_root, task_join=tj))
            with patch.dict(sys.modules, {"jsonschema": None}):
                dep_rec = records.validate_record(policy_raw, path=policy_rel)
                self.assertFalse(dep_rec.ok)
                self.assertEqual(dep_rec.diagnostic.reason_code, codec.ReasonCode.DEPENDENCY_UNAVAILABLE)
                with self.assertRaises(codec.CodecError) as dep_b_ctx:
                    records.published_bundle(clone_root, task_join=tj)
                self.assertEqual(dep_b_ctx.exception.diagnostic.reason_code, codec.ReasonCode.DEPENDENCY_UNAVAILABLE)

            schema_copy = Path(tmp) / "schemas"
            shutil.copytree(schema_res.DIRECTORY, schema_copy)
            fg_path = schema_copy / "flow-graph.schema.json"
            self.assertTrue(fg_path.is_file())
            with patch.object(schema_res, "DIRECTORY", schema_copy):
                dg_base = fast_cache._formal_schemas_digest()
                fg_path.write_bytes(fg_path.read_bytes() + b" ")
                dg_mut = fast_cache._formal_schemas_digest()
                fg_path.unlink()
                dg_absent = fast_cache._formal_schemas_digest()
                self.assertEqual(len({dg_base, dg_mut, dg_absent}), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
