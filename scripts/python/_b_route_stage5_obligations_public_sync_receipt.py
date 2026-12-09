"""Stage5 obligations public sync receipt."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def public_sync_paths(_owner, operation_id: str) -> tuple[str, str]:
    """Return repository-relative POSIX paths for raw-byte public sync journal and pending marker."""
    home = _owner.journal._operation_ref(operation_id).rsplit("/", 1)[0]
    return home + "/public-sync-journal.json", home + "/public-sync.pending.json"


def _seal_public_sync_journal(_owner, doc: dict[str, Any]) -> dict[str, Any]:
    sealed = _owner.deepcopy(doc)
    body = {k: v for k, v in sealed.items() if k != "journal_digest"}
    sealed["journal_digest"] = _owner.codec.canonical_digest(body)
    return sealed


def _validate_public_sync_entries(_owner, entries: Any) -> list[dict[str, Any]]:
    _owner._require(type(entries) is list, "list of raw-byte public sync entries", type(entries).__name__, _owner.codec.ReasonCode.INVALID_TYPE)
    seen_paths: set[str] = set()
    validated: list[dict[str, Any]] = []
    for row in entries:
        _owner._require(
            type(row) is dict
            and set(row) == {"path", "kind", "before_sha256", "before_base64", "after_sha256", "after_base64"},
            "complete raw-byte public sync entry",
            row,
            _owner.codec.ReasonCode.INVALID_TYPE,
        )
        rel = _owner.codec.validate_reference_path(row["path"])
        key = rel.casefold()
        _owner._require(key not in seen_paths, "distinct public sync file paths", rel)
        seen_paths.add(key)
        _owner._require(row["kind"] == "mvg_manifest", "mvg_manifest public sync kind", row["kind"], _owner.codec.ReasonCode.INVALID_ENUM)
        b_sha, b_b64 = row["before_sha256"], row["before_base64"]
        if b_sha is None:
            _owner._require(b_b64 is None, "null before_base64 for new public file", rel)
        else:
            b_bytes = _owner._decode_b64(b_b64)
            _owner._require(
                b_bytes is not None and _owner.codec.raw_digest(b_bytes) == b_sha,
                b_sha,
                rel,
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
            )
        a_bytes = _owner._decode_b64(row["after_base64"])
        _owner._require(
            a_bytes is not None and _owner.codec.raw_digest(a_bytes) == row["after_sha256"],
            row["after_sha256"],
            rel,
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
        )
        validated.append(row)
    return validated


def validate_public_sync_local(_owner, root: Path, envelope: dict[str, Any]) -> dict[str, Any] | None:
    """Validate optional local public-sync-journal.json and public-sync.pending.json."""
    op_id = envelope["operation_id"]
    journal_rel, pending_rel = _owner.public_sync_paths(op_id)
    j_raw = _owner._read_bytes(root, journal_rel, optional=True)
    p_raw = _owner._read_bytes(root, pending_rel, optional=True)
    expected_marker = {
        "schema_version": _owner.PUBLIC_SYNC_PENDING_SCHEMA,
        "operation_id": op_id,
        "frozen_digest": envelope["frozen_digest"],
    }
    if p_raw is not None:
        _owner._require(
            _owner.codec.strict_json_loads(p_raw) == expected_marker,
            "exact owned public-sync.pending.json marker",
            pending_rel,
            entity_id=op_id,
            resume_ref=pending_rel,
        )
    if j_raw is None:
        return None
    doc = _owner.codec.strict_json_loads(j_raw)
    _owner._require(
        type(doc) is dict,
        "JSON object in public-sync-journal.json",
        type(doc).__name__,
        _owner.codec.ReasonCode.INVALID_TYPE,
        entity_id=op_id,
        resume_ref=journal_rel,
    )
    _owner._require(
        set(doc) == {"schema_version", "operation_id", "frozen_digest", "phase", "entries", "journal_digest"}
        and doc["schema_version"] == _owner.PUBLIC_SYNC_SCHEMA
        and doc["operation_id"] == op_id
        and doc["frozen_digest"] == envelope["frozen_digest"]
        and doc["phase"] in ("intent", "applied", "complete"),
        "valid operation-bound public-sync-journal.json",
        journal_rel,
        entity_id=op_id,
        resume_ref=journal_rel,
    )
    _owner._require(
        doc == _owner._seal_public_sync_journal(doc),
        "intact sealed public-sync-journal.json digest",
        journal_rel,
        _owner.codec.ReasonCode.DIGEST_MISMATCH,
        entity_id=op_id,
        resume_ref=journal_rel,
    )
    _owner._validate_public_sync_entries(doc["entries"])
    expected_entries = envelope["frozen"]["binding_meta"]["public_sync_entries"]
    _owner._require(
        doc["entries"] == expected_entries,
        "public-sync-journal entries matching frozen binding_meta",
        journal_rel,
        entity_id=op_id,
        resume_ref=journal_rel,
    )
    return doc


def public_sync_terminal_ok(_owner, root: Path, envelope: dict[str, Any], *, graph: dict[str, Any] | None) -> bool:
    """Return True only when public-sync.pending.json is absent and any journal is complete."""
    op_id = envelope["operation_id"]
    journal_rel, pending_rel = _owner.public_sync_paths(op_id)
    if graph is not None and "local_bytes" in graph:
        p_raw = graph["local_bytes"].get(pending_rel)
        j_raw = graph["local_bytes"].get(journal_rel)
    else:
        p_raw = _owner._read_bytes(root, pending_rel, optional=True)
        j_raw = _owner._read_bytes(root, journal_rel, optional=True)
    if p_raw is not None:
        return False
    has_changes = bool(envelope["frozen"]["binding_meta"]["has_public_changes"])
    if not has_changes:
        return j_raw is None
    if j_raw is None:
        return False
    doc = _owner.codec.strict_json_loads(j_raw)
    return type(doc) is dict and doc.get("phase") == "complete"
