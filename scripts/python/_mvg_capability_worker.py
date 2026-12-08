"""Private candidate lifecycles with coordinator-owned durable dispatch reservations."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid

from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json, parse_model_json
from _mvg_worker_lifetime import worker_lifetime

SCHEMA = "newrouge.mvg-capability-worker.v1"


def _read_mailbox_json(path: Path) -> dict:
    """Retry transient Windows sharing locks right after atomic rename."""
    attempts = 9 if os.name == "nt" else 1
    for idx in range(attempts):
        try:
            return load_json(path)
        except PermissionError:
            if idx + 1 >= attempts:
                raise
            time.sleep(0.02)
    raise PermissionError(str(path))


def write_output_schema(path, value, *, compact=False):
    """Write identical JSON values; compact only the versioned review carrier."""
    if not compact:
        atomic_json(path, value)
        return
    from _b_route_codec import validate_json_value
    validate_json_value(value)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write((json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class Mailbox:
    def __init__(self, directory, identity, timeout=60):
        self.directory, self.identity, self.timeout = directory, identity, timeout
        self.sequence = 0
        self.reservation = None
        self._lock = threading.Lock()
        self._local = threading.local()

    def request(self, kind, **payload):
        with self._lock:
            self.sequence += 1
            seq = self.sequence
            stem = str(seq)
            atomic_json(self.directory / (stem + ".request.json"), {
                "identity": self.identity, "sequence": seq, "kind": kind, **payload})
            deadline = time.monotonic() + self.timeout
            target = self.directory / (stem + ".response.json")
            while time.monotonic() < deadline:
                if target.is_file():
                    response = _read_mailbox_json(target)
                    if response.get("identity") != self.identity or response.get("sequence") != seq:
                        raise ValueError("worker_mailbox_response_identity_changed")
                    if response.get("error"):
                        from _mvg_capability_append import RunBudgetExhausted, AppendBudgetExhausted
                        error = response["error"]
                        if error["type"] == "RunBudgetExhausted":
                            raise RunBudgetExhausted(error["detail"])
                        if error["type"] == "AppendBudgetExhausted":
                            raise AppendBudgetExhausted(error["detail"])
                        if error["type"] == "SlicePauseRequested":
                            from _mvg_capability_append import SlicePauseRequested
                            raise SlicePauseRequested(error["detail"])
                        raise ValueError(error["detail"])
                    value = response.get("value")
                    if kind == "reserve":
                        self.reservation = value
                        self._local.reservation = value
                    return value
                time.sleep(.025)
            raise RuntimeError("worker_coordinator_mailbox_timeout")


def runner_invoke(root, run_dir, state, workspace, config, mailbox):
    """A fresh runner sandbox sees only this call's complete relevant payload."""
    import shutil
    import plan_mvg as pm
    from _mvg_capability_generation import preflight_dispatch, dispatch_request_identity
    runner = Path(config["runner"])
    from _b_route_planning_runtime import enabled as is_3b
    if is_3b(state):
        from _b_route_planning_runtime import descriptor
        descriptor(state)
        if file_sha(runner) != config.get("runner_sha256"):
            raise ValueError("b_route_runner_identity_changed")

    def invoke(prompt, attempt, *, output_name, output_schema_path, output_schema, before_dispatch=None):
        name = Path(output_name)
        sandbox = workspace / "llm-sandbox" / f"attempt-{attempt}" / name.with_suffix("").as_posix().replace("/", "-")
        # Pure request preflight may already have created this sandbox. A model
        # output would indicate an attempted reuse, which is never permitted.
        sandbox.mkdir(parents=True, exist_ok=True)
        output = sandbox / name.name
        if output.exists():
            raise ValueError("worker_model_output_already_exists")
        compact_schema = False
        if is_3b(state):
            from _b_route_planning_runtime import INDEXED_REVIEW
            compact_schema = output_schema.get("properties", {}).get("schema_version", {}).get("const") == INDEXED_REVIEW
        write_output_schema(output_schema_path, output_schema, compact=compact_schema)
        schema = sandbox / "output-schema.json"
        shutil.copyfile(output_schema_path, schema)
        stem = name.with_suffix("").as_posix().replace("/", "-")
        prompt_path = sandbox / f"prompt-{attempt}-{stem}.txt"
        prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
        pm._validate_input_freshness(root, run_dir, state)
        preflight_dispatch(runner, workspace=sandbox, prompt_path=prompt_path, output_path=output,
                           output_schema=schema, timeout_sec=config["timeout_sec"])
        request = dispatch_request_identity(run_dir, runner, workspace=sandbox, prompt_path=prompt_path,
            output_path=output, output_schema=schema, attempt=attempt)
        binding_path = workspace / f"execution-binding-{attempt}-{stem}.json"
        host_path = workspace / f"host-execution-{attempt}-{stem}.json"
        if is_3b(state):
            from _b_route_planning_runtime import prepare_dispatch
            request, actual_payload, measurement = prepare_dispatch(root, run_dir, state, runner, sandbox,
                prompt_path, schema, output, attempt, binding_path, timeout_sec=config["timeout_sec"])
        local_state = getattr(mailbox, "_local", None)
        # A fresh thread must never inherit a sibling thread's shared mailbox reservation.
        previous_reservation = (getattr(local_state, "reservation", None)
                                if local_state is not None else mailbox.reservation)
        if before_dispatch:
            returned_reservation = before_dispatch(request_identity=request)
            if is_3b(state) and isinstance(returned_reservation, dict):
                mailbox.reservation = returned_reservation
                if local_state is not None:
                    local_state.reservation = returned_reservation
        reservation = (getattr(local_state, "reservation", None)
                       if local_state is not None else mailbox.reservation)
        if not isinstance(reservation, dict) or reservation is previous_reservation:
            raise ValueError("worker_dispatch_requires_parent_reservation")
        dispatch_timeout = reservation.get("request_identity", {}).get("timeout_sec", config["timeout_sec"])
        try:
            if is_3b(state):
                from _b_route_planning_runtime import require_live_high
                require_live_high(state, runner)
            receipt = pm.run_isolated_model(runner, workspace=sandbox, prompt_path=prompt_path,
                output_path=output, output_schema=schema, timeout_sec=dispatch_timeout,
                **({"execution_log": host_path, "model_request_budget": 1,
                    **({"wall_timeout_sec": dispatch_timeout} if state["planning_runtime"]["planner"] == "capabilities" else {}),
                    "suppress_bytecode": True} if is_3b(state) else {}))
            binding = None
            if is_3b(state):
                from _b_route_planning_runtime import capture_binding
                binding = capture_binding(sandbox, prompt_path, schema, output, actual_payload, measurement,
                    host_path, config["backend_info"], receipt)
                atomic_json(binding_path, binding)
            parse_model_json(output)
            outcome = {"status": "completed", "completed_at_utc": pm.now(),
                "error_type": None, "output_sha256": file_sha(output),
                **({"active_elapsed_seconds": binding["host_execution"]["active_elapsed_seconds"]} if is_3b(state) else {})}
        except Exception as exc:
            mailbox.request("outcome", reservation_id=reservation["reservation_id"], outcome={
                "status": "failed", "completed_at_utc": pm.now(),
                "error_type": pm.classify_review_error(exc), "error_class": type(exc).__name__,
                **({"active_elapsed_seconds": failure_elapsed(host_path)} if is_3b(state) else {})})
            raise
        mailbox.request("outcome", reservation_id=reservation["reservation_id"], outcome=outcome)
        return output, {"attempt": attempt, "invocation": reservation, "backend": config["backend"],
            "backend_info": config["backend_info"], "runner": runner.as_posix(), "returncode": 0, "receipt": receipt,
            **({"execution_binding": binding} if is_3b(state) else {})}
    return invoke


def failure_elapsed(host_path):
    """Missing or malformed host evidence is unknown, never measured zero."""
    import math
    try:
        host = load_json(host_path, {})
        value = host.get("active_elapsed_seconds") if type(host) is dict else None
    except (OSError, ValueError, TypeError):
        return None
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def execute(job_path):
    from _mvg_capability_generation import generate_append
    job = load_json(job_path)
    binding = job["identity"]
    if job.get("schema_version") != SCHEMA or canonical_sha(job["input"]) != binding:
        raise ValueError("worker_job_identity_changed")
    data = job["input"]
    root, run_dir, workspace = (Path(data[key]) for key in ("root", "run_dir", "workspace"))
    mailbox = Mailbox(job_path.parent / "mailbox", binding)
    state = data["state"]
    from _b_route_3b_segmented_runtime import is_segmented_state, slice_pause_guard
    pause_cb = (lambda: mailbox.request("check_pause")) if is_segmented_state(state) else None
    with slice_pause_guard(pause_cb):
        result = generate_append(root, state, workspace,
            invoke_factory=lambda target: runner_invoke(root, run_dir, state, target, data["runner"], mailbox),
            before_call=lambda phase, request_identity=None: mailbox.request("reserve", phase=phase,
                request_identity=request_identity),
            checkpoint=lambda progress: atomic_json(job_path.parent / "progress.json", {
                "status": progress["status"], "total_invocations": progress["total_invocations"]}),
            scope_index=data["scope_index"], accepted_seed=data["accepted_seed"],
            selected_records=data["selected_records"],
            cost_budget=lambda phase, **kwargs: mailbox.request("cost", phase=phase, **kwargs),
            replacement=(lambda **kwargs: mailbox.request("replacement", **kwargs))
                if data["state"].get("input_stage") == "3b" else None)
    # Intermediate drafts and model conversations never cross this boundary.
    output = {"schema_version": SCHEMA, "identity": binding, "pid": os.getpid(),
        "status": result["status"], "total_invocations": result["total_invocations"],
        "errors": result.get("errors", [])}
    if result["status"] == "admitted":
        output["artifacts"] = {name: file_sha(workspace / name) for name in (
            "proposal.json", "admission-review.json", "admission-execution.json")}
    atomic_json(job_path.parent / "result.json", output)


def _cleanup_candidate(process, job, job_dir, flags, *, primary_error, cleanup_timeout=10):
    """Reap only this owned child; independent failures share one cleanup deadline."""
    deadline = time.monotonic() + cleanup_timeout
    failures = []
    def attempt(stage, action):
        try:
            action()
        except BaseException as error:
            failures.append({"stage": stage, "type": type(error).__name__, "detail": str(error)})
    def remaining():
        return max(0, deadline - time.monotonic())
    attempt("stdin_close", process.stdin.close)
    def stop_tree():
        if process.poll() is None and os.name == "nt":
            budget = remaining()
            if budget <= 0:
                raise TimeoutError("worker cleanup deadline exhausted before taskkill")
            result = subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
                check=False, timeout=budget)
            if result.returncode and process.poll() is None:
                raise RuntimeError("worker taskkill failed:" + str(result.returncode))
    attempt("taskkill", stop_tree)
    def kill_if_running():
        if process.poll() is None:
            process.kill()
    attempt("kill", kill_if_running)
    if job is not None:
        attempt("job_close", job.close)
    # wait(timeout=0) is still a nonblocking reap when the cleanup budget expires.
    attempt("wait", lambda: process.wait(timeout=remaining()))
    if not failures:
        return
    diagnostic = {"schema_version": "newrouge.mvg-worker-host-cleanup.v1",
        "pid": process.pid, "primary_error": None if primary_error is None else
            {"type": type(primary_error).__name__, "detail": str(primary_error)},
        "failures": failures}
    attempt("diagnostic_save", lambda: atomic_json(job_dir / "worker-cleanup.json", diagnostic))
    note = "worker_cleanup: " + json.dumps(diagnostic, ensure_ascii=False)
    if primary_error is not None:
        BaseException.add_note(primary_error, note)
        return
    error = RuntimeError("candidate_worker_cleanup_failed")
    BaseException.add_note(error, note)
    raise error


def run_candidate(job_dir, data, *, reserve, cost_budget, outcome, inline=None, replacement=None, timeout_sec=None, should_pause=None, child_env=None):
    """Run a real OS child; the optional inline callable is a unit-test seam.

    child_env adds explicit overrides (for example NEWROGUE_3B_MAX_WORKERS="1" for
    concurrent candidates) without mutating the coordinator's global os.environ.
    """
    if child_env is not None and (type(child_env) is not dict or any(
            type(k) is not str or type(v) is not str for k, v in child_env.items())):
        raise ValueError("worker_child_env_invalid")
    deadline = time.monotonic() + timeout_sec if timeout_sec is not None else None
    job_dir.mkdir(parents=True, exist_ok=False)
    identity = canonical_sha(data)
    job_path = job_dir / "job.json"
    atomic_json(job_path, {"schema_version": SCHEMA, "identity": identity, "input": data})
    mailbox = job_dir / "mailbox"
    mailbox.mkdir()
    sequence = 1
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with (job_dir / "worker.log").open("w", encoding="utf-8") as log, worker_lifetime() as job:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--job", str(job_path), "--start-gate"],
            cwd=data["workspace"], stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.PIPE,
            env={**os.environ, **(child_env or {}), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}, creationflags=flags)
        try:
            if job is not None:
                job.assign(process)
            atomic_json(job_dir / "process.json", {"pid": process.pid, "identity": identity})
            # EOF before assignment makes the child exit without dispatch. Once
            # released, the entire descendant tree is owned by the Job Object.
            process.stdin.write(b"start\n")
            process.stdin.close()
            while True:
                if deadline is not None and time.monotonic() >= deadline:
                    atomic_json(job_dir / "lifecycle-timeout.json", {"status": "deadline_exhausted",
                        "pid": process.pid, "identity": identity, "timeout_sec": timeout_sec,
                        "next_mailbox_sequence": sequence, "dispatch_outcome": "unknown_if_reserved"})
                    raise TimeoutError("candidate_worker_deadline_exhausted:" + str(job_dir))
                request_path = mailbox / (str(sequence) + ".request.json")
                if request_path.is_file():
                    request = _read_mailbox_json(request_path)
                    if request.get("identity") != identity or request.get("sequence") != sequence:
                        raise ValueError("worker_mailbox_request_identity_changed")
                    response = {"identity": identity, "sequence": sequence}
                    try:
                        kind = request["kind"]
                        if kind == "reserve":
                            value = reserve(request["phase"], request.get("request_identity"))
                        elif kind == "cost":
                            value = cost_budget(request["phase"], known_evidence_calls=request["known_evidence_calls"])
                        elif kind == "replacement" and replacement is not None:
                            value = replacement(context=request["context"], issue=request["issue"])
                        elif kind == "outcome":
                            value = outcome(request["reservation_id"], request["outcome"])
                        elif kind == "check_pause":
                            value = bool(should_pause()) if should_pause is not None else False
                        else:
                            raise ValueError("worker_mailbox_request_kind_invalid")
                        response["value"] = value
                    except (OSError, ValueError, RuntimeError) as exc:
                        response["error"] = {"type": type(exc).__name__, "detail": str(exc)}
                    atomic_json(mailbox / (str(sequence) + ".response.json"), response)
                    sequence += 1
                    continue
                if process.poll() is not None:
                    break
                time.sleep(.025)
            if process.returncode:
                raise RuntimeError("candidate_worker_failed:" + str(process.returncode) + ":" + str(job_dir))
            result = load_json(job_dir / "result.json")
            if (result.get("schema_version") != SCHEMA or result.get("identity") != identity
                    or result.get("pid") != process.pid):
                raise ValueError("candidate_worker_result_identity_changed")
            workspace = Path(data["workspace"])
            if result.get("status") == "admitted":
                expected = {name: file_sha(workspace / name) for name in (
                    "proposal.json", "admission-review.json", "admission-execution.json")}
                if result.get("artifacts") != expected:
                    raise ValueError("candidate_worker_artifacts_changed")
                result["accepted"] = load_json(workspace / "proposal.json")
            return result
        finally:
            _cleanup_candidate(process, job, job_dir, flags, primary_error=sys.exc_info()[1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--start-gate", action="store_true")
    args = parser.parse_args()
    if not args.start_gate or sys.stdin.buffer.readline() == b"start\n":
        execute(args.job)
