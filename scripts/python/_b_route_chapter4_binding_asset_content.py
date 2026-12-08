"""Chapter4 binding asset content."""

from __future__ import annotations


def _check_implementation_asset_location(_owner, obj_id: str, kind: str, rel_path: str) -> None:
    if kind in ("command", "read_only_state"):
        _owner._require(
            (rel_path.startswith("Game.Core/Contracts/") or rel_path.startswith("Game.Core/Services/"))
            and rel_path.endswith(".cs"),
            "Game.Core/Contracts/**.cs or Game.Core/Services/**.cs path for command/read_only_state asset",
            rel_path,
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=obj_id,
            resume_ref=rel_path,
            return_stage="4",
        )
    elif kind == "adapter":
        _owner._require(
            rel_path.startswith("Game.Godot/") and rel_path.endswith(".cs"),
            "Game.Godot/**.cs path for thin C# adapter asset",
            rel_path,
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=obj_id,
            resume_ref=rel_path,
            return_stage="4",
        )


def _read_existing_implementation_text(_owner, obj_id, rel_path, raw):
    if not rel_path.endswith((".cs", ".tscn", ".tres")):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            "supported existing implementation asset extension (.cs, .tscn, .tres, .res)",
            rel_path,
            entity_id=obj_id,
            resume_ref=rel_path,
            return_stage="4",
        )

    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_UTF8,
            "valid UTF-8 existing implementation file",
            rel_path,
            entity_id=obj_id,
            resume_ref=rel_path,
            return_stage="4",
        )
    _owner._require(
        bool(text.strip()),
        "non-empty existing implementation file",
        rel_path,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )
    _owner._require(
        _owner._FAKE_NODE_RE.search(text) is None,
        "real implementation artifact without fake/placeholder markers",
        rel_path,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )
    return text


def _require_csharp_asset(_owner, obj_id, expected_type, rel_path, text, event_types_map):
    if rel_path.startswith("Game.Core/Contracts/"):
        _owner._validate_contract_source(rel_path, text, event_types_map)
    else:
        if rel_path.startswith("Game.Core/"):
            bcl_issues = _owner.validate_contracts._validate_bcl_only(rel_path, text)
            _owner._require(
                not bcl_issues,
                "BCL-only Game.Core implementation without Godot.* or non-BCL dependencies",
                bcl_issues,
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=obj_id,
                resume_ref=rel_path,
                return_stage="4",
            )
        _owner._check_no_empty_interfaces_or_dtos(rel_path, text)
    cleaned = _owner._strip_csharp_comments(text)
    # Extract simple symbol token from expected_type (supports Namespace.Type, Type<T>, Type.Member).
    base_type = expected_type.split("<", 1)[0].strip()
    parts = [p for p in _owner.re.split(r"[.:/]", base_type) if p]
    symbol = parts[-1] if parts else base_type
    parent_symbol = parts[-2] if len(parts) >= 2 else None
    type_decl = _owner.re.search(
        rf"\b(?:record(?:\s+(?:class|struct))?|class|struct|interface|enum)\s+{_owner.re.escape(symbol)}\b",
        cleaned,
    )
    member_decl = _owner.re.search(rf"\b{_owner.re.escape(symbol)}\b", cleaned)
    parent_decl = (
        _owner.re.search(
            rf"\b(?:record(?:\s+(?:class|struct))?|class|struct|interface|enum)\s+{_owner.re.escape(parent_symbol)}\b",
            cleaned,
        )
        if parent_symbol
        else None
    )
    _owner._require(
        type_decl is not None or (parent_decl is not None and member_decl is not None),
        f"existing C# symbol matching {expected_type}",
        {"path": rel_path, "expected_type": expected_type},
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )


def _require_tscn_asset(_owner, obj_id, expected_type, rel_path, text):
    uncommented = _owner._strip_godot_text_comments(text)
    _owner._require(
        "[gd_scene" in uncommented,
        "valid Godot .tscn [gd_scene header",
        rel_path,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )
    node_types = set(_owner.re.findall(r'\[node\s+[^\]]*type="([^"]+)"', uncommented))
    node_names = set(_owner.re.findall(r'\[node\s+[^\]]*name="([^"]+)"', uncommented))
    _owner._require(
        bool(node_types),
        "at least one real typed [node ...] in .tscn",
        rel_path,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )
    simple = expected_type.split(":", 1)[-1].split(".", 1)[-1].strip()
    _owner._require(
        simple in node_types or simple in node_names or expected_type in uncommented,
        f"scene node matching expected_type {expected_type}",
        {"node_types": sorted(node_types), "node_names": sorted(node_names)},
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )


def _require_tres_asset(_owner, obj_id, expected_type, rel_path, text):
    uncommented = _owner._strip_godot_text_comments(text)
    _owner._require(
        "[gd_resource" in uncommented,
        "valid Godot .tres [gd_resource header",
        rel_path,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )
    res_types = set(_owner.re.findall(r'type="([^"]+)"', uncommented))
    script_classes = set(_owner.re.findall(r'script_class="([^"]+)"', uncommented))
    simple = expected_type.split(":", 1)[-1].split(".", 1)[-1].strip()
    _owner._require(
        simple in res_types or simple in script_classes or expected_type in uncommented,
        f"resource type matching expected_type {expected_type}",
        {"resource_types": sorted(res_types), "script_classes": sorted(script_classes)},
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        entity_id=obj_id,
        resume_ref=rel_path,
        return_stage="4",
    )


def _strip_godot_text_comments(_owner, text: str) -> str:
    """Strip ';' comment lines from Godot .tscn/.tres text files."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(";"))


def _verify_existing_asset_content(
    _owner,
    *,
    obj_id: str,
    kind: str,
    expected_type: str,
    rel_path: str,
    raw: bytes,
    event_types_map: dict[str, str],
) -> None:
    _check_implementation_asset_location(_owner, obj_id, kind, rel_path)
    if rel_path.endswith(".res"):
        _owner._require(
            len(raw) >= 4 and (raw.startswith((b"RSRC", b"RSCC")) or bool(raw.strip())),
            "non-empty valid Godot .res binary or text resource",
            rel_path,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=obj_id,
            resume_ref=rel_path,
            return_stage="4",
        )
        return
    text = _read_existing_implementation_text(_owner, obj_id, rel_path, raw)
    if rel_path.endswith(".cs"):
        _require_csharp_asset(_owner, obj_id, expected_type, rel_path, text, event_types_map)
    elif rel_path.endswith(".tscn"):
        _require_tscn_asset(_owner, obj_id, expected_type, rel_path, text)
    elif rel_path.endswith(".tres"):
        _require_tres_asset(_owner, obj_id, expected_type, rel_path, text)
    else:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            "supported existing implementation asset extension (.cs, .tscn, .tres, .res)",
            rel_path,
            entity_id=obj_id,
            resume_ref=rel_path,
            return_stage="4",
        )
