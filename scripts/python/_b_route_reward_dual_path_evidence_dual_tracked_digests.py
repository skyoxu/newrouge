"""Dual tracked digests."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_tracked_digests(_owner, root: Path, env_doc: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    sealed = env_doc.get("tracked_file_digests")
    if not isinstance(sealed, dict) or not sealed:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "tracked_file_digests",
            "nonempty map of repo-relative tracked paths to sha256 raw digests",
            type(sealed).__name__,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))
        return {"verified_count": 0, "mismatches": ["missing_tracked_file_digests"], "ok": False}

    missing_required = [p for p in _owner.REQUIRED_TRACKED_SEALED_FILES if p not in sealed]
    if missing_required:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "tracked_file_digests",
            list(_owner.REQUIRED_TRACKED_SEALED_FILES),
            {"missing_required": missing_required},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    mismatches: list[str] = []
    verified_count = 0
    for rel, expected_digest in sorted(sealed.items()):
        if not _owner._is_nonempty_str(rel) or rel.startswith("logs/") or not _owner._is_nonempty_str(expected_digest) or not _owner._SHA256_RE.fullmatch(expected_digest):
            mismatches.append(f"invalid_entry:{rel}")
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.SCHEMA_MISMATCH,
                _owner.codec.Stage.CONTENT,
                str(rel),
                "non-logs repo-relative path with sha256:<64-hex> digest",
                expected_digest,
                _owner.EXPECTED_EVIDENCE_PATH,
            ))
            continue
        try:
            raw = _owner.reward_core._safe_read_bytes(root, rel, allow_logs=False)
            actual = _owner.codec.raw_digest(raw)
        except (OSError, ValueError) as exc:
            mismatches.append(f"unreadable:{rel}")
            diagnostics.append(_owner._diag(
                _owner.reward_core._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                rel,
                expected_digest,
                str(exc)[:200],
                rel,
            ))
            continue
        if actual != expected_digest:
            mismatches.append(f"digest_mismatch:{rel}")
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                rel,
                expected_digest,
                actual,
                rel,
            ))
            continue
        verified_count += 1

    return {
        "verified_count": verified_count,
        "sealed_count": len(sealed),
        "missing_required": missing_required,
        "mismatches": mismatches,
        "ok": (not missing_required) and (not mismatches),
    }
