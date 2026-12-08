"""Resolve gate settings and invoke individual commands."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _b_route_runtime_gate(m) -> dict[str, Any]:
    python = m.os.environ.get("BR_PYTHON") or m.sys.executable
    return {
        "name": "b_route_runtime_deterministic",
        "cmd": [python, "-B", "-m", "unittest",
                *m.B_ROUTE_RUNTIME_DETERMINISTIC_TESTS, "-v"],
    }


def _configure_console_streams(m) -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(m.sys, stream_name, None)
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            continue


def _safe_print(m, text: str, *, end: str) -> None:
    try:
        print(text, end=end)
        return
    except UnicodeEncodeError:
        pass

    stream = getattr(m.sys, "stdout", None)
    encoding = getattr(stream, "encoding", None) or "utf-8"
    rendered = text.encode(encoding, errors="replace").decode(encoding, errors="replace")
    print(rendered, end=end)


def _existing_task_files(m, task_files: list[str], repo_root: Path) -> list[str]:
    existing: list[str] = []
    for item in task_files:
        candidate = (repo_root / str(item)).resolve()
        if candidate.exists() and candidate.is_file():
            existing.append(str(item))
    return existing


def _skip_reason_for_gate(m, name: str, *, repo_root: Path, task_files: list[str], mode: str) -> str | None:
    if name == "b_route_runtime_deterministic" and mode == "hard" and m.os.environ.get("BR_SKIP_B_ROUTE_IN_HARD", "").strip() == "1":
        return "delegated_to_b_route_hard_gate_matrix"
    existing_task_files = m._existing_task_files(task_files, repo_root)
    if name in m.TASK_FILE_DEPENDENT_GATES and not existing_task_files:
        return "missing_task_files"
    if name == "contract_interface_docs" and not (repo_root / m.CONTRACT_INTERFACES_DIR).exists():
        return "missing_contract_interfaces_dir"
    if name == "prd_gdd_semantic_consistency" and not (repo_root / m.PRD_GDD_CONSISTENCY_CONFIG).exists():
        return "missing_prd_gdd_consistency_config"
    return None


def _today(m) -> str:
    return m.dt.date.today().strftime("%Y-%m-%d")


def _default_run_id(m) -> str:
    gh_run = m.os.getenv("GITHUB_RUN_ID", "").strip()
    gh_attempt = m.os.getenv("GITHUB_RUN_ATTEMPT", "").strip()
    if gh_run:
        return f"gh-{gh_run}" + (f"-a{gh_attempt}" if gh_attempt else "")

    ci_pipeline = m.os.getenv("CI_PIPELINE_ID", "").strip()
    if ci_pipeline:
        return f"ci-{ci_pipeline}"

    build_id = m.os.getenv("BUILD_BUILDID", "").strip()
    if build_id:
        return f"build-{build_id}"

    ts = m.dt.datetime.now(m.dt.timezone.utc).strftime("%H%M%S-%f")
    return f"local-{ts}-{m.os.getpid()}"


def _default_out_root(m, run_id: str) -> Path:
    return m.Path("logs") / "ci" / m._today() / "gate-bundle" / "runs" / run_id


def resolve_gate_bundle_runtime(
    m,
    *,
    delivery_profile: str | None,
    task_links_max_warnings: int | None,
    stability_template_hard: bool,
) -> dict[str, Any]:
    resolved_delivery_profile = m.resolve_delivery_profile(delivery_profile)
    defaults = m.profile_gate_bundle_defaults(resolved_delivery_profile)
    resolved_task_links_max_warnings = task_links_max_warnings
    if resolved_task_links_max_warnings is None:
        resolved_task_links_max_warnings = int(defaults.get("task_links_max_warnings", -1) or -1)
    resolved_stability_template_hard = bool(stability_template_hard or defaults.get("stability_template_hard", False))
    return {
        "delivery_profile": resolved_delivery_profile,
        "task_links_max_warnings": int(resolved_task_links_max_warnings),
        "stability_template_hard": resolved_stability_template_hard,
    }


def _resolve_gate_command(m, name: str, cmd: list[str], out_dir: Path) -> list[str]:
    resolved = [str(x) for x in cmd]
    if name in {"backfill_semantic_review_tier", "validate_semantic_review_tier"}:
        summary_name = "backfill-semantic-review-tier-summary.json" if name == "backfill_semantic_review_tier" else "validate-semantic-review-tier-summary.json"
        if "--summary-path" not in resolved:
            resolved.extend(["--summary-path", str((out_dir / summary_name)).replace("\\", "/")])
    if name == "task_contract_test_matrix":
        out_json = str((out_dir / "task-contract-test-matrix.json")).replace("\\", "/")
        out_md = str((out_dir / "task-contract-test-matrix.md")).replace("\\", "/")
        if "--out-json" not in resolved:
            resolved.extend(["--out-json", out_json])
        if "--out-md" not in resolved:
            resolved.extend(["--out-md", out_md])
    if name == "check_tasks_all_refs_warning_budget":
        out_json = str((out_dir / "check-tasks-all-refs-summary.json")).replace("\\", "/")
        if "--summary-out" not in resolved:
            resolved.extend(["--summary-out", out_json])
    return resolved


def _run_command(m, cmd: list[str], log_path: Path, *, environment: dict[str, str] | None) -> tuple[int, str]:
    proc = m.subprocess.run(
        cmd,
        stdout=m.subprocess.PIPE,
        stderr=m.subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
        env=environment,
    )
    output = proc.stdout or ""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(output, encoding="utf-8")
    return proc.returncode, output
