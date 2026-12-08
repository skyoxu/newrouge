"""Parse resume CLI arguments and record selected outputs."""

from __future__ import annotations

import argparse


def build_parser(m) -> argparse.ArgumentParser:
    parser = m.argparse.ArgumentParser(
        description=(
            "Build a task-scoped recovery summary after live B-route InputSet, Chapter 5 readiness, "
            "Stage-5 obligations, and Task/dependency eligibility revalidation."
        )
    )
    parser.add_argument("--repo-root", default=str(m.REPO_ROOT))
    parser.add_argument("--task-id", default="", help="Taskmaster task id.")
    parser.add_argument("--run-id", default="", help="Optional run id filter.")
    parser.add_argument("--latest", default="", help="Optional latest.json path.")
    parser.add_argument("--out-json", default="", help="Optional output JSON path (ignored with --recommendation-only).")
    parser.add_argument("--out-md", default="", help="Optional output Markdown path (ignored with --recommendation-only).")
    parser.add_argument(
        "--recommendation-only",
        action="store_true",
        help="Strictly read-only zero-write mode: print a compact recovery recommendation without writing active-task or summary files.",
    )
    parser.add_argument(
        "--recommendation-format",
        default="kv",
        choices=["kv", "json"],
        help="Output format for --recommendation-only.",
    )
    return parser


def main(m, argv: list[str] | None) -> int:
    args = m.build_parser().parse_args(argv)
    task_id = str(args.task_id or "").strip()
    latest = str(args.latest or "").strip()
    if not task_id and not latest:
        print("ERROR: pass --task-id or --latest", file=m.sys.stderr)
        return 2
    root = m.Path(str(args.repo_root or m.REPO_ROOT)).resolve()
    rec_only = bool(args.recommendation_only)
    try:
        build_rc, payload = m.build_resume_payload(
            repo_root=root,
            task_id=task_id,
            latest=latest,
            run_id=str(args.run_id or "").strip(),
            recommendation_only=rec_only,
        )
    except Exception as exc:
        print(f"ERROR: failed to build task resume summary: {exc}", file=m.sys.stderr)
        return 2

    is_b_blocked = (
        str(payload.get("recommended_action") or "").strip() in {"blocked-by-b-route-gate", "return-to-owning-stage"}
        or str(payload.get("blocked_by") or "").strip() in {"b_route_chapter6_gate", "b_route_defect_routing"}
    )
    if rec_only:
        # Strictly read-only zero-write mode: NEVER repair active-task or write summary files.
        if str(args.recommendation_format or "kv").strip().lower() == "json":
            print(m.json.dumps(m._compact_recommendation_payload(payload), ensure_ascii=False))
        else:
            print(m._render_recommendation_only(payload), end="")
        return 2 if is_b_blocked else 0

    active_task = payload.get("active_task") if isinstance(payload.get("active_task"), dict) else {}
    repair = m._repair_active_task_latest_pointer(
        root,
        task_id=str(payload.get("task_id") or task_id or "").strip(),
        resolved_latest=str((((payload.get("inspection") or {}).get("paths") or {}).get("latest")) or "").strip(),
    )
    if bool(repair.get("repaired")):
        active_task["latest_json"] = str(repair.get("latest_json") or active_task.get("latest_json") or "").strip()
        active_task["reported_latest_json"] = str(repair.get("reported_latest_json") or active_task.get("reported_latest_json") or "").strip()
        active_task["latest_json_mismatch"] = False
        active_task["latest_json_repaired"] = True
        payload["active_task"] = active_task

    out_json, out_md = m._default_output_paths(root, str(payload.get("task_id") or task_id or "unknown"))
    if str(args.out_json or "").strip():
        out_json = m._resolve_path(root, str(args.out_json or "").strip())
    if str(args.out_md or "").strip():
        out_md = m._resolve_path(root, str(args.out_md or "").strip())
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    out_md.write_text(m._render_markdown(payload), encoding="utf-8", newline="\n")
    status_label = "blocked" if is_b_blocked else "ok"
    print(f"TASK_RESUME status={status_label} out_json={m._repo_rel(root, out_json)} out_md={m._repo_rel(root, out_md)}")
    return 2 if is_b_blocked else 0
