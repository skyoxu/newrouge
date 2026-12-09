"""Core bcl boundaries."""

from __future__ import annotations

def _scan_core_bcl_boundary(_owner, diagnostics, root):
    csproj_text = _owner._safe_read_text(root, _owner.CORE_CSPROJ_PATH, diagnostics)
    csproj_bcl_only = False
    package_refs: list[str] = []
    godot_in_csproj = False
    if csproj_text is not None:
        try:
            xml_root = _owner.ET.fromstring(csproj_text)
            for elem in xml_root.iter():
                tag = elem.tag.rsplit("}", 1)[-1]
                if tag == "PackageReference":
                    package_refs.append(elem.attrib.get("Include", ""))
            godot_in_csproj = "godot" in csproj_text.lower()
            csproj_bcl_only = (not godot_in_csproj) and (len(package_refs) == 0)
        except _owner.ET.ParseError as exc:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_JSON,
                _owner.codec.Stage.CONTENT,
                _owner.CORE_CSPROJ_PATH,
                "valid XML Game.Core.csproj",
                str(exc)[:200],
                _owner.CORE_CSPROJ_PATH,
            ))
    if not csproj_bcl_only:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.CORE_CSPROJ_PATH,
            {"godot_referenced": False, "package_references": []},
            {"godot_referenced": godot_in_csproj, "package_references": package_refs},
            _owner.CORE_CSPROJ_PATH,
        ))

    # Walk all Game.Core/**/*.cs with no_reparse and confirm zero Godot.* references.
    core_cs_files = _owner._walk_cs_files_no_reparse(root, "Game.Core", diagnostics)
    godot_violations: list[str] = []
    for rel_cs, cs_text in core_cs_files:
        stripped = _owner._strip_cs_comments(cs_text)
        if _owner._GODOT_USING_RE.search(stripped) or _owner._GODOT_SYMBOL_RE.search(stripped):
            godot_violations.append(rel_cs)
    if godot_violations:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "Game.Core",
            "zero Godot.* references in Game.Core/**/*.cs",
            godot_violations,
            godot_violations[0],
        ))
    return csproj_bcl_only, core_cs_files, godot_violations
