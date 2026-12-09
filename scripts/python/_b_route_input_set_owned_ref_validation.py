"""Input set owned ref validation."""

from __future__ import annotations

from typing import Any


def _validate_owned_locator(_owner, owner, ref_str, entity_id, seen_paths):
    if owner == "contract":
        if "#" in ref_str:
            _owner._fail(
                _owner.codec.ReasonCode.UNSUPPORTED_LOCATOR,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=entity_id,
                expected="native contract symbol or file",
                actual=ref_str,
            )
    else:
        source, separator, fragment = ref_str.partition("#")
        ref_path = _owner.preflight.path(_owner.codec.validate_reference_path(source))
        if owner == "verification_record":
            if not fragment:
                _owner._fail(
                    _owner.codec.ReasonCode.UNSUPPORTED_LOCATOR,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected="#<evidence_id> fragment",
                    actual=ref_str,
                    resume_ref=ref_path,
                )
        elif separator:
            if fragment.startswith("/"):
                for part in fragment[1:].split("/"):
                    if _owner.re.search(r"~(?![01])", part):
                        _owner._fail(
                            _owner.codec.ReasonCode.INVALID_REFERENCE,
                            stage=_owner.codec.Stage.REFERENCE,
                            entity_id=entity_id,
                            expected="RFC 6901 escape in JSON Pointer fragment",
                            actual=ref_str,
                            resume_ref=ref_path,
                        )
            else:
                lines = _owner.re.fullmatch(r"L([1-9][0-9]*)(?:-L([1-9][0-9]*))?", fragment)
                if lines is None:
                    _owner._fail(
                        _owner.codec.ReasonCode.UNSUPPORTED_LOCATOR,
                        stage=_owner.codec.Stage.REFERENCE,
                        entity_id=entity_id,
                        expected="JSON Pointer or line range",
                        actual=fragment,
                        resume_ref=ref_path,
                    )
                first = int(lines.group(1))
                last = int(lines.group(2) or lines.group(1))
                if first > last:
                    _owner._fail(
                        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                        stage=_owner.codec.Stage.REFERENCE,
                        entity_id=entity_id,
                        expected="existing ordered line range",
                        actual=fragment,
                        resume_ref=ref_path,
                    )
        if seen_paths != {ref_path}:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=entity_id,
                expected={"files": [ref_path]},
                actual={"files": sorted(seen_paths)},
                resume_ref=ref_path,
            )


def _validate_owned_ref_syntax(_owner, ref: Any, *, entity_id: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Validate OwnedRef owner, locator syntax/fragment, and declared files unconditionally."""
    if type(ref) is not dict or set(ref) != {"owner", "ref", "files"}:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=entity_id,
            expected="complete OwnedRef fields (owner, ref, files)",
            actual=ref,
        )
    owner = ref["owner"]
    ref_str = ref["ref"]
    files = ref["files"]
    if type(owner) is not str or owner not in _owner.record_owners.OWNERS:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=entity_id,
            expected="registered external owner",
            actual=owner,
        )
    if type(ref_str) is not str or not ref_str.strip():
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=entity_id,
            expected="nonempty locator string",
            actual=ref_str,
        )
    if type(files) is not list or not files:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=entity_id,
            expected="nonempty OwnedRef files",
            actual=ref,
        )
    declared_rows: list[tuple[str, str]] = []
    seen_paths: set[str] = set()
    for row in files:
        if type(row) is not dict or set(row) != {"path", "raw_digest"}:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=entity_id,
                expected="complete raw-file fields (path, raw_digest)",
                actual=row,
            )
        rel = _owner.preflight.path(_owner.codec.validate_reference_path(row["path"]))
        expected_dg = row["raw_digest"]
        if type(expected_dg) is not str or _owner._DIGEST_RE.fullmatch(expected_dg) is None:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_DIGEST,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=entity_id,
                expected="sha256:<64 lowercase hex digits>",
                actual=expected_dg,
                resume_ref=rel,
            )
        if rel in seen_paths:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=entity_id,
                expected="unique resolved file paths",
                actual=rel,
                resume_ref=rel,
            )
        seen_paths.add(rel)
        declared_rows.append((rel, expected_dg))

    _validate_owned_locator(_owner, owner, ref_str, entity_id, seen_paths)
    return owner, ref_str, declared_rows
