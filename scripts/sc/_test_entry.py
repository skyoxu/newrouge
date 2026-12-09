"""Validate the test environment, apply gates and persist the summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def main(m) -> int:
    args = m.build_parser().parse_args()
    if bool(args.self_check):
        return m._run_self_check(args)

    if not _check_task_scope(m, args):
        return 2
    return _run(m, args)


def _check_task_scope(m, args):
    if args.task_id is not None:
        import re as _re
        import sys

        python_scripts_dir = str(Path(m.__file__).resolve().parents[1] / "python")
        if python_scripts_dir not in sys.path:
            sys.path.insert(0, python_scripts_dir)
        import _b_route_chapter6_gate as _ch6_gate

        raw_arg_tid = str(args.task_id)
        if _re.fullmatch(r"^[1-9][0-9]*(\.[1-9][0-9]*)?$", raw_arg_tid, _re.ASCII) is None:
            print("[sc-test] ERROR: --task-id must be an ASCII positive integer.")
            return False
        raw_tid = raw_arg_tid.split(".", 1)[0]
        gate_res = _ch6_gate.enforce_internal_script_gate(
            m.repo_root(),
            raw_tid,
            consumer="sc_test",
        )
        if not gate_res.get("ok"):
            print(_ch6_gate.format_gate_block_message("sc-test", gate_res))
            return False
    return True



def _run(m, args):
    runtime = m.resolve_test_runtime(
        delivery_profile=args.delivery_profile,
        security_profile=args.security_profile,
        no_coverage_gate=bool(args.no_coverage_gate),
    )
    m.os.environ["DELIVERY_PROFILE"] = str(runtime["delivery_profile"])
    m.os.environ["SECURITY_PROFILE"] = str(runtime["security_profile"])
    out_dir = m.ci_dir("sc-test")
    run_id = str(args.run_id or "").strip() or m.uuid.uuid4().hex
    run_date = m.today_str()
    m.write_text(out_dir / "run_id.txt", run_id + "\n")
    m.os.environ["SC_TEST_RUN_ID"] = run_id
    m.os.environ["SC_TEST_DATE"] = run_date
    godot_bin = args.godot_bin or m.os.environ.get("GODOT_BIN")

    summary: dict[str, Any] = {
        "cmd": "sc-test",
        "run_id": run_id,
        "type": args.type,
        "solution": args.solution,
        "configuration": args.configuration,
        "status": "fail",
        "steps": [],
    }
    task_root_id = m._normalize_task_root_id(args.task_id)
    if task_root_id:
        summary["task_id"] = task_root_id
    schema_error_log = out_dir / "summary-schema-validation-error.log"

    try:
        m._validate_planned_runtime_summary(
            run_id=run_id,
            args=args,
            task_root_id=task_root_id,
            include_coverage_report=not bool(args.no_coverage_report),
        )
    except m.SummarySchemaError as exc:
        m.write_text(schema_error_log, f"{exc}\n")
        m.write_json(out_dir / "summary.invalid.json", summary)
        print(f"[sc-test] ERROR: planned summary schema validation failed. details={schema_error_log}")
        return 2


    def _persist_summary():
        return _persist(m, out_dir, summary, schema_error_log)

    hard_fail = False
    if not _persist_summary():
        return 2

    task_cs_refs = m._task_scoped_cs_refs(task_id=args.task_id) if args.task_id else []
    task_gd_refs = m._task_scoped_gdunit_refs(task_id=args.task_id, tests_project=m.repo_root() / "Tests.Godot") if args.task_id else []
    task_scoped_engine_only = bool(args.task_id and args.type == "all" and not task_cs_refs and bool(task_gd_refs))


    if args.type in ("unit", "all"):
        if task_scoped_engine_only:
            if not m._lanes._skip_unit(m, args, summary, _persist_summary):
                return 2
        else:
            hard_fail, status = m._lanes._unit(m, args, runtime, out_dir, run_id, summary, _persist_summary)
            if status:
                return status
    hard_fail, status = m._lanes._engine(m, args, runtime, out_dir, run_id, task_gd_refs, godot_bin, summary,
                                       hard_fail, _persist_summary)
    if status:
        return status
    summary["status"] = "ok" if not hard_fail else "fail"
    if not _persist_summary():
        return 2
    print(f"SC_TEST status={summary['status']} out={out_dir}")
    return 0 if not hard_fail else 1


def _persist(m, out_dir, summary, schema_error_log):
    try:
        m.validate_sc_test_summary(summary)
    except m.SummarySchemaError as exc:
        m.write_text(schema_error_log, f"{exc}\n")
        m.write_json(out_dir / "summary.invalid.json", summary)
        print(f"[sc-test] ERROR: summary schema validation failed. details={schema_error_log}")
        return False
    invalid_summary_path = out_dir / "summary.invalid.json"
    if schema_error_log.exists():
        schema_error_log.unlink(missing_ok=True)
    if invalid_summary_path.exists():
        invalid_summary_path.unlink(missing_ok=True)
    m.write_json(out_dir / "summary.json", summary)
    return True
