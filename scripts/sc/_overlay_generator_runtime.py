from __future__ import annotations

import datetime as dt
import re
import shutil
import sys
import os
import tempfile
import uuid
from pathlib import Path

from _overlay_generator_model import parse_existing_page_markdown
from _overlay_generator_scaffold import build_scaffold_base_page
from _overlay_generator_support import parse_prd_docs_csv


def reserve_output_dir(base: Path) -> Path:
    """Keep named runs immutable; reused labels receive another directory."""
    target = base
    while True:
        target.mkdir(parents=True, exist_ok=True)
        if not any(target.iterdir()):
            try:
                with (target / "run_id.txt").open("x", encoding="utf-8") as marker:
                    marker.write(uuid.uuid4().hex + "\n")
                return target
            except FileExistsError:
                pass
        target = base.with_name(base.name + "--" + uuid.uuid4().hex[:12])


def write_verified_pages(target_dir: Path, contents: dict[str, bytes], expected: dict[str, bytes | None]) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    staged: list[tuple[Path, Path]] = []
    replaced: list[Path] = []
    try:
        for name, content in contents.items():
            target = target_dir / name
            current = target.read_bytes() if target.exists() else None
            if current != expected[name]:
                raise ValueError(f"Overlay source changed before apply: {name}")
            if current == content:
                continue
            fd, name_tmp = tempfile.mkstemp(prefix=name + ".", suffix=".tmp", dir=target_dir)
            os.close(fd)
            temporary = Path(name_tmp)
            staged.append((target, temporary))
            temporary.write_bytes(content)
        for target, temporary in staged:
            current = target.read_bytes() if target.exists() else None
            if current != expected[target.name]:
                raise ValueError(f"Overlay source changed before apply: {target.name}")
            os.replace(temporary, target)
            replaced.append(target)
    except Exception:
        for target in reversed(replaced):
            original = expected[target.name]
            if original is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(original)
        raise
    finally:
        for _, temporary in staged:
            temporary.unlink(missing_ok=True)


def _has_active_b_route_presence(repo_root_path: Path) -> bool:
    for rel in (
        "docs/planning/b-route/catalog.v1.json",
        "docs/planning/b-route/policy.v1.json",
        "docs/planning/b-route/task-origins.v1.json",
        "docs/planning/b-route/origins/origins.json",
    ):
        if (repo_root_path / rel).exists():
            return True
    ops_dir = repo_root_path / "logs/ci/b-route-operations"
    if ops_dir.is_dir():
        for item in ops_dir.rglob("*.json"):
            if not item.name.endswith(".lock.json"):
                return True
    return False


def _guard_active_b_route_direct_write(repo_root_path: Path) -> None:
    """Fail-closed guard blocking direct overlay batch --apply when B-route governance is active."""
    if not _has_active_b_route_presence(repo_root_path):
        return
    scripts_py = str(Path(__file__).resolve().parents[1] / "python")
    if scripts_py not in sys.path:
        sys.path.insert(0, scripts_py)
    try:
        import _b_route_chapter6_gate as _ch6_gate
    except ImportError as exc:
        raise SystemExit(
            f"active B-route governance blocks direct Overlay --apply; "
            f"use dev_cli.py b-route-chapter4-binding ({exc})"
        ) from exc
    presence = _ch6_gate.detect_b_route_presence(repo_root_path)
    if presence.get("b_route_present") or _has_active_b_route_presence(repo_root_path):
        raise SystemExit(
            "active B-route governance blocks direct Overlay --apply; "
            "use dev_cli.py b-route-chapter4-binding"
        )


def reset_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def artifact_name(filename: str) -> str:
    return filename.replace("\\", "_").replace("/", "_").replace(":", "_")


def select_pages(profile: list[dict[str, object]], page_filter_csv: str) -> list[dict[str, object]]:
    selected_names = set(parse_prd_docs_csv(page_filter_csv))
    if not selected_names:
        return list(profile)
    return [page for page in profile if str(page.get("filename") or "") in selected_names]


def slugify_run_suffix(value: str) -> str:
    slug = re.sub(r"[^a-z0-9._-]+", "-", str(value).strip().lower())
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    return slug or "run"


def default_run_suffix() -> str:
    return dt.datetime.now().strftime("run-%H%M%S-%f")


def build_output_dir_name(prd_id: str, run_suffix: str, *, default_suffix: str | None = None) -> str:
    prd_slug = str(prd_id).strip().lower().replace("/", "-").replace(" ", "-")
    suffix = slugify_run_suffix(run_suffix) if str(run_suffix).strip() else (default_suffix or default_run_suffix())
    return f"sc-llm-overlay-gen-{prd_slug}--{suffix}"


def build_page_context(task_digest: dict[str, object], page: dict[str, object]) -> dict[str, object]:
    target_path = str(page.get("path") or "")
    target_filename = str(page.get("filename") or "")
    overlay_clusters = list(task_digest.get("overlay_clusters") or [])
    for cluster in overlay_clusters:
        if not isinstance(cluster, dict):
            continue
        overlay_path = str(cluster.get("overlay_path") or "")
        if overlay_path == target_path or overlay_path.endswith("/" + target_filename):
            return cluster
    return {
        "overlay_path": target_path,
        "master_task_ids": [],
        "back_task_ids": [],
        "gameplay_task_ids": [],
        "titles": [],
    }


def prepare_page_runtime_state(
    *,
    selected_pages: list[dict[str, object]],
    current_dir: Path,
    task_digest: dict[str, object],
) -> dict[str, dict[str, object]]:
    state: dict[str, dict[str, object]] = {}
    for page in selected_pages:
        filename = str(page.get("filename") or "")
        current_page_path = current_dir / filename
        current_page_text = current_page_path.read_text(encoding="utf-8") if current_page_path.exists() else ""
        page_context = build_page_context(task_digest, page)
        current_page_model = (
            parse_existing_page_markdown(
                filename=filename,
                page_kind=str(page.get("page_kind") or ""),
                markdown_text=current_page_text,
            )
            if current_page_text.strip()
            else None
        )
        scaffold_base_page = build_scaffold_base_page(page, page_context, current_page=current_page_model)
        state[filename] = {
            "current_page_path": current_page_path,
            "current_page_text": current_page_text,
            "page_context": page_context,
            "current_page_model": current_page_model,
            "scaffold_base_page": scaffold_base_page,
        }
    return state
