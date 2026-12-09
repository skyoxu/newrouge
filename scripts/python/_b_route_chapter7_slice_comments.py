"""Strip comments and optionally mask script literal bodies."""

from __future__ import annotations


def _strip_comments(m, text: str, *, is_cs: bool, mask_strings: bool) -> str:
    """Strip C# or GDScript comments, optionally masking string literal bodies."""
    out: list[str] = []
    scan_next = _scan_cs if is_cs else _scan_gd
    index = 0
    while index < len(text):
        index = scan_next(text, index, out, mask_strings)
    return "".join(out)


def _scan_cs(text: str, i: int, out: list[str], mask_strings: bool) -> int:
    n = len(text)
    ch = text[i]
    # Verbatim string @"..."
    if ch == "@" and i + 1 < n and text[i + 1] == '"':
        if mask_strings:
            out.append('""')
        else:
            out.append('@"')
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
        while i < n:
            if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                i += 2
                break
            if text[i] == "\n":
                out.append("\n")
            i += 1
        return i
    out.append(ch)
    return i + 1


def _scan_gd(text: str, i: int, out: list[str], mask_strings: bool) -> int:
    n = len(text)
    ch = text[i]
    # GDScript triple-quoted strings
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
    if ch == "#":
        i += 1
        while i < n and text[i] != "\n":
            i += 1
        return i
    out.append(ch)
    return i + 1
