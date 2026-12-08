"""Selector recovery transaction journal."""

from __future__ import annotations


def _publication_members(_owner, root, kind):
    home = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1")
    if not home.exists():
        return []
    return sorted(path for path in home.iterdir() if path.name.startswith(kind + "-publication-"))


def _has_transaction(_owner, root, kind):
    home = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1")
    return _owner.os.path.lexists(home / (kind + "-transaction.json")) or bool(_owner._publication_members(root, kind))


def _journal(_owner, root, kind, anchor, *, publication_image):
    home = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1")
    final = home / (kind + "-transaction.json")
    members = _owner._publication_members(root, kind)
    if _owner.os.path.lexists(final):
        raw = _owner.codec.read_reference_bytes(root, final.relative_to(root).as_posix())
        try:
            value = _owner.codec.strict_json_loads(raw)
        except _owner.codec.CodecError as error:
            raise ValueError("b_route_selector_recovery:published_transaction_malformed_preserved") from error
    else:
        candidates = []
        for path in members:
            match = _owner.re.fullmatch(_owner.re.escape(kind) + r"-publication-([0-9a-f]{32})-([0-9a-f]{64})\.(image|part|pending)", path.name)
            _owner.require(match is not None, "publication_filename_changed")
            candidate = _owner._plain_bytes(path)
            if _owner.codec.raw_digest(candidate)[7:] == match.group(2):
                decoded = _owner.codec.strict_json_loads(candidate)
                _owner.require(type(decoded) is dict and decoded.get("nonce") == match.group(1), "publication_nonce_changed")
                candidates.append(candidate)
        if publication_image is not None:
            _owner.require(type(publication_image) is bytes, "original_publication_image_bytes_required")
            decoded = _owner.codec.strict_json_loads(publication_image)
            _owner.require(type(decoded) is dict and decoded.get("kind") == kind, "original_publication_image_kind_changed")
            expected_paths = _owner._publication_paths(home, decoded, publication_image)
            _owner.require(any(path in members for path in expected_paths), "original_publication_provenance_missing")
            candidates.append(publication_image)
        _owner.require(bool(candidates), "publication_material_incomplete_original_image_required")
        _owner.require(all(candidate == candidates[0] for candidate in candidates), "publication_material_ambiguous")
        raw = candidates[0]
        value = _owner.codec.strict_json_loads(raw)
    checked, operations = _owner._validate_transaction(root, kind, anchor, value)
    if publication_image is not None:
        _owner.require(publication_image == raw, "original_publication_image_changed")
    if members:
        _owner.require(raw == _owner._json_bytes(value), "publication_canonical_bytes_changed")
        allowed = set(_owner._publication_paths(home, value, raw))
        _owner.require(all(path in allowed for path in members), "publication_identity_occupied")
        for path in members:
            data = _owner._plain_bytes(path)
            _owner.require(raw.startswith(data) and (path.suffix != ".image" or data == raw), "publication_prefix_changed")
    return checked, operations


def _operation_paths(_owner, root, value, index, target_ref):
    target = _owner.sources.checked_path(root, target_ref)
    temporary = target.with_name(target.name + "." + value["nonce"] + ".tmp")
    evidence = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1/" + value["kind"] + "-temporary-" + str(index) + ".bin")
    return target, temporary, evidence
