"""Evidence reuse receipt admission."""

from __future__ import annotations

from typing import Any


def is_planning_adoption_payload(_owner, doc: Any) -> bool:
    """Return True if a JSON payload is a Story 2.9 planning adoption or formal planning record."""
    if not isinstance(doc, dict):
        return False
    schema = str(doc.get("schema_version") or "").strip()
    if schema in _owner._PLANNING_ADOPTION_SCHEMAS:
        return True
    if "adoption" in schema.lower():
        return True
    if ("adopted" in doc or "operation_id" in doc) and "steps" not in doc and "executed_tests" not in doc:
        return True
    return False


def verify_receipt_seal(_owner, receipt_doc: Any) -> bool:
    """Re-verify Story 4.3/4.4 coverage-receipt.json canonical receipt_id seal."""
    if not isinstance(receipt_doc, dict):
        return False
    if receipt_doc.get("schema_version") != _owner.EXECUTION_RECEIPT_SCHEMA:
        return False
    expected = receipt_doc.get("receipt_id")
    if not isinstance(expected, str) or not expected:
        return False
    body = {k: v for k, v in receipt_doc.items() if k not in _owner._VOLATILE_RECEIPT_FIELDS}
    return _owner.codec.canonical_digest(body) == expected


def _normalize_evidence_level(_owner, kind: str, raw_level: str | None) -> str:
    lvl = str(raw_level or "").strip().lower()
    if kind == "dotnet" or lvl in {"domain-integration", "domain-xunit"}:
        return "domain-xunit"
    if lvl in {"engine-input", "scene-method", "godot-gdunit", "static-wiring", "manual", "other-verification"}:
        return lvl
    if kind == "gdunit":
        return "godot-gdunit"
    if kind == "other_verification":
        return "other-verification"
    return lvl or kind


def _is_volatile_nuget_metadata(_owner, rel_posix: str) -> bool:
    """Return True for volatile NuGet restore metadata under obj/ touched with absolute snapshot paths."""
    low = rel_posix.lower()
    if "/obj/" not in f"/{low}":
        return False
    name = _owner.PurePosixPath(low).name
    return (
        name == "project.assets.json"
        or name.endswith(".nuget.dgspec.json")
        or name.endswith(".nuget.cache")
        or name.endswith(".nuget.g.props")
        or name.endswith(".nuget.g.targets")
    )
