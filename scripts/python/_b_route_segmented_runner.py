"""Bounded parallel execution helper for prepared Stage-6b segmented adoption reviews.

Keeps model process invocation strictly outside the offline _b_route_adoption_review
subject/proof owner while executing independent prepared segment turns concurrently.
"""
from __future__ import annotations

import base64
import concurrent.futures
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import subprocess
import threading
import time
from typing import Any

import _b_route_adoption_review as review
import _b_route_codec as codec
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_segmented_runner_evidence as seg_ev
from _mvg_capability_checkpoint import coordinator_lock
from _mvg_capability_selection import resolve_3b_max_workers

FLAGS = {"formal_adoption": False, "readiness": False, "runtime_verified": False}


def _terminate_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False, timeout=15,
            )
        except (subprocess.TimeoutExpired, OSError):
            pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=5)
    except (subprocess.TimeoutExpired, OSError):
        pass


def _terminate_active_procs(active_procs: set[subprocess.Popen[bytes]], procs_lock: threading.Lock) -> None:
    with procs_lock:
        running = list(active_procs)
    for proc in running:
        _terminate_tree(proc)


def _select_provider_key(root_path: Path, operation_id: str, runner: str | None) -> str:
    if runner is None or str(runner).strip().lower() in {"", "auto"}:
        script_name = review._selected_review_runner_script(root_path)
        return "google" if script_name == "gemini_isolated_model_runner.py" else "openai"
    token = str(runner).strip()
    lowered, leaf = token.lower(), Path(token).name.lower()
    if lowered in {"codex", "codex-cli", "openai"} or leaf == "codex_isolated_model_runner.py":
        return "openai"
    if lowered in {"gemini", "gemini-cli", "google"} or leaf == "gemini_isolated_model_runner.py":
        return "google"
    raise seg_ev.diag_error(
        codec.ReasonCode.INVALID_ARGUMENT, codec.Stage.BUNDLE, operation_id,
        "official Plane-B isolated runner (codex or gemini)", token,
    )


@contextmanager
def _execution_locks(root_path: Path, operation_id: str, scope_ids: Any, lock_dir: Path, home: str):
    """Hold business scope leases plus the operation coordinator lock for the whole Stage-6b run."""
    with ExitStack() as stack:
        try:
            stack.enter_context(
                op_scope.business_guard(root_path, scope_ids, operation_id=operation_id, review_only=True)
            )
            if not lock_dir.is_dir():
                raise FileNotFoundError(str(lock_dir))
            stack.enter_context(coordinator_lock(lock_dir))
        except codec.CodecError:
            raise
        except Exception as exc:
            raise seg_ev.conflict(
                operation_id, "exclusive Stage-6b business scope lease and coordinator lock",
                f"{type(exc).__name__}: {exc}"[:400], home,
            ) from exc
        yield


def _segment_already_valid(
    root_path: Path, workspace: Path, seg: dict[str, Any], expected_cmd: list[str],
    provider_key: str, exec_path: Path, out_path: Path, *,
    subject: dict[str, Any] | None = None, seen_threads: set[str] | None = None,
    seen_turns: set[str] | None = None, expected_segment_model: str | None = None,
) -> bool:
    return (
        seg_ev.validate_reusable_segment(
            root_path, workspace, seg, expected_cmd, provider_key, exec_path, out_path,
            subject=subject, seen_threads=seen_threads, seen_turns=seen_turns,
            expected_segment_model=expected_segment_model,
        )
        is not None
    )


def _prepare_segment_jobs(
    root_path: Path, operation_id: str, subject: dict[str, Any], home: str,
    expected_plan: dict[str, Any], provider_key: str, ledger: dict[str, Any], *, resume: bool,
) -> tuple[list[str], list[dict[str, Any]]]:
    reused_segments: list[str] = []
    pending_jobs: list[dict[str, Any]] = []
    seen_threads: set[str] = set()
    seen_turns: set[str] = set()
    expected_segment_model: str | None = None
    for slot_index, seg in enumerate(expected_plan["segments"]):
        sid = seg["segment_id"]
        seg_rel = f"{home}/s/{sid}"
        workspace = review.path(root_path, f"{seg_rel}/w")
        prompt_path = review.path(root_path, f"{seg_rel}/w/p.txt")
        schema_path = review.path(root_path, f"{seg_rel}/w/s.json")
        req_path = review.path(root_path, f"{seg_rel}/req.txt")
        if (
            not prompt_path.is_file() or not schema_path.is_file() or not req_path.is_file()
            or prompt_path.read_bytes() != seg["prompt_bytes"]
            or schema_path.read_bytes() != seg["schema_bytes"]
            or req_path.read_bytes() != seg["request_bytes"]
        ):
            raise seg_ev.diag_error(
                codec.ReasonCode.INPUT_STALE, codec.Stage.CONTENT, operation_id,
                "exact prepared segment prompt/schema/request bytes", seg_rel, seg_rel,
            )
        allowed_cmds = review._allowed_runner_commands_for_workspace(
            workspace, prompt_name="p.txt", output_name="o.json", schema_name="s.json"
        )
        cmd = list(allowed_cmds[provider_key])
        exec_path = review.path(root_path, f"{seg_rel}/exec.json")
        out_path = review.path(root_path, f"{seg_rel}/w/o.json")
        intent_path = review.path(root_path, f"{seg_rel}/dispatch-intent.json")
        action, info = seg_ev.classify_segment_state(
            root_path, workspace, seg, operation_id=operation_id, plan_digest=expected_plan["plan_digest"],
            seg_rel=seg_rel, expected_cmd=cmd, provider_key=provider_key, exec_path=exec_path,
            out_path=out_path, intent_path=intent_path, ledger=ledger, resume=resume, subject=subject,
            seen_threads=seen_threads, seen_turns=seen_turns, expected_segment_model=expected_segment_model,
        )
        if action == "reuse":
            reused_segments.append(sid)
            if expected_segment_model is None and info is not None:
                expected_segment_model = info["model"]
            continue
        pending_jobs.append({
            "sid": sid, "slot_index": slot_index, "seg_rel": seg_rel, "workspace": workspace,
            "exec_path": exec_path, "out_path": out_path, "intent_path": intent_path, "cmd": cmd,
        })
    return reused_segments, pending_jobs


def _settle_segment_process(
    proc: subprocess.Popen[bytes], stdout_bytes: bytes, stderr_bytes: bytes, *,
    elapsed: float, job: dict[str, Any], ctx: dict[str, Any], intent: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    sid, seg_rel = job["sid"], job["seg_rel"]
    exec_path, out_path, intent_path = job["exec_path"], job["out_path"], job["intent_path"]
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    stderr_text = stderr_bytes.decode("utf-8", errors="replace")
    try:
        if os.path.lexists(out_path):
            inventory.no_reparse(out_path)
        if os.path.lexists(exec_path):
            inventory.no_reparse(exec_path)
    except ValueError as exc:
        with ctx["ledger_lock"]:
            seg_ev.update_dispatch_outcome(
                ctx["ledger_path"], ctx["ledger"], intent_path, intent, status="failed_execution", detail=str(exc)
            )
        raise seg_ev.conflict(
            ctx["operation_id"], "reparse-free segment capture files", str(exc), f"{seg_rel}/exec.json"
        ) from exc
    if proc.returncode != 0 or not out_path.is_file():
        status = "interrupted_unknown" if ctx["stop_event"].is_set() else "failed_execution"
        detail = (stderr_text or stdout_text or f"returncode={proc.returncode}").strip()[:400]
        with ctx["ledger_lock"]:
            seg_ev.update_dispatch_outcome(
                ctx["ledger_path"], ctx["ledger"], intent_path, intent, status=status, detail=detail
            )
        raise seg_ev.diag_error(
            codec.ReasonCode.IDENTITY_UNPROVABLE, codec.Stage.BUNDLE, ctx["operation_id"],
            f"successful isolated runner completion for segment {sid}", detail, f"{seg_rel}/exec.json",
        )
    execution = {
        "command": job["cmd"], "status": "completed", "returncode": int(proc.returncode),
        "runner_dispatch_count": 1, "active_elapsed_seconds": elapsed,
        "stdout": stdout_text, "stdout_base64": base64.b64encode(stdout_bytes).decode("ascii"),
    }
    exec_raw, out_raw = review.raw(execution), out_path.read_bytes()
    seg_ev.atomic_write_bytes(exec_path, exec_raw)
    with ctx["ledger_lock"]:
        seg_ev.update_dispatch_outcome(
            ctx["ledger_path"], ctx["ledger"], intent_path, intent, status="completed",
            exec_sha256=codec.raw_digest(exec_raw), output_sha256=codec.raw_digest(out_raw),
        )
    return sid, execution


def _execute_one_segment(job: dict[str, Any], ctx: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    sid, seg_rel, intent_path = job["sid"], job["seg_rel"], job["intent_path"]
    with ctx["ledger_lock"]:
        if ctx["stop_event"].is_set():
            raise concurrent.futures.CancelledError("aborted_before_dispatch")
        intent = seg_ev.record_dispatch_reservation(
            ctx["ledger_path"], ctx["ledger"], intent_path, operation_id=ctx["operation_id"],
            plan_digest=ctx["plan_digest"], sid=sid, provider=ctx["provider_key"],
            command=job["cmd"], slot_index=job["slot_index"], intent_rel=f"{seg_rel}/dispatch-intent.json",
        )
    t0 = time.monotonic()
    proc = subprocess.Popen(
        job["cmd"], cwd=str(job["workspace"]), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=False, env=ctx["base_env"], creationflags=ctx["creationflags"],
    )
    with ctx["procs_lock"]:
        ctx["active_procs"].add(proc)
    try:
        stdout_bytes, stderr_bytes = proc.communicate(timeout=ctx["timeout_sec"])
    except subprocess.TimeoutExpired as exc:
        _terminate_tree(proc)
        with ctx["ledger_lock"]:
            seg_ev.update_dispatch_outcome(
                ctx["ledger_path"], ctx["ledger"], intent_path, intent,
                status="unknown_timeout", detail="timeout_expired",
            )
        raise seg_ev.diag_error(
            codec.ReasonCode.IDENTITY_UNPROVABLE, codec.Stage.BUNDLE, ctx["operation_id"],
            f"segment {sid} completed within {ctx['timeout_sec']}s", "timeout_expired", f"{seg_rel}/exec.json",
        ) from exc
    except BaseException as exc:
        _terminate_tree(proc)
        with ctx["ledger_lock"]:
            seg_ev.update_dispatch_outcome(
                ctx["ledger_path"], ctx["ledger"], intent_path, intent,
                status="interrupted_unknown", detail=type(exc).__name__,
            )
        raise
    finally:
        with ctx["procs_lock"]:
            ctx["active_procs"].discard(proc)
    return _settle_segment_process(
        proc, stdout_bytes, stderr_bytes, elapsed=round(max(0.0, time.monotonic() - t0), 6),
        job=job, ctx=ctx, intent=intent,
    )


def _run_pending_jobs(pending_jobs: list[dict[str, Any]], *, workers: int, ctx: dict[str, Any]) -> list[str]:
    if not pending_jobs:
        return []
    pool_size = min(workers, len(pending_jobs))
    if pool_size == 1:
        return [_execute_one_segment(job, ctx)[0] for job in pending_jobs]
    outcomes: dict[str, tuple[str, Any]] = {}
    first_error: Exception | None = None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=pool_size)
    future_map: dict[Any, str] = {}
    try:
        future_map = {pool.submit(_execute_one_segment, job, ctx): job["sid"] for job in pending_jobs}
        for fut in concurrent.futures.as_completed(future_map):
            sid = future_map[fut]
            try:
                outcomes[sid] = ("ok", fut.result())
            except concurrent.futures.CancelledError:
                continue
            except Exception as exc:
                outcomes[sid] = ("err", exc)
                if first_error is None:
                    first_error = exc
                ctx["stop_event"].set()
                for other in future_map:
                    other.cancel()
                _terminate_active_procs(ctx["active_procs"], ctx["procs_lock"])
    except BaseException:
        ctx["stop_event"].set()
        for other in future_map:
            other.cancel()
        _terminate_active_procs(ctx["active_procs"], ctx["procs_lock"])
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    pool.shutdown(wait=True, cancel_futures=True)
    if first_error is not None:
        raise first_error
    return [job["sid"] for job in pending_jobs if job["sid"] in outcomes and outcomes[job["sid"]][0] == "ok"]


def _run_locked(
    root_path: Path, operation_id: str, subject: dict[str, Any], home: str, *,
    runner: str | None, workers: int, timeout_sec: int, resume: bool,
) -> dict[str, Any]:
    plan_rel, expected_plan = seg_ev.load_verified_plan(root_path, operation_id, subject, home)
    provider_key = _select_provider_key(root_path, operation_id, runner)
    ledger_rel = f"{home}/segmented-dispatch-ledger.json"
    ledger_path = review.path(root_path, ledger_rel)
    segments = expected_plan["segments"]
    ledger = seg_ev.load_or_init_dispatch_ledger(
        ledger_path, operation_id=operation_id, plan_digest=expected_plan["plan_digest"],
        provider=provider_key, segment_count=len(segments), ledger_rel=ledger_rel,
    )
    reused_segments, pending_jobs = _prepare_segment_jobs(
        root_path, operation_id, subject, home, expected_plan, provider_key, ledger, resume=resume
    )
    ctx = {
        "operation_id": operation_id, "plan_digest": expected_plan["plan_digest"],
        "provider_key": provider_key, "timeout_sec": timeout_sec,
        "base_env": {
            **os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1", "NEWROGUE_CODEX_REASONING_EFFORT": "high",
            **({"NEWROGUE_GEMINI_REASONING_EFFORT": "high"} if provider_key == "google" else {}),
        },
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        "ledger_path": ledger_path, "ledger": ledger, "ledger_lock": threading.Lock(),
        "stop_event": threading.Event(), "active_procs": set(), "procs_lock": threading.Lock(),
    }
    executed_segments = _run_pending_jobs(pending_jobs, workers=workers, ctx=ctx)
    return {
        "status": "review_executed", "operation_id": operation_id, "segmented_review": True,
        "plan_ref": plan_rel, "plan_digest": expected_plan["plan_digest"],
        "dispatch_ledger_ref": ledger_rel if ledger_path.is_file() else None,
        "logical_calls_reserved": len(ledger["slots"]), "provider": provider_key, "max_workers": workers,
        "segment_count": len(segments), "executed_segments": executed_segments,
        "reused_segments": reused_segments, **FLAGS,
    }


def run_prepared_adoption_segments(
    root: Path | str, operation_id: str, *, runner: str | None = None,
    max_workers: int | None = None, timeout_sec: int = 900, resume: bool = False,
) -> dict[str, Any]:
    """Execute prepared Stage-6b adoption review segments with bounded concurrency."""
    codec.validate_json_value(operation_id)
    codec.validate_business_id(operation_id)
    workers = resolve_3b_max_workers(max_workers)
    if type(timeout_sec) is not int or timeout_sec < 1:
        raise ValueError("invalid_timeout_sec")
    if type(resume) is not bool:
        raise ValueError("invalid_resume_flag")
    root_path = Path(root).resolve()
    pre_subject = review.read_subject(root_path, operation_id)
    home = review.location(operation_id)
    try:
        scope_ids = pre_subject["preview"]["scope_ids"]
    except (KeyError, TypeError) as exc:
        raise seg_ev.diag_error(
            codec.ReasonCode.IDENTITY_UNPROVABLE, codec.Stage.CONTENT, operation_id,
            "prepared adoption subject preview.scope_ids", type(exc).__name__, home,
        ) from exc
    with _execution_locks(root_path, operation_id, scope_ids, review.path(root_path, home), home):
        locked_subject = review.read_subject(root_path, operation_id)
        locked_scopes = (
            locked_subject.get("preview", {}).get("scope_ids")
            if isinstance(locked_subject, dict) and isinstance(locked_subject.get("preview"), dict) else None
        )
        if locked_scopes != scope_ids:
            raise seg_ev.diag_error(
                codec.ReasonCode.INPUT_STALE, codec.Stage.CONTENT, operation_id,
                "unchanged prepared adoption subject scope_ids across lock acquisition", locked_scopes, home,
            )
        return _run_locked(
            root_path, operation_id, locked_subject, home,
            runner=runner, workers=workers, timeout_sec=timeout_sec, resume=resume,
        )
