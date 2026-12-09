"""Completion verdict manifest evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_and_verify_manifest(_owner, root: Path, manifest_path: str) -> tuple[dict[str, Any], str, str]:
    doc, target, rel = _owner._load_strict_json(root, manifest_path, label="manifest", allow_logs=False)
    if doc.get("schema_version") != "newrouge.mvg-integration.v1":
        raise _owner._err(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            rel,
            "newrouge.mvg-integration.v1",
            doc.get("schema_version"),
            rel,
        )
    sha = _owner.manifest_sha256(target.read_bytes())
    errors = _owner.validate_manifest(root, doc, executable=False)
    if errors:
        raise _owner._err(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            _owner.codec.Stage.SCHEMA,
            rel,
            "valid MVG manifest",
            errors,
            rel,
        )
    return doc, rel, sha


def _resolve_receipt_entry_spec(
    _owner, entry: dict[str, Any], manifest_tests: dict[str, dict[str, Any]],
) -> tuple[str, str, int]:
    tid = str(entry.get("id") or "")
    kind = str(entry.get("kind") or "").strip().lower()
    mtest = manifest_tests.get(tid) or {}
    if kind == "dotnet":
        expected = str(mtest.get("selector") or "")
        if not expected:
            cmd = entry.get("command") or []
            for idx, tok in enumerate(cmd):
                if tok == "--filter" and idx + 1 < len(cmd):
                    expected = str(cmd[idx + 1]).removeprefix("FullyQualifiedName~")
                    break
        if not expected:
            expected = tid
    else:
        path = str(mtest.get("path") or "")
        if not path:
            cmd = entry.get("command") or []
            for idx, tok in enumerate(cmd):
                if tok == "--add" and idx + 1 < len(cmd):
                    path = str(cmd[idx + 1])
                    break
        expected = Path(path).stem if path else tid
    raw_min = mtest.get("min_tests")
    min_tests = _owner._strict_int(raw_min, field="min_tests", entity_id=tid or None, resume_ref=None, default=1)
    return kind, expected, max(1, min_tests)
