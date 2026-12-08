"""Parse scene file declarations and preserve native manual regions."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _res_to_repo_rel(m, res_path: str) -> str:
    s = str(res_path or "").strip()
    if s.startswith("res://"):
        s = s.removeprefix("res://")
    return m._norm_rel(s)


def _is_manual_sub_resource_type(m, sub_type: str) -> bool:
    return sub_type in {"Animation", "AnimationLibrary", "Theme"} or sub_type.startswith("StyleBox")


def _parse_tscn(m, scene_text: str) -> dict[str, Any]:
    """Parse Godot scene resource declarations, nodes, connections, and manual regions."""
    ext_resources = {}
    for match in m._EXT_RES_RE.finditer(scene_text):
        ext_resources[match.group(2)] = match.group(1)
    for match in m._EXT_RES_ALT_RE.finditer(scene_text):
        ext_resources.setdefault(match.group(1), match.group(2))
    result = {
        "root_name": None,
        "ext_resources": ext_resources,
        "nodes": {},
        "unique_names": {},
        "connections": [],
        "sub_resources": [],
        "manual_regions": [],
    }
    _read_scene_body(m, scene_text, result)
    return result


def _parse_tscn_with_instances(m, root_path: Path, srel: str, *, depth: int, visited: frozenset[str]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Parse a .tscn file and recursively resolve child scene instances via instance=ExtResource(...)."""
    findings: list[dict[str, Any]] = []
    target, canon_rel, path_err = m._resolve_contained_path(
        root_path, srel, label="scene_path", entity_id=srel
    )
    if path_err is not None or target is None or canon_rel is None:
        findings.append(
            {
                "failure_kind": "unsafe_scene_path",
                "status": "failed",
                "scene_path": srel,
                "adapter_path": None,
                "node_path": None,
                "message": f"Scene path escapes repository or crosses reparse point: {srel}",
                "return_stage": "4",
            }
        )
        return None, findings
    if not target.is_file():
        findings.append(
            {
                "failure_kind": "missing_scene_file" if depth == 0 else "broken_node_binding",
                "status": "failed",
                "scene_path": canon_rel,
                "adapter_path": None,
                "node_path": None,
                "message": (
                    f"Declared target-slice scene file does not exist: {canon_rel}"
                    if depth == 0
                    else f"Instanced child scene does not exist: {canon_rel}"
                ),
                "return_stage": "4",
            }
        )
        return None, findings
    text = target.read_text(encoding="utf-8", errors="replace")
    parsed = m._parse_tscn(text)
    if depth >= 16 or canon_rel in visited:
        return parsed, findings
    _merge_child_instances(m, root_path, parsed, canon_rel, depth, visited, findings)
    return parsed, findings


def _parse_project_autoloads(m, root_path: Path) -> set[str]:
    """Read Godot [autoload] singleton names from project.godot when present."""
    proj = root_path / "project.godot"
    if not proj.is_file():
        return set()
    autoloads: set[str] = set()
    in_autoload = False
    for raw_line in proj.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            in_autoload = line == "[autoload]"
            continue
        if not in_autoload or not line or line.startswith(";"):
            continue
        match = m._PROJECT_AUTOLOAD_ENTRY_RE.match(line)
        if match:
            autoloads.add(match.group(1))
    return autoloads


def _is_declared_autoload_ref(m, node_ref: str, autoload_names: set[str]) -> bool:
    cleaned = str(node_ref or "").strip().replace("\\", "/")
    if not cleaned.startswith("/root/") or not autoload_names:
        return False
    tail = cleaned[len("/root/") :]
    first_seg = tail.split("/", 1)[0]
    return first_seg in autoload_names


def _resolve_scene_node(m, parsed_scene: dict[str, Any], raw_ref: str, *, owner_path: str) -> dict[str, Any] | None:
    """Resolve a Godot node path relative to owner_path (supports '.', '..', '%UniqueName', and '/root/<RootName>/...')."""
    ref = str(raw_ref or "").strip()
    if not ref:
        return None
    nodes = parsed_scene["nodes"]
    norm_owner = "." if not owner_path or owner_path == "." else m._norm_rel(owner_path)
    if ref == ".":
        return nodes.get(norm_owner)
    if ref.startswith("%"):
        body = ref[1:]
        uname = body.split("/", 1)[0]
        target_path = parsed_scene["unique_names"].get(uname)
        if not target_path:
            return None
        rest = body.split("/", 1)[1] if "/" in body else ""
        if not rest:
            return nodes.get(target_path)
        return m._resolve_scene_node(parsed_scene, rest, owner_path=target_path)

    cleaned = ref.replace("\\", "/")
    if cleaned.startswith("/"):
        if cleaned.startswith("/root/"):
            root_node = nodes.get(".")
            root_name = str(root_node.get("name") or "") if isinstance(root_node, dict) else ""
            tail = cleaned[len("/root/") :]
            parts = [p for p in tail.split("/") if p]
            if root_name and parts and parts[0] == root_name:
                if len(parts) == 1:
                    return root_node
                return m._resolve_scene_node(parsed_scene, "/".join(parts[1:]), owner_path=".")
        return None
    base_parts = [] if norm_owner == "." else [p for p in norm_owner.split("/") if p]
    for seg in cleaned.split("/"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            if not base_parts:
                return None
            base_parts.pop()
        else:
            base_parts.append(seg)
    resolved_path = "." if not base_parts else "/".join(base_parts)
    return nodes.get(resolved_path)


def _read_scene_body(m, scene_text: str, result: dict[str, Any]) -> None:
    ext_resources = result["ext_resources"]
    manual_regions = result["manual_regions"]
    current_node_path = None
    current_sub_resource = None
    current_sub_lines = []
    for raw_line in scene_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("["):
            _record_manual_resource(m, current_sub_resource, current_sub_lines, manual_regions)
            current_node_path = None
            current_sub_resource = None
            current_sub_lines = []
            sub_resource = m._SUB_RES_HEADER_RE.match(line)
            if sub_resource:
                current_sub_resource = dict(m._ATTR_RE.findall(sub_resource.group(1)))
                result["sub_resources"].append(current_sub_resource)
                continue
            node_header = m._NODE_HEADER_RE.match(line)
            if node_header:
                current_node_path = _record_scene_node(m, node_header.group(1), result)
                continue
            connection = m._CONN_HEADER_RE.match(line)
            if connection:
                attrs = dict(m._ATTR_RE.findall(connection.group(1)))
                result["connections"].append(
                    {key: attrs.get(key, "") for key in ("signal", "from", "to", "method")}
                )
            continue
        if current_sub_resource is not None:
            current_sub_lines.append(line)
            continue
        if current_node_path is not None and current_node_path in result["nodes"]:
            _read_scene_property(m,
                line, result["nodes"][current_node_path], current_node_path,
                ext_resources, result["unique_names"], manual_regions,
            )
    _record_manual_resource(m, current_sub_resource, current_sub_lines, manual_regions)


def _record_manual_resource(m, resource, resource_lines, manual_regions) -> None:
    if resource is not None and m._is_manual_sub_resource_type(resource.get("type", "")):
        manual_regions.append({
            "kind": "sub_resource",
            "type": resource.get("type", ""),
            "id": resource.get("id", ""),
            "body_hash": m.codec.raw_digest("\n".join(resource_lines).encode("utf-8")),
        })


def _record_scene_node(m, header_body: str, result: dict[str, Any]) -> str:
    node = _read_scene_node(m, header_body, result["ext_resources"])
    node_path = node["path"]
    result["nodes"][node_path] = node
    if node["parent"] is None:
        result["root_name"] = node["name"]
    if node["type"] in {"AnimationPlayer", "AudioStreamPlayer", "GPUParticles2D", "CPUParticles2D"}:
        result["manual_regions"].append({"kind": "node", "path": node_path, "type": node["type"]})
    return node_path


def _read_scene_node(m, header_body: str, ext_resources: dict[str, str]) -> dict[str, Any]:
    attrs = dict(m._ATTR_RE.findall(header_body))
    name = attrs.get("name", "")
    ntype = attrs.get("type", "")
    parent = attrs.get("parent")
    m_inst = m._INSTANCE_EXT_RE.search(header_body)
    inst_res = None
    if m_inst:
        inst_id = m_inst.group(1)
        inst_res = ext_resources.get(inst_id) or inst_id
    if parent is None:
        node_path = "."
    elif parent == ".":
        node_path = name
    else:
        node_path = f"{parent}/{name}"
    return {
        "name": name,
        "type": ntype,
        "parent": parent,
        "path": node_path,
        "script_res": None,
        "instance_res": inst_res,
        "unique": False,
        "manual_props": {},
    }


def _read_scene_property(
    m,
    line: str,
    node_info: dict[str, Any],
    current_node_path: str,
    ext_resources: dict[str, str],
    unique_names: dict[str, str],
    manual_regions: list[dict[str, Any]],
) -> None:
    m_script = m._SCRIPT_EXT_RE.match(line)
    if m_script:
        res_id = m_script.group(1)
        node_info["script_res"] = ext_resources.get(res_id) or res_id
        return
    if line.replace(" ", "") == "unique_name_in_owner=true":
        node_info["unique"] = True
        unique_names[node_info["name"]] = current_node_path
        return
    if "=" in line:
        prop_key, prop_val = [p.strip() for p in line.split("=", 1)]
        if any(prop_key == pref or prop_key.startswith(pref) for pref in m._MANUAL_PROP_PREFIXES):
            node_info["manual_props"][prop_key] = prop_val
            manual_regions.append(
                {
                    "kind": "property",
                    "path": current_node_path,
                    "property": prop_key,
                    "value": prop_val,
                }
            )


def _merge_child_instances(
    m,
    root_path: Path,
    parsed: dict[str, Any],
    canon_rel: str,
    depth: int,
    visited: frozenset[str],
    findings: list[dict[str, Any]],
) -> None:
    next_visited = visited | {canon_rel}
    node_items = list(parsed["nodes"].items())
    for npath, ninfo in node_items:
        inst_res = ninfo.get("instance_res")
        if not inst_res:
            continue
        child_rel = m._res_to_repo_rel(inst_res)
        child_parsed, child_findings = m._parse_tscn_with_instances(
            root_path, child_rel, depth=depth + 1, visited=next_visited
        )
        for cf in child_findings:
            if cf.get("node_path") is None:
                cf["node_path"] = npath
            findings.append(cf)
        if child_parsed is None:
            continue
        child_root = child_parsed["nodes"].get(".")
        if child_root is not None:
            if ninfo.get("type") and child_root.get("type"):
                if not m._is_godot_type_compatible(child_root["type"], ninfo["type"]):
                    findings.append(
                        {
                            "failure_kind": "object_type_mismatch",
                            "status": "failed",
                            "scene_path": canon_rel,
                            "adapter_path": None,
                            "node_path": npath,
                            "message": (
                                f"Instanced scene '{child_rel}' root type '{child_root['type']}' "
                                f"is incompatible with node '{npath}' type '{ninfo['type']}' in {canon_rel}"
                            ),
                            "return_stage": "4",
                        }
                    )
            if not ninfo.get("type") and child_root.get("type"):
                ninfo["type"] = child_root["type"]
            if not ninfo.get("script_res") and child_root.get("script_res"):
                ninfo["script_res"] = child_root["script_res"]
        for cpath, cinfo in child_parsed["nodes"].items():
            if cpath == ".":
                continue
            merged_path = cpath if npath == "." else f"{npath}/{cpath}"
            if merged_path not in parsed["nodes"]:
                merged_node = m.deepcopy(cinfo)
                merged_node["path"] = merged_path
                parsed["nodes"][merged_path] = merged_node
            else:
                # Preserve parent override while inheriting child type/script if omitted in parent.
                existing_n = parsed["nodes"][merged_path]
                if not existing_n.get("type") and cinfo.get("type"):
                    existing_n["type"] = cinfo["type"]
                if not existing_n.get("script_res") and cinfo.get("script_res"):
                    existing_n["script_res"] = cinfo["script_res"]
