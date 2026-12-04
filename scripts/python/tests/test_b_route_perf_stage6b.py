"""Track 2 Stage-6b segmented adoption runner concurrency, ledger, and edge-case tests."""
from __future__ import annotations

import ast
import base64
import contextlib
from copy import deepcopy
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from _perf_opt_stage6b_support import (
    Stage6bFakeProviderEnv,
    prepare_oversized_stage6b_operation,
    stage6b_adoption_fixture,
)
from _perf_opt_test_support import NEWROUGE_PYTHON, _same_size_single_byte_tamper
import _b_route_adoption as adoption
import _b_route_adoption_review as adoption_review
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_fast_cache as fast_cache
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_segmented_runner as seg_runner
import _b_route_segmented_runner_evidence as seg_ev
from _mvg_capability_checkpoint import coordinator_lock
import b_route_adoption as adoption_cli


class BRoutePerfStage6bTests(unittest.TestCase):
    """Verify Stage-6b segmented adoption runner concurrency, D1 ledger, and P6 edge cases."""

    provider_env: Stage6bFakeProviderEnv

    @classmethod
    def setUpClass(cls) -> None:
        fast_cache.install(commit.pass_cache_scope)
        cls.provider_env = Stage6bFakeProviderEnv()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.provider_env.cleanup()

    def _assert_tamper_cases(self, comp_root: Path, op_id: str, seg_home: str) -> None:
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
                        seg_runner.run_prepared_adoption_segments(comp_root, op_id, runner="codex", max_workers=3, resume=True)
                    self.assertEqual(t_ctx.exception.diagnostic.reason_code, expected_code)
                    self.assertEqual(target.read_bytes(), tampered)
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        rc_t = adoption_cli.main(
                            ["--root", str(comp_root), "--stage", "review-execute", "--operation-id", op_id,
                             "--runner", "codex", "--max-workers", "3", "--resume-segments"]
                        )
                    self.assertEqual(rc_t, 2)
                    cli_out = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
                    self.assertEqual(cli_out["diagnostics"][0]["reason_code"], expected_code.value)
                    self.assertEqual(target.read_bytes(), tampered)
                finally:
                    target.write_bytes(original)

    def test_11_parallel_stage6b_segmented_adoption_runner_overlap_and_semantic_verification(self) -> None:
        review_ast = ast.parse((NEWROUGE_PYTHON / "_b_route_adoption_review.py").read_text(encoding="utf-8"))
        for node in ast.walk(review_ast):
            if isinstance(node, ast.Import):
                self.assertNotIn("subprocess", [a.name for a in node.names])
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, "subprocess")

        with stage6b_adoption_fixture() as fx_seq, stage6b_adoption_fixture() as fx_par:
            seq_root, _rs, prep_seq = prepare_oversized_stage6b_operation(fx_seq, "OP-perf-s6b-seq")
            par_root, _rp, prep_par = prepare_oversized_stage6b_operation(fx_par, "OP-perf-s6b-par")
            self.assertTrue(prep_seq.get("segmented_review"))
            self.assertGreaterEqual(prep_seq["segment_count"], 3)
            self.assertEqual(prep_seq["segment_count"], prep_par["segment_count"])

            lock, active, max_conc = threading.Lock(), [0], [0]
            barrier = threading.Barrier(min(3, prep_par["segment_count"]))
            orig_popen = subprocess.Popen

            class _TrackedPopen(orig_popen):
                def __init__(self, *args, **kw):
                    with lock:
                        active[0] += 1
                        max_conc[0] = max(max_conc[0], active[0])
                    with contextlib.suppress(threading.BrokenBarrierError):
                        barrier.wait(timeout=5.0)
                    super().__init__(*args, **kw)

                def communicate(self, *args, **kw):
                    try:
                        return super().communicate(*args, **kw)
                    finally:
                        with lock:
                            active[0] -= 1

            with patch.dict(os.environ, self.provider_env.stage6b_env(sleep_sec=0.0)):
                res_seq = seg_runner.run_prepared_adoption_segments(
                    seq_root, "OP-perf-s6b-seq", runner="codex", max_workers=1, timeout_sec=120
                )
                buf = io.StringIO()
                with patch.object(seg_runner.subprocess, "Popen", _TrackedPopen), contextlib.redirect_stdout(buf):
                    rc_par = adoption_cli.main([
                        "--root", str(par_root), "--stage", "review-execute", "--operation-id", "OP-perf-s6b-par",
                        "--runner", "codex", "--max-workers", "3",
                    ])
                res_par = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
                self.assertEqual(rc_par, 0, res_par)
                self.assertGreaterEqual(max_conc[0], 2, f"Expected parallel Stage-6b overlap, got {max_conc[0]}")
                self.assertEqual(res_seq["status"], "review_executed")
                self.assertEqual(res_par["status"], "review_executed")
                self.assertEqual(res_par["executed_segments"], res_seq["executed_segments"])
                self.assertEqual(len(res_par["executed_segments"]), prep_par["segment_count"])

                ver_seq = adoption_review._verify_segmented_adoption_semantic(seq_root, adoption_review.read_subject(seq_root, "OP-perf-s6b-seq"))
                ver_par = adoption_review._verify_segmented_adoption_semantic(par_root, adoption_review.read_subject(par_root, "OP-perf-s6b-par"))
                self.assertEqual(ver_seq["segment_count"], ver_par["segment_count"])
                self.assertEqual(ver_seq["delivery"], ver_par["delivery"])
                with patch.object(adoption, "capture_completed", fx_seq.synthetic_capture):
                    self.assertEqual(adoption.complete_review(seq_root, operation_id="OP-perf-s6b-seq")["status"], "reviewed")
                with patch.object(adoption, "capture_completed", fx_par.synthetic_capture):
                    self.assertEqual(adoption.complete_review(par_root, operation_id="OP-perf-s6b-par")["status"], "reviewed")

    def test_12_parallel_stage6b_segmented_runner_resume_and_tamper_fail_closed(self) -> None:
        with stage6b_adoption_fixture() as fx_comp:
            comp_root, _req_rel, prep = prepare_oversized_stage6b_operation(fx_comp, "OP-perf-s6b-res")
            seg_ids = [s["segment_id"] for s in prep["segments"]]
            self.assertGreaterEqual(len(seg_ids), 3)
            home = adoption_review.location("OP-perf-s6b-res")

            with patch.dict(os.environ, self.provider_env.stage6b_env(sleep_sec=0.0)):
                first = seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, timeout_sec=120)
                self.assertEqual(first["executed_segments"], seg_ids)
                self.assertEqual(first["reused_segments"], [])
                with self.assertRaises(codec.CodecError) as c_ctx:
                    seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=False)
                self.assertEqual(c_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)

                mid_sid = seg_ids[1]
                (comp_root / f"{home}/s/{mid_sid}/exec.json").unlink()
                (comp_root / f"{home}/s/{mid_sid}/w/o.json").unlink()
                with self.assertRaises(codec.CodecError) as prior_ctx:
                    seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=2, resume=True)
                self.assertEqual(prior_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)

                (comp_root / f"{home}/s/{mid_sid}/dispatch-intent.json").unlink()
                ledger_path = comp_root / f"{home}/segmented-dispatch-ledger.json"
                ledger_doc = codec.strict_json_loads(ledger_path.read_bytes())
                ledger_doc["slots"].pop(mid_sid, None)
                ledger_path.write_bytes(adoption_review.raw(ledger_doc))
                resumed = seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=2, resume=True)
                self.assertEqual(resumed["executed_segments"], [mid_sid])
                self.assertEqual(resumed["reused_segments"], [s for s in seg_ids if s != mid_sid])

                seg_home = f"{home}/s/{seg_ids[-1]}"
                self._assert_tamper_cases(comp_root, "OP-perf-s6b-res", seg_home)

                orphan_exec, orphan_out = comp_root / f"{seg_home}/exec.json", comp_root / f"{seg_home}/w/o.json"
                saved_exec, saved_out = orphan_exec.read_bytes(), orphan_out.read_bytes()
                orphan_exec.unlink()
                try:
                    with self.assertRaises(codec.CodecError) as o_ctx:
                        seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True)
                    self.assertEqual(o_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                    self.assertEqual(orphan_out.read_bytes(), saved_out)
                finally:
                    orphan_exec.write_bytes(saved_exec)

                again = seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True)
                self.assertEqual(again["executed_segments"], [])
                self.assertEqual(again["reused_segments"], seg_ids)

                with coordinator_lock(comp_root / home):
                    with self.assertRaises(codec.CodecError) as l_ctx:
                        seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True)
                    self.assertEqual(l_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                with patch.object(op_scope.leases, "operation_leases", side_effect=ValueError("capability_coordinator_busy")):
                    with self.assertRaises(codec.CodecError) as b_ctx:
                        seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True)
                    self.assertEqual(b_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                with patch.object(seg_runner, "coordinator_lock", side_effect=PermissionError("locked")):
                    with self.assertRaises(codec.CodecError) as p_ctx:
                        seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=3, resume=True)
                    self.assertEqual(p_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)

                plan_path = comp_root / prep["plan_ref"]
                tampered_plan = _same_size_single_byte_tamper(plan_path.read_bytes(), b'"001"', b'"999"')
                plan_path.write_bytes(tampered_plan)
                with self.assertRaises(codec.CodecError) as tp_ctx:
                    seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-res", runner="codex", max_workers=2, resume=True)
                self.assertEqual(tp_ctx.exception.diagnostic.reason_code, codec.ReasonCode.DIGEST_MISMATCH)

    def test_20_stage6b_predispatch_ledger_timeout_and_nonzero_exit_fail_closed(self) -> None:
        # Verification Gap #6a + D1: pre-dispatch ledger written before Popen; non-zero exit and
        # timeout persist failed_execution / unknown_timeout and --resume-segments fails closed with CONFLICT.
        with stage6b_adoption_fixture() as fx_fail, stage6b_adoption_fixture() as fx_to:
            fail_root, _rf, prep_fail = prepare_oversized_stage6b_operation(fx_fail, "OP-perf-s6b-fail")
            home_fail = adoption_review.location("OP-perf-s6b-fail")
            first_sid = prep_fail["segments"][0]["segment_id"]
            saw_pre_popen: list[tuple[str, bool]] = []
            orig_popen = subprocess.Popen

            def _spy_popen(*args, **kw):
                intent_p = fail_root / f"{home_fail}/s/{first_sid}/dispatch-intent.json"
                ledger_p = fail_root / f"{home_fail}/segmented-dispatch-ledger.json"
                if intent_p.is_file() and ledger_p.is_file():
                    idoc = codec.strict_json_loads(intent_p.read_bytes())
                    saw_pre_popen.append((idoc["status"], bool(idoc["model_dispatched"])))
                return orig_popen(*args, **kw)

            with patch.dict(os.environ, self.provider_env.stage6b_env(sleep_sec=0.0, extra_env={"FAKE_TURN_FAIL_EXIT": "1"})), patch.object(
                seg_runner.subprocess, "Popen", side_effect=_spy_popen
            ):
                with self.assertRaises(codec.CodecError) as fail_ctx:
                    seg_runner.run_prepared_adoption_segments(fail_root, "OP-perf-s6b-fail", runner="codex", max_workers=1, timeout_sec=60)
                self.assertEqual(fail_ctx.exception.diagnostic.reason_code, codec.ReasonCode.IDENTITY_UNPROVABLE)
            self.assertIn(("dispatched_unknown", True), saw_pre_popen)
            intent_fail_path = fail_root / f"{home_fail}/s/{first_sid}/dispatch-intent.json"
            intent_fail_bytes = intent_fail_path.read_bytes()
            self.assertEqual(codec.strict_json_loads(intent_fail_bytes)["status"], "failed_execution")
            with patch.dict(os.environ, self.provider_env.stage6b_env(sleep_sec=0.0)):
                with self.assertRaises(codec.CodecError) as res_fail_ctx:
                    seg_runner.run_prepared_adoption_segments(fail_root, "OP-perf-s6b-fail", runner="codex", max_workers=1, resume=True)
                self.assertEqual(res_fail_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
                self.assertEqual(intent_fail_path.read_bytes(), intent_fail_bytes)

            # Timeout kills real child process tree and persists unknown_timeout; resume fails closed.
            to_root, _rt, prep_to = prepare_oversized_stage6b_operation(fx_to, "OP-perf-s6b-to")
            home_to = adoption_review.location("OP-perf-s6b-to")
            to_sid = prep_to["segments"][0]["segment_id"]
            spawned: list[subprocess.Popen[bytes]] = []

            def _sleep_popen(_cmd, **kw):
                p = orig_popen([sys.executable, "-B", "-c", "import time; time.sleep(30)"], **kw)
                spawned.append(p)
                return p

            with patch.dict(os.environ, self.provider_env.stage6b_env(sleep_sec=0.0)), patch.object(
                seg_runner.subprocess, "Popen", side_effect=_sleep_popen
            ):
                with self.assertRaises(codec.CodecError) as to_ctx:
                    seg_runner.run_prepared_adoption_segments(to_root, "OP-perf-s6b-to", runner="codex", max_workers=1, timeout_sec=1)
                self.assertEqual(to_ctx.exception.diagnostic.reason_code, codec.ReasonCode.IDENTITY_UNPROVABLE)
            self.assertTrue(spawned and spawned[0].poll() is not None, "timed-out child must be terminated")
            intent_to_path = to_root / f"{home_to}/s/{to_sid}/dispatch-intent.json"
            intent_to_bytes = intent_to_path.read_bytes()
            self.assertEqual(codec.strict_json_loads(intent_to_bytes)["status"], "unknown_timeout")
            with self.assertRaises(codec.CodecError) as res_to_ctx:
                seg_runner.run_prepared_adoption_segments(to_root, "OP-perf-s6b-to", runner="codex", max_workers=1, resume=True)
            self.assertEqual(res_to_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)
            self.assertEqual(intent_to_path.read_bytes(), intent_to_bytes)

    def test_21_stage6b_validate_reusable_segment_negative_controls(self) -> None:
        # Verification Gap #6b + P6: _segment_already_valid / validate_reusable_segment rejects
        # blocked verdict, wrong model_provider, native/sibling thread/turn collision, and model mismatch.
        with stage6b_adoption_fixture() as fx_comp:
            comp_root, _req_rel, _prep = prepare_oversized_stage6b_operation(fx_comp, "OP-perf-s6b-neg")
            home = adoption_review.location("OP-perf-s6b-neg")
            with patch.dict(os.environ, self.provider_env.stage6b_env(sleep_sec=0.0)):
                seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-neg", runner="codex", max_workers=2, timeout_sec=120)

            subject = adoption_review.read_subject(comp_root, "OP-perf-s6b-neg")
            plan = adoption_review.build_segmented_adoption_plan(subject)
            seg = plan["segments"][0]
            sid = seg["segment_id"]
            seg_rel = f"{home}/s/{sid}"
            ws = adoption_review.path(comp_root, f"{seg_rel}/w")
            exec_p = adoption_review.path(comp_root, f"{seg_rel}/exec.json")
            out_p = adoption_review.path(comp_root, f"{seg_rel}/w/o.json")
            cmd = list(adoption_review._allowed_runner_commands_for_workspace(ws, prompt_name="p.txt", output_name="o.json", schema_name="s.json")["openai"])

            info = seg_ev.validate_reusable_segment(comp_root, ws, seg, cmd, "openai", exec_p, out_p, subject=subject)
            self.assertIsNotNone(info)
            assert info is not None
            # 1. Wrong model_provider rejected.
            self.assertFalse(seg_runner._segment_already_valid(comp_root, ws, seg, cmd, "google", exec_p, out_p, subject=subject))
            # 2. Collision with subject native_threads / native_turns rejected.
            subj_th = deepcopy(subject)
            subj_th["native_threads"] = [*subj_th["native_threads"], info["thread_id"]]
            self.assertFalse(seg_runner._segment_already_valid(comp_root, ws, seg, cmd, "openai", exec_p, out_p, subject=subj_th))
            subj_tn = deepcopy(subject)
            subj_tn["native_turns"] = [*subj_tn["native_turns"], info["turn_id"]]
            self.assertFalse(seg_runner._segment_already_valid(comp_root, ws, seg, cmd, "openai", exec_p, out_p, subject=subj_tn))
            # 3. Sibling thread / turn collision rejected.
            self.assertFalse(seg_runner._segment_already_valid(comp_root, ws, seg, cmd, "openai", exec_p, out_p, subject=subject, seen_threads={info["thread_id"]}))
            self.assertFalse(seg_runner._segment_already_valid(comp_root, ws, seg, cmd, "openai", exec_p, out_p, subject=subject, seen_turns={info["turn_id"]}))
            # 4. Cross-segment model mismatch rejected.
            self.assertFalse(seg_runner._segment_already_valid(comp_root, ws, seg, cmd, "openai", exec_p, out_p, subject=subject, expected_segment_model="other-model-v9"))
            # 5. Blocked verdict in segment output rejected by _validate_segment_verdict.
            blocked_doc = codec.strict_json_loads(out_p.read_bytes())
            blocked_doc["verdict"] = "blocked"
            blocked_doc["checks"][0]["verdict"] = "blocked"
            blocked_doc["findings"] = [blocked_doc["checks"][0]["rationale"]]
            self.assertFalse(seg_ev._validate_segment_verdict(seg, adoption_review.raw(blocked_doc)))

    def test_22_stage6b_runner_selection_raw_bytes_lock_stale_and_reparse(self) -> None:
        # Verification Gap #6c + P6: provider selection, raw \r\n + non-UTF-8 stdout preservation,
        # lock-before-read INPUT_STALE, and reparse/junction refusal.
        with stage6b_adoption_fixture() as fx_comp:
            comp_root, _req_rel, prep = prepare_oversized_stage6b_operation(fx_comp, "OP-perf-s6b-edge")
            home = adoption_review.location("OP-perf-s6b-edge")
            sid = prep["segments"][0]["segment_id"]

            # 1. Runner selection: gemini, auto, invalid.
            self.assertEqual(seg_runner._select_provider_key(comp_root, "OP-perf-s6b-edge", "gemini"), "google")
            with patch.object(adoption_review, "_selected_review_runner_script", return_value="gemini_isolated_model_runner.py"):
                self.assertEqual(seg_runner._select_provider_key(comp_root, "OP-perf-s6b-edge", "auto"), "google")
            with patch.object(adoption_review, "_selected_review_runner_script", return_value="codex_isolated_model_runner.py"):
                self.assertEqual(seg_runner._select_provider_key(comp_root, "OP-perf-s6b-edge", None), "openai")
            with self.assertRaises(codec.CodecError) as inv_ctx:
                seg_runner._select_provider_key(comp_root, "OP-perf-s6b-edge", "bogus-runner")
            self.assertEqual(inv_ctx.exception.diagnostic.reason_code, codec.ReasonCode.INVALID_ARGUMENT)

            # 2. Raw \r\n + non-UTF-8 stdout preserved in stdout_base64 without UnicodeDecodeError.
            raw_stdout = b"\xff\xfe\r\nline-two\r\n"
            seg_dir = comp_root / f"{home}/s/{sid}"
            out_path = seg_dir / "w/o.json"
            out_path.write_bytes(b'{"ok":true}\n')
            ledger = {"schema_version": seg_ev.DISPATCH_LEDGER_SCHEMA, "slots": {}}
            intent = {"schema_version": seg_ev.DISPATCH_INTENT_SCHEMA, "segment_id": sid, "status": "dispatched_unknown"}
            job = {"sid": sid, "seg_rel": f"{home}/s/{sid}", "exec_path": seg_dir / "exec.json", "out_path": out_path, "intent_path": seg_dir / "dispatch-intent.json", "cmd": ["fake"]}
            ctx = {"operation_id": "OP-perf-s6b-edge", "ledger_path": comp_root / f"{home}/segmented-dispatch-ledger.json", "ledger": ledger, "ledger_lock": threading.Lock(), "stop_event": threading.Event()}
            fake_proc = type("P", (), {"returncode": 0})()
            _sid_out, execution = seg_runner._settle_segment_process(fake_proc, raw_stdout, b"\x80\r\n", elapsed=0.01, job=job, ctx=ctx, intent=intent)
            self.assertEqual(base64.b64decode(execution["stdout_base64"]), raw_stdout)
            out_path.unlink()
            (seg_dir / "exec.json").unlink()
            (seg_dir / "dispatch-intent.json").unlink()
            (comp_root / f"{home}/segmented-dispatch-ledger.json").unlink()

            # 3. Lock-before-read INPUT_STALE when subject scope_ids change before lock acquisition.
            orig_read = adoption_review.read_subject
            reads = [0]

            def _drifted_subject(root_arg, op_arg):
                doc = orig_read(root_arg, op_arg)
                reads[0] += 1
                if reads[0] == 2:
                    doc = deepcopy(doc)
                    doc["preview"]["scope_ids"] = ["DRIFTED-SCOPE"]
                return doc

            with patch.object(adoption_review, "read_subject", side_effect=_drifted_subject):
                with self.assertRaises(codec.CodecError) as stale_ctx:
                    seg_runner.run_prepared_adoption_segments(comp_root, "OP-perf-s6b-edge", runner="codex", max_workers=1)
                self.assertEqual(stale_ctx.exception.diagnostic.reason_code, codec.ReasonCode.INPUT_STALE)

            # 4. Junction / reparse point refusal in workspace fails closed with CONFLICT.
            with patch.object(inventory, "no_reparse", side_effect=ValueError("reparse_point_detected")):
                with self.assertRaises(codec.CodecError) as rep_ctx:
                    seg_ev.check_or_clean_workspace(seg_dir / "w", "OP-perf-s6b-edge", f"{home}/s/{sid}", resume=False)
                self.assertEqual(rep_ctx.exception.diagnostic.reason_code, codec.ReasonCode.CONFLICT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
