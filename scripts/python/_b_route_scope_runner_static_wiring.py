"""Scope runner static wiring."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_scope_runner_csharp_wiring as _csharp_wiring
import _b_route_scope_runner_gdscript_wiring as _gdscript_wiring


def _check_scene_resource_paths(_owner, snapshot_root, srel, scene_text, findings):
    for m in _owner._EXT_RES_PATH_RE.finditer(scene_text):
        res_rel = m.group(1)
        try:
            res_file = _owner.safe_path(snapshot_root, res_rel)
        except ValueError:
            findings.append({
                "failure_kind": "unsafe_ext_resource",
                "status": "failed",
                "scene_path": srel,
                "adapter_path": res_rel,
                "node_path": None,
                "message": f"Scene {srel} references unsafe ext_resource res://{res_rel}",
                "return_stage": "4",
            })
            continue
        if not res_file.is_file():
            findings.append({
                "failure_kind": "missing_ext_resource",
                "status": "failed",
                "scene_path": srel,
                "adapter_path": res_rel,
                "node_path": None,
                "message": f"Scene {srel} references missing ext_resource res://{res_rel}",
                "return_stage": "4",
            })


def _collect_attached_wiring_scripts(_owner, snapshot_root, nodes):
    scripts_to_scan: list[tuple[str, str]] = []
    seen_scan: set[tuple[str, str]] = set()
    for npath, ninfo in nodes.items():
        sres = ninfo.get("script_res") or ""
        if not sres:
            continue
        script_rel = sres.removeprefix("res://")
        key = (npath, script_rel.casefold())
        if key not in seen_scan:
            seen_scan.add(key)
            scripts_to_scan.append((npath, script_rel))
        for pre_rel in sorted(_owner._collect_preloaded_scripts(snapshot_root, [script_rel])):
            pkey = (npath, pre_rel.casefold())
            if pkey not in seen_scan:
                seen_scan.add(pkey)
                scripts_to_scan.append((npath, pre_rel))
    return scripts_to_scan


def _inspect_attached_scene_wiring(
    _owner, snapshot_root, srel, scripts_to_scan, button_nodes, connected_methods,
    programmatically_connected_buttons, script_methods_by_node, declared_pressed_handlers,
    findings,
):
    for npath, script_rel in scripts_to_scan:
        try:
            sfile = _owner.safe_path(snapshot_root, script_rel)
        except ValueError:
            continue
        if not sfile.is_file():
            continue
        raw_stext = sfile.read_text(encoding="utf-8", errors="replace")
        is_cs = script_rel.endswith(".cs")
        no_comments = _owner._strip_comments(raw_stext, is_cs=is_cs, mask_strings=False)
        masked = _owner._strip_comments(raw_stext, is_cs=is_cs, mask_strings=True)

        if is_cs:
            _csharp_wiring._inspect_csharp_script(_owner,
                srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods, programmatically_connected_buttons, script_methods_by_node, declared_pressed_handlers, findings,
            )
        elif script_rel.endswith(".gd"):
            _gdscript_wiring._inspect_gdscript_script(_owner,
                srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods, programmatically_connected_buttons, script_methods_by_node, declared_pressed_handlers, findings,
            )


def _inspect_wiring_scene(_owner, snapshot_root, srel, parsed_scenes, findings):
    scene_file = _owner.safe_path(snapshot_root, srel)
    if not scene_file.is_file():
        return
    scene_text = scene_file.read_text(encoding="utf-8", errors="replace")
    _check_scene_resource_paths(_owner, snapshot_root, srel, scene_text, findings)

    parsed = parsed_scenes.get(srel)
    if not isinstance(parsed, dict):
        return
    nodes = parsed.get("nodes") or {}
    connections = parsed.get("connections") or []
    button_nodes = [
        npath for npath, ninfo in nodes.items()
        if ninfo.get("type") in _owner._BUTTON_NODE_TYPES
    ]
    pressed_sources = {
        conn.get("from", "") for conn in connections if conn.get("signal") == "pressed"
    }
    connected_methods = {conn.get("method", "") for conn in connections if conn.get("method")}
    programmatically_connected_buttons: set[str] = set()
    script_methods_by_node: dict[str, tuple[str, set[str]]] = {}
    declared_pressed_handlers: list[tuple[str, str]] = []
    scripts_to_scan = _collect_attached_wiring_scripts(_owner, snapshot_root, nodes)
    _inspect_attached_scene_wiring(_owner,
        snapshot_root, srel, scripts_to_scan, button_nodes, connected_methods, programmatically_connected_buttons, script_methods_by_node, declared_pressed_handlers, findings,
    )

    # 2. Verify EVERY interactive Button node individually has a pressed connection (in .tscn or programmatic).
    for bpath in button_nodes:
        if bpath not in pressed_sources and bpath not in programmatically_connected_buttons:
            findings.append({
                "failure_kind": "disconnected_signal_binding",
                "status": "failed",
                "scene_path": srel,
                "adapter_path": None,
                "node_path": bpath,
                "message": (
                    f"Interactive button node '{bpath}' in {srel} has no 'pressed' signal connection "
                    "in .tscn or attached adapter script"
                ),
                "return_stage": "4",
            })

    # 3. Verify pressed handler methods declared in attached scripts are wired if buttons exist.
    if button_nodes:
        for script_rel, handler in declared_pressed_handlers:
            if handler not in connected_methods:
                findings.append({
                    "failure_kind": "disconnected_signal_binding",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": script_rel,
                    "node_path": ".",
                    "message": (
                        f"Pressed handler '{handler}' in {script_rel} is not connected by any "
                        f"[connection] in {srel} or programmatic subscription"
                    ),
                    "return_stage": "4",
                })


def inspect_scoped_static_wiring(
    _owner, snapshot_root: Path, *, scene_paths: list[str], adapter_paths: list[str],
    binding_objects: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run static .tscn/adapter/signal/node/type wiring inspection in the isolated snapshot."""
    if not scene_paths and not adapter_paths:
        return {
            "applicable": False,
            "wiring_static_ok": True,
            "scenes_inspected": [],
            "adapters_inspected": [],
            "findings": [],
        }

    scoped_adapter_paths = _owner._filter_adapters_for_scenes(
        snapshot_root, scene_paths, adapter_paths, binding_objects
    )

    base = _owner.ch7_slice.inspect_scene_and_adapter_wiring(
        snapshot_root,
        scene_paths=scene_paths,
        adapter_paths=scoped_adapter_paths,
        binding_objects=binding_objects,
    )
    findings = list(base.get("findings") or [])
    parsed_scenes = base.get("parsed_scenes") or {}

    for srel in base.get("scenes_inspected") or []:
        _inspect_wiring_scene(_owner, snapshot_root, srel, parsed_scenes, findings)

    return {
        "applicable": True,
        "wiring_static_ok": len(findings) == 0,
        "scenes_inspected": list(base.get("scenes_inspected") or []),
        "adapters_inspected": list(base.get("adapters_inspected") or []),
        "findings": findings,
    }
