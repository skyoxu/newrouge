"""Scope runner scene adapter filter."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _filter_adapters_for_scenes(
    _owner, snapshot_root: Path, scene_paths: list[str], adapter_paths: list[str],
    binding_objects: list[dict[str, Any]],
) -> list[str]:
    """Avoid false-positive cross-scene checks of unrelated manifest scripts against scoped scenes."""
    if not scene_paths or not adapter_paths:
        return list(adapter_paths)

    binding_adapters_cf: set[str] = set()
    for obj in binding_objects:
        if not isinstance(obj, dict) or obj.get("availability") != "existing":
            continue
        tref = obj.get("target_ref")
        if isinstance(tref, dict):
            for fitem in tref.get("files") or []:
                fpath = fitem.get("path") if isinstance(fitem, dict) else None
                if isinstance(fpath, str) and fpath.endswith((".cs", ".gd")):
                    binding_adapters_cf.add(fpath.strip().casefold())

    attached_scripts: list[str] = []
    attached_cf: set[str] = set()
    all_scenes_have_scripts = True
    for srel in scene_paths:
        try:
            sfile = _owner.safe_path(snapshot_root, srel)
        except ValueError:
            all_scenes_have_scripts = False
            continue
        if not sfile.is_file():
            all_scenes_have_scripts = False
            continue
        parsed, _ = _owner.ch7_slice._parse_tscn_with_instances(snapshot_root, srel)
        if not isinstance(parsed, dict):
            all_scenes_have_scripts = False
            continue
        scene_scripts = [
            str(ninfo.get("script_res") or "").removeprefix("res://")
            for ninfo in (parsed.get("nodes") or {}).values()
            if ninfo.get("script_res")
        ]
        if not scene_scripts:
            all_scenes_have_scripts = False
        for sc in scene_scripts:
            if sc.casefold() not in attached_cf:
                attached_cf.add(sc.casefold())
                attached_scripts.append(sc)

    if not all_scenes_have_scripts:
        return list(adapter_paths)

    preloaded_cf = {p.casefold() for p in _owner._collect_preloaded_scripts(snapshot_root, attached_scripts)}
    allowed_cf = attached_cf | preloaded_cf | binding_adapters_cf
    filtered: list[str] = []
    for arel in adapter_paths:
        cf = arel.strip().casefold()
        if cf in allowed_cf:
            filtered.append(arel)
            continue
        try:
            afile = _owner.safe_path(snapshot_root, arel)
        except ValueError:
            filtered.append(arel)
            continue
        if not afile.is_file():
            # Preserve missing files so static inspection reports missing_adapter_file honestly.
            filtered.append(arel)
    return filtered
