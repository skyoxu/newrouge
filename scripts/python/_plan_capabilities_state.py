#!/usr/bin/env python3
"""Constants, run state, identity, workspace, and preflight helpers for Capability planning."""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


RUN_SCHEMA = "newrouge.capability-planning-run.v1"
DEFAULT_RUN_ROOT = Path("logs/ci/capability-planning")
FORMAL_CAPABILITIES = Path("docs/planning/semantic-topology/capabilities.v1.json")
FORMAL_SELECTION = Path("docs/planning/semantic-topology/capability-selection.v1.json")
FORMAL_EDGES = Path("docs/planning/semantic-topology/topology-edges.v1.json")
FORMAL_MANIFEST = Path("docs/planning/semantic-topology/topology-manifest.v1.json")
TASK_VIEWS = (
    Path(".taskmaster/tasks/tasks_back.json"),
    Path(".taskmaster/tasks/tasks_gameplay.json"),
)


def _manifest_artifact_sha(cap: Any, path: Path) -> str:
    """Return a Git-newline-stable identity for text topology artifacts."""
    return cap.normalized_file_sha(path)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _run_dir(cap: Any, root: Path, run_id: str) -> Path:
    return root / cap.DEFAULT_RUN_ROOT / run_id


def _load_run(cap: Any, root: Path, run_id: str) -> tuple[Path, dict[str, Any]]:
    path = cap._run_dir(root, run_id) / "run.json"
    payload = cap.load_json(path, {})
    if payload.get("schema_version") != cap.RUN_SCHEMA:
        raise ValueError(f"missing or invalid Capability planning run: {run_id}")
    return path, payload


def _repository_identity(cap: Any, root: Path) -> dict[str, Any]:
    try:
        revision = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"],
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout
        return {
            "revision": revision,
            "workspace_dirty": bool(status.strip()),
            "workspace_status_sha256": cap.text_sha(status),
        }
    except (OSError, subprocess.SubprocessError):
        return {
            "revision": None,
            "workspace_dirty": None,
            "workspace_status_sha256": None,
        }


def _copy_analysis(run_dir: Path, workspace: Path) -> None:
    target = workspace / "analysis-input"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(run_dir / "analysis-input", target)


def _budget(state: dict[str, Any]) -> dict[str, Any]:
    value = state.get("budget")
    if not isinstance(value, dict):
        raise ValueError("Capability planning budget state is missing")
    return value


def _candidate_record(state: dict[str, Any], label: str) -> dict[str, Any]:
    records = state.setdefault("candidate_attempts", {})
    row = records.get(label)
    if not isinstance(row, dict) or "attempts" not in row:
        row = {"attempts": [], "valid_attempt": None, "final_meta": None}
        records[label] = row
    return row


def _candidate_retry_mode(errors: list[str]) -> str:
    """Choose whether a failed candidate can be repaired from its parsed JSON.

    Transport, parsing, and model-identity failures do not establish a trustworthy
    candidate artifact. Deterministic schema/accounting failures do, so the next
    isolated session may use that artifact as a narrowly scoped repair seed.
    """
    clean_markers = (
        "runner_or_output_failure:",
        "analysis_identity_mismatch",
        "actual_model_identity_missing",
        "actual_model_mismatch:",
    )
    if any(any(str(error).startswith(marker) for marker in clean_markers) for error in errors):
        return "clean"
    return "repair"


def _classify_runner_error(errors: list[str]) -> str | None:
    """Return a stable machine category without replacing human diagnostics."""
    text = " ".join(str(value) for value in errors).casefold()
    if "synthesis-time budget exhausted" in text:
        return "runner_synthesis_timeout"
    if "runner_input_too_large" in text:
        return "runner_input_too_large"
    if "runner_context_budget_exceeded" in text:
        return "runner_context_budget_exceeded"
    if "timed out" in text or "timeout" in text:
        return "runner_timeout"
    if "not valid json" in text or "invalid_json" in text:
        return "invalid_model_json"
    if "actual_model_identity_missing" in text:
        return "model_identity_missing"
    if "actual_model_mismatch" in text:
        return "model_identity_mismatch"
    if any(str(value).startswith("runner_or_output_failure:") for value in errors):
        return "runner_transport_or_output"
    return None


def _latest_candidate_attempt_path(run_dir: Path, label: str, attempts: list[dict[str, Any]]) -> Path | None:
    """Return the most recent parsed candidate artifact for a failed attempt."""
    for row in reversed(attempts):
        attempt_no = row.get("attempt")
        if isinstance(attempt_no, int):
            path = run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.json"
            if path.is_file():
                return path
    return None


def _valid_candidate_reusable(
    cap: Any,
    run_dir: Path,
    state: dict[str, Any],
    label: str,
    *,
    prompt_sha: str,
    runner_info: dict[str, Any],
) -> bool:
    record = cap._candidate_record(state, label)
    meta = record.get("final_meta")
    path = run_dir / "candidates" / f"{label}.json"
    return (
        isinstance(meta, dict)
        and not meta.get("validation_errors")
        and meta.get("analysis_identity_sha256") == state.get("analysis_identity_sha256")
        and meta.get("prompt_sha256") == prompt_sha
        and meta.get("runner_contract_model") == runner_info.get("model")
        and path.is_file()
        and meta.get("output_sha256") == cap.file_sha(path)
    )


def _preflight_model_input(
    cap: Any,
    run_path: Path,
    state: dict[str, Any],
    *,
    runner: Path,
    runner_info: dict[str, Any],
    workspace: Path,
    prompt_path: Path,
    output: Path,
    stage: str,
    output_schema: Path | None = None,
) -> None:
    """Deterministic input errors spend no model attempt or activity reservation."""
    if runner_info.get("supports_input_preflight") is not True:
        return
    prefix = [sys.executable, str(runner)] if runner.suffix.lower() == ".py" else [str(runner)]
    command = [
        *prefix, "--preflight", "--workspace", str(workspace),
        "--prompt-file", str(prompt_path), "--output", str(output),
    ]
    if output_schema is not None:
        command.extend(["--output-schema", str(output_schema)])
    result = subprocess.run(
        command,
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    if result.returncode:
        detail = (result.stdout or result.stderr).strip()
        error_type = next(
            (kind for kind in (
                "runner_input_too_large",
                "runner_context_budget_exceeded",
                "capability_input_integrity_",
            ) if kind in detail),
            "input_preflight_failed",
        )
        state.update(
            phase=stage + "-blocked",
            error_type=error_type,
            stop_reason="Capability input preflight failed: " + detail,
        )
        cap.atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
