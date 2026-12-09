"""Inspect scene, adapter, and Stage 4 binding consistency."""

from __future__ import annotations

import _b_route_chapter7_slice_wiring_adapters as _wiring_adapters

from pathlib import Path
from types import SimpleNamespace
from typing import Any


def _extract_cs_constructor_bodies(m, cs_clean_text: str) -> list[tuple[str, str]]:
    """Extract C# class constructor bodies from comment/string-stripped source for lifecycle checks."""
    out: list[tuple[str, str]] = []
    for m_cls in m._CS_CLASS_RE.finditer(cs_clean_text):
        cls_name = m_cls.group(1)
        ctor_re = m.re.compile(
            rf"\b(?:(?:public|private|protected|internal)\s+)?{m.re.escape(cls_name)}\s*\([^)]*\)\s*(?::\s*(?:base|this)\s*\([^)]*\)\s*)?\{{",
            m.re.MULTILINE,
        )
        for m_ctor in ctor_re.finditer(cs_clean_text, m_cls.end()):
            start = m_ctor.end()
            depth = 1
            idx = start
            while idx < len(cs_clean_text) and depth > 0:
                ch = cs_clean_text[idx]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                idx += 1
            out.append((cls_name, cs_clean_text[start : max(start, idx - 1)]))
    return out


def _extract_cs_ready_bodies(m, cs_clean_text: str) -> list[str]:
    ready_re = m.re.compile(r"\boverride\s+void\s+_Ready\s*\(\s*\)\s*\{", m.re.MULTILINE)
    bodies: list[str] = []
    for match in ready_re.finditer(cs_clean_text):
        start = match.end()
        depth = 1
        idx = start
        while idx < len(cs_clean_text) and depth > 0:
            if cs_clean_text[idx] == "{":
                depth += 1
            elif cs_clean_text[idx] == "}":
                depth -= 1
            idx += 1
        bodies.append(cs_clean_text[start : max(start, idx - 1)])
    return bodies


def inspect_scene_and_adapter_wiring(
    m,
    root_path: Path,
    *,
    scene_paths: list[str],
    adapter_paths: list[str],
    binding_objects: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministically inspect .tscn scenes (recursively) and C#/GD adapters for honest AC-3 checks."""
    findings: list[dict[str, Any]] = []
    all_scene_paths, all_adapter_paths, seen_adapters = _collect_wiring_paths(m,
        root_path, scene_paths, adapter_paths, findings,
    )
    state = SimpleNamespace(
        findings=findings, parsed_scenes={}, manual_region_inventory={}, script_class_bases={},
        scene_node_script_classes={}, all_scene_paths=all_scene_paths, all_adapter_paths=all_adapter_paths,
        seen_adapters=seen_adapters,
    )
    for srel in all_scene_paths:
        _inspect_scene_wiring(m, root_path, srel, state)
    autoload_names = m._parse_project_autoloads(root_path)
    for arel in all_adapter_paths:
        _wiring_adapters._inspect_adapter_wiring(m, root_path, arel, autoload_names, state)
    _check_stage4_bound_nodes(m, binding_objects, state)
    parsed_scenes = state.parsed_scenes
    manual_region_inventory = state.manual_region_inventory
    return {
        "wiring_static_ok": len(findings) == 0,
        "scenes_inspected": all_scene_paths,
        "adapters_inspected": all_adapter_paths,
        "findings": findings,
        "parsed_scenes": parsed_scenes,
        "manual_region_inventory": manual_region_inventory,
    }


def _collect_wiring_paths(m, root_path, scene_paths, adapter_paths, findings):
    all_scene_paths: list[str] = []
    seen_scenes: set[str] = set()
    for p in scene_paths:
        raw_p = str(p or "").strip()
        if not raw_p:
            continue
        _target, canon, path_err = m._resolve_contained_path(
            root_path, raw_p, label="scene_path", entity_id=raw_p
        )
        if path_err is not None or canon is None:
            findings.append(
                {
                    "failure_kind": "unsafe_scene_path",
                    "status": "failed",
                    "scene_path": raw_p,
                    "adapter_path": None,
                    "node_path": None,
                    "message": f"Declared scene path escapes repository or crosses reparse point: {raw_p}",
                    "return_stage": "4",
                }
            )
            continue
        if canon.endswith(".tscn") and canon not in seen_scenes:
            seen_scenes.add(canon)
            all_scene_paths.append(canon)

    all_adapter_paths: list[str] = []
    seen_adapters: set[str] = set()
    for p in adapter_paths:
        raw_p = str(p or "").strip()
        if not raw_p:
            continue
        _target, canon, path_err = m._resolve_contained_path(
            root_path, raw_p, label="adapter_path", entity_id=raw_p
        )
        if path_err is not None or canon is None:
            findings.append(
                {
                    "failure_kind": "unsafe_adapter_path",
                    "status": "failed",
                    "scene_path": all_scene_paths[0] if all_scene_paths else None,
                    "adapter_path": raw_p,
                    "node_path": None,
                    "message": f"Declared adapter path escapes repository or crosses reparse point: {raw_p}",
                    "return_stage": "4",
                }
            )
            continue
        if canon.endswith((".cs", ".gd")) and canon not in seen_adapters:
            seen_adapters.add(canon)
            all_adapter_paths.append(canon)
    return all_scene_paths, all_adapter_paths, seen_adapters


def _inspect_scene_wiring(m, root_path, srel, state):
    findings = state.findings
    parsed_scenes = state.parsed_scenes
    manual_region_inventory = state.manual_region_inventory
    scene_node_script_classes = state.scene_node_script_classes
    parsed, scene_findings = m._parse_tscn_with_instances(root_path, srel)
    findings.extend(scene_findings)
    if parsed is None:
        return
    parsed_scenes[srel] = parsed
    manual_region_inventory[srel] = list(parsed["manual_regions"])
    node_classes: dict[str, tuple[str, str | None]] = {}
    scene_node_script_classes[srel] = node_classes
    attached_methods = _read_attached_scene_scripts(m, root_path, srel, parsed, node_classes, state)
    _check_scene_signals(m, srel, parsed, attached_methods, findings)
    _check_scene_adapter_attachment(m, srel, parsed, state.all_adapter_paths, findings)


def _read_attached_scene_scripts(m, root_path, srel, parsed, node_classes, state):
    findings = state.findings
    seen_adapters = state.seen_adapters
    all_adapter_paths = state.all_adapter_paths
    script_class_bases = state.script_class_bases
    attached_methods: dict[str, set[str]] = {}
    for npath, ninfo in parsed["nodes"].items():
        sres = ninfo.get("script_res")
        if not sres:
            continue
        raw_script_rel = m._res_to_repo_rel(sres)
        script_file, script_rel, path_err = m._resolve_contained_path(
            root_path, raw_script_rel, label="script_res", entity_id=f"{srel}:{npath}"
        )
        if path_err is not None or script_file is None or script_rel is None:
            findings.append(
                {
                    "failure_kind": "broken_script_attachment",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": raw_script_rel,
                    "node_path": npath,
                    "message": f"Scene {srel} node '{npath}' attaches unsafe script path {raw_script_rel}",
                    "return_stage": "4",
                }
            )
            continue
        if not script_file.is_file():
            findings.append(
                {
                    "failure_kind": "broken_script_attachment",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": script_rel,
                    "node_path": npath,
                    "message": f"Scene {srel} node '{npath}' attaches missing script {script_rel}",
                    "return_stage": "4",
                }
            )
            continue
        if script_rel not in seen_adapters and script_rel.endswith((".cs", ".gd")):
            seen_adapters.add(script_rel)
            all_adapter_paths.append(script_rel)
        stext = script_file.read_text(encoding="utf-8", errors="replace")
        if script_rel.endswith(".cs"):
            clean_cs = m._strip_comments(stext, is_cs=True, mask_strings=True)
            methods = {
                name for name in m._CS_METHOD_RE.findall(clean_cs) if name not in m._CS_CONTROL_KEYWORDS
            }
            attached_methods[npath] = methods
            for m_cls in m._CS_CLASS_RE.finditer(clean_cs):
                cname = m_cls.group(1)
                bname = m_cls.group(2)
                if cname:
                    node_classes.setdefault(npath, (cname, bname))
                    if bname:
                        script_class_bases[cname] = bname.split(".")[-1]
        else:
            clean_gd = m._strip_comments(stext, is_cs=False, mask_strings=True)
            attached_methods[npath] = set(m._GD_FUNC_RE.findall(clean_gd))
    return attached_methods



def _check_scene_signals(m, srel, parsed, attached_methods, findings):
    for conn in parsed["connections"]:
        from_node = m._resolve_scene_node(parsed, conn["from"], owner_path=".")
        to_node = m._resolve_scene_node(parsed, conn["to"], owner_path=".")
        method = conn["method"]
        if from_node is None:
            findings.append(
                {
                    "failure_kind": "broken_signal_binding",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": None,
                    "node_path": conn["from"],
                    "message": f"Broken signal '{conn['signal']}': source node '{conn['from']}' not found in {srel}",
                    "return_stage": "4",
                }
            )
        if to_node is None:
            findings.append(
                {
                    "failure_kind": "broken_signal_binding",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": None,
                    "node_path": conn["to"],
                    "message": f"Broken signal '{conn['signal']}': target node '{conn['to']}' not found in {srel}",
                    "return_stage": "4",
                }
            )
        elif method and method not in m._GODOT_BUILTIN_NODE_METHODS:
            target_path = to_node["path"]
            if target_path in attached_methods and method not in attached_methods[target_path]:
                findings.append(
                    {
                        "failure_kind": "broken_signal_binding",
                        "status": "failed",
                        "scene_path": srel,
                        "adapter_path": m._res_to_repo_rel(to_node.get("script_res") or ""),
                        "node_path": target_path,
                        "message": (
                            f"Broken signal '{conn['signal']}': handler method '{method}' "
                            f"missing on node '{target_path}' script in {srel}"
                        ),
                        "return_stage": "4",
                    }
                )
            elif target_path not in attached_methods and not to_node.get("script_res"):
                findings.append(
                    {
                        "failure_kind": "lifecycle_mismatch",
                        "status": "failed",
                        "scene_path": srel,
                        "adapter_path": None,
                        "node_path": target_path,
                        "message": (
                            f"Signal '{conn['signal']}' targets method '{method}' on node '{target_path}' "
                            f"without an attached script in {srel}"
                        ),
                        "return_stage": "4",
                    }
                )



def _check_scene_adapter_attachment(m, srel, parsed, all_adapter_paths, findings):
    root_node = parsed["nodes"].get(".")
    if all_adapter_paths and root_node is not None and not root_node.get("script_res"):
        any_script = any(n.get("script_res") for n in parsed["nodes"].values())
        if not any_script:
            findings.append(
                {
                    "failure_kind": "lifecycle_mismatch",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": all_adapter_paths[0],
                    "node_path": ".",
                    "message": f"Scene {srel} has no attached adapter script despite bound adapter {all_adapter_paths[0]}",
                    "return_stage": "4",
                }
            )


def _check_stage4_bound_nodes(m, binding_objects, state):
    findings = state.findings
    all_scene_paths = state.all_scene_paths
    parsed_scenes = state.parsed_scenes
    scene_node_script_classes = state.scene_node_script_classes
    script_class_bases = state.script_class_bases
    for obj in binding_objects:
        if obj.get("availability") != "existing":
            continue
        kind = obj.get("kind")
        if kind not in {"binding", "scene", "adapter"}:
            continue
        meta = m.ch4_binding._parse_prefixed_json(obj.get("lifecycle", ""), m.ch4_binding.STAGE4_LIFECYCLE_PREFIX) or {}
        declared_paths = list(meta.get("node_paths") or [])
        expected_type = str(obj.get("expected_type") or "").strip()
        if declared_paths and parsed_scenes:
            for nref in declared_paths:
                nref_s = str(nref).strip()
                if not nref_s:
                    continue
                matched = None
                matched_srel = None
                for srel, parsed in parsed_scenes.items():
                    found = m._resolve_scene_node(parsed, nref_s, owner_path=".")
                    if found is not None:
                        matched = found
                        matched_srel = srel
                        break
                if matched is None:
                    findings.append(
                        {
                            "failure_kind": "broken_node_binding",
                            "status": "failed",
                            "scene_path": all_scene_paths[0] if all_scene_paths else None,
                            "adapter_path": None,
                            "node_path": nref_s,
                            "message": f"Stage-4 binding '{obj.get('id')}' node_path '{nref_s}' missing in target .tscn",
                            "return_stage": "4",
                        }
                    )
                elif kind == "binding" and expected_type and matched.get("type"):
                    n_cls = scene_node_script_classes.get(matched_srel or "", {}).get(matched["path"])
                    if not m._is_godot_type_compatible(
                        matched["type"],
                        expected_type,
                        node_script_class=n_cls,
                        script_class_bases=script_class_bases,
                    ):
                        findings.append(
                            {
                                "failure_kind": "object_type_mismatch",
                                "status": "failed",
                                "scene_path": matched_srel,
                                "adapter_path": None,
                                "node_path": nref_s,
                                "message": (
                                    f"Stage-4 binding '{obj.get('id')}' expects '{expected_type}' "
                                    f"but node '{nref_s}' in {matched_srel} is '{matched['type']}'"
                                ),
                                "return_stage": "4",
                            }
                        )
