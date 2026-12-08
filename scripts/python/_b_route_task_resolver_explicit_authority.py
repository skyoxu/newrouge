"""Task resolver explicit authority."""

from __future__ import annotations

from typing import Any


def _check_adr_0040_not_enabled(
    _owner, observations: preflight.Observations, *, entity_id: str | None,
) -> tuple[bool, dict[str, Any] | None]:
    raw = observations.read(_owner.ADR_0040, optional=True)
    if raw is None:
        return False, _owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="Accepted ADR-0040 establishing explicit not-enabled A boundary",
            actual=None,
            resume_ref=_owner.ADR_0040,
        )
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return False, _owner._diag(
            _owner.codec.ReasonCode.INVALID_UTF8,
            stage=_owner.codec.Stage.DECODE,
            entity_id=entity_id,
            expected="UTF-8 ADR-0040 governance document",
            actual="invalid UTF-8",
            resume_ref=_owner.ADR_0040,
        )
    authority_body = "\n".join(line for _, line in _owner.inventory.markdown_status_lines(text))
    statuses: list[str] = []
    for line in authority_body.splitlines():
        match = _owner.re.match(
            r"^\s*(?:[-*]\s+)?(?:\*\*)?(?:status|\u72b6\u6001)(?:\*\*)?\s*[:\uff1a]\s*(.+?)\s*$",
            line,
            _owner.re.IGNORECASE,
        )
        if match:
            statuses.append(match[1].strip("* ").casefold())
    required_clauses = (
        "\u672c\u6587\u4e0d\u51bb\u7ed3 A\u3001\u4e0d\u5207\u6362\u9ed8\u8ba4 B\u3001\u4e0d\u9000\u51fa A",
        "\u8fc1\u79fb\u542f\u7528\u524d\u6cbf\u663e\u5f0f\u539f\u5165\u53e3\u6267\u884c\u5f53\u524d A",
    )
    if set(statuses) == {"accepted"} and all(clause in authority_body for clause in required_clauses):
        return True, None
    return False, _owner._diag(
        _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
        stage=_owner.codec.Stage.BUNDLE,
        entity_id=entity_id,
        expected="Accepted ADR-0040 with explicit not-enabled governance clauses",
        actual={"statuses": sorted(set(statuses))},
        resume_ref=_owner.ADR_0040,
    )
