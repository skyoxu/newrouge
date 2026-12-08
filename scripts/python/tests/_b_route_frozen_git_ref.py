"""Resolve frozen historical source files from sibling worktrees or git refs."""
from __future__ import annotations

from pathlib import Path
import subprocess

REPO_ROOT = Path(__file__).resolve().parents[3]
R5_COMMIT = "53d672ae"
R22_COMMIT = "e130209f"
R22_PRODUCER_REL_PATH = "scripts/python/_b_route_selector_recovery.py"
R5_DESCRIPTOR_MODULES = (
    "_b_route_candidate.py",
    "_b_route_codec.py",
    "_b_route_compact_literal.py",
    "_b_route_inventory.py",
    "_b_route_planning_input.py",
    "_b_route_planning_runtime.py",
    "_b_route_planning_wire.py",
    "_b_route_record_owners.py",
    "_b_route_records.py",
    "_b_route_schema_resources.py",
    "_b_route_source_audit.py",
    "_b_route_sources.py",
    "_capability_input_integrity.py",
    "_capability_task_evidence.py",
    "_chapter5_contract_bindings.py",
    "_model_response_identity.py",
    "_mvg_evidence_transport.py",
    "_mvg_lossless_context.py",
    "_mvg_manifest.py",
    "_mvg_requirement_routes.py",
    "_mvg_structured_context.py",
    "_planning_skill_common.py",
    "build_source_ledger.py",
    "openai_isolated_model_runner.py",
    "project_semantics_from_sources.py",
    "validate_semantic_conservation.py",
)


def git_show_bytes(commit: str, rel_path: str, *, repo_root: Path = REPO_ROOT) -> bytes | None:
    """Return exact blob bytes from git commit:rel_path, or None if unavailable."""
    try:
        proc = subprocess.run(
            ["git", "show", f"{commit}:{rel_path}"],
            cwd=repo_root,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def resolve_r22_producer(local_path: Path, *, repo_root: Path = REPO_ROOT) -> tuple[bytes, str] | None:
    """Read local R22 producer file if present, else fetch exact bytes from git ref."""
    if local_path.is_file():
        return local_path.read_bytes(), str(local_path)
    raw = git_show_bytes(R22_COMMIT, R22_PRODUCER_REL_PATH, repo_root=repo_root)
    return (raw, f"{R22_COMMIT}:{R22_PRODUCER_REL_PATH}") if raw is not None else None


def materialize_r5_python_dir(
    local_dir: Path, temp_root: Path, *, repo_root: Path = REPO_ROOT
) -> Path | None:
    """Return local R5 scripts/python dir if present, else materialize archived files."""
    if local_dir.is_dir():
        return local_dir
    for rel in (*(f"scripts/python/{n}" for n in R5_DESCRIPTOR_MODULES), "scripts/sc/_llm_backend.py"):
        raw = git_show_bytes(R5_COMMIT, rel, repo_root=repo_root)
        if raw is None:
            return None
        dst = temp_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
    return temp_root / "scripts/python"
