"""Verify adapter node bindings, compatible types, and lifecycle."""

from __future__ import annotations


def _inspect_adapter_wiring(m, root_path, arel, autoload_names, state):
    findings = state.findings
    all_scene_paths = state.all_scene_paths
    parsed_scenes = state.parsed_scenes
    afile, canon_arel, path_err = m._resolve_contained_path(
        root_path, arel, label="adapter_path", entity_id=arel
    )
    if path_err is not None or afile is None or canon_arel is None:
        findings.append(
            {
                "failure_kind": "unsafe_adapter_path",
                "status": "failed",
                "scene_path": all_scene_paths[0] if all_scene_paths else None,
                "adapter_path": arel,
                "node_path": None,
                "message": f"Declared adapter path is unsafe: {arel}",
                "return_stage": "4",
            }
        )
        return
    if not afile.is_file():
        findings.append(
            {
                "failure_kind": "missing_adapter_file",
                "status": "failed",
                "scene_path": all_scene_paths[0] if all_scene_paths else None,
                "adapter_path": canon_arel,
                "node_path": None,
                "message": f"Declared adapter file does not exist: {canon_arel}",
                "return_stage": "4",
            }
        )
        return
    atext = afile.read_text(encoding="utf-8", errors="replace")
    attached_targets: list[tuple[str, str]] = []
    for srel, parsed in parsed_scenes.items():
        for npath, ninfo in parsed["nodes"].items():
            if m._res_to_repo_rel(ninfo.get("script_res") or "").casefold() == canon_arel.casefold():
                attached_targets.append((srel, npath))
    candidate_targets = attached_targets or [(srel, ".") for srel in parsed_scenes.keys()]

    if canon_arel.endswith(".cs"):
        _check_cs_adapter(m, canon_arel, atext, candidate_targets, autoload_names, state)
    elif canon_arel.endswith(".gd") and candidate_targets:
        _check_gd_adapter(m, canon_arel, atext, candidate_targets, autoload_names, state)


def _check_cs_adapter(m, canon_arel, atext, candidate_targets, autoload_names, state):
    findings = state.findings
    script_class_bases = state.script_class_bases
    no_comments = m._strip_comments(atext, is_cs=True, mask_strings=False)
    clean_code = m._strip_comments(atext, is_cs=True, mask_strings=True)
    for m_cls in m._CS_CLASS_RE.finditer(clean_code):
        if m_cls.group(1) and m_cls.group(2):
            script_class_bases[m_cls.group(1)] = m_cls.group(2).split(".")[-1]
    _check_cs_adapter_lifecycle(m, canon_arel, clean_code, candidate_targets, findings)
    if candidate_targets:
        _check_typed_cs_nodes(m, canon_arel, no_comments, candidate_targets, autoload_names, state)
        _check_untyped_cs_nodes(m, canon_arel, no_comments, candidate_targets, autoload_names, state)


def _check_cs_adapter_lifecycle(m, canon_arel, clean_code, candidate_targets, findings):
    for cls_name, ctor_body in m._extract_cs_constructor_bodies(clean_code):
        if m.re.search(r"\b(?:GetNode|GetNodeOrNull|GetTree)\s*[<\(]", ctor_body):
            findings.append(
                {
                    "failure_kind": "lifecycle_mismatch",
                    "status": "failed",
                    "scene_path": candidate_targets[0][0] if candidate_targets else None,
                    "adapter_path": canon_arel,
                    "node_path": candidate_targets[0][1] if candidate_targets else ".",
                    "message": (
                        f"Lifecycle mismatch in {canon_arel}: constructor '{cls_name}' accesses "
                        "scene tree nodes before _Ready()"
                    ),
                    "return_stage": "6",
                }
            )
    # Lifecycle anti-pattern 2: unconditional self QueueFree/Free inside _Ready().
    for ready_body in m._extract_cs_ready_bodies(clean_code):
        has_self_free = bool(
            m.re.search(r"(?<![A-Za-z0-9_\.])(?:this\.)?(?:QueueFree|Free)\s*\(\s*\)", ready_body)
        )
        has_guard = bool(m.re.search(r"\bif\b|\?", ready_body))
        if has_self_free and not has_guard:
            findings.append(
                {
                    "failure_kind": "lifecycle_mismatch",
                    "status": "failed",
                    "scene_path": candidate_targets[0][0] if candidate_targets else None,
                    "adapter_path": canon_arel,
                    "node_path": candidate_targets[0][1] if candidate_targets else ".",
                    "message": (
                        f"Lifecycle mismatch in {canon_arel}: _Ready() unconditionally frees active bound surface"
                    ),
                    "return_stage": "6",
                }
            )



def _check_typed_cs_nodes(m, canon_arel, no_comments, candidate_targets, autoload_names, state):
    findings = state.findings
    parsed_scenes = state.parsed_scenes
    scene_node_script_classes = state.scene_node_script_classes
    script_class_bases = state.script_class_bases
    for m_gn in m._CS_GETNODE_RE.finditer(no_comments):
        expected_t = m_gn.group(1).strip()
        node_ref = m_gn.group(2).strip()
        if m._is_declared_autoload_ref(node_ref, autoload_names):
            continue
        matched_node = None
        matched_scene = None
        for srel, owner_npath in candidate_targets:
            found = m._resolve_scene_node(parsed_scenes[srel], node_ref, owner_path=owner_npath)
            if found is not None:
                matched_node = found
                matched_scene = srel
                break
        if matched_node is None:
            findings.append(
                {
                    "failure_kind": "broken_node_binding",
                    "status": "failed",
                    "scene_path": candidate_targets[0][0],
                    "adapter_path": canon_arel,
                    "node_path": node_ref,
                    "message": (
                        f"Broken node binding in {canon_arel}: GetNode<{expected_t}>(\"{node_ref}\") "
                        f"not found in {candidate_targets[0][0]}"
                    ),
                    "return_stage": "4",
                }
            )
        else:
            actual_t = matched_node.get("type", "")
            n_cls = (
                scene_node_script_classes.get(matched_scene or "", {}).get(matched_node["path"])
                if matched_scene
                else None
            )
            if actual_t and not m._is_godot_type_compatible(
                actual_t,
                expected_t,
                node_script_class=n_cls,
                script_class_bases=script_class_bases,
            ):
                findings.append(
                    {
                        "failure_kind": "object_type_mismatch",
                        "status": "failed",
                        "scene_path": matched_scene,
                        "adapter_path": canon_arel,
                        "node_path": node_ref,
                        "message": (
                            f"Object type mismatch in {canon_arel} vs {matched_scene}: "
                            f"node '{node_ref}' is '{actual_t}' in .tscn but bound as '{expected_t}'"
                        ),
                        "return_stage": "4",
                    }
                )



def _check_untyped_cs_nodes(m, canon_arel, no_comments, candidate_targets, autoload_names, state):
    findings = state.findings
    parsed_scenes = state.parsed_scenes
    for m_untyped in m._CS_GETNODE_UNTYPED_RE.finditer(no_comments):
        node_ref = m_untyped.group(1).strip()
        if m._is_declared_autoload_ref(node_ref, autoload_names):
            continue
        if not any(
            m._resolve_scene_node(parsed_scenes[srel], node_ref, owner_path=owner_npath) is not None
            for srel, owner_npath in candidate_targets
        ):
            findings.append(
                {
                    "failure_kind": "broken_node_binding",
                    "status": "failed",
                    "scene_path": candidate_targets[0][0],
                    "adapter_path": canon_arel,
                    "node_path": node_ref,
                    "message": (
                        f"Broken node binding in {canon_arel}: GetNode(\"{node_ref}\") "
                        f"not found in {candidate_targets[0][0]}"
                    ),
                    "return_stage": "4",
                }
            )



def _check_gd_adapter(m, canon_arel, atext, candidate_targets, autoload_names, state):
    findings = state.findings
    parsed_scenes = state.parsed_scenes
    no_comments_gd = m._strip_comments(atext, is_cs=False, mask_strings=False)
    gd_lines = no_comments_gd.splitlines()
    resolved_gd_vars: set[str] = set()
    for m_gd in m._GD_NODE_REF_RE.finditer(no_comments_gd):
        is_or_null = bool(m_gd.group(1))
        node_ref = (m_gd.group(2) or m_gd.group(3) or m_gd.group(4) or "").strip()
        if not node_ref:
            continue
        if m._is_declared_autoload_ref(node_ref, autoload_names):
            continue
        prefix = no_comments_gd[max(0, m_gd.start() - 64) : m_gd.start()]
        if is_or_null:
            m_recv = m._GD_PREV_IDENT_DOT_RE.search(prefix)
            if m_recv and m_recv.group(1) != "self":
                # Optional lookup on a child/external node, not self's scene tree.
                continue
        line_idx = no_comments_gd[: m_gd.start()].count("\n")
        cur_line = gd_lines[line_idx] if line_idx < len(gd_lines) else ""
        m_lhs = m._GD_ASSIGN_LHS_RE.match(cur_line)
        lhs_var = m_lhs.group(1) if m_lhs else ""
        matched_any = any(
            m._resolve_scene_node(parsed_scenes[srel], node_ref, owner_path=owner_npath) is not None
            for srel, owner_npath in candidate_targets
        )
        if matched_any:
            if lhs_var:
                resolved_gd_vars.add(lhs_var)
            continue
        if is_or_null and lhs_var and lhs_var in resolved_gd_vars and line_idx > 0:
            prev_non_empty = ""
            for p_idx in range(line_idx - 1, max(-1, line_idx - 4), -1):
                if gd_lines[p_idx].strip():
                    prev_non_empty = gd_lines[p_idx]
                    break
            m_if = m._GD_NULL_FALLBACK_IF_RE.match(prev_non_empty)
            if m_if and m_if.group(1) == lhs_var:
                # Defensive fallback get_node_or_null after an already-resolved primary path.
                continue
        findings.append(
            {
                "failure_kind": "broken_node_binding",
                "status": "failed",
                "scene_path": candidate_targets[0][0],
                "adapter_path": canon_arel,
                "node_path": node_ref,
                "message": (
                    f"Broken node binding in {canon_arel}: node ref '{node_ref}' "
                    f"not found in {candidate_targets[0][0]}"
                ),
                "return_stage": "4",
            }
        )
