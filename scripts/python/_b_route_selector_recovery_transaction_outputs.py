"""Selector recovery transaction outputs."""

from __future__ import annotations

from pathlib import Path


def _publication_paths(_owner, home, value, raw):
    stem = value["kind"] + "-publication-" + value["nonce"] + "-" + _owner.codec.raw_digest(raw)[7:]
    return home / (stem + ".image"), home / (stem + ".part"), home / (stem + ".pending")


def _plain_bytes(_owner, path):
    info = path.lstat()
    _owner.require(_owner.stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not _owner.stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & 0x400, "metadata_plain_single_link_required")
    raw = path.read_bytes()
    after = path.lstat()
    _owner.require((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "metadata_changed_during_read")
    return raw


def _append_exact(_owner, path, expected):
    """Append a proven suffix; never replace or truncate an observed prefix."""
    exists = _owner.os.path.lexists(path)
    identity = path.lstat() if exists else None
    before = _owner._plain_bytes(path) if exists else b""
    _owner.require(expected.startswith(before), "transaction_temporary_bytes_changed")
    if exists and before == expected:
        return
    if identity is not None:
        after_read = path.lstat()
        _owner.require((identity.st_dev, identity.st_ino, identity.st_size, identity.st_mtime_ns) ==
                (after_read.st_dev, after_read.st_ino, after_read.st_size, after_read.st_mtime_ns),
                "metadata_append_identity_changed")
    with path.open("ab" if exists else "xb") as stream:
        current = _owner.os.fstat(stream.fileno())
        _owner.require(_owner.stat.S_ISREG(current.st_mode) and current.st_nlink == 1
                and (identity is None or (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns) ==
                     (identity.st_dev, identity.st_ino, identity.st_size, identity.st_mtime_ns)),
                "metadata_append_identity_changed")
        stream.write(expected[len(before):])
        stream.flush()
        _owner.os.fsync(stream.fileno())
    _owner.require(_owner._plain_bytes(path) == expected, "metadata_append_incomplete")


def _prefix_path(_owner, root, value, tag, expected, prefix):
    _owner.require(expected.startswith(prefix), "transaction_temporary_bytes_changed")
    name = (value["kind"] + "-history-" + value["nonce"] + "-" + tag + "-" + str(len(prefix)) +
            "-" + _owner.codec.raw_digest(prefix)[7:] + ".bin")
    return _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1/" + name)


def _remember_prefix(_owner, root, value, tag, expected, prefix):
    evidence = _owner._prefix_path(root, value, tag, expected, prefix)
    _owner._append_exact(evidence, prefix)
    return evidence


def _exclusive_rename(_owner, source, destination):
    _owner.require(_owner.os.name == "nt", "exclusive_metadata_publication_requires_windows")
    _owner.os.rename(source, destination)


def _publish_transaction(_owner, path, value, raw):
    """Publish a full journal exclusively, retaining independent full material.

    A first incomplete material is not enough to reconstruct arbitrary lost
    request identity. It remains blocked unless an exact original full image
    is explicitly supplied and authenticated by its existing name and prefix.
    """
    _owner.require(_owner.os.name == "nt", "exclusive_metadata_publication_requires_windows")
    home = path.parent
    root = home.parents[len(Path(_owner.RUN_REF).parts) + 1]
    _owner.require(path.name == value["kind"] + "-transaction.json"
            and home == _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1"), "fixed_publication_path")
    material, part, pending = _owner._publication_paths(home, value, raw)
    if _owner.os.path.lexists(material):
        _owner.require(_owner._plain_bytes(material) == raw, "publication_material_changed")
    else:
        if _owner.os.path.lexists(part):
            _owner._remember_prefix(root, value, "p", raw, _owner._plain_bytes(part))
        _owner._append_exact(part, raw)
        _owner._exclusive_rename(part, material)
    if _owner.os.path.lexists(path):
        _owner.require(_owner._plain_bytes(path) == raw, "published_transaction_changed")
        return
    if _owner.os.path.lexists(pending):
        _owner._remember_prefix(root, value, "j", raw, _owner._plain_bytes(pending))
    _owner._append_exact(pending, raw)
    _owner._exclusive_rename(pending, path)
    _owner.require(_owner._plain_bytes(path) == raw and _owner._plain_bytes(material) == raw, "publication_closing_changed")
