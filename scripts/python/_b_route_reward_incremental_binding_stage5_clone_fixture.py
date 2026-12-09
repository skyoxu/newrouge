"""Stage5 clone fixture."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _build_formal_workspace_copy_functions(_owner, source_root, dest_root):
    copied: set[str] = set()

    def _copy_file(rel: str) -> None:
        norm = _owner._norm_rel(rel)
        if not norm or norm.startswith("logs/") or norm in copied:
            return
        try:
            raw = _owner._safe_read_bytes(source_root, norm, allow_logs=False)
        except (OSError, ValueError):
            return
        _owner._write_temp_file(dest_root, norm, raw)
        copied.add(norm)

    def _copy_dir(
        rel_dir: str,
        *,
        suffix: str | None = None,
        prefix: str | None = None,
        recursive: bool = True,
    ) -> None:
        try:
            rels = _owner._iter_safe_rel_files(
                source_root,
                rel_dir,
                suffix=suffix,
                prefix=prefix,
                recursive=recursive,
            )
        except (OSError, ValueError):
            return
        for rel in rels:
            _copy_file(rel)
    return _copy_file, _copy_dir


def _copy_stage5_governed_files(_owner, _copy_file, _copy_dir):
    explicit_files = (
        _owner.CATALOG_PATH,
        _owner.POLICY_PATH,
        _owner.ORIGINS_PATH,
        _owner.REWARD_SCOPE_BASELINE_PATH,
        _owner.TASKS_MASTER_PATH,
        _owner.TASKS_BACK_PATH,
        _owner.TASKS_GAMEPLAY_PATH,
        ".taskmaster/docs/prd.txt",
        "docs/architecture/ADR_INDEX_GODOT.md",
        "docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md",
        _owner.INCREMENTAL_GDD_PATH,
        "docs/gdd/GDD-NEWROUGE-V1.md",
        "docs/gdd/ui-gdd-flow.md",
        "_bmad-output/gdd.md",
        "docs/workflows/chapter3-source-set.json",
        "docs/workflows/b-route-reward-source-set.json",
        "docs/workflows/chapter7-profile.json",
        "AGENTS.md",
        "DELIVERY_PROFILE.md",
        "README.md",
        "project.godot",
        _owner.CORE_CSPROJ_PATH,
        _owner.EXPECTED_SCENE_PATH,
        "Game.Godot/Scripts/Main.gd",
        "Game.Godot/Scripts/RewardScene.gd",
    )
    for rel in explicit_files:
        _copy_file(rel)

    _copy_dir("docs/planning/b-route/schemas", suffix=".schema.json", recursive=False)
    _copy_dir("docs/planning/b-route/plans", suffix=".json", recursive=True)
    _copy_dir("docs/planning/b-route/bindings", suffix=".json", recursive=True)
    _copy_dir("docs/planning/b-route/commits", suffix=".json", recursive=True)
    _copy_dir("docs/adr", prefix="ADR-", suffix=".md", recursive=False)
    _copy_dir("docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08", recursive=True)
    _copy_dir("docs/testing/mvg", suffix=".json", recursive=False)
    _copy_dir("knowledge/policies", suffix=".json", recursive=False)
    _copy_dir("Game.Core/Contracts", suffix=".cs", recursive=True)
    _copy_dir("Game.Core/Services", suffix=".cs", recursive=True)
    _copy_dir("Game.Godot/Scripts/Reward", suffix=".cs", recursive=True)


def _copy_stage5_referenced_sources(_owner, source_root, dest_root, _copy_file, _copy_dir):
    referenced_paths: set[str] = set()
    for rel_sub in ("docs/planning/b-route/bindings", "docs/planning/b-route/commits"):
        for rel_jf in _owner._iter_safe_rel_files(source_root, rel_sub, suffix=".json", recursive=True):
            try:
                _owner._collect_nested_ref_paths(
                    _owner.codec.strict_json_loads(_owner._safe_read_bytes(source_root, rel_jf, allow_logs=False)),
                    referenced_paths,
                )
            except (OSError, ValueError, _owner.codec.CodecError):
                pass
    for mrel in (_owner.MVG_CRITICAL_PATH, _owner.MVG_FULL_PATH, _owner.MVG_PILOT_PATH):
        try:
            mdoc = _owner.codec.strict_json_loads(_owner._safe_read_bytes(source_root, mrel, allow_logs=False))
            if isinstance(mdoc, dict):
                for trow in mdoc.get("tests") or []:
                    if isinstance(trow, dict) and type(trow.get("path")) is str:
                        referenced_paths.add(_owner._norm_rel(trow["path"]))
                for frow in mdoc.get("flows") or []:
                    if isinstance(frow, dict):
                        for sp in frow.get("source_paths") or []:
                            if type(sp) is str:
                                referenced_paths.add(_owner._norm_rel(sp))
                        for hrow in frow.get("handoffs") or []:
                            if isinstance(hrow, dict) and type(hrow.get("contract_ref")) is str:
                                referenced_paths.add(_owner._norm_rel(hrow["contract_ref"]))
        except (OSError, ValueError, _owner.codec.CodecError):
            pass
    for vrel in (_owner.TASKS_BACK_PATH, _owner.TASKS_GAMEPLAY_PATH):
        try:
            vdoc = _owner.codec.strict_json_loads(_owner._safe_read_bytes(source_root, vrel, allow_logs=False))
            if isinstance(vdoc, list):
                for row in vdoc:
                    if isinstance(row, dict) and row.get("taskmaster_id") in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
                        for tref in row.get("test_refs") or []:
                            if type(tref) is str:
                                referenced_paths.add(_owner._norm_rel(tref))
        except (OSError, ValueError, _owner.codec.CodecError):
            pass

    for ov_md_rel in _owner._iter_safe_rel_files(
        source_root,
        "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08",
        suffix=".md",
        recursive=True,
    ):
        try:
            ov_text = _owner._safe_read_bytes(source_root, ov_md_rel, allow_logs=False).decode("utf-8")
            for bt_ref in _owner.overlay_exec.extract_backtick_paths(ov_text):
                if not _owner.overlay_exec.should_check_path(bt_ref):
                    continue
                bt_norm = _owner._norm_rel(bt_ref.rstrip("/"))
                if not bt_norm or bt_norm.startswith("logs/"):
                    continue
                src_bt = _owner.inventory.safe_input(source_root, bt_norm, allow_logs=False)
                if src_bt.is_dir():
                    (dest_root / bt_norm).mkdir(parents=True, exist_ok=True)
                    _copy_dir(bt_norm, recursive=False)
                elif src_bt.is_file():
                    referenced_paths.add(bt_norm)
        except (OSError, ValueError, UnicodeDecodeError):
            pass

    for ref_rel in sorted(referenced_paths):
        _copy_file(ref_rel)


def _iter_safe_rel_files(_owner, root: Path, rel_dir: str, *, suffix: str | None, prefix: str | None, recursive: bool) -> list[str]:
    """Walk a bounded relative directory with ancestor + entry no_reparse checks."""
    base_dir = _owner._safe_path(root, rel_dir, allow_logs=False)
    _owner.observability._check_ancestors_no_reparse(root, base_dir)
    if not _owner.os.path.lexists(base_dir):
        return []
    _owner.inventory.no_reparse(base_dir)
    if not base_dir.is_dir():
        return []

    found: list[str] = []
    stack: list[_owner.Path] = [base_dir]
    while stack:
        current = stack.pop()
        entries = sorted(_owner.os.scandir(current), key=lambda e: e.name)
        subdirs: list[_owner.Path] = []
        for entry in entries:
            epath = _owner.Path(entry.path)
            _owner.inventory.no_reparse(epath)
            if entry.is_dir(follow_symlinks=False):
                if recursive and entry.name not in _owner._SKIP_DIR_NAMES:
                    subdirs.append(epath)
                continue
            if not entry.is_file(follow_symlinks=False):
                continue
            if epath.suffix in _owner._SKIP_FILE_SUFFIXES:
                continue
            if suffix is not None and not entry.name.endswith(suffix):
                continue
            if prefix is not None and not entry.name.startswith(prefix):
                continue
            found.append(epath.relative_to(root).as_posix())
        for sd in reversed(subdirs):
            stack.append(sd)
    found.sort()
    return found


def _norm_rel(_owner, raw: str) -> str:
    norm = raw.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _collect_nested_ref_paths(_owner, node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("files", "authority", "targets") and isinstance(v, list):
                for item in v:
                    if isinstance(item, dict) and type(item.get("path")) is str:
                        norm = _owner._norm_rel(item["path"])
                        if norm and not norm.startswith("logs/"):
                            out.add(norm)
            _owner._collect_nested_ref_paths(v, out)
    elif isinstance(node, list):
        for item in node:
            _owner._collect_nested_ref_paths(item, out)


def _seed_clean_stage5_workspace(_owner, source_root: Path, dest_root: Path, plan_id: str) -> None:
    """Copy ONLY formal governed non-log authorities into dest_root with strict no_reparse safety."""
    _copy_file, _copy_dir = _build_formal_workspace_copy_functions(_owner, source_root, dest_root)

    _copy_stage5_governed_files(_owner, _copy_file, _copy_dir)

    # Copy any non-log files referenced by bindings/**/*.json, commits/*.json, MVG tests, or 134/135 test_refs.
    _copy_stage5_referenced_sources(_owner, source_root, dest_root, _copy_file, _copy_dir)
