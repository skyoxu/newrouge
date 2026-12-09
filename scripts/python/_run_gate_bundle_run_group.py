"""Execute gate groups and write their retained summaries."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_gate(m, mode, item, out_dir, repo_root, task_files):
    name = str(item["name"])
    cmd = m._resolve_gate_command(name, [str(x) for x in item["cmd"]], out_dir)
    log_path = out_dir / f"{name}.log"

    skip_reason = m._skip_reason_for_gate(name, repo_root=repo_root, task_files=task_files, mode=mode)
    if skip_reason:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        skip_text = f"[gate-bundle] SKIP mode={mode} gate={name} reason={skip_reason}\n"
        log_path.write_text(skip_text, encoding="utf-8")
        m._safe_print(skip_text, end="")
        return {
            "name": name, "rc": 0, "command": cmd, "log": str(log_path).replace("\\", "/"),
            "skipped": True, "skip_reason": skip_reason,
        }
    m._safe_print(f"[gate-bundle] START mode={mode} gate={name}")
    if name == "b_route_runtime_deterministic":
        rc, output = _run_runtime_gate(m, cmd, log_path, repo_root)
    else:
        rc, output = m._run_command(cmd, log_path)
    if output:
        m._safe_print(output, end="" if output.endswith("\n") else "\n")
    m._safe_print(f"[gate-bundle] END mode={mode} gate={name} rc={rc}")
    result = {
        "name": name,
        "rc": rc,
        "command": cmd,
        "log": str(log_path).replace("\\", "/"),
    }
    if name == "b_route_runtime_deterministic":
        result["test_selectors"] = list(m.B_ROUTE_RUNTIME_DETERMINISTIC_TESTS)
        result["execution_scope"] = "offline_synthetic_protocols_only"
    return result


def _run_runtime_gate(m, cmd, log_path, repo_root):
    environment = m.os.environ.copy()
    paths = [repo_root / "scripts/python", repo_root / "scripts/python/tests",
             repo_root / "scripts/sc", repo_root]
    environment.update({
        "PYTHONPATH": m.os.pathsep.join(str(path) for path in paths),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NEWROGUE_CODEX_REASONING_EFFORT": "high",
        "NEWROGUE_B_ROUTE_FIXTURE_REASONING_EFFORT": "high",
    })
    if environment.get("BR_TIKTOKEN_CACHE_DIR"):
        environment["TIKTOKEN_CACHE_DIR"] = environment["BR_TIKTOKEN_CACHE_DIR"]
    if environment.get("BR_TEST_TEMP"):
        tmp = environment["BR_TEST_TEMP"]
        environment.update({"TEMP": tmp, "TMP": tmp, "ADOPTION_TEST_TEMP": tmp, "FROZEN_READER_TEST_TEMP": tmp})
    workers = int((environment.get("BR_RUNTIME_WORKERS") or "1").strip() or "1")
    shard = (environment.get("BR_RUNTIME_SHARD") or "").strip()
    if workers > 1 or shard:
        try:
            from _run_gate_bundle_parallel import run_b_route_parallel
        except ImportError:
            from scripts.python._run_gate_bundle_parallel import run_b_route_parallel
        rc, output = run_b_route_parallel(cmd, log_path, environment, workers=workers, shard=shard)
    else:
        rc, output = m._run_command(cmd, log_path, environment=environment)
    return rc, output



def _record_soft_gate_warnings(m, out_dir, gate_results, summary):
    failed_gates = [g["name"] for g in gate_results if int(g["rc"]) != 0]
    warning_summary = {
        "failed_gates": failed_gates,
        "failed_count": len(failed_gates),
        "is_warning": len(failed_gates) > 0,
    }
    summary["warning_summary"] = warning_summary
    warning_path = out_dir / "warning-summary.json"
    warning_path.write_text(
        m.json.dumps(warning_summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if failed_gates:
        print(
            f"GATE_BUNDLE_SOFT_WARNING failed={len(failed_gates)} "
            f"gates={','.join(failed_gates)} out={str(warning_path).replace('\\', '/')}"
        )
        if m.os.getenv("GITHUB_ACTIONS", "").lower() == "true":
            print(
                f"::warning title=Soft Gate Failures::"
                f"{len(failed_gates)} soft gates failed: {', '.join(failed_gates)}"
            )
    else:
        print(
            f"GATE_BUNDLE_SOFT_WARNING failed=0 out={str(warning_path).replace('\\', '/')}"
        )


def _soft_gate_commands(m, task_files: list[str], stability_template_hard: bool) -> list[dict[str, Any]]:
    commands = [
        {
            "name": "task_contract_test_matrix",
            "cmd": [
                "py",
                "-3",
                "scripts/python/generate_task_contract_test_matrix.py",
                "--task-views",
                *task_files,
            ],
        },
    ]
    if not stability_template_hard:
        commands.append(m._acceptance_stability_gate(task_files))
    return commands


def _append_github_step_summary(m, mode: str, summary: dict[str, Any], out_dir: Path) -> None:
    if mode != "soft":
        return

    step_summary = m.os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if not step_summary:
        return

    failed_gates = [g["name"] for g in summary.get("gates", []) if int(g.get("rc", 1)) != 0]
    lines = [
        "## Gate Bundle Soft Summary",
        f"- status: `{summary.get('status')}`",
        f"- failed: `{summary.get('failed')}/{summary.get('total')}`",
        f"- output: `{str((out_dir / 'summary.json')).replace('\\', '/')}`",
        f"- failed_gates: `{', '.join(failed_gates) if failed_gates else 'none'}`",
        "",
    ]

    step_path = m.Path(step_summary)
    step_path.parent.mkdir(parents=True, exist_ok=True)
    with step_path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def _run_group(
    m,
    mode: str,
    commands: list[dict[str, Any]],
    strict_soft: bool,
    out_dir: Path,
    run_id: str,
    repo_root: Path,
    task_files: list[str],
) -> tuple[int, dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)

    gate_results: list[dict[str, Any]] = []
    failed = 0

    for item in commands:
        result = _run_gate(m, mode, item, out_dir, repo_root, task_files)
        if result["rc"] != 0:
            failed += 1
        gate_results.append(result)
    exit_code = 0 if (failed == 0 or (mode == "soft" and not strict_soft)) else 1

    summary = {
        "ts": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "action": "gate-bundle",
        "run_id": run_id,
        "out_dir": str(out_dir).replace("\\", "/"),
        "mode": mode,
        "strict_soft": strict_soft,
        "total": len(gate_results),
        "failed": failed,
        "skipped": sum(1 for item in gate_results if item.get("skipped")),
        "status": "ok" if exit_code == 0 else "fail",
        "gates": gate_results,
    }

    if mode == "soft":
        _record_soft_gate_warnings(m, out_dir, gate_results, summary)
    (out_dir / "summary.json").write_text(
        m.json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    m._append_github_step_summary(mode, summary, out_dir)

    print(
        f"GATE_BUNDLE status={summary['status']} mode={mode} "
        f"failed={failed}/{len(gate_results)} out={str((out_dir / 'summary.json')).replace('\\', '/')}"
    )
    return exit_code, summary
