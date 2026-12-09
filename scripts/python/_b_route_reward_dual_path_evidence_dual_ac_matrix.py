"""Dual ac matrix."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_dual_ac_entry_shape(_owner, diagnostics, seen_ids, idx, entry, root):
    if not isinstance(entry, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, f"ac_br_audit[{idx}]", "dict", type(entry).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return True, None
    ac_id = entry.get("ac_id")
    if not _owner._is_nonempty_str(ac_id):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, f"ac_br_audit[{idx}]", "nonempty ac_id", ac_id, _owner.EXPECTED_EVIDENCE_PATH))
        return True, None
    seen_ids.append(ac_id)

    source_ref = entry.get("source_ref")
    if not _owner._is_nonempty_str(source_ref):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, ac_id, "nonempty source_ref", source_ref, _owner.EXPECTED_EVIDENCE_PATH))
    else:
        clean_src = _owner._strip_hash_anchor(source_ref)
        if clean_src == "logs" or clean_src.startswith("logs/"):
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, ac_id, "tracked non-logs/** source_ref path", clean_src, _owner.EXPECTED_EVIDENCE_PATH))
        else:
            try:
                tpath = _owner.reward_core._safe_path(root, clean_src, allow_logs=False)
                if not tpath.is_file():
                    diagnostics.append(_owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, ac_id, "existing source_ref file", clean_src, _owner.EXPECTED_EVIDENCE_PATH))
            except (OSError, ValueError) as exc:
                diagnostics.append(_owner._diag(_owner.reward_core._classify_read_exc(exc), _owner.codec.Stage.PATH, ac_id, "safe non-reparse source_ref", str(exc)[:200], _owner.EXPECTED_EVIDENCE_PATH))

    appl = entry.get("applicability")
    if not _owner._is_nonempty_str(appl) or appl.strip().lower() in _owner._TRIVIAL_APPLICABILITY_TOKENS or len(appl.strip()) < 8:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            f"{ac_id}.applicability",
            "substantive applicability statement (never N/A or blank)",
            appl,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    for field_name in ("observed_evidence_summary", "limitations"):
        val = entry.get(field_name)
        if not _owner._is_nonempty_str(val) or len(val.strip()) < 16 or val.strip().lower() in _owner._TRIVIAL_APPLICABILITY_TOKENS:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"{ac_id}.{field_name}",
                "substantive explanation (>=16 chars, never N/A)",
                val,
                _owner.EXPECTED_EVIDENCE_PATH,
            ))
        elif _owner._FORBIDDEN_BLANKET_CLAIM_RE.search(val):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"{ac_id}.{field_name}",
                "no blanket 302-script-test or fake-runner claims",
                val[:160],
                _owner.EXPECTED_EVIDENCE_PATH,
            ))
    return False, ac_id


def _verify_dual_ac_entry_evidence(_owner, diagnostics, tracked_refs_checked, entry, ac_id, root):
    for ref_field in ("positive_evidence_refs", "negative_or_boundary_evidence_refs"):
        refs = entry.get(ref_field)
        if not isinstance(refs, list) or not refs or not all(_owner._is_nonempty_str(r) for r in refs):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"{ac_id}.{ref_field}",
                "nonempty list of repo-relative evidence references",
                refs,
                _owner.EXPECTED_EVIDENCE_PATH,
            ))
            continue
        tracked_count = 0
        for r in refs:
            if _owner._FORBIDDEN_BLANKET_CLAIM_RE.search(r) or r.strip().lower() in _owner._TRIVIAL_APPLICABILITY_TOKENS:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{ac_id}.{ref_field}", "concrete file path evidence", r, _owner.EXPECTED_EVIDENCE_PATH))
                continue
            clean_r = _owner._strip_hash_anchor(r)
            if clean_r == "logs" or clean_r.startswith("logs/"):
                if any(part == ".." for part in clean_r.split("/")):
                    diagnostics.append(_owner._diag(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, f"{ac_id}.{ref_field}", "safe logs/** path without parent traversal", clean_r, _owner.EXPECTED_EVIDENCE_PATH))
                    continue
                try:
                    lpath = _owner.reward_core._safe_path(root, clean_r, allow_logs=True)
                    if _owner.os.path.lexists(lpath) and not lpath.is_file():
                        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, f"{ac_id}.{ref_field}", "regular file when logs/** evidence ref exists on disk", clean_r, _owner.EXPECTED_EVIDENCE_PATH))
                except (OSError, ValueError) as exc:
                    diagnostics.append(_owner._diag(_owner.reward_core._classify_read_exc(exc), _owner.codec.Stage.PATH, f"{ac_id}.{ref_field}", "safe non-reparse logs/** path", str(exc)[:200], _owner.EXPECTED_EVIDENCE_PATH))
                continue
            tracked_count += 1
            try:
                tpath = _owner.reward_core._safe_path(root, clean_r, allow_logs=False)
                if not tpath.is_file():
                    diagnostics.append(_owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, f"{ac_id}.{ref_field}", "existing tracked repo-relative file", clean_r, _owner.EXPECTED_EVIDENCE_PATH))
                else:
                    tracked_refs_checked += 1
            except (OSError, ValueError) as exc:
                diagnostics.append(_owner._diag(_owner.reward_core._classify_read_exc(exc), _owner.codec.Stage.PATH, f"{ac_id}.{ref_field}", "safe tracked repo-relative path", str(exc)[:200], _owner.EXPECTED_EVIDENCE_PATH))
        if tracked_count == 0:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                f"{ac_id}.{ref_field}",
                "at least one tracked (non-logs/) repo-relative file for clean-clone verification",
                refs,
                _owner.EXPECTED_EVIDENCE_PATH,
            ))

    unmet = entry.get("unmet_or_pending_items")
    if not isinstance(unmet, list) or not all(_owner._is_nonempty_str(u) for u in unmet):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, f"{ac_id}.unmet_or_pending_items", "list of strings", unmet, _owner.EXPECTED_EVIDENCE_PATH))
    elif ac_id in _owner.MANUAL_PENDING_AC_BR_IDS and _owner.MANUAL_SIGNOFF_ID not in unmet:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{ac_id}.unmet_or_pending_items", f"must retain pending {_owner.MANUAL_SIGNOFF_ID}", unmet, _owner.EXPECTED_EVIDENCE_PATH))
    elif ac_id == "AC-BR-22" and not unmet:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "AC-BR-22.unmet_or_pending_items", "must retain pending m1-full cumulative obligations", unmet, _owner.EXPECTED_EVIDENCE_PATH))
    return tracked_refs_checked


def _verify_ac5(_owner, root: Path, evidence: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    items = evidence.get("ac_br_audit")
    if not isinstance(items, list):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "ac_br_audit", "list of 23 AC-BR items", type(items).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return {"ok": False, "item_count": 0}

    seen_ids: list[str] = []
    tracked_refs_checked = 0
    for idx, entry in enumerate(items):
        section_continues, ac_id = _verify_dual_ac_entry_shape(
            _owner, diagnostics, seen_ids, idx, entry, root,
        )
        if section_continues:
            continue

        tracked_refs_checked = _verify_dual_ac_entry_evidence(
            _owner, diagnostics, tracked_refs_checked, entry, ac_id, root,
        )

    if tuple(seen_ids) != _owner.REQUIRED_AC_BR_IDS:
        missing_ac = [x for x in _owner.REQUIRED_AC_BR_IDS if x not in seen_ids]
        extra_ac = [x for x in seen_ids if x not in _owner.REQUIRED_AC_BR_IDS]
        dups_ac = sorted({x for x in seen_ids if seen_ids.count(x) > 1})
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "ac_br_audit",
            "exact ordered AC-BR-01..AC-BR-23 coverage",
            {"missing": missing_ac, "extra": extra_ac, "duplicates": dups_ac},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "item_count": len(seen_ids),
        "tracked_refs_checked": tracked_refs_checked,
    }
