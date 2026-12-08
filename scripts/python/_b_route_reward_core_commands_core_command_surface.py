"""Core command surface."""

from __future__ import annotations

def _verify_core_production_commands(_owner, diagnostics, snapshot_src, owner_src, cmd_src):
    for_test_hits: list[str] = []
    cancel_hits: list[str] = []
    for rel_path, src_text in (
        (_owner.REWARD_SNAPSHOT_PATH, snapshot_src),
        (_owner.REWARD_STATE_OWNER_PATH, owner_src),
        (_owner.REWARD_COMMAND_SERVICE_PATH, cmd_src),
    ):
        if _owner._PUBLIC_FOR_TEST_RE.search(src_text):
            for_test_hits.append(rel_path)
        if _owner._PUBLIC_CANCEL_RE.search(src_text):
            cancel_hits.append(rel_path)
    if for_test_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "public_for_test_backdoor",
            "zero public *ForTest methods on production reward services",
            for_test_hits,
            for_test_hits[0],
        ))
    if cancel_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "destructive_cancel_command",
            "zero public Cancel* methods on production reward services",
            cancel_hits,
            cancel_hits[0],
        ))

    missing_cmd_methods = [
        m for m in _owner.REQUIRED_COMMAND_METHODS
        if not _owner.re.search(rf"\bpublic\s+[^;{{\n]*\b{_owner.re.escape(m)}\s*\(", cmd_src)
    ]
    missing_owner_methods = [
        m for m in _owner.REQUIRED_OWNER_READONLY_METHODS
        if not _owner.re.search(rf"\bpublic\s+[^;{{\n]*\b{_owner.re.escape(m)}\s*\(", owner_src)
    ]
    if missing_cmd_methods:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_COMMAND_SERVICE_PATH,
            list(_owner.REQUIRED_COMMAND_METHODS),
            missing_cmd_methods,
            _owner.REWARD_COMMAND_SERVICE_PATH,
        ))
    if missing_owner_methods:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_STATE_OWNER_PATH,
            list(_owner.REQUIRED_OWNER_READONLY_METHODS),
            missing_owner_methods,
            _owner.REWARD_STATE_OWNER_PATH,
        ))
    return for_test_hits, cancel_hits, missing_cmd_methods, missing_owner_methods
