"""Parse and format the Chapter 6 command."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_parser(m) -> argparse.ArgumentParser:
    parser = m.argparse.ArgumentParser(
        description=(
            "Route Chapter 6 recovery decisions through a live-revalidated, artifact-aware entrypoint "
            "(verifies B-route InputSet, Chapter 5 readiness, Stage-5 obligations, and Task/dependency eligibility)."
        )
    )
    parser.add_argument("--repo-root", default=str(m.REPO_ROOT))
    parser.add_argument("--task-id", default="", help="Taskmaster task id.")
    parser.add_argument("--run-id", default="", help="Optional run id filter.")
    parser.add_argument("--latest", default="", help="Optional latest.json path.")
    parser.add_argument(
        "--record-residual",
        action="store_true",
        help="Record deferrable findings in docs/technical-debt.md (suppressed when --recommendation-only is set).",
    )
    parser.add_argument("--fix-through", default="P1", choices=["P1", "P2", "P3"], help="Must-fix severity floor used by residual eligibility.")
    parser.add_argument("--out-json", default="", help="Optional output JSON path (ignored with --recommendation-only).")
    parser.add_argument("--out-md", default="", help="Optional output Markdown path (ignored with --recommendation-only).")
    parser.add_argument(
        "--recommendation-only",
        action="store_true",
        help="Strictly read-only zero-write mode: print a compact route summary without writing technical-debt.md or output files.",
    )
    parser.add_argument("--recommendation-format", default="kv", choices=["kv", "json"], help="Output format for --recommendation-only.")
    return parser


def _render_markdown(m, payload: dict[str, Any]) -> str:
    residual = payload.get("residual_recording") if isinstance(payload.get("residual_recording"), dict) else {}
    lines = [
        "# Chapter6 Route",
        "",
        f"- Task id: `{payload.get('task_id') or 'n/a'}`",
        f"- Run id: `{payload.get('run_id') or 'n/a'}`",
        f"- Preferred lane: {payload.get('preferred_lane') or 'inspect-first'}",
        f"- Recommended command: `{payload.get('recommended_command')}`" if payload.get("recommended_command") else "- Recommended command: n/a",
        f"- Latest reason: {payload.get('latest_reason') or 'n/a'}",
        f"- Chapter6 next action: {payload.get('chapter6_next_action') or 'n/a'}",
        f"- Blocked by: {payload.get('blocked_by') or 'n/a'}",
        f"- Reviewer anchor hit: {'yes' if bool(payload.get('reviewer_anchor_hit')) else 'no'}",
        f"- 6.8 worthwhile: {'yes' if bool(payload.get('six_eight_worthwhile')) else 'no'}",
        f"- Full 6.7 recommended: {'yes' if bool(payload.get('full_67_recommended')) else 'no'}",
        f"- Repo noise classification: {payload.get('repo_noise_classification') or 'task-issue'}",
        f"- Repo noise reason: {payload.get('repo_noise_reason') or 'n/a'}",
        f"- Residual eligible: {'yes' if bool(residual.get('eligible')) else 'no'}",
        f"- Residual performed: {'yes' if bool(residual.get('performed')) else 'no'}",
    ]
    if residual.get("decision_log_path"):
        lines.append(f"- Decision log: `{residual.get('decision_log_path')}`")
    if residual.get("execution_plan_path"):
        lines.append(f"- Execution plan: `{residual.get('execution_plan_path')}`")
    return "\n".join(lines) + "\n"


def _compact_payload(m, payload: dict[str, Any]) -> dict[str, Any]:
    residual = payload.get("residual_recording") if isinstance(payload.get("residual_recording"), dict) else {}
    result = {
        "task_id": str(payload.get("task_id") or "").strip() or "n/a",
        "run_id": str(payload.get("run_id") or "").strip() or "n/a",
        "preferred_lane": str(payload.get("preferred_lane") or "").strip() or "inspect-first",
        "recommended_command": str(payload.get("recommended_command") or "").strip() or "n/a",
        "latest_reason": str(payload.get("latest_reason") or "").strip() or "n/a",
        "chapter6_next_action": str(payload.get("chapter6_next_action") or "").strip() or "n/a",
        "blocked_by": str(payload.get("blocked_by") or "").strip() or "n/a",
        "reviewer_anchor_hit": "yes" if bool(payload.get("reviewer_anchor_hit")) else "no",
        "six_eight_worthwhile": "yes" if bool(payload.get("six_eight_worthwhile")) else "no",
        "repo_noise_classification": str(payload.get("repo_noise_classification") or "").strip() or "task-issue",
        "residual_recording": "performed" if bool(residual.get("performed")) else ("eligible" if bool(residual.get("eligible")) else "no"),
    }
    b_rec = payload.get("b_route_recovery") if isinstance(payload.get("b_route_recovery"), dict) else None
    b_def = payload.get("b_route_defect_routing") if isinstance(payload.get("b_route_defect_routing"), dict) else None
    if (isinstance(b_rec, dict) and not bool(b_rec.get("ok"))) or str(payload.get("blocked_by") or "").strip() == "b_route_defect_routing":
        result["reason_code"] = str(
            payload.get("reason_code") or (b_def or {}).get("reason_code") or (b_rec or {}).get("reason_code") or ""
        ).strip() or "n/a"
        result["return_stage"] = str(
            payload.get("return_stage") or (b_def or {}).get("return_stage") or (b_rec or {}).get("return_stage") or ""
        ).strip() or "n/a"
        result["resume_ref"] = str(
            payload.get("resume_ref") or (b_def or {}).get("resume_ref") or (b_rec or {}).get("resume_ref") or ""
        ).strip() or "n/a"
    return result


def main(m, argv: list[str] | None) -> int:
    args = m.build_parser().parse_args(argv)
    task_id = str(args.task_id or "").strip()
    latest = str(args.latest or "").strip()
    if not task_id and not latest:
        print("ERROR: pass --task-id or --latest", file=m.sys.stderr)
        return 2
    root = Path(str(args.repo_root or m.REPO_ROOT)).resolve()
    rec_only = bool(args.recommendation_only)
    try:
        route_rc, payload = m.route_chapter6(
            repo_root=root,
            task_id=task_id,
            latest=latest,
            run_id=str(args.run_id or "").strip(),
            record_residual=False if rec_only else bool(args.record_residual),
            fix_through=str(args.fix_through),
            recommendation_only=rec_only,
        )
    except Exception as exc:
        print(f"ERROR: failed to route chapter6 recovery: {exc}", file=m.sys.stderr)
        return 2

    if rec_only:
        # Strictly read-only zero-write mode: NEVER write technical-debt.md or output files.
        compact = m._compact_payload(payload)
        if str(args.recommendation_format or "kv").strip().lower() == "json":
            print(m.json.dumps(compact, ensure_ascii=False))
        else:
            print("\n".join(f"{key}={value}" for key, value in compact.items()))
        return route_rc

    out_json = str(args.out_json or "").strip()
    if out_json:
        out_json_path = m._resolve_path(root, out_json)
        assert out_json_path is not None
        out_json_path.parent.mkdir(parents=True, exist_ok=True)
        out_json_path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    out_md = str(args.out_md or "").strip()
    if out_md:
        out_md_path = m._resolve_path(root, out_md)
        assert out_md_path is not None
        out_md_path.parent.mkdir(parents=True, exist_ok=True)
        out_md_path.write_text(m._render_markdown(payload), encoding="utf-8", newline="\n")

    print(m.json.dumps(payload, ensure_ascii=False, indent=2))
    return route_rc
