"""Completion verdict manual signoff."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_manual_signoff_header(_owner, doc, rel, expected_scope_id, expected_snapshot_digest):
    if doc.get("schema_version") != _owner.MANUAL_SIGNOFF_SCHEMA:
        raise _owner._err(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            rel,
            _owner.MANUAL_SIGNOFF_SCHEMA,
            doc.get("schema_version"),
            rel,
        )
    doc_scope_id = doc.get("scope_id")
    if type(doc_scope_id) is not str or not doc_scope_id.strip():
        raise _owner._err(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            rel,
            "nonempty scope_id matching target VerificationScope",
            doc_scope_id,
            rel,
        )
    if expected_scope_id is not None and doc_scope_id != expected_scope_id:
        raise _owner._err(
            _owner.codec.ReasonCode.INPUT_STALE,
            _owner.codec.Stage.CONTENT,
            rel,
            expected_scope_id,
            doc_scope_id,
            rel,
        )
    doc_snap = doc.get("snapshot_digest")
    if type(doc_snap) is not str or not _owner._SNAPSHOT_DIGEST_RE.fullmatch(doc_snap):
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_DIGEST,
            _owner.codec.Stage.CONTENT,
            rel,
            "nonempty 64-hex or sha256:<64-hex> snapshot_digest",
            doc_snap,
            rel,
        )
    if expected_snapshot_digest is not None and _owner._raw_hex(doc_snap) != _owner._raw_hex(expected_snapshot_digest):
        raise _owner._err(
            _owner.codec.ReasonCode.INPUT_STALE,
            _owner.codec.Stage.CONTENT,
            rel,
            expected_snapshot_digest,
            doc_snap,
            rel,
        )
    reviewer = doc.get("reviewer")
    if type(reviewer) is not str or not reviewer.strip():
        raise _owner._err(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            rel,
            "nonempty reviewer name",
            reviewer,
            rel,
        )
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        raise _owner._err(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            rel,
            "nonempty manual signoff entries list",
            entries,
            rel,
        )
    return reviewer, entries


def _verify_manual_signoff_entries(_owner, root, entries, rel, reviewer):
    verified: dict[str, dict[str, Any]] = {}
    for item in entries:
        if not isinstance(item, dict):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, rel, "manual entry dict", type(item).__name__, rel)
        mid = str(item.get("manual_id") or "").strip()
        if not mid:
            raise _owner._err(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, _owner.codec.Stage.CONTENT, rel, "nonempty manual_id", item, rel)
        if mid in verified:
            raise _owner._err(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                mid,
                "unique manual_id in manual_signoff entries",
                f"duplicate:{mid}",
                rel,
            )
        st = str(item.get("status") or "").strip().lower()
        if st != "approved":
            raise _owner._err(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                mid,
                "status == 'approved'",
                item.get("status"),
                rel,
            )
        if not _owner._is_substantive_manual_notes(item.get("notes")):
            raise _owner._err(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                _owner.codec.Stage.CONTENT,
                mid,
                "substantive manual acceptance notes (>= 12 chars, no forbidden skip/waive/placeholder tokens)",
                item.get("notes"),
                rel,
            )
        verified[mid] = {
            "manual_id": mid,
            "reviewer": reviewer.strip(),
            "notes": str(item["notes"]).strip(),
            "signed_at": item.get("signed_at"),
            "signoff_path": rel,
        }
    return verified, rel


def _is_substantive_manual_notes(_owner, notes: Any) -> bool:
    if type(notes) is not str:
        return False
    text = notes.strip()
    if len(text) < _owner._MIN_MANUAL_NOTE_CHARS:
        return False
    lower = text.lower()
    if _owner.re.search(r"(?<![a-z0-9])n/a(?![a-z0-9])", lower):
        return False
    slash_tokens = set(_owner.re.findall(r"[a-z0-9]+(?:/[a-z0-9]+)?", lower))
    word_tokens = set(_owner.re.findall(r"[a-z0-9]+", lower))
    all_ascii_tokens = slash_tokens | word_tokens
    if all_ascii_tokens & _owner._FORBIDDEN_MANUAL_NOTE_TOKENS:
        return False
    cjk_chars = _owner._CJK_RE.findall(text)
    if not all_ascii_tokens and len(cjk_chars) < 6:
        return False
    return True


def _is_substantive_governance_rationale(_owner, rationale: Any) -> bool:
    """Validate non-Flow governance rationale without rejecting domain words like 'skip' or 'no fake Task'."""
    if type(rationale) is not str:
        return False
    text = rationale.strip()
    if len(text) < _owner._MIN_MANUAL_NOTE_CHARS:
        return False
    lower = text.lower()
    if _owner.re.search(r"(?<![a-z0-9])n/a(?![a-z0-9])", lower):
        return False
    word_tokens = _owner.re.findall(r"[a-z0-9]+", lower)
    token_set = set(word_tokens)
    if lower in _owner._FORBIDDEN_MANUAL_NOTE_TOKENS:
        return False
    if word_tokens and len(word_tokens) <= 4 and (token_set & _owner._FORBIDDEN_MANUAL_NOTE_TOKENS):
        return False
    cjk_chars = _owner._CJK_RE.findall(text)
    if not token_set and len(cjk_chars) < 6:
        return False
    return True


def _load_and_verify_manual_signoff(
    _owner, root: Path, manual_signoff_path: str | None, *, expected_scope_id: str | None,
    expected_snapshot_digest: str | None,
) -> tuple[dict[str, dict[str, Any]], str | None]:
    if manual_signoff_path is None:
        return {}, None
    doc, _, rel = _owner._load_strict_json(root, manual_signoff_path, label="manual_signoff", allow_logs=True)
    reviewer, entries = _verify_manual_signoff_header(_owner, doc, rel, expected_scope_id, expected_snapshot_digest)
    return _verify_manual_signoff_entries(_owner, root, entries, rel, reviewer)
