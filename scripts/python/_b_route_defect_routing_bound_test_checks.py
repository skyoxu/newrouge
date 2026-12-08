"""Defect routing bound test checks."""

from __future__ import annotations


def _scan_text_for_skip(_owner, content: str) -> list[str]:
    hits: list[str] = []
    for pat in _owner._TEST_SKIP_PATTERNS:
        for m in pat.finditer(content):
            hits.append(m.group(0).strip())
    return hits


def _strip_code_comments(_owner, tpath: str, content: str) -> str:
    low = tpath.lower()
    if low.endswith(".cs"):
        no_block = _owner.re.sub(r"/\*.*?\*/", "", content, flags=_owner.re.DOTALL)
        return _owner.re.sub(r"//[^\r\n]*", "", no_block)
    if low.endswith((".gd", ".py")):
        return _owner.re.sub(r"#[^\r\n]*", "", content)
    return content


def _detect_gutted_test_file(
    _owner, tpath: str, content: str, *, previous_content: str | None,
) -> str | None:
    """Detect empty, comment-only, or gutted bound .cs/.gd test files."""
    low = tpath.lower()
    if not low.endswith((".cs", ".gd")):
        return None
    stripped = _owner._strip_code_comments(tpath, content).strip()
    if not stripped:
        return "empty_or_comment_only_test_file"
    if low.endswith(".cs"):
        has_active_attr = bool(_owner._CS_TEST_ATTR_RE.search(stripped))
        has_active_method = bool(_owner._CS_TEST_METHOD_RE.search(stripped))
        if not has_active_attr and _owner._CS_TEST_ATTR_RE.search(content):
            return "all_test_attributes_commented_out"
        if _owner._CS_TEST_FRAMEWORK_RE.search(stripped) and not has_active_attr and not has_active_method:
            return "xunit_test_file_missing_executable_tests"
        if previous_content is not None:
            prev_stripped = _owner._strip_code_comments(tpath, previous_content)
            prev_had_tests = bool(_owner._CS_TEST_ATTR_RE.search(prev_stripped) or _owner._CS_TEST_METHOD_RE.search(prev_stripped))
            if prev_had_tests and not has_active_attr and not has_active_method:
                return "test_declarations_gutted"
    elif low.endswith(".gd"):
        if not _owner._GD_TEST_FUNC_RE.search(stripped):
            return "gdunit_test_file_missing_test_methods"
    return None
