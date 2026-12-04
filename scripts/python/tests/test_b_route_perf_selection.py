"""Track 2 bounded concurrency tests: max_workers guards, Mailbox, and 3B candidate lineages."""
from __future__ import annotations

import ast
import concurrent.futures
import contextlib
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from _perf_opt_test_support import (
    NEWROUGE_PYTHON,
    NEWROUGE_ROOT,
    PerfRuntimeTemplateMixin,
    run_3b_candidate_selection_trial,
)
import _b_route_3b_segmented_input as seg_input
import _b_route_3b_segmented_runtime as seg_runtime
import _b_route_codec as codec
import _b_route_planning_input as planning
import _b_route_planning_runtime as runtime
import _b_route_segmented_runner as seg_runner
import _mvg_capability_selection as selection
import _mvg_capability_worker as worker
import _planning_skill_common as common
import b_route_adoption as adoption_cli
import dev_cli
import dev_cli_builders as builders
import plan_capabilities
import plan_mvg


class BRoutePerfSelectionTests(PerfRuntimeTemplateMixin, unittest.TestCase):
    """Verify resolve_3b_max_workers, Mailbox isolation, and parallel 3B candidates."""

    def test_05_resolve_3b_max_workers_validation_and_cli_guards(self) -> None:
        resolvers = (selection.resolve_3b_max_workers, seg_runtime.resolve_3b_max_workers, seg_runner.resolve_3b_max_workers)
        self.assertIs(resolvers[0], resolvers[1])
        self.assertIs(resolvers[0], resolvers[2])
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NEWROGUE_3B_MAX_WORKERS", None)
            self.assertEqual((resolvers[0](), resolvers[0](None)), (1, 1))
            for valid_n in (1, 2, 3, 8):
                self.assertEqual(resolvers[0](valid_n), valid_n)
            for invalid_val in (0, 9, -1, True, False, 1.5, "3"):  # type: ignore[arg-type]
                with self.assertRaisesRegex(ValueError, "invalid_max_workers"):
                    resolvers[0](invalid_val)  # type: ignore[arg-type]
        with patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": "4"}):
            self.assertEqual((resolvers[0](), resolvers[0](2)), (4, 2))
        for bad_env in ("0", "9", "-1", "abc", "2.0"):
            with patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": bad_env}):
                with self.assertRaisesRegex(ValueError, "invalid_max_workers"):
                    resolvers[0]()

        for args_dict, pattern in (
            ({"repo_root": str(NEWROUGE_ROOT), "command": "review", "input_stage": "3b", "planning_profile": "3b-mvg-v1", "prepared_ref": "logs/ci/prep.json", "run_id": "r1", "max_new_dispatches": None, "pause_after_sec": None, "max_workers": 2}, "b_route_runtime_max_workers_requires_generate"),
            ({"command": "generate", "input_stage": "legacy", "max_new_dispatches": None, "pause_after_sec": None, "max_workers": 999}, "invalid_max_workers"),
            ({"command": "generate", "input_stage": "legacy", "max_new_dispatches": None, "pause_after_sec": None, "max_workers": 2}, "b_route_runtime_requires_explicit_3b"),
        ):
            with self.assertRaisesRegex(ValueError, pattern):
                runtime.cli_stage(type("Args", (), args_dict)(), planner="mvg")

        parser = dev_cli.build_parser()
        built_cmd = builders.build_plan_mvg_cmd(parser.parse_args(
            ["plan-mvg", "--stage", "generate", "--run-id", "r1", "--input-stage", "3b", "--planning-profile", "3b-mvg-v1", "--prepared-ref", "logs/ci/prep.json", "--max-workers", "3"]
        ))
        self.assertEqual(built_cmd[built_cmd.index("--max-workers") + 1], "3")
        for argv, pattern in (
            (["plan-mvg", "--stage", "review", "--run-id", "r1", "--max-workers", "2"], "limited to the generate stage"),
            (["plan-mvg", "--stage", "generate", "--run-id", "r1", "--max-workers", "999"], "invalid_max_workers"),
            (["plan-capabilities", "--stage", "review", "--run-id", "r1", "--max-workers", "2"], "limited to the generate stage"),
            (["plan-capabilities", "--stage", "generate", "--run-id", "r1", "--max-workers", "0"], "invalid_max_workers"),
        ):
            builder = builders.build_plan_mvg_cmd if argv[0] == "plan-mvg" else builders.build_plan_capabilities_cmd
            with self.assertRaisesRegex(ValueError, pattern):
                builder(parser.parse_args(argv))

        with tempfile.TemporaryDirectory(prefix="nr-perf-t05-") as tmp:
            for bad in ("999", "0", "-1"):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(plan_capabilities.main(["--repo-root", tmp, "generate", "--run-id", "r1", "--max-workers", bad]), 2)
                self.assertIn("invalid_max_workers", buf.getvalue())
            fake_state = {"generation_strategy": "independent-candidates-single", "formal_ready": True}
            with patch.object(plan_mvg, "_load_run", return_value=(Path(tmp) / "run.json", fake_state)), patch.object(
                plan_mvg, "_validate_input_freshness", return_value=None
            ):
                with self.assertRaisesRegex(ValueError, "b_route_runtime_requires_explicit_3b"):
                    plan_mvg._generate(Path(tmp), run_id="r1", timeout_sec=60, llm_backend="codex-cli", segmented=True, max_workers=2)

        for argv in (["--stage", "review-complete", "--operation-id", "OP-1", "--max-workers", "2"],
                     ["--stage", "review-execute", "--operation-id", "OP-1", "--max-workers", "999"]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(adoption_cli.main(argv), 2)
            self.assertEqual(codec.strict_json_loads(buf.getvalue().encode("utf-8"))["diagnostics"][0]["reason_code"], "invalid_argument")

    def test_06_worker_mailbox_thread_safety_and_per_thread_reservation_isolation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nr-perf-mbox-") as tmp:
            mbox_dir = Path(tmp) / "mailbox"
            mbox_dir.mkdir()
            identity = "worker-threadsafe-identity"
            mbox = worker.Mailbox(mbox_dir, identity, timeout=15)
            stop_coord, observed = threading.Event(), []

            def _coordinator_loop() -> None:
                seq, reserve_counter = 1, 0
                while not stop_coord.is_set() or (mbox_dir / f"{seq}.request.json").is_file():
                    req_path = mbox_dir / f"{seq}.request.json"
                    if req_path.is_file():
                        req = worker._read_mailbox_json(req_path)
                        observed.append(req)
                        if req["kind"] == "reserve":
                            reserve_counter += 1
                            val = {"number": reserve_counter, "reservation_id": f"run:dispatch:{reserve_counter}", "slot_tag": req["slot_tag"], "request_identity": {"timeout_sec": 30}}
                        else:
                            val = True
                        common.atomic_json(mbox_dir / f"{seq}.response.json", {"identity": identity, "sequence": seq, "value": val})
                        seq += 1
                        continue
                    time.sleep(0.005)

            coord = threading.Thread(target=_coordinator_loop, daemon=True)
            coord.start()
            try:
                barrier = threading.Barrier(4)
                def _segment_worker(slot_idx: int) -> tuple[str, str]:
                    barrier.wait(timeout=10)
                    self.assertIsNone(getattr(mbox._local, "reservation", None))
                    returned = mbox.request("reserve", phase="semantic", slot_tag=f"seg-{slot_idx}")
                    barrier.wait(timeout=10)
                    local_res = getattr(mbox._local, "reservation", None)
                    self.assertIsInstance(local_res, dict)
                    self.assertEqual((local_res["reservation_id"], local_res["slot_tag"]), (returned["reservation_id"], f"seg-{slot_idx}"))
                    mbox.request("outcome", reservation_id=local_res["reservation_id"], outcome={"status": "completed"})
                    return local_res["slot_tag"], local_res["reservation_id"]
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    results = [f.result() for f in [pool.submit(_segment_worker, i) for i in range(4)]]
            finally:
                stop_coord.set()
                coord.join(timeout=5)
            self.assertEqual([r["sequence"] for r in observed], list(range(1, 9)))
            self.assertEqual({rid for _t, rid in results}, {f"run:dispatch:{i}" for i in range(1, 5)})

    def test_06b_runner_invoke_per_thread_reservation_isolation_and_mailbox_slice_pause(self) -> None:
        # Verification Gap #3: 2 threads calling runner_invoke sharing one Mailbox never leak
        # _local.reservation across threads, and Mailbox.request raises SlicePauseRequested.
        from _mvg_capability_append import SlicePauseRequested
        import _mvg_capability_generation as cap_gen

        with tempfile.TemporaryDirectory(prefix="nr-perf-t06b-") as tmp:
            root = Path(tmp)
            mbox_dir = root / "mailbox"
            mbox_dir.mkdir()
            runner_file = root / "fake_runner.py"
            runner_file.write_text("# runner\n", encoding="utf-8")
            mbox = worker.Mailbox(mbox_dir, "id-gap3", timeout=10)

            def _respond_pause() -> None:
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline and not (mbox_dir / "1.request.json").is_file():
                    time.sleep(0.005)
                common.atomic_json(mbox_dir / "1.response.json", {"identity": "id-gap3", "sequence": 1, "error": {"type": "SlicePauseRequested", "detail": "b_route_slice_pause_requested"}})

            t_pause = threading.Thread(target=_respond_pause, daemon=True)
            t_pause.start()
            with self.assertRaises(SlicePauseRequested):
                mbox.request("reserve", phase="semantic")
            t_pause.join(timeout=5)

            t1_reserved, t2_checked, outcomes = threading.Event(), threading.Event(), []
            state = {"input_stage": "legacy"}
            config = {"runner": str(runner_file), "timeout_sec": 30, "backend": "codex-cli", "backend_info": {"name": "fake"}}

            def _fake_run(_runner, *, output_path, **_kw):
                t1_reserved.set()
                t2_checked.wait(timeout=5.0)
                output_path.write_text('{"ok": true}\n', encoding="utf-8")
                return {"model": "fake"}

            with patch.object(plan_mvg, "_validate_input_freshness", return_value=None), patch.object(
                cap_gen, "preflight_dispatch", return_value=None
            ), patch.object(cap_gen, "dispatch_request_identity", return_value={"req": 1}), patch.object(
                plan_mvg, "run_isolated_model", side_effect=_fake_run
            ), patch.object(mbox, "request", side_effect=lambda kind, **kw: outcomes.append(kw["reservation_id"]) if kind == "outcome" else None):
                invoke = worker.runner_invoke(root, root / "run", state, root / "ws", config, mbox)
                def _run_t1() -> Path:
                    def _bd_t1(request_identity=None):
                        res = {"reservation_id": "t1:res:1", "request_identity": {"timeout_sec": 30}}
                        mbox.reservation = mbox._local.reservation = res
                        return res
                    return invoke("p1", 1, output_name="t1.json", output_schema_path=root / "ws/s1.json", output_schema={"type": "object"}, before_dispatch=_bd_t1)[0]

                def _run_t2() -> Exception:
                    t1_reserved.wait(timeout=5.0)
                    try:
                        invoke("p2", 2, output_name="t2.json", output_schema_path=root / "ws/s2.json", output_schema={"type": "object"}, before_dispatch=lambda request_identity=None: None)
                        raise AssertionError("Thread 2 must not inherit Thread 1's mailbox.reservation")
                    except ValueError as exc:
                        return exc
                    finally:
                        t2_checked.set()

                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    f1, f2 = pool.submit(_run_t1), pool.submit(_run_t2)
                    self.assertTrue(f1.result().is_file())
                    self.assertIn("worker_dispatch_requires_parent_reservation", str(f2.result()))
            self.assertEqual(outcomes, ["t1:res:1"])

    def test_07_parallel_3b_candidates_overlap_monotonic_reservations_and_deterministic_selection(self) -> None:
        seq = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=1, turn_sleep_sec=0.0)
        par = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.0, barrier_size=3)

        self.assertIsNone(seq["error"], repr(seq["state"].get("candidate_admissions")))
        self.assertIsNone(par["error"], repr(par["state"].get("candidate_admissions")))
        self.assertEqual((seq["max_concurrent"], par["max_concurrent"]), (1, 3))
        par_calls = par["state"]["capability_selection"]["calls"]
        self.assertEqual([c["number"] for c in par_calls], list(range(1, len(par_calls) + 1)))
        self.assertEqual([c["reservation_id"] for c in par_calls], [f"r1:dispatch:{i}" for i in range(1, len(par_calls) + 1)])
        self.assertEqual(par["state"]["capability_selection"]["lineage_invocations"], seq["state"]["capability_selection"]["lineage_invocations"])
        self.assertEqual((par["cand_proposals"], par["result"]["selected"], par["result"]["proposal_sha256"], par["selected_bytes"]),
                         (seq["cand_proposals"], seq["result"]["selected"], seq["result"]["proposal_sha256"], seq["selected_bytes"]))

    def test_08_parallel_3b_candidates_canonical_error_and_admission_ordering(self) -> None:
        from _mvg_capability_append import RunBudgetExhausted

        seq = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=1, turn_sleep_sec=0.0, fail_candidate="candidate-2")
        par = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.0, fail_candidate="candidate-2")
        self.assertIsInstance(seq["error"], ValueError)
        self.assertIsInstance(par["error"], ValueError)
        self.assertIn("selection_blocked_insufficient_admitted_candidates", str(par["error"]))
        self.assertEqual(par["state"]["selection_status"], "blocked")
        par_adm = par["state"]["capability_selection"]["current"]["admissions"]
        self.assertEqual((par_adm["candidate-1"]["status"], par_adm["candidate-3"]["status"]), ("admitted", "admitted"))
        self.assertNotEqual(par_adm["candidate-2"]["status"], "admitted")

        # P7: RunBudgetExhausted persists completed sibling admissions before re-raising.
        b_trial = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.0, budget_fail_candidate="candidate-3", barrier_size=3)
        self.assertIsInstance(b_trial["error"], RunBudgetExhausted)
        disk_adm = b_trial["disk_state"]["capability_selection"]["current"]["admissions"]
        self.assertEqual((disk_adm["candidate-1"]["status"], disk_adm["candidate-2"]["status"]), ("admitted", "admitted"))
        self.assertNotIn("candidate-3", disk_adm)

        # P7: post-admission file_sha OSError is recorded cleanly as execution-failed.
        orig_sha = selection.file_sha
        def _fail_c2_sha(path: Path) -> str:
            if "candidate-2" in str(path) and Path(path).name == "proposal.json":
                raise OSError("injected_file_sha_failure")
            return orig_sha(path)
        with patch.object(selection, "file_sha", side_effect=_fail_c2_sha):
            sha_trial = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.0)
        self.assertIsInstance(sha_trial["error"], ValueError)
        sha_adm = sha_trial["state"]["capability_selection"]["current"]["admissions"]
        self.assertEqual(sha_adm["candidate-2"]["status"], "execution-failed")
        self.assertIn("injected_file_sha_failure", json.dumps(sha_adm["candidate-2"]["errors"]))

    def test_14_concurrent_slice_limit_zero_overshoot_and_nested_worker_cap(self) -> None:
        # Verification Gap #5: max_workers=3 with max_new_dispatches=1 and 2, zero overshoot, and deferred_labels paused_at="before_candidate".
        for limit in (1, 2):
            trial = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.02, max_new_dispatches=limit)
            self.assertIsNone(trial["error"], repr(trial["error"]))
            self.assertEqual(trial["result"]["status"], "paused", trial["result"])
            self.assertLessEqual(len(trial["state"]["capability_selection"].get("calls", [])), limit)
            self.assertLessEqual(trial["result"]["new_dispatches"], limit)

        def _admit_inline(_root, _st, ws, **_kw):
            for name in ("proposal.json", "admission-review.json", "admission-execution.json"):
                common.atomic_json(ws / name, {"ok": True})
            return {"status": "admitted", "total_invocations": 1, "accepted": deepcopy(self._rt_template.value), "errors": []}

        with patch.object(selection, "_run_generate_append", side_effect=_admit_inline), patch.object(
            selection, "candidate_artifacts", return_value=None
        ), patch.object(plan_mvg, "validate_proposal", return_value={"ok": True}):
            t_def = run_3b_candidate_selection_trial(self._rt_template, self._clone_rt_workspace, max_workers=3, turn_sleep_sec=0.0, max_new_dispatches=2)
        self.assertIsNone(t_def["error"], repr(t_def["error"]))
        self.assertEqual((t_def["result"]["status"], t_def["result"]["paused_at"], t_def["result"]["candidate"]), ("paused", "before_candidate", "candidate-3"))

        captured: dict[str, str] = {}
        def _capture_popen(*_a, **kw):
            captured.update(kw.get("env") or {})
            raise RuntimeError("captured_child_env")
        with tempfile.TemporaryDirectory(prefix="nr-perf-env-") as tmp, patch.dict(os.environ, {"NEWROGUE_3B_MAX_WORKERS": "8"}), patch.object(worker.subprocess, "Popen", side_effect=_capture_popen):
            with self.assertRaisesRegex(RuntimeError, "captured_child_env"):
                worker.run_candidate(Path(tmp) / "job", {"workspace": tmp}, reserve=None, cost_budget=None, outcome=None, child_env={"NEWROGUE_3B_MAX_WORKERS": "1"})
            self.assertEqual(os.environ["NEWROGUE_3B_MAX_WORKERS"], "8")
        self.assertEqual(captured["NEWROGUE_3B_MAX_WORKERS"], "1")
        for node in ast.walk(ast.parse((NEWROUGE_PYTHON / "_b_route_planning_runtime.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                self.assertNotIn("NEWROGUE_3B_MAX_WORKERS", ast.unparse(node))

    def test_14b_worker_config_concurrent_os_worker_and_max_workers_forwarding(self) -> None:
        # Verification Gap #4: worker_config concurrent OS-worker path passes child_env,
        # plus runtime.operate & plan_mvg._generate forward max_workers=3.
        tmp_handle, case_root = self._clone_rt_workspace()
        frozen, ref = self._rt_template.frozen, self._rt_template.ref
        try:
            with patch.object(planning, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)), patch.object(
                seg_input, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ):
                run_dir = runtime.run_location(case_root, "mvg", "w1")
                state = runtime.create_run(case_root, run_dir, "w1", ref, "3b-mvg-v1")
                common.atomic_json(run_dir / "run.json", state)

            lock, active, max_conc, seen_envs, barrier = threading.Lock(), [0], [0], [], threading.Barrier(2)
            def _fake_run_candidate(_job_dir, _payload, **kw):
                with lock:
                    active[0] += 1
                    max_conc[0] = max(max_conc[0], active[0])
                    seen_envs.append(dict(kw.get("child_env") or {}))
                try:
                    with contextlib.suppress(threading.BrokenBarrierError):
                        barrier.wait(timeout=5.0)
                    return {"status": "paused", "total_invocations": 0, "order": [], "completed": [], "errors": []}
                finally:
                    with lock:
                        active[0] -= 1

            with patch.object(planning, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)), patch.object(
                runtime, "_frozen_input_owned", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ), patch.object(worker, "run_candidate", side_effect=_fake_run_candidate):
                res = selection.generate_selected_capabilities(
                    case_root, run_dir, state, backend="codex-cli",
                    invoke_factory=lambda *_a, **_k: None, selector_factory=lambda *_a, **_k: None,
                    worker_config={"runner": "fake.py", "timeout_sec": 30, "backend": "codex-cli", "backend_info": {}},
                    max_workers=2,
                )
            self.assertEqual((res["status"], max_conc[0]), ("paused", 2))
            self.assertTrue(len(seen_envs) >= 2 and all(e == {"NEWROGUE_3B_MAX_WORKERS": "1"} for e in seen_envs))

            recorded: list[int | None] = []
            fake_info = {"name": "fake", "requested_reasoning_effort": "high"}
            with patch.object(planning, "load_prepared", side_effect=lambda *_a, **_k: deepcopy(frozen)), patch.object(
                runtime, "_frozen_input_owned", side_effect=lambda *_a, **_k: deepcopy(frozen)
            ), patch.object(common, "inspect_isolated_runner", return_value=fake_info), patch.object(
                selection, "generate_selected_capabilities", side_effect=lambda *_a, **kw: recorded.append(kw.get("max_workers")) or {"status": "paused"}
            ):
                runtime.operate(case_root, planner="mvg", command="generate", run_id="w1", prepared_ref=ref, profile="3b-mvg-v1", max_workers=3)
            self.assertEqual(recorded, [3])

            recorded.clear()
            fake_inc = {"generation_strategy": selection.STRATEGY, "formal_ready": True, "run_id": "w1", "input_stage": "3b"}
            with patch.object(plan_mvg, "_load_run", return_value=(run_dir / "run.json", fake_inc)), patch.object(
                plan_mvg, "_validate_input_freshness", return_value=None
            ), patch.object(plan_mvg, "inspect_isolated_runner", return_value=fake_info), patch.object(
                selection, "generate_selected_capabilities", side_effect=lambda *_a, **kw: recorded.append(kw.get("max_workers")) or {"status": "paused"}
            ):
                plan_mvg._generate(case_root, run_id="w1", timeout_sec=60, llm_backend="codex-cli", segmented=True, max_workers=3)
            self.assertEqual(recorded, [3])
        finally:
            tmp_handle.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
