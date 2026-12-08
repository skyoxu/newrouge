"""Execute unit and engine test lanes under existing constraints."""

from __future__ import annotations

from pathlib import Path


def _skip_unit(m, args, summary, _persist_summary):
    summary["steps"].append(
        m._skipped_step(
            name="unit",
            reason="task_scoped_no_cs_refs_engine_only",
            cmd=["py", "-3", "scripts/python/run_dotnet.py"],
        )
    )
    if not _persist_summary():
        return False
    summary["steps"].append(
        m._skipped_step(
            name="csharp-test-conventions",
            reason="task_scoped_no_cs_refs_engine_only",
            cmd=["py", "-3", "scripts/python/check_csharp_test_conventions.py"],
        )
    )
    if not _persist_summary():
        return False
    if not args.no_coverage_report:
        summary["steps"].append(
            m._skipped_step(
                name="coverage-report",
                reason="task_scoped_no_cs_refs_engine_only",
                cmd=["reportgenerator"],
            )
        )
        if not _persist_summary():
            return False
    return True



def _unit(m, args, runtime, out_dir, run_id, summary, _persist_summary):
    hard_fail = False
    if bool(runtime["coverage_gate"]):
        m.os.environ["COVERAGE_LINES_MIN"] = str(runtime["coverage_lines_min"])
        m.os.environ["COVERAGE_BRANCHES_MIN"] = str(runtime["coverage_branches_min"])
        m.os.environ["COVERAGE_GATE_MODE"] = "hard"
    else:
        m.os.environ.pop("COVERAGE_LINES_MIN", None)
        m.os.environ.pop("COVERAGE_BRANCHES_MIN", None)
        # Keep run_dotnet in soft mode so --no-coverage-gate truly disables hard coverage failure.
        m.os.environ["COVERAGE_GATE_MODE"] = "soft"
    step = m.run_unit(
        out_dir,
        args.solution,
        args.configuration,
        run_id=run_id,
        task_id=args.task_id,
        allow_full_unit_fallback=bool(runtime["allow_full_unit_fallback"]) or bool(args.allow_full_unit_fallback),
    )
    summary["steps"].append(step)
    if not _persist_summary():
        return hard_fail, 2
    if step["rc"] != 0:
        hard_fail = True
    else:
        if bool(args.skip_csharp_test_conventions):
            summary["steps"].append(
                m._skipped_step(
                    name="csharp-test-conventions",
                    reason="disabled_by_flag",
                    cmd=["py", "-3", "scripts/python/check_csharp_test_conventions.py"],
                )
            )
            if not _persist_summary():
                return hard_fail, 2
        else:
            conventions = m.run_csharp_test_conventions(out_dir, task_id=args.task_id)
            summary["steps"].append(conventions)
            if not _persist_summary():
                return hard_fail, 2
            if conventions["rc"] != 0:
                hard_fail = True
    if not hard_fail and not args.no_coverage_report:
        cov = m.run_coverage_report(out_dir, Path(step["artifacts_dir"]))
        summary["steps"].append(cov)
        if not _persist_summary():
            return hard_fail, 2
        if cov.get("status") == "fail":
            hard_fail = True
    return hard_fail, None


def _engine(
    m, args, runtime, out_dir, run_id, task_gd_refs, godot_bin, summary, hard_fail, _persist_summary,
):
    explicit_engine_lane = args.type in ("integration", "e2e")
    should_run_engine_lane = args.type in ("integration", "e2e") or (args.type == "all" and (not args.task_id or bool(task_gd_refs)))

    if args.type in ("integration", "e2e", "all"):
        if args.type == "all" and args.task_id and not task_gd_refs:
            summary["steps"].append(
                m._skipped_step(
                    name="gdunit-hard",
                    reason="task_scoped_no_gd_refs_unit_only",
                    cmd=["py", "-3", "scripts/python/run_gdunit.py"],
                )
            )
            if not _persist_summary():
                return hard_fail, 2
            if not args.skip_smoke:
                summary["steps"].append(
                    m._skipped_step(
                        name="smoke",
                        reason="task_scoped_no_gd_refs_unit_only",
                        cmd=["py", "-3", "scripts/python/smoke_headless.py"],
                    )
                )
                if not _persist_summary():
                    return hard_fail, 2
        elif args.type == "all" and hard_fail:
            summary["steps"].append(
                m._skipped_step(
                    name="gdunit-hard",
                    reason="unit_failed_prevents_engine_lane",
                    cmd=["py", "-3", "scripts/python/run_gdunit.py"],
                )
            )
            if not _persist_summary():
                return hard_fail, 2
            if not args.skip_smoke:
                summary["steps"].append(
                    m._skipped_step(
                        name="smoke",
                        reason="unit_failed_prevents_engine_lane",
                        cmd=["py", "-3", "scripts/python/smoke_headless.py"],
                    )
                )
                if not _persist_summary():
                    return hard_fail, 2
        elif should_run_engine_lane:
            if not godot_bin:
                print("[sc-test] ERROR: --godot-bin (or env GODOT_BIN) is required for e2e/integration tests.")
                return hard_fail, 2
            step = m.run_gdunit_hard(
                out_dir,
                godot_bin,
                args.timeout_sec,
                run_id=run_id,
                task_id=args.task_id,
                require_task_scoped_refs=bool(args.task_id and (explicit_engine_lane or bool(task_gd_refs))),
            )
            summary["steps"].append(step)
            if not _persist_summary():
                return hard_fail, 2
            if step["rc"] != 0:
                hard_fail = True
            if not args.skip_smoke:
                smoke = m.run_smoke(out_dir, godot_bin, args.smoke_scene, task_id=args.task_id, strict=bool(runtime["smoke_strict"]))
                summary["steps"].append(smoke)
                if not _persist_summary():
                    return hard_fail, 2
                if smoke["rc"] != 0:
                    hard_fail = True
    return hard_fail, None
