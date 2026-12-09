"""Chapter4 binding contract syntax."""

from __future__ import annotations


def _require_interface_members(_owner, rel_path: str, cleaned: str) -> None:
    for match in _owner.re.finditer(
        r"\binterface\s+([A-Za-z_][A-Za-z0-9_]*)[^{;]*\{",
        cleaned,
        flags=_owner.re.S,
    ):
        name = match.group(1)
        extracted = _owner._extract_balanced_brace_body(cleaned, match.end() - 1)
        if extracted is None:
            continue
        body, _ = extracted
        _owner._require(
            bool(_owner.re.sub(r"[;\s]+", "", body)),
            f"non-empty interface declaration for {name}",
            {"file": rel_path, "symbol": name, "issue": "empty_interface"},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=name,
            resume_ref=rel_path,
            return_stage="4",
        )


def _require_primary_constructor_members(_owner, rel_path: str, cleaned: str) -> None:
    for match in _owner.re.finditer(
        r"\b((?:(?:public|internal|private|protected|sealed|abstract|readonly|static|partial|ref|file)\s+)*)"
        r"(record(?:\s+(?:class|struct))?|class|struct)\s+([A-Za-z_][A-Za-z0-9_]*)"
        r"(?:<[^<>]+>)?\s*\(\s*\)\s*(?::[^{;]+)?(\{|;)",
        cleaned,
        flags=_owner.re.S,
    ):
        modifiers = match.group(1).split()
        kind_tok = match.group(2)
        name = match.group(3)
        delim = match.group(4)
        if "static" in modifiers:
            continue
        if delim == ";":
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                f"non-empty primary-constructor {kind_tok} DTO declaration for {name}",
                {"file": rel_path, "symbol": name, "issue": "empty_dto"},
                entity_id=name,
                resume_ref=rel_path,
                return_stage="4",
            )
        extracted = _owner._extract_balanced_brace_body(cleaned, match.end() - 1)
        if extracted is None:
            continue
        body, _ = extracted
        _owner._require(
            _owner._body_has_non_const_member(body),
            f"non-empty {kind_tok} DTO declaration for {name}",
            {"file": rel_path, "symbol": name, "issue": "empty_dto"},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=name,
            resume_ref=rel_path,
            return_stage="4",
        )


def _require_declared_dto_members(_owner, rel_path: str, cleaned: str) -> None:
    for match in _owner.re.finditer(
        r"\b((?:(?:public|internal|sealed|abstract|readonly|static|partial|ref|file)\s+)+)"
        r"(record(?:\s+(?:class|struct))?|class|struct)\s+([A-Za-z_][A-Za-z0-9_]*)"
        r"(?:<[^<>]+>)?\s*(?::[^{;(]+)?\{",
        cleaned,
        flags=_owner.re.S,
    ):
        modifiers = match.group(1).split()
        kind_tok = match.group(2)
        name = match.group(3)
        if "static" in modifiers:
            continue
        extracted = _owner._extract_balanced_brace_body(cleaned, match.end() - 1)
        if extracted is None:
            continue
        body, _ = extracted
        _owner._require(
            _owner._body_has_non_const_member(body),
            f"non-empty {kind_tok} DTO declaration for {name}",
            {"file": rel_path, "symbol": name, "issue": "empty_dto"},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=name,
            resume_ref=rel_path,
            return_stage="4",
        )


def _strip_csharp_comments(_owner, text: str) -> str:
    """Single-pass C# lexer preserving string/char literals while stripping // and /* */ comments."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        # Line comment: // ... \n
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            if i < n:
                out.append("\n")
                i += 1
            continue
        # Block comment: /* ... */
        if ch == "/" and nxt == "*":
            i += 2
            out.append(" ")
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    i += 2
                    break
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            continue
        # Verbatim string literal: @"..." or $@"..." or @$"..."
        if (ch == "@" and nxt == '"') or (
            ch in ("$", "@")
            and nxt in ("$", "@")
            and ch != nxt
            and i + 2 < n
            and text[i + 2] == '"'
        ):
            start_q = i + 1 if ch == "@" and nxt == '"' else i + 2
            out.append(text[i : start_q + 1])
            i = start_q + 1
            while i < n:
                c = text[i]
                out.append(c)
                if c == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        out.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if ch in ('"', "'"):
            delimiter = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if c == delimiter or c == "\n":
                    break
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_balanced_brace_body(_owner, text: str, open_idx: int) -> tuple[str, int] | None:
    """Return (inner_body, close_idx) for a '{' at open_idx, respecting strings/chars."""
    if open_idx >= len(text) or text[open_idx] != "{":
        return None
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if ch == "'":
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if text[i] == "'":
                    i += 1
                    break
                i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i], i
        i += 1
    return None


def _body_has_non_const_member(_owner, body: str) -> bool:
    """Return True if a type body contains at least one non-const member (property/field/method/ctor)."""
    stripped = body.strip()
    if not stripped:
        return False
    without_consts = _owner.re.sub(
        r"(?:\[[^\]]*\]\s*)*(?:(?:public|internal|private|protected|new|static)\s+)*const\s+[^;]+;",
        "",
        stripped,
        flags=_owner.re.S,
    )
    return bool(_owner.re.sub(r"[;\s]+", "", without_consts))


def _check_no_empty_interfaces_or_dtos(_owner, rel_path: str, text: str) -> None:
    cleaned = _owner._strip_csharp_comments(text)
    _require_interface_members(_owner, rel_path, cleaned)
    _require_primary_constructor_members(_owner, rel_path, cleaned)
    _require_declared_dto_members(_owner, rel_path, cleaned)


def _validate_contract_source(_owner, rel_path: str, text: str, event_types_map: dict[str, str]) -> None:
    _owner._require(
        rel_path.startswith("Game.Core/Contracts/") and rel_path.endswith(".cs"),
        "Game.Core/Contracts/**.cs path",
        rel_path,
        _owner.codec.ReasonCode.INVALID_REFERENCE,
        entity_id=rel_path,
        resume_ref=rel_path,
        return_stage="4",
    )
    ns_issues = _owner.validate_contracts._validate_namespace(rel_path, text)
    _owner._require(
        not ns_issues,
        "Game.Core.Contracts namespace",
        ns_issues,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=rel_path,
        resume_ref=rel_path,
        return_stage="4",
    )
    bcl_issues = _owner.validate_contracts._validate_bcl_only(rel_path, text)
    _owner._require(
        not bcl_issues,
        "BCL-only contract without Godot.* or non-BCL dependencies",
        bcl_issues,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=rel_path,
        resume_ref=rel_path,
        return_stage="4",
    )
    has_event_const = "public const string EventType" in text
    xml_issues = _owner.validate_contracts._validate_xml_comments(rel_path, text, require_remarks=has_event_const)
    _owner._require(
        not xml_issues,
        "XML documentation comments on public contract type",
        xml_issues,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=rel_path,
        resume_ref=rel_path,
        return_stage="4",
    )
    ev_issues = _owner.validate_contracts._validate_eventtype_constants(rel_path, text, event_types_map)
    _owner._require(
        not ev_issues,
        "valid ADR-0004 EventType constants",
        ev_issues,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=rel_path,
        resume_ref=rel_path,
        return_stage="4",
    )
    _owner._check_no_empty_interfaces_or_dtos(rel_path, text)
