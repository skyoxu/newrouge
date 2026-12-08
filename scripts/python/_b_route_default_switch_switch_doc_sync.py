"""Switch doc sync."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_docs_and_skills_sync(_owner, root: Path) -> dict[str, Any]:
    """AC-6: Verify AGENTS.md, owning doc, and 8 governed Skills accurately reflect Story 5.8 switch."""
    diagnostics: list[dict[str, _owner.Any]] = []
    agents_raw = _owner._read_bytes(root, "AGENTS.md")
    owning_raw = _owner._read_bytes(root, _owner.OWNING_DOC_PATH, optional=True)
    assert agents_raw is not None
    agents_text = agents_raw.decode("utf-8-sig")
    owning_text = owning_raw.decode("utf-8-sig") if owning_raw is not None else ""

    agents_ok = (
        "b-route-default-switch.md" in agents_text
        and "OP-b-route-default-switch-58" in agents_text
        and "a_write_compatibility_retired=false" in agents_text
    )
    if not agents_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "AGENTS.md",
            "AGENTS.md references Story 5.8 default-B switch (OP-b-route-default-switch-58, b-route-default-switch.md, a_write_compatibility_retired=false)",
            "missing_story_5_8_sync",
            "AGENTS.md",
        ))

    owning_ok = (
        bool(owning_text)
        and "b-route-default-switch-verify" in owning_text
        and "OP-b-route-default-switch-58" in owning_text
        and "a_write_compatibility_retired=false" in owning_text
        and all(sec in owning_text for sec in ("input_contract", "output_contract", "identity_preservation", "recovery_procedure"))
    )
    if not owning_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.OWNING_DOC_PATH,
            "owning doc with contract/recovery sections and Story 5.8 switch boundaries",
            "missing_or_incomplete",
            _owner.OWNING_DOC_PATH,
        ))

    skill_issues: list[dict[str, _owner.Any]] = []
    for skill_rel in _owner.alignment.GOVERNED_SKILLS:
        sraw = _owner._read_bytes(root, skill_rel, optional=True)
        if sraw is None:
            skill_issues.append({"skill": skill_rel, "reason": "missing"})
            continue
        stext = sraw.decode("utf-8-sig")
        req_tokens = _owner.alignment.PER_SKILL_REQUIRED_TOKENS.get(skill_rel, ())
        missing_req = [tok for tok in req_tokens if tok not in stext]
        has_58 = "Story 5.8" in stext or "OP-b-route-default-switch-58" in stext
        claims_a_retired = "a_write_compatibility_retired=true" in stext.lower()
        if missing_req or not has_58 or claims_a_retired:
            skill_issues.append({
                "skill": skill_rel,
                "missing_required_tokens": missing_req,
                "has_story_5_8_sync": has_58,
                "claims_a_retired": claims_a_retired,
            })

    if skill_issues:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "governed_skills",
            "all 8 governed Skills preserve required tokens, reflect Story 5.8 default-B switch, and never claim A is retired",
            skill_issues,
            ".agents/skills",
        ))

    return {
        "ok": len(diagnostics) == 0,
        "agents_md_synced": agents_ok,
        "owning_doc_synced": owning_ok,
        "skills_checked_count": len(_owner.alignment.GOVERNED_SKILLS),
        "skill_issues": skill_issues,
        "diagnostics": diagnostics,
    }
