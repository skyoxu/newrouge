"""Continue xunit inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_xunit_suite(_owner, root: Path, rel: str, *, min_facts: int, strict_naming: bool, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    src = _owner.reward_core._safe_read_text(root, rel, diagnostics)
    if src is None:
        return {"path": rel, "exists": False, "fact_count": 0, "ok": False}
    clean = _owner._strip_cs_comments_safe(src)
    skip_match = _owner._CS_SKIP_ATTR_RE.search(clean)
    if skip_match:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "zero Skip attributes on xUnit facts", skip_match.group(0)[:120], rel))
    facts = _owner.reward_core._FACT_METHOD_RE.findall(clean)
    naming_violations = [m for m in facts if strict_naming and not _owner.reward_core._STRICT_SHOULD_WHEN_RE.fullmatch(m)]
    if len(facts) < min_facts:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, f">= {min_facts} [Fact] methods", len(facts), rel))
    if naming_violations:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "strict ShouldDoX_WhenY [Fact] names", naming_violations, rel))
    ok = (len(facts) >= min_facts) and not naming_violations and skip_match is None
    return {
        "path": rel,
        "exists": True,
        "fact_count": len(facts),
        "naming_violations": naming_violations,
        "ok": ok,
    }
