"""Track 2 parallel Stage-5 segmented admission review tests."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
import unittest

from _perf_opt_test_support import (
    NEWROUGE_PYTHON,
    PerfRuntimeTemplateMixin,
    run_3b_candidate_selection_trial,
    run_stage5_segmented_review_trial,
)
import _b_route_3b_segmented_runtime as seg_runtime


class _StubStage5Runtime:
    @staticmethod
    def verify_call(_binding):
        return None


def _run_parallel_segments_with_timeout(ws: Path, pending: list, factory: object) -> BaseException | None:
    done = threading.Event()
    captured: list[BaseException] = []

    def _target() -> None:
        try:
            seg_runtime._execute_review_segments_parallel(
                workspace=ws, runtime=_StubStage5Runtime(), pending_segs=pending, seg_workers=3,
                invoke_factory=factory, call=lambda _ph, _req: 1, effective_pause=None,
                count=[0], base_count=0, replayed_by_idx={},
            )
        except BaseException as exc:
            captured.append(exc)
        finally:
            done.set()

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()
    if not done.wait(timeout=5.0):
        raise AssertionError("turn_events deadlocked in _execute_review_segments_parallel")
    return captured[0] if captured else None


class BRoutePerfStage5Tests(PerfRuntimeTemplateMixin, unittest.TestCase):
    """Verify Stage-5 parallel segmented review overlap, error precedence, and no-deadlock invariants."""

    def test_09_parallel_stage5_segmented_review_overlap_order_and_byte_identical_aggregation(self) -> None:
        seq = run_stage5_segmented_review_trial(self._rt_template, self._clone_rt_workspace, "1", turn_sleep_sec=0.0)
        par = run_stage5_segmented_review_trial(
            self._rt_template, self._clone_rt_workspace, "3", turn_sleep_sec=0.0, barrier_size=3
        )
        self.assertEqual(seq["result"]["status"], "admitted", seq["result"])
        self.assertEqual(par["result"]["status"], "admitted", par["result"])
        self.assertEqual((seq["max_active_segs"], par["max_active_segs"]), (1, 3))
        self.assertEqual(par["reserved_order"], seq["reserved_order"])
        self.assertEqual(len(par["reserved_order"]), 3)
        self.assertIsNotNone(par["aggregated_review_bytes"])
        self.assertEqual(par["aggregated_review_bytes"], seq["aggregated_review_bytes"])
        self.assertEqual(par["review_bytes"], seq["review_bytes"])

    def test_10_parallel_stage5_segmented_review_fail_closed_error_propagation(self) -> None:
        post_fail = run_stage5_segmented_review_trial(
            self._rt_template, self._clone_rt_workspace, "3", turn_sleep_sec=0.02, fail_segment_call_no=2, fail_before_dispatch=False
        )
        self.assertEqual(post_fail["result"]["status"], "blocked", post_fail["result"])
        self.assertIn("semantic_segment_failed_2", json.dumps(post_fail["result"]["errors"]))

        pre_fail = run_stage5_segmented_review_trial(
            self._rt_template, self._clone_rt_workspace, "3", turn_sleep_sec=0.02, fail_segment_call_no=1, fail_before_dispatch=True
        )
        self.assertEqual(pre_fail["result"]["status"], "blocked", pre_fail["result"])
        self.assertIn("preflight_abort_on_call_1", json.dumps(pre_fail["result"]["errors"]))

    def test_15_parallel_terminal_failure_beats_pause_and_stage5_budget_priority(self) -> None:
        trial = run_3b_candidate_selection_trial(
            self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.02,
            fail_candidate="candidate-1", pause_candidate="candidate-2",
        )
        self.assertIsInstance(trial["error"], ValueError)
        self.assertIn("selection_blocked_insufficient_admitted_candidates", str(trial["error"]))
        self.assertEqual(trial["state"]["selection_status"], "blocked")
        self.assertIs(trial["state"]["capability_selection"].get("terminal"), True)

        paused = run_stage5_segmented_review_trial(
            self._rt_template, self._clone_rt_workspace, "3", turn_sleep_sec=0.02, pause_after_reservations=1
        )
        self.assertEqual((paused["result"]["status"], len(paused["reserved_order"])), ("paused", 1))

        capped = run_stage5_segmented_review_trial(
            self._rt_template, self._clone_rt_workspace, "3", turn_sleep_sec=0.02, nested_cap=1
        )
        self.assertEqual((capped["result"]["status"], capped["max_active_segs"]), ("admitted", 1))

        from _mvg_capability_append import RunBudgetExhausted

        with self.assertRaises(RunBudgetExhausted):
            run_stage5_segmented_review_trial(
                self._rt_template, self._clone_rt_workspace, "3", turn_sleep_sec=0.05,
                fail_segment_call_no=1, budget_fail_call_no=2,
            )

        src = (NEWROUGE_PYTHON / "_mvg_capability_worker.py").read_text(encoding="utf-8")
        self.assertNotIn('getattr(local_state, "reservation", mailbox.reservation)', src)

    def test_15b_stage5_no_deadlock_on_uncalled_before_dispatch_and_sibling_error_beats_pause(self) -> None:
        # P5: turn_events never deadlocks when invoke returns/raises without before_dispatch,
        # and a real sibling error always beats SlicePauseRequested.
        from _mvg_capability_append import SlicePauseRequested

        pending = [(0, 1, {}, {}, "p0"), (1, 2, {}, {}, "p1"), (2, 3, {}, {}, "p2")]

        def _make_factory(mode: str):
            barrier = threading.Barrier(2) if mode == "pause_vs_err" else None

            def _factory(call_dir: Path):
                call_dir.mkdir(parents=True, exist_ok=True)
                def _invoke(_prm, call_no, *, output_name, output_schema_path, output_schema, before_dispatch):
                    if mode == "skip_bd" and call_no == 1:
                        return call_dir / "nonexistent.json", {"execution_binding": {"request_payload": "x"}}
                    if mode == "raise_before_bd" and call_no == 1:
                        raise RuntimeError("early_abort_before_bd")
                    before_dispatch({"call_no": call_no})
                    if barrier is not None and call_no in (1, 2):
                        barrier.wait(timeout=3.0)
                    if mode == "pause_vs_err" and call_no == 1:
                        raise SlicePauseRequested("b_route_slice_pause_requested")
                    if mode == "pause_vs_err" and call_no == 2:
                        raise ValueError("real_sibling_segment_error")
                    out = call_dir / output_name
                    out.write_text('{"ok": true}\n', encoding="utf-8")
                    return out, {"execution_binding": {"request_payload": "x"}}
                return _invoke
            return _factory

        with tempfile.TemporaryDirectory(prefix="nr-perf-p5-") as tmp:
            ws = Path(tmp)
            err_a = _run_parallel_segments_with_timeout(ws / "a", pending, _make_factory("skip_bd"))
            self.assertIsInstance(err_a, FileNotFoundError)
            err_b = _run_parallel_segments_with_timeout(ws / "b", pending, _make_factory("raise_before_bd"))
            self.assertIsInstance(err_b, RuntimeError)
            self.assertIn("early_abort_before_bd", str(err_b))
            err_c = _run_parallel_segments_with_timeout(ws / "c", pending, _make_factory("pause_vs_err"))
            self.assertIsInstance(err_c, ValueError)
            self.assertIn("real_sibling_segment_error", str(err_c))


if __name__ == "__main__":
    unittest.main(verbosity=2)
