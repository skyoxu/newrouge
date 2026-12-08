"""Scope runner comment lexing."""

from __future__ import annotations


def _scan_csharp_comment_token(_owner, text, n, out, i, ch, mask_strings):
    if ch == "@" and i + 1 < n and text[i + 1] == '"':
        out.append('""' if mask_strings else '@"')
        i += 2
        while i < n:
            if text[i] == '"':
                if i + 1 < n and text[i + 1] == '"':
                    if not mask_strings:
                        out.append('""')
                    i += 2
                    continue
                if not mask_strings:
                    out.append('"')
                i += 1
                break
            if not mask_strings:
                out.append(text[i])
            elif text[i] == "\n":
                out.append("\n")
            i += 1
        return i
    # Regular string or char literal
    if ch in ('"', "'"):
        quote = ch
        out.append(quote)
        i += 1
        while i < n:
            c = text[i]
            if c == "\\" and i + 1 < n:
                if not mask_strings:
                    out.append(text[i : i + 2])
                i += 2
                continue
            if c == quote:
                out.append(quote)
                i += 1
                break
            if not mask_strings:
                out.append(c)
            elif c == "\n":
                out.append("\n")
            i += 1
        return i
    # Line comment //
    if ch == "/" and i + 1 < n and text[i + 1] == "/":
        i += 2
        while i < n and text[i] != "\n":
            i += 1
        return i
    # Block comment /* ... */
    if ch == "/" and i + 1 < n and text[i + 1] == "*":
        i += 2
        while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
            if text[i] == "\n":
                out.append("\n")
            i += 1
        i = min(n, i + 2)
        return i
    out.append(ch)
    i += 1
    return i


def _scan_gdscript_comment_token(_owner, text, n, out, i, ch, mask_strings):
    if text[i : i + 3] in ('"""', "'''"):
        delim = text[i : i + 3]
        out.append('""' if mask_strings else delim)
        i += 3
        while i < n:
            if text[i : i + 3] == delim:
                if not mask_strings:
                    out.append(delim)
                i += 3
                break
            if text[i] == "\\" and i + 1 < n:
                if not mask_strings:
                    out.append(text[i : i + 2])
                i += 2
                continue
            if not mask_strings:
                out.append(text[i])
            elif text[i] == "\n":
                out.append("\n")
            i += 1
        return i
    # GDScript single/double-quoted string
    if ch in ('"', "'"):
        quote = ch
        out.append(quote)
        i += 1
        while i < n:
            c = text[i]
            if c == "\\" and i + 1 < n:
                if not mask_strings:
                    out.append(text[i : i + 2])
                i += 2
                continue
            if c == quote:
                out.append(quote)
                i += 1
                break
            if not mask_strings:
                out.append(c)
            elif c == "\n":
                out.append("\n")
            i += 1
        return i
    # GDScript line comment #
    if ch == "#":
        i += 1
        while i < n and text[i] != "\n":
            i += 1
        return i
    out.append(ch)
    i += 1
    return i


def _strip_comments(_owner, text: str, *, is_cs: bool, mask_strings: bool) -> str:
    """Strip C# (//, /* */) or GDScript (#) comments while respecting/optionally masking string literals."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if is_cs:
            i = _scan_csharp_comment_token(_owner, text, n, out, i, ch, mask_strings)
        else:
            i = _scan_gdscript_comment_token(_owner, text, n, out, i, ch, mask_strings)
    return "".join(out)
