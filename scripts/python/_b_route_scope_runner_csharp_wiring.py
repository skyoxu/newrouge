"""Scope runner csharp wiring."""

from __future__ import annotations


def _inspect_csharp_script(
    _owner, srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods,
    programmatically_connected_buttons, script_methods_by_node, declared_pressed_handlers,
    findings,
):
    methods = set(_owner._CS_METHOD_DECL_RE.findall(masked))
    cs_delegate_vars = set(
        _owner.re.findall(
            r"\b(?:System\.)?(?:Action(?:<[^>]+>)?|Callable)\s+([A-Za-z_][A-Za-z0-9_]*)\b",
            masked,
        )
    ) | set(
        _owner.re.findall(
            r"\bvar\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)\s*=>",
            masked,
        )
    )
    script_methods_by_node[npath] = (script_rel, methods)
    for mh in _owner._CS_HANDLER_PRESSED_RE.finditer(masked):
        declared_pressed_handlers.append((script_rel, mh.group(1)))
    var_to_node: dict[str, str] = {}
    array_var_to_nodes: dict[str, set[str]] = {}
    for mv in _owner._CS_GETNODE_ASSIGN_RE.finditer(no_comments):
        vname = mv.group(1)
        vidx = mv.group(2)
        resolved_btn = _owner._resolve_button_target(mv.group(3), npath, button_nodes)
        if resolved_btn:
            if vidx is not None:
                var_to_node[f"{vname}[{vidx.strip()}]"] = resolved_btn
                array_var_to_nodes.setdefault(vname, set()).add(resolved_btn)
            else:
                var_to_node[vname] = resolved_btn
    _check_direct_csharp_pressed_bindings(_owner,
        srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods, programmatically_connected_buttons, findings, methods, cs_delegate_vars, var_to_node,
    )
    _check_csharp_pressed_helpers(_owner,
        srel, npath, script_rel, masked, connected_methods, programmatically_connected_buttons, findings, methods, cs_delegate_vars, var_to_node, array_var_to_nodes,
    )
    _check_csharp_connect_and_self(_owner,
        srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods, programmatically_connected_buttons, findings, methods, var_to_node,
    )


def _check_direct_csharp_pressed_bindings(
    _owner, srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods,
    programmatically_connected_buttons, findings, methods, cs_delegate_vars, var_to_node,
):
    for mi in _owner._CS_INLINE_PRESSED_ADD_RE.finditer(no_comments):
        resolved_btn = _owner._resolve_button_target(mi.group(1), npath, button_nodes)
        handler = mi.group(2)
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)
        if handler:
            connected_methods.add(handler)
            if handler not in methods:
                findings.append({
                    "failure_kind": "missing_signal_handler",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": script_rel,
                    "node_path": resolved_btn or npath,
                    "message": f"Programmatic pressed handler '{handler}' is not declared in {script_rel}",
                    "return_stage": "4",
                })
    # Variable btn.Pressed += Handler
    for mp in _owner._CS_VAR_PRESSED_ADD_RE.finditer(masked):
        var_name, handler = mp.group(1), mp.group(2)
        resolved_btn = var_to_node.get(var_name)
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)
        if handler:
            connected_methods.add(handler)
            if handler not in methods and handler not in cs_delegate_vars:
                findings.append({
                    "failure_kind": "missing_signal_handler",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": script_rel,
                    "node_path": resolved_btn or npath,
                    "message": f"Programmatic pressed handler '{handler}' is not declared in {script_rel}",
                    "return_stage": "4",
                })
    # Variable btn.Pressed += () => ...
    for ml in _owner._CS_VAR_PRESSED_LAMBDA_RE.finditer(masked):
        resolved_btn = var_to_node.get(ml.group(1))
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)


def _check_csharp_connect_and_self(
    _owner, srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods,
    programmatically_connected_buttons, findings, methods, var_to_node,
):
    for mc in _owner._CS_VAR_CONNECT_PRESSED_RE.finditer(no_comments):
        var_name = mc.group(1)
        handler = mc.group(2) or mc.group(3) or mc.group(4) or ""
        resolved_btn = var_to_node.get(var_name)
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)
        if handler:
            connected_methods.add(handler)
            if handler not in methods:
                findings.append({
                    "failure_kind": "missing_signal_handler",
                    "status": "failed",
                    "scene_path": srel,
                    "adapter_path": script_rel,
                    "node_path": resolved_btn or npath,
                    "message": f"Programmatic pressed handler '{handler}' is not declared in {script_rel}",
                    "return_stage": "4",
                })
    # Self-attached script on a Button node: Pressed += Handler
    if npath in button_nodes:
        for ms in _owner._CS_SELF_PRESSED_ADD_RE.finditer(masked):
            handler = ms.group(1)
            programmatically_connected_buttons.add(npath)
            if handler:
                connected_methods.add(handler)
                if handler not in methods:
                    findings.append({
                        "failure_kind": "missing_signal_handler",
                        "status": "failed",
                        "scene_path": srel,
                        "adapter_path": script_rel,
                        "node_path": npath,
                        "message": f"Self pressed handler '{handler}' is not declared in {script_rel}",
                        "return_stage": "4",
                    })


def _check_csharp_pressed_helpers(
    _owner, srel, npath, script_rel, masked, connected_methods,
    programmatically_connected_buttons, findings, methods, cs_delegate_vars, var_to_node,
    array_var_to_nodes,
):
    for helper_name in sorted(_owner._find_cs_pressed_helper_methods(masked)):
        helper_call_re = _owner.re.compile(
            rf"(?<![A-Za-z0-9_.]){_owner.re.escape(helper_name)}\s*\(\s*([^,\)]+)\s*(?:,\s*([^\n;]+))?\)"
        )
        for mhc in helper_call_re.finditer(masked):
            arg_expr = mhc.group(1).strip().rstrip("!").strip()
            handler_expr = (mhc.group(2) or "").strip()
            matched_btns: set[str] = set()
            if arg_expr in var_to_node:
                matched_btns.add(var_to_node[arg_expr])
            else:
                m_arr = _owner.re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\[\s*([^\]]+)\s*\]$", arg_expr)
                if m_arr:
                    aname, aidx = m_arr.group(1), m_arr.group(2).strip()
                    exact_key = f"{aname}[{aidx}]"
                    if exact_key in var_to_node:
                        matched_btns.add(var_to_node[exact_key])
                    elif (
                        aname in array_var_to_nodes
                        and _owner.re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", aidx)
                        and _owner.re.search(rf"\bfor(?:each)?\s*\([^)]*\b{_owner.re.escape(aname)}\b", masked)
                    ):
                        matched_btns.update(array_var_to_nodes[aname])
            programmatically_connected_buttons.update(matched_btns)
            if handler_expr:
                direct_h = _owner.re.match(r"^([A-Za-z_][A-Za-z0-9_]*)$", handler_expr)
                if direct_h:
                    hname = direct_h.group(1)
                    connected_methods.add(hname)
                    if hname not in methods and hname not in cs_delegate_vars:
                        findings.append({
                            "failure_kind": "missing_signal_handler",
                            "status": "failed",
                            "scene_path": srel,
                            "adapter_path": script_rel,
                            "node_path": next(iter(matched_btns), npath),
                            "message": f"Programmatic pressed handler '{hname}' is not declared in {script_rel}",
                            "return_stage": "4",
                        })
                else:
                    for mc_h in _owner.re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", handler_expr):
                        connected_methods.add(mc_h.group(1))
