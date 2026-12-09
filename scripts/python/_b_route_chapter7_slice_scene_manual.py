"""Detect proposed native-scene manual-region changes."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_manual_region_preservation(m, root_path: Path, *, wiring_report: dict[str, Any], gap_doc: dict[str, Any] | None) -> tuple[bool, list[dict[str, Any]]]:
    """AC-4: Verify native .tscn manual layout/theme/animation regions (including sub_resource bodies) are preserved."""
    violations: list[dict[str, Any]] = []
    if not isinstance(gap_doc, dict):
        return True, violations

    if gap_doc.get("overwrite_manual_regions") is True:
        scene_ref = (wiring_report.get("scenes_inspected") or [None])[0]
        violations.append(
            {
                "scene_path": scene_ref,
                "reason": "explicit_overwrite_manual_regions_forbidden",
                "diagnostic": m._diag(
                    m.codec.ReasonCode.CONFLICT,
                    stage=m.codec.Stage.CONTENT,
                    entity_id=str(scene_ref or "scene"),
                    expected={"native_scene_manual_regions_preserved": True, "return_stage": "4"},
                    actual={"overwrite_manual_regions": True, "return_stage": "4"},
                    resume_ref=scene_ref,
                ),
            }
        )

    patches = gap_doc.get("proposed_scene_patches")
    if isinstance(patches, dict):
        for raw_srel, proposed_text in patches.items():
            _check_scene_patch(m, root_path, wiring_report, violations, raw_srel, proposed_text)
    return len(violations) == 0, violations


def _check_scene_patch(
    m,
    root_path: Path,
    wiring_report: dict[str, Any],
    violations: list[dict[str, Any]],
    raw_srel: Any,
    proposed_text: Any,
) -> None:
    raw_key = str(raw_srel or "").strip()
    live_file, srel, path_err = m._resolve_contained_path(
        root_path, raw_key, label="proposed_scene_patches", entity_id=raw_key
    )
    if path_err is not None or live_file is None or srel is None:
        violations.append(
            {
                "scene_path": raw_key,
                "reason": "unsafe_proposed_scene_patch_path",
                "diagnostic": path_err
                or m._diag(
                    m.codec.ReasonCode.UNSAFE_PATH,
                    stage=m.codec.Stage.PATH,
                    entity_id=raw_key,
                    expected="safe repository-contained .tscn path",
                    actual={"path": raw_key, "return_stage": "4"},
                    resume_ref=raw_key,
                ),
            }
        )
        return
    if not srel.endswith(".tscn") or not isinstance(proposed_text, str):
        return
    if not live_file.is_file():
        return
    live_parsed = wiring_report.get("parsed_scenes", {}).get(srel) or m._parse_tscn(
        live_file.read_text(encoding="utf-8", errors="replace")
    )
    prop_parsed = m._parse_tscn(proposed_text)
    live_regions = live_parsed.get("manual_regions") or []
    if not live_regions:
        return
    clobbered = _clobbered_manual_regions(m, live_regions, prop_parsed)
    if clobbered:
        violations.append(
            {
                "scene_path": srel,
                "reason": "native_scene_manual_regions_clobbered",
                "clobbered_regions": clobbered,
                "diagnostic": m._diag(
                    m.codec.ReasonCode.CONFLICT,
                    stage=m.codec.Stage.CONTENT,
                    entity_id=srel,
                    expected={"native_scene_manual_regions_preserved": True, "return_stage": "4"},
                    actual={"clobbered_count": len(clobbered), "clobbered_regions": clobbered[:5], "return_stage": "4"},
                    resume_ref=srel,
                ),
            }
        )



def _clobbered_manual_regions(
    m,
    live_regions: list[dict[str, Any]], prop_parsed: dict[str, Any],
) -> list[dict[str, Any]]:
    prop_prop_keys = {
        (r["path"], r["property"]): r["value"]
        for r in prop_parsed.get("manual_regions", [])
        if r.get("kind") == "property"
    }
    prop_nodes = {
        (r["path"], r["type"])
        for r in prop_parsed.get("manual_regions", [])
        if r.get("kind") == "node"
    }
    prop_subs = {
        (r["type"], r["id"]): r.get("body_hash")
        for r in prop_parsed.get("manual_regions", [])
        if r.get("kind") == "sub_resource"
    }
    clobbered: list[dict[str, Any]] = []
    for reg in live_regions:
        kind = reg.get("kind")
        if kind == "property":
            key = (reg["path"], reg["property"])
            if key not in prop_prop_keys or prop_prop_keys[key] != reg["value"]:
                clobbered.append(reg)
        elif kind == "node":
            if (reg["path"], reg["type"]) not in prop_nodes:
                clobbered.append(reg)
        elif kind == "sub_resource":
            sub_key = (reg["type"], reg["id"])
            if sub_key not in prop_subs or prop_subs[sub_key] != reg.get("body_hash"):
                clobbered.append(reg)
    return clobbered
