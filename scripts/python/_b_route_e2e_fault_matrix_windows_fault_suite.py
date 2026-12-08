"""Windows fault suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _probe_windows_native_sharing(
    _owner, used_real_windows_msvcrt_lock, used_real_child_process_termination,
):
    lock_contention_ok = False
    lock_release_ok = False
    lock_diag: dict[str, _owner.Any] | None = None
    with _owner._temp_workspace("nr410-lock-") as lock_root:
        meta_dir, _scopes_dir = _owner.op_scope.initialize_lock_namespace(lock_root)
        lock_file = meta_dir / "capability-coordinator.lock"
        ready_file = lock_root / "lock-ready.txt"
        child = _owner.subprocess.Popen(
            [_owner.sys.executable, "-B", "-c", _owner._WIN_MSVCRT_LOCK_HOLDER_CODE, str(lock_file), str(ready_file)],
            cwd=str(lock_root),
            stdout=_owner.subprocess.PIPE,
            stderr=_owner.subprocess.PIPE,
            creationflags=_owner.subprocess.CREATE_NO_WINDOW,
        )
        try:
            deadline = _owner.time.monotonic() + 3.0
            while not ready_file.is_file() and _owner.time.monotonic() < deadline:
                if child.poll() is not None:
                    break
                _owner.time.sleep(0.02)
            if ready_file.is_file():
                used_real_windows_msvcrt_lock = True
                try:
                    with _owner.op_scope.scope_guard(
                        lock_root,
                        ["plan:win-lock-probe"],
                        prepare_under_lease=lambda: "should-not-run",
                    ):
                        pass
                except _owner.codec.CodecError as err:
                    lock_diag = err.diagnostic.to_dict()
                    lock_contention_ok = _owner._is_valid_six_field_diag(lock_diag) and lock_diag["reason_code"] in (
                        _owner.codec.ReasonCode.CONFLICT.value,
                        _owner.codec.ReasonCode.PENDING.value,
                    )
        finally:
            used_real_child_process_termination = _owner._kill_child_process_tree(child)
            if child.stdout:
                child.stdout.close()
            if child.stderr:
                child.stderr.close()

        if used_real_child_process_termination:
            entered: list[str] = []
            with _owner.op_scope.scope_guard(
                lock_root,
                ["plan:win-lock-probe"],
                prepare_under_lease=lambda: entered.append("acquired_after_taskkill"),
            ):
                pass
            lock_release_ok = entered == ["acquired_after_taskkill"]
    return used_real_windows_msvcrt_lock, used_real_child_process_termination, lock_contention_ok, lock_release_ok, lock_diag


def _check_windows_native_controls(
    _owner, diagnostics, used_real_windows_msvcrt_lock, used_real_child_process_termination,
    lock_contention_ok, lock_release_ok,
):
    if not (used_real_windows_msvcrt_lock and used_real_child_process_termination and lock_contention_ok and lock_release_ok):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "windows_msvcrt_lock",
            "real Windows msvcrt child lock contention blocked + taskkill release succeeded",
            {
                "lock_acquired": used_real_windows_msvcrt_lock,
                "child_terminated": used_real_child_process_termination,
                "contention_blocked": lock_contention_ok,
                "release_ok": lock_release_ok,
            },
            None,
        ))


def _seed_native_prepare_and_reserve(_owner, ac1_tmp, source_root):
    base_seeded = ac1_tmp / "base_seeded"
    base_seeded.mkdir(parents=True, exist_ok=True)
    seed = _owner._seed_chapter4_commit_workspace(base_seeded, source_root)
    op_id = seed["op_id"]
    req_rel = seed["request_rel"]
    req_doc = seed["request_doc"]
    initial_tasks_raw = (base_seeded / ".taskmaster/tasks/tasks.json").read_bytes()

    ws_prep = ac1_tmp / "ws_prep"
    _owner.shutil.copytree(base_seeded, ws_prep)
    prep_ready = ac1_tmp / "prep-crash-marker.txt"
    rc_crash, _, _ = _owner._run_stage_child(
        ws_prep, action="prepare", op_id=op_id, arg_extra=req_rel,
        crash_at="mid_prepare_write", ready_file=str(prep_ready),
    )
    prep_mid_hook_hit = prep_ready.is_file() and "CRASHING:mid_prepare_write:" in prep_ready.read_text(encoding="utf-8")
    _owner.ch4_binding.prepare(ws_prep, operation_id=op_id, request_ref=req_rel)
    base_prepared = ac1_tmp / "base_prepared"
    _owner.shutil.copytree(ws_prep, base_prepared)

    ws_res = ac1_tmp / "ws_res"
    _owner.shutil.copytree(base_prepared, ws_res)
    res_ready = ac1_tmp / "res-crash-marker.txt"
    rc_res_crash, _, _ = _owner._run_stage_child(
        ws_res, action="reserve", op_id=op_id,
        crash_at="mid_reserve_write", ready_file=str(res_ready),
    )
    res_mid_hook_hit = res_ready.is_file() and "CRASHING:mid_reserve_write:" in res_ready.read_text(encoding="utf-8")
    _owner.ch4_binding.reserve(ws_res, operation_id=op_id)
    base_reserved = ac1_tmp / "base_reserved"
    _owner.shutil.copytree(ws_res, base_reserved)
    return op_id, req_rel, req_doc, initial_tasks_raw, ws_prep, rc_crash, prep_mid_hook_hit, ws_res, rc_res_crash, res_mid_hook_hit, base_reserved


def _start_native_post_reserve_cases(_owner, ac1_tmp, op_id, req_rel, base_reserved):
    worker_specs: dict[str, tuple[str, list[str]]] = {}
    for st_name in ("apply", "verify", "publish", "recover"):
        st_ws = ac1_tmp / f"ws_{st_name}"
        _owner.shutil.copytree(base_reserved, st_ws)
        worker_specs[st_name] = ("ac1_stage", [st_name, str(st_ws), op_id, req_rel])

    handles = _owner._start_parallel_workers(ac1_tmp, worker_specs)
    return handles


def _verify_native_prepare_replay(
    _owner, op_id, req_rel, req_doc, initial_tasks_raw, ws_prep, rc_crash, prep_mid_hook_hit,
):
    inspect_prep = _owner.commit.inspect_recovery(ws_prep, operation_id=op_id)
    prep_replay_ok = False
    try:
        _owner.ch4_binding.prepare(ws_prep, operation_id=op_id, request_ref=req_rel)
        prep_replay_ok = True
    except _owner.codec.CodecError:
        prep_replay_ok = False
    mutated_req = _owner.copy.deepcopy(req_doc)
    mutated_req["reason"] = "Mutated Stage-4 request payload for same-ID conflict check."
    mut_rel = "logs/ci/test-inputs/ch4-request-mutated.json"
    _owner._put_json(ws_prep, mut_rel, mutated_req)
    mut_diag: dict[str, _owner.Any] | None = None
    try:
        _owner.ch4_binding.prepare(ws_prep, operation_id=op_id, request_ref=mut_rel)
    except _owner.codec.CodecError as err:
        mut_diag = err.diagnostic.to_dict()
    prep_ok = (
        rc_crash == 73
        and prep_mid_hook_hit
        and inspect_prep.get("next_stage") == "reserve"
        and prep_replay_ok
        and _owner._is_valid_six_field_diag(mut_diag)
        and (mut_diag or {}).get("reason_code") == _owner.codec.ReasonCode.CONFLICT.value
        and _owner._ac1_check_live_statuses_preserved(ws_prep)
        and (ws_prep / ".taskmaster/tasks/tasks.json").read_bytes() == initial_tasks_raw
    )
    prep_info = {
        "ok": prep_ok,
        "crash_rc": rc_crash,
        "mid_prepare_hook_reached": prep_mid_hook_hit,
        "next_stage_after_prepare": inspect_prep.get("next_stage"),
        "same_id_replay_ok": prep_replay_ok,
        "same_id_mutated_conflict": (mut_diag or {}).get("reason_code") == _owner.codec.ReasonCode.CONFLICT.value,
        "live_task_statuses_preserved": _owner._ac1_check_live_statuses_preserved(ws_prep),
    }
    return prep_info


def _verify_native_reserve_replay(_owner, op_id, initial_tasks_raw, ws_res, rc_res_crash, res_mid_hook_hit):
    res_replay_ok = False
    try:
        _owner.ch4_binding.reserve(ws_res, operation_id=op_id)
        res_replay_ok = True
    except _owner.codec.CodecError:
        res_replay_ok = False
    inspect_res = _owner.commit.inspect_recovery(ws_res, operation_id=op_id)
    res_ok = (
        rc_res_crash == 73
        and res_mid_hook_hit
        and res_replay_ok
        and inspect_res.get("next_stage") == "apply"
        and _owner._ac1_check_live_statuses_preserved(ws_res)
        and (ws_res / ".taskmaster/tasks/tasks.json").read_bytes() == initial_tasks_raw
    )
    res_info = {
        "ok": res_ok,
        "crash_rc": rc_res_crash,
        "mid_reserve_hook_reached": res_mid_hook_hit,
        "reserve_idempotent_replay_ok": res_replay_ok,
        "next_stage_after_reserve": inspect_res.get("next_stage"),
        "live_task_statuses_preserved": _owner._ac1_check_live_statuses_preserved(ws_res),
    }
    return res_info


def _record_native_stage_outcomes(_owner, prep_info, res_info, post_reserve_results):
    stage_results = {
        "prepare": prep_info,
        "reserve": res_info,
        "apply": post_reserve_results["apply"],
        "verify": post_reserve_results["verify"],
        "publish": post_reserve_results["publish"],
        "recover": post_reserve_results["recover"],
    }
    return stage_results


def _summarize_windows_fault_matrix(
    _owner, diagnostics, stage_results, used_real_windows_msvcrt_lock,
    used_real_child_process_termination, lock_contention_ok, lock_release_ok, lock_diag,
):
    for st_name, st_info in stage_results.items():
        if not st_info.get("ok"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                f"ac1_stage:{st_name}",
                f"stage {st_name} fault injection passed",
                st_info,
                None,
            ))

    ok = (
        used_real_windows_msvcrt_lock
        and used_real_child_process_termination
        and lock_contention_ok
        and lock_release_ok
        and len(stage_results) == 6
        and all(v.get("ok") for v in stage_results.values())
        and not diagnostics
    )
    return {
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "platform_evidence": {
            "os_name": _owner.os.name,
            "platform": _owner.platform.platform(),
            "python_version": _owner.sys.version,
            "used_real_windows_msvcrt_lock": used_real_windows_msvcrt_lock,
            "used_real_child_process_termination": used_real_child_process_termination,
            "mock_os_exception_claimed_as_windows_proof": False,
        },
        "windows_lock_contention": {
            "ok": lock_contention_ok and lock_release_ok,
            "contention_blocked": lock_contention_ok,
            "release_after_taskkill": lock_release_ok,
            "diagnostic": lock_diag,
        },
        "stages": stage_results,
        "untested_windows_boundaries": list(_owner.UNTESTED_WINDOWS_BOUNDARIES),
        "diagnostics": diagnostics,
    }


def _run_ac1_windows_fault_injection_matrix(_owner, source_root: Path) -> dict[str, Any]:
    diagnostics: list[dict[str, _owner.Any]] = []
    stage_results: dict[str, dict[str, _owner.Any]] = {}
    used_real_windows_msvcrt_lock = False
    used_real_child_process_termination = False

    if _owner.os.name != "nt":
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE,
            _owner.codec.Stage.TARGET,
            "windows_platform",
            "os.name == 'nt' for real Windows msvcrt lock and child process fault verification",
            _owner.os.name,
            None,
        ))
        return {
            "ok": False,
            "status": "blocked",
            "platform_evidence": {
                "os_name": _owner.os.name,
                "platform": _owner.platform.platform(),
                "python_version": _owner.sys.version,
                "used_real_windows_msvcrt_lock": False,
                "used_real_child_process_termination": False,
                "mock_os_exception_claimed_as_windows_proof": False,
            },
            "untested_windows_boundaries": list(_owner.UNTESTED_WINDOWS_BOUNDARIES),
            "stages": stage_results,
            "diagnostics": diagnostics,
        }

    # 1. Real Windows msvcrt.locking contention in a real child process + taskkill /F /T release
    used_real_windows_msvcrt_lock, used_real_child_process_termination, lock_contention_ok, lock_release_ok, lock_diag = _probe_windows_native_sharing(
        _owner, used_real_windows_msvcrt_lock, used_real_child_process_termination,
    )

    _check_windows_native_controls(
        _owner, diagnostics, used_real_windows_msvcrt_lock, used_real_child_process_termination,
        lock_contention_ok, lock_release_ok,
    )

    # 2. Seed base workspace, snapshot base_prepared & base_reserved via shutil.copytree,
    #    and run isolated apply/verify/publish/recover stage workspaces concurrently.
    with _owner._temp_workspace("nr410-ac1-") as ac1_tmp:
        op_id, req_rel, req_doc, initial_tasks_raw, ws_prep, rc_crash, prep_mid_hook_hit, ws_res, rc_res_crash, res_mid_hook_hit, base_reserved = _seed_native_prepare_and_reserve(
            _owner, ac1_tmp, source_root,
        )

        handles = _start_native_post_reserve_cases(_owner, ac1_tmp, op_id, req_rel, base_reserved)
        try:
            # Complete Stage 1 (prepare) checks while post-reserve stages execute in parallel
            prep_info = _verify_native_prepare_replay(
                _owner, op_id, req_rel, req_doc, initial_tasks_raw, ws_prep, rc_crash, prep_mid_hook_hit,
            )

            # Complete Stage 2 (reserve) checks
            res_info = _verify_native_reserve_replay(
                _owner, op_id, initial_tasks_raw, ws_res, rc_res_crash, res_mid_hook_hit,
            )

            post_reserve_results = _owner._collect_parallel_workers(handles, timeout_sec=240.0)
        finally:
            _owner._cleanup_parallel_workers(handles)

        stage_results = _record_native_stage_outcomes(_owner, prep_info, res_info, post_reserve_results)

    return _summarize_windows_fault_matrix(
        _owner, diagnostics, stage_results, used_real_windows_msvcrt_lock,
        used_real_child_process_termination, lock_contention_ok, lock_release_ok, lock_diag,
    )
