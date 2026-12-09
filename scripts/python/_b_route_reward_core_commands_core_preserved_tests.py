"""Core preserved tests."""

from __future__ import annotations

def _verify_core_named_and_preserved_tests(_owner, diagnostics, root):
    test_src = _owner._safe_read_text(root, _owner.REWARD_CORE_TESTS_PATH, diagnostics)
    fact_methods: list[str] = []
    naming_violations: list[str] = []
    if test_src is not None:
        fact_methods = _owner._FACT_METHOD_RE.findall(test_src)
        naming_violations = [m for m in fact_methods if not _owner._STRICT_SHOULD_WHEN_RE.fullmatch(m)]
        if len(fact_methods) < 14:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.REWARD_CORE_TESTS_PATH,
                "at least 14 [Fact] test methods",
                len(fact_methods),
                _owner.REWARD_CORE_TESTS_PATH,
            ))
        if naming_violations:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.REWARD_CORE_TESTS_PATH,
                "all [Fact] methods match ^Should[A-Z][a-zA-Z0-9]*_When[A-Z][a-zA-Z0-9]*$",
                naming_violations,
                _owner.REWARD_CORE_TESTS_PATH,
            ))

    missing_preserved_tests: list[str] = []
    for rel_test in _owner.PRESERVED_STABLE_TESTS:
        try:
            target = _owner._safe_path(root, rel_test, allow_logs=False)
            if not target.is_file():
                missing_preserved_tests.append(rel_test)
        except (OSError, ValueError):
            missing_preserved_tests.append(rel_test)
    if missing_preserved_tests:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            "preserved_stable_tests",
            list(_owner.PRESERVED_STABLE_TESTS),
            missing_preserved_tests,
            missing_preserved_tests[0],
        ))
    return fact_methods, naming_violations, missing_preserved_tests
