"""Run the selected gate bundle mode."""

from __future__ import annotations


def _build_parser(m):
    parser = m.argparse.ArgumentParser(description="Run grouped hard/soft gates.")
    parser.add_argument(
        "--mode",
        choices=["hard", "soft", "all", "b-route-runtime"],
        default="all",
        help="Bundle mode: hard | soft | all | b-route-runtime (offline controls only)",
    )
    parser.add_argument(
        "--strict-soft",
        action="store_true",
        help="When mode=soft/all, return non-zero if any soft gate fails",
    )
    parser.add_argument(
        "--delivery-profile",
        default=None,
        choices=m.DELIVERY_PROFILE_CHOICES,
        help="Delivery profile (default: env DELIVERY_PROFILE or fast-ship).",
    )
    parser.add_argument(
        "--task-links-max-warnings",
        type=int,
        default=None,
        help=(
            "Hard fail threshold for check_tasks_all_refs warnings. "
            "-1 disables this budget gate. Default reads TASK_LINKS_MAX_WARNINGS env, then delivery profile."
        ),
    )
    parser.add_argument(
        "--stability-template-hard",
        action="store_true",
        help=(
            "Move acceptance_stability_template from soft gates into hard gates. "
            "Default keeps it in soft gates."
        ),
    )
    parser.add_argument(
        "--task-files",
        nargs="*",
        default=[
            ".taskmaster/tasks/tasks_back.json",
            ".taskmaster/tasks/tasks_gameplay.json",
        ],
        help="Task view files passed to contract-related gates",
    )
    parser.add_argument(
        "--out-dir",
        default="",
        help="Optional output directory root. Default: logs/ci/<YYYY-MM-DD>/gate-bundle/runs/<run-id>",
    )
    parser.add_argument(
        "--run-id",
        default="",
        help="Optional run id. Default auto-derived from CI env vars or local timestamp.",
    )
    parser.add_argument(
        "--retention-days",
        type=int,
        default=14,
        help="Keep gate-bundle runs for at most N days (default: 14).",
    )
    parser.add_argument(
        "--max-runs-per-day",
        type=int,
        default=20,
        help="Keep at most N run directories per day (default: 20).",
    )
    parser.add_argument(
        "--skip-prune-runs",
        action="store_true",
        help="Skip post-run cleanup for gate-bundle/runs retention.",
    )
    return parser



def _run_bundle_mode(m, args, hard_commands, soft_commands, out_root, run_id):
    if args.mode == "b-route-runtime":
        rc, _ = m._run_group("b-route-runtime", [m._b_route_runtime_gate()], args.strict_soft,
                           out_root, run_id, m.Path.cwd().resolve(), [])
    elif args.mode == "hard":
        rc, _ = m._run_group("hard", hard_commands, args.strict_soft, out_root / "hard", run_id, m.Path.cwd().resolve(), list(args.task_files))
    elif args.mode == "soft":
        rc, _ = m._run_group("soft", soft_commands, args.strict_soft, out_root / "soft", run_id, m.Path.cwd().resolve(), list(args.task_files))
    else:
        hard_rc, hard_summary = m._run_group("hard", hard_commands, args.strict_soft, out_root / "hard", run_id, m.Path.cwd().resolve(), list(args.task_files))
        soft_rc, soft_summary = m._run_group("soft", soft_commands, args.strict_soft, out_root / "soft", run_id, m.Path.cwd().resolve(), list(args.task_files))

        combined = {
            "ts": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
            "action": "gate-bundle",
            "run_id": run_id,
            "out_dir": str(out_root).replace("\\", "/"),
            "mode": "all",
            "hard": hard_summary,
            "soft": soft_summary,
            "status": "ok" if hard_rc == 0 and soft_rc == 0 else "fail",
        }
        combined_path = out_root / "summary.json"
        combined_path.write_text(m.json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(
            f"GATE_BUNDLE status={combined['status']} mode=all "
            f"hard_failed={hard_summary['failed']} soft_failed={soft_summary['failed']} "
            f"out={str(combined_path).replace('\\', '/')}"
        )
        rc = 0 if combined["status"] == "ok" else 1
    return rc



def _prune_gate_runs(m, args, out_root, run_id):
    prune = m.prune_gate_bundle_runs(
        m.Path("logs") / "ci",
        retention_days=args.retention_days,
        max_runs_per_day=args.max_runs_per_day,
        keep_run_id=run_id,
    )
    prune_path = out_root / "prune-summary.json"
    prune_path.parent.mkdir(parents=True, exist_ok=True)
    prune_path.write_text(m.json.dumps(prune, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        "GATE_BUNDLE_PRUNE "
        f"deleted={prune['deleted_count']} failed={prune['failed_count']} "
        f"out={str(prune_path).replace('\\', '/')}"
    )


def main(m) -> int:
    m._configure_console_streams()
    env_task_links_budget = -1
    try:
        env_task_links_budget = int((m.os.getenv("TASK_LINKS_MAX_WARNINGS", "") or "-1").strip())
    except ValueError:
        env_task_links_budget = -1

    args = _build_parser(m).parse_args()
    task_links_max_warnings = args.task_links_max_warnings
    if task_links_max_warnings is None and env_task_links_budget >= 0:
        task_links_max_warnings = env_task_links_budget
    runtime = m.resolve_gate_bundle_runtime(
        delivery_profile=args.delivery_profile,
        task_links_max_warnings=task_links_max_warnings,
        stability_template_hard=bool(args.stability_template_hard),
    )
    m.os.environ["DELIVERY_PROFILE"] = str(runtime["delivery_profile"])

    if args.retention_days < 0:
        print("GATE_BUNDLE status=fail reason=invalid-retention-days")
        return 2
    if args.max_runs_per_day < 1:
        print("GATE_BUNDLE status=fail reason=invalid-max-runs-per-day")
        return 2

    run_id = args.run_id.strip() if isinstance(args.run_id, str) else ""
    if not run_id:
        run_id = m._default_run_id()

    if args.out_dir:
        out_root = m.Path(args.out_dir)
    else:
        out_root = m._default_out_root(run_id)

    hard_commands = m._hard_gate_commands_with_options(
        args.task_files,
        bool(runtime["stability_template_hard"]),
        int(runtime["task_links_max_warnings"]),
    )
    soft_commands = m._soft_gate_commands(args.task_files, bool(runtime["stability_template_hard"]))

    rc: int
    rc = _run_bundle_mode(m, args, hard_commands, soft_commands, out_root, run_id)
    if not args.skip_prune_runs:
        _prune_gate_runs(m, args, out_root, run_id)
    return rc
