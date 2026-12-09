"""Closeout isolated workspace."""

from __future__ import annotations

from pathlib import Path


def _copy_entry(_owner, src_root: Path, dst_root: Path, rel: str) -> None:
    src = src_root / rel
    if not _owner.os.path.lexists(src):
        return
    dst = dst_root / rel
    if src.is_dir():
        _owner.shutil.copytree(src, dst, ignore=_owner.COPYTREE_IGNORE, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        _owner.shutil.copyfile(src, dst)


def _materialize_isolated_closeout_workspace(_owner, src_root: Path, dst_root: Path) -> None:
    """Copy minimal governance + non-log OwnedRef targets + triplet + single snapshot.json (zero raw/*.bin)."""
    for rel in (
        "AGENTS.md",
        "geminiuse.md",
        "workflow.md",
        "NewRouge.csproj",
        "docs/planning/b-route",
        "docs/adr",
        "docs/architecture",
        "docs/workflows",
        "docs/testing/mvg",
        "docs/gdd",
        "docs/prd",
        "docs/technical-debt.md",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
        "Game.Core",
        "Game.Core.Tests",
        "Game.Godot/Scenes",
        "Game.Godot/Scripts",
        "Game.Godot/Translations",
        "Tests.Godot/tests",
        "scripts/sc",
        "scripts/ci",
        "_bmad-output/gdd.md",
        "_bmad-output/planning-artifacts",
        "_bmad-output/implementation-artifacts/b-route/sprint-status.yaml",
        "knowledge/policies",
        "knowledge/indexes",
    ):
        _owner._copy_entry(src_root, dst_root, rel)

    src_py = src_root / "scripts/python"
    if src_py.is_dir():
        dst_py = dst_root / "scripts/python"
        dst_py.mkdir(parents=True, exist_ok=True)
        for py_item in src_py.iterdir():
            if py_item.is_file() and py_item.suffix == ".py":
                _owner.shutil.copyfile(py_item, dst_py / py_item.name)

    b_route_dir = src_root / "docs/planning/b-route"
    if b_route_dir.is_dir():
        for json_file in sorted(b_route_dir.rglob("*.json")):
            if "schemas" in json_file.parts:
                continue
            try:
                doc = _owner.codec.strict_json_loads(json_file.read_bytes())
            except _owner.codec.CodecError:
                continue
            for node in _owner.records._walk(doc):
                for key in ("path", "ref"):
                    val = node.get(key)
                    if type(val) is str and val:
                        ref_path = val.partition("#")[0]
                        if (
                            ref_path
                            and not ref_path.startswith(("http://", "https://", "logs/"))
                            and "/" in ref_path
                        ):
                            _owner._copy_entry(src_root, dst_root, ref_path)

    # Copy ONLY small JSON log artifacts (NEVER reward-52-prot/raw/*.bin!).
    for opt_log in (
        _owner.SNAPSHOT_REL,
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare",
        "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json",
        "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json",
        "logs/ci/mvg-planning/reward-52-mvg-r9/run.json",
    ):
        _owner._copy_entry(src_root, dst_root, opt_log)

    if not (src_root / _owner.SNAPSHOT_REL).is_file():
        _owner._compact_clean_clone_commits_in_isolated_ws(dst_root)
