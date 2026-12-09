"""Scope runner gdscript wiring."""

from __future__ import annotations


def _check_gdscript_connect_and_self(
    _owner, srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods,
    programmatically_connected_buttons, findings, methods, var_to_node,
):
    for mc in _owner._GD_VAR_CONNECT_STR_RE.finditer(no_comments):
        var_name = mc.group(1)
        handler = mc.group(2) or mc.group(3) or ""
        resolved_btn = var_to_node.get(var_name)
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)
        if handler and handler != "func":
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
    if npath in button_nodes:
        for ms in _owner._GD_SELF_PRESSED_CONNECT_RE.finditer(masked):
            handler = ms.group(1)
            programmatically_connected_buttons.add(npath)
            if handler and handler != "func":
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


def _inspect_gdscript_script(
    _owner, srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods,
    programmatically_connected_buttons, script_methods_by_node, declared_pressed_handlers,
    findings,
):
    methods = set(_owner._GD_FUNC_DECL_RE.findall(masked))
    script_methods_by_node[npath] = (script_rel, methods)
    for mh in _owner._GD_HANDLER_PRESSED_RE.finditer(masked):
        declared_pressed_handlers.append((script_rel, mh.group(1)))
    var_to_node = {}
    for mv in _owner._GD_GETNODE_ASSIGN_RE.finditer(no_comments):
        raw_target = mv.group(2) or mv.group(3) or mv.group(4) or ""
        resolved_btn = _owner._resolve_button_target(raw_target, npath, button_nodes)
        if resolved_btn:
            var_to_node[mv.group(1)] = resolved_btn
    for mi in _owner._GD_INLINE_PRESSED_CONNECT_RE.finditer(no_comments):
        raw_target = mi.group(1) or mi.group(2) or mi.group(3) or ""
        handler = mi.group(4)
        resolved_btn = _owner._resolve_button_target(raw_target, npath, button_nodes)
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)
        if handler and handler != "func":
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
    for mp in _owner._GD_VAR_PRESSED_CONNECT_RE.finditer(masked):
        var_name, handler = mp.group(1), mp.group(2)
        resolved_btn = var_to_node.get(var_name)
        if resolved_btn:
            programmatically_connected_buttons.add(resolved_btn)
        if handler and handler != "func":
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
    _check_gdscript_connect_and_self(_owner,
        srel, npath, script_rel, no_comments, masked, button_nodes, connected_methods, programmatically_connected_buttons, findings, methods, var_to_node,
    )
