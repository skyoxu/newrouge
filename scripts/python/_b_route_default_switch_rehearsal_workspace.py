"""Rehearsal workspace."""

from __future__ import annotations

from pathlib import Path


def _copy_if_exists(_owner, src_root: Path, dst_root: Path, rel: str) -> None:
    src = src_root / rel
    if not src.exists():
        return
    dst = dst_root / rel
    if src.is_dir():
        _owner.shutil.copytree(
            src,
            dst,
            dirs_exist_ok=True,
            ignore=_owner.shutil.ignore_patterns(".godot", ".mono", "TestResults", ".vs", "bin", "obj", "__pycache__"),
        )
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        _owner.shutil.copyfile(src, dst)


def _materialize_isolated_governance_workspace(_owner, src_root: Path, dst_root: Path) -> None:
    """Copy minimal governance + taskmaster + all referenced source/proof files into an isolated temp workspace."""
    for rel in (
        "docs/planning/b-route",
        "docs/adr",
        "docs/workflows/chapter3-task-scope.json",
        "docs/workflows/chapter3-source-set.json",
        "docs/testing/mvg",
        "docs/gdd",
        "docs/prd",
        "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
        "Game.Core/Contracts",
        "Game.Core/Services/Reward",
        "Game.Godot/Scenes/Reward.tscn",
        "Game.Godot/Scripts/Reward",
        "Game.Godot/Scripts/RewardScene.gd",
        "Game.Godot/Scripts/Main.gd",
        "scripts/python/inventory_b_route_reward_scope.py",
    ):
        _owner._copy_if_exists(src_root, dst_root, rel)

    # Dynamically copy every file referenced by committed B-route records (plans/bindings/origins/policy)
    b_route_dir = src_root / "docs/planning/b-route"
    if b_route_dir.is_dir():
        for json_file in sorted(b_route_dir.rglob("*.json")):
            if "schemas" in json_file.parts:
                continue
            try:
                doc = _owner.codec.strict_json_loads(json_file.read_bytes())
            except Exception:
                continue
            for node in _owner.records._walk(doc):
                for key in ("path", "ref"):
                    val = node.get(key)
                    if type(val) is str and val:
                        ref_path = val.partition("#")[0]
                        if (
                            ref_path
                            and not ref_path.startswith(("http://", "https://"))
                            and not ref_path.startswith("logs/")
                            and "/" in ref_path
                        ):
                            _owner._copy_if_exists(src_root, dst_root, ref_path)

    # Copy local 3A/3B log artifacts and single snapshot.json if available on disk (skip bulky raw/*.bin; live ROOT keeps full frozen-A checks)
    for opt_log_dir in (
        "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json",
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare",
        "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json",
        "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json",
    ):
        _owner._copy_if_exists(src_root, dst_root, opt_log_dir)
