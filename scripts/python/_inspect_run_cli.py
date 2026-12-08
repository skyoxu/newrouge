"""Parse and render run inspection output."""

from __future__ import annotations

from typing import Any
import argparse


def build_parser(m) -> argparse.ArgumentParser:
    parser = m.argparse.ArgumentParser(
        description=(
            "Inspect the latest local harness run and emit a stable read-only JSON summary "
            "(with live B-route recovery revalidation when active)."
        )
    )
    parser.add_argument("--repo-root", default=str(m.REPO_ROOT), help="Repository root used to resolve relative paths.")
    parser.add_argument("--latest", default="", help="Explicit latest index path.")
    parser.add_argument("--kind", default="", choices=["", "pipeline", "local-hard-checks"], help="Expected run kind.")
    parser.add_argument("--task-id", default="", help="Task id used to resolve the latest pipeline run.")
    parser.add_argument("--run-id", default="", help="Optional run id filter when resolving latest.json automatically.")
    parser.add_argument("--out-json", default="", help="Optional file path to persist the inspection payload (ignored with --recommendation-only).")
    parser.add_argument(
        "--recommendation-only",
        action="store_true",
        help="Strictly read-only zero-write mode: print a compact recovery recommendation instead of writing or printing the full JSON payload.",
    )
    parser.add_argument(
        "--recommendation-format",
        default="kv",
        choices=["kv", "json"],
        help="Output format for --recommendation-only.",
    )
    return parser


def _render_recommendation_only(m, payload: dict[str, Any]) -> str:
    fields = m._compact_recommendation_payload(payload)
    return "\n".join(f"{key}={value}" for key, value in fields.items()) + "\n"


def _compact_recommendation_payload(m, payload: dict[str, Any]) -> dict[str, str]:
    return m.compact_recommendation_fields(payload)


def main(m, argv: list[str] | None) -> int:
    args = m.build_parser().parse_args(argv)
    try:
        rc, payload = m.inspect_run_artifacts(
            repo_root=m.Path(str(args.repo_root or m.REPO_ROOT)),
            latest=str(args.latest or "").strip(),
            kind=str(args.kind or "").strip(),
            task_id=str(args.task_id or "").strip(),
            run_id=str(args.run_id or "").strip(),
        )
    except FileNotFoundError as exc:
        print(m.json.dumps({"status": "fail", "failure": {"code": "artifact-missing", "message": str(exc), "severity": "hard"}}, ensure_ascii=False, indent=2))
        return 2

    if bool(args.recommendation_only):
        if str(args.recommendation_format or "kv").strip().lower() == "json":
            print(m.json.dumps(m._compact_recommendation_payload(payload), ensure_ascii=False))
        else:
            print(m._render_recommendation_only(payload), end="")
        return rc

    out_json = str(args.out_json or "").strip()
    if out_json:
        out_path = m.Path(out_json)
        if not out_path.is_absolute():
            out_path = m.Path(str(args.repo_root or m.REPO_ROOT)) / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(m.json.dumps(payload, ensure_ascii=False, indent=2))
    return rc
