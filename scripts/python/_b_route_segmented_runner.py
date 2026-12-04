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
import uuid

import _b_route_adoption_review as review
import _b_route_codec as codec
import _b_route_operation_scope as op_scope
from _mvg_capability_checkpoint import coordinator_lock
from _planning_execution_binding import receipt_from, validate_execution

FLAGS = {"formal_adoption": False, "readiness": False, "runtime_verified": False}


def resolve_3b_max_workers(explicit: int | None = None) -> int:
    """Resolve bounded worker concurrency (1..8), defaulting to 1 when unset."""
    if explicit is not None:
        if type(explicit) is not int or explicit < 1 or explicit > 8:
            raise ValueError("invalid_max_workers")
        return explicit
    raw = os.environ.get("NEWROGUE_3B_MAX_WORKERS", "").strip()
    if not raw:
        return 1
    if not (raw.isascii() and raw.isdigit()):
        raise ValueError("invalid_max_workers")
    value = int(raw)
    if value < 1 or value > 8:
        raise ValueError("invalid_max_workers")
    return value


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def _terminate_tree(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
            timeout=15,
        )
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def _select_provider_key(root_path: Path, operation_id: str, runner: str | None) -> str:
    if runner is None or str(runner).strip().lower() in {"", "auto"}:
        script_name = review._selected_review_runner_script(root_path)
        return "google" if script_name == "gemini_isolated_model_runner.py" else "openai"
    token = str(runner).strip()
    lowered = token.lower()
    leaf = Path(token).name.lower()
    if lowered in {"codex", "codex-cli", "openai"} or leaf == "codex_isolated_model_runner.py":
        return "openai"
    if lowered in {"gemini", "gemini-cli", "google"} or leaf == "gemini_isolated_model_runner.py":
        return "google"
    raise codec.CodecError(
        codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.BUNDLE,
            operation_id,
            "official Plane-B isolated runner (codex or gemini)",
            token,
        )
    )


def _conflict(operation_id: str, expected: str, actual: Any, resume_ref: str | None = None) -> codec.CodecError:
    return codec.CodecError(
        codec.Diagnostic(
            codec.ReasonCode.CONFLICT,
            codec.Stage.TARGET,
            operation_id,
            expected,
            actual,
            resume_ref,
        )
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
            raise _conflict(
                operation_id,
                "exclusive Stage-6b business scope lease and coordinator lock",
                f"{type(exc).__name__}: {exc}"[:400],
                home,
            ) from exc
        yield


def _no_reparse_tree(path: Path) -> None:
    """Reject any symlink/junction/reparse point anywhere under path before removal."""
    import _b_route_inventory as inventory

    inventory.no_reparse(path)
    if path.is_dir():
        for child in path.iterdir():
            _no_reparse_tree(child)


def _remove_stray_workspace_entries(workspace: Path, operation_id: str, seg_rel: str) -> None:
    """Remove only stray, reparse-free scratch entries; never follow Windows junctions."""
    import shutil

    if not workspace.is_dir():
        return
    for item in list(workspace.iterdir()):
        if item.name in {"p.txt", "s.json", "o.json"}:
            continue
        try:
            _no_reparse_tree(item)
        except ValueError as exc:
            raise _conflict(
                operation_id,
                "reparse-free segment workspace scratch entries",
                str(exc),
                seg_rel,
            ) from exc
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink(missing_ok=True)


def _segment_already_valid(
    root_path: Path,
    workspace: Path,
    seg: dict[str, Any],
    expected_cmd: list[str],
    provider_key: str,
    exec_path: Path,
    out_path: Path,
) -> bool:
    try:
        import _b_route_inventory as inventory

        inventory.no_reparse(exec_path)
        inventory.no_reparse(out_path)
    except ValueError:
        return False
    if not (exec_path.is_file() and out_path.is_file()):
        return False
    try:
        import jsonschema

        execution = codec.strict_json_loads(exec_path.read_bytes())
        if type(execution) is not dict or execution.get("command") != expected_cmd:
            return False
        output_bytes = out_path.read_bytes()
        receipt = receipt_from(execution)
        expected_model = review._expected_review_model(provider_key, root_path)
        validate_execution(
            workspace,
            execution,
            receipt,
            expected_model,
            output_bytes,
            prompt=seg["request_text"],
            schema=seg["schema"],
            require_runtime=True,
            expected_reasoning_effort="high",
        )
        verdict_val = codec.strict_json_loads(output_bytes)
        if list(jsonschema.Draft202012Validator(seg["schema"]).iter_errors(verdict_val)):
            return False
        return True
    except Exception:
        return False


def run_prepared_adoption_segments(
    root: Path | str,
    operation_id: str,
    *,
    runner: str | None = None,
    max_workers: int | None = None,
    timeout_sec: int = 900,
    resume: bool = False,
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
    subject = review.read_subject(root_path, operation_id)
    home = review.location(operation_id)
    try:
        scope_ids = subject["preview"]["scope_ids"]
    except (KeyError, TypeError) as exc:
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                codec.Stage.CONTENT,
                operation_id,
                "prepared adoption subject preview.scope_ids",
                type(exc).__name__,
                home,
            )
        ) from exc
    with _execution_locks(root_path, operation_id, scope_ids, review.path(root_path, home), home):
        return _run_locked(
            root_path,
            operation_id,
            subject,
            home,
            runner=runner,
            workers=workers,
            timeout_sec=timeout_sec,
            resume=resume,
        )


def _run_locked(
    root_path: Path,
    operation_id: str,
    subject: dict[str, Any],
    home: str,
    *,
    runner: str | None,
    workers: int,
    timeout_sec: int,
    resume: bool,
) -> dict[str, Any]:
    plan_rel = home + "/segmented-plan.json"
    plan_path = review.path(root_path, plan_rel)
    if not plan_path.is_file():
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.FILE_NOT_FOUND,
                codec.Stage.PATH,
                operation_id,
                "prepared segmented adoption plan",
                plan_rel,
                plan_rel,
            )
        )

    plan_raw = plan_path.read_bytes()
    plan_doc = codec.strict_json_loads(plan_raw)
    expected_plan = review.build_segmented_adoption_plan(subject)
    if (
        type(plan_doc) is not dict
        or plan_raw != review.raw(expected_plan["plan_record"])
        or plan_doc.get("plan_digest") != expected_plan["plan_digest"]
    ):
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                operation_id,
                expected_plan["plan_digest"],
                plan_doc.get("plan_digest") if isinstance(plan_doc, dict) else None,
                plan_rel,
            )
        )

    provider_key = _select_provider_key(root_path, operation_id, runner)
    base_env = dict(os.environ)
    base_env["PYTHONIOENCODING"] = "utf-8"
    base_env["PYTHONUNBUFFERED"] = "1"
    base_env["PYTHONDONTWRITEBYTECODE"] = "1"
    base_env["NEWROGUE_CODEX_REASONING_EFFORT"] = "high"
    if provider_key == "google":
        base_env["NEWROGUE_GEMINI_REASONING_EFFORT"] = "high"

    segments = expected_plan["segments"]
    reused_segments: list[str] = []
    pending_jobs: list[tuple[dict[str, Any], Path, Path, Path, list[str]]] = []

    for seg in segments:
        sid = seg["segment_id"]
        seg_rel = f"{home}/s/{sid}"
        workspace = review.path(root_path, f"{seg_rel}/w")
        prompt_path = review.path(root_path, f"{seg_rel}/w/p.txt")
        schema_path = review.path(root_path, f"{seg_rel}/w/s.json")
        req_path = review.path(root_path, f"{seg_rel}/req.txt")
        if (
            not prompt_path.is_file()
            or not schema_path.is_file()
            or not req_path.is_file()
            or prompt_path.read_bytes() != seg["prompt_bytes"]
            or schema_path.read_bytes() != seg["schema_bytes"]
            or req_path.read_bytes() != seg["request_bytes"]
        ):
            raise codec.CodecError(
                codec.Diagnostic(
                    codec.ReasonCode.INPUT_STALE,
                    codec.Stage.CONTENT,
                    operation_id,
                    "exact prepared segment prompt/schema/request bytes",
                    seg_rel,
                    seg_rel,
                )
            )
        allowed_cmds = review._allowed_runner_commands_for_workspace(
            workspace, prompt_name="p.txt", output_name="o.json", schema_name="s.json"
        )
        cmd = list(allowed_cmds[provider_key])
        exec_path = review.path(root_path, f"{seg_rel}/exec.json")
        out_path = review.path(root_path, f"{seg_rel}/w/o.json")
        if os.path.lexists(exec_path) or os.path.lexists(out_path):
            if not resume:
                raise _conflict(
                    operation_id,
                    "clean segment workspace or explicit resume=True",
                    seg_rel,
                    f"{seg_rel}/exec.json",
                )
            if _segment_already_valid(root_path, workspace, seg, cmd, provider_key, exec_path, out_path):
                reused_segments.append(sid)
                continue
            # ADR-0039: existing but invalid/partial/tampered captures are preserved byte-for-byte.
            raise _conflict(
                operation_id,
                "valid reusable segment capture (exec.json + w/o.json); invalid evidence is preserved, never deleted",
                "tampered_corrupt_or_partial_segment_capture",
                f"{seg_rel}/exec.json",
            )
        if resume:
            _remove_stray_workspace_entries(workspace, operation_id, seg_rel)
        pending_jobs.append((seg, workspace, exec_path, out_path, cmd))

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    active_procs: set[subprocess.Popen[str]] = set()
    procs_lock = threading.Lock()

    def _run_one(job: tuple[dict[str, Any], Path, Path, Path, list[str]]) -> tuple[str, dict[str, Any]]:
        seg, workspace, exec_path, out_path, cmd = job
        sid = seg["segment_id"]
        t0 = time.monotonic()
        proc = subprocess.Popen(
            cmd,
            cwd=str(workspace),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=base_env,
            creationflags=creationflags,
        )
        with procs_lock:
            active_procs.add(proc)
        try:
            stdout_text, stderr_text = proc.communicate(timeout=timeout_sec)
        except subprocess.TimeoutExpired as exc:
            _terminate_tree(proc)
            raise codec.CodecError(
                codec.Diagnostic(
                    codec.ReasonCode.IDENTITY_UNPROVABLE,
                    codec.Stage.BUNDLE,
                    operation_id,
                    f"segment {sid} completed within {timeout_sec}s",
                    "timeout_expired",
                    f"{home}/s/{sid}/exec.json",
                )
            ) from exc
        except BaseException:
            _terminate_tree(proc)
            raise
        finally:
            with procs_lock:
                active_procs.discard(proc)
        elapsed = round(max(0.0, time.monotonic() - t0), 6)
        if proc.returncode != 0 or not out_path.is_file():
            detail = (stderr_text or stdout_text or f"returncode={proc.returncode}").strip()[:400]
            raise codec.CodecError(
                codec.Diagnostic(
                    codec.ReasonCode.IDENTITY_UNPROVABLE,
                    codec.Stage.BUNDLE,
                    operation_id,
                    f"successful isolated runner completion for segment {sid}",
                    detail,
                    f"{home}/s/{sid}/exec.json",
                )
            )
        execution = {
            "command": cmd,
            "status": "completed",
            "returncode": int(proc.returncode),
            "runner_dispatch_count": 1,
            "active_elapsed_seconds": elapsed,
            "stdout": stdout_text,
            "stdout_base64": base64.b64encode(stdout_text.encode("utf-8")).decode("ascii"),
        }
        _atomic_write_bytes(exec_path, review.raw(execution))
        return sid, execution

    executed_segments: list[str] = []
    if pending_jobs:
        pool_size = min(workers, len(pending_jobs))
        if pool_size == 1:
            for job in pending_jobs:
                sid, _exec_doc = _run_one(job)
                executed_segments.append(sid)
        else:
            outcomes: dict[str, tuple[str, Any]] = {}
            pool = concurrent.futures.ThreadPoolExecutor(max_workers=pool_size)
            future_map: dict[Any, str] = {}
            try:
                future_map = {pool.submit(_run_one, job): job[0]["segment_id"] for job in pending_jobs}
                for fut, sid in future_map.items():
                    try:
                        outcomes[sid] = ("ok", fut.result())
                    except concurrent.futures.CancelledError:
                        continue
                    except Exception as exc:
                        outcomes[sid] = ("err", exc)
                        # Early hard failure: never start queued segment turns.
                        for other in future_map:
                            other.cancel()
            except BaseException:
                # KeyboardInterrupt/SystemExit: cancel queued turns and kill running child trees.
                for other in future_map:
                    other.cancel()
                with procs_lock:
                    running = list(active_procs)
                for proc in running:
                    _terminate_tree(proc)
                pool.shutdown(wait=True, cancel_futures=True)
                raise
            pool.shutdown(wait=True, cancel_futures=True)
            for job in pending_jobs:
                sid = job[0]["segment_id"]
                if sid in outcomes and outcomes[sid][0] == "err":
                    raise outcomes[sid][1]
            for job in pending_jobs:
                sid = job[0]["segment_id"]
                if sid in outcomes:
                    executed_segments.append(sid)

    return {
        "status": "review_executed",
        "operation_id": operation_id,
        "segmented_review": True,
        "plan_ref": plan_rel,
        "plan_digest": expected_plan["plan_digest"],
        "provider": provider_key,
        "max_workers": workers,
        "segment_count": len(segments),
        "executed_segments": executed_segments,
        "reused_segments": reused_segments,
        **FLAGS,
    }
