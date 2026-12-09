"""Resolve Chapter 6 output paths and delivery profile policy."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _repo_root(m) -> Path:
    return m.Path(m.__file__).resolve().parents[2]


def _today(m) -> str:
    return m.dt.date.today().strftime("%Y-%m-%d")


def _default_out_dir(m, task_id: str) -> Path:
    return m._repo_root() / "logs" / "ci" / m._today() / f"single-task-chapter6-task-{task_id}"


def _write_json(m, path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def resolve_profile_policy(
    m,
    delivery_profile: str | None,
    *,
    security_profile: str | None,
    fix_through: str | None,
) -> dict[str, str]:
    config = m._load_delivery_profiles()
    profiles = config.get("profiles") if isinstance(config.get("profiles"), dict) else {}
    default_profile = str(config.get("default_profile") or "fast-ship").strip().lower() or "fast-ship"
    resolved_profile = str(delivery_profile or m.os.environ.get("DELIVERY_PROFILE") or default_profile).strip().lower()
    if resolved_profile not in profiles:
        resolved_profile = default_profile

    profile_payload = profiles.get(resolved_profile) if isinstance(profiles.get(resolved_profile), dict) else {}
    resolved_security = str(security_profile or profile_payload.get("security_profile_default") or "host-safe").strip().lower()
    if resolved_security not in {"host-safe", "strict"}:
        resolved_security = "host-safe"

    default_fix_through = "P1"
    resolved_fix_through = str(fix_through or default_fix_through).strip().upper() or default_fix_through
    if resolved_fix_through not in {"P0", "P1", "P2", "P3"}:
        resolved_fix_through = default_fix_through
    if resolved_fix_through == "P0":
        raise ValueError("fix-through P0 is below the repository P1 must-fix floor")

    return {
        "delivery_profile": resolved_profile,
        "security_profile": resolved_security,
        "fix_through": resolved_fix_through,
        "execution_plan_policy": "warn" if resolved_profile == "playable-ea" else "draft",
        "red_verify": "auto" if resolved_profile == "standard" else "unit",
        "needs_fix_max_rounds": "1",
        "record_residual": "true" if resolved_fix_through == "P1" else "false",
    }


def _append_handoff_args(m, cmd: list[str], *, frozen_context: str, impact_report: str, revision: str) -> list[str]:
    for name, value in (("frozen-context", frozen_context), ("impact-report", impact_report), ("revision", revision)):
        if str(value or "").strip():
            cmd.extend([f"--{name}", str(value)])
    return cmd
