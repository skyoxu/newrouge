"""Adoption native reader bridge."""

from __future__ import annotations

from pathlib import Path


def _frozen_native_reader(_owner):
    """Execute the checked reader source, never an import or bytecode cache."""
    source_root = Path(_owner.__file__).absolute().parents[2]
    relative = 'scripts/python/_b_route_frozen_native_reader.py'
    path = _owner.sources.checked_path(source_root, relative)
    info = path.lstat()
    _owner.require(_owner.stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            'single plain native reader source', relative, _owner.codec.ReasonCode.UNSAFE_PATH)
    raw = path.read_bytes()
    identity = (info.st_dev, info.st_ino)
    def unchanged():
        current = _owner.sources.checked_path(source_root, relative)
        current_info = current.lstat()
        _owner.require(_owner.stat.S_ISREG(current_info.st_mode) and current_info.st_nlink == 1
                and (current_info.st_dev, current_info.st_ino) == identity and current.read_bytes() == raw,
                'same checked native reader source bytes and file', relative, _owner.codec.ReasonCode.INPUT_STALE)
    reader = _owner.ModuleType('_b_route_frozen_native_reader_parent_source')
    reader.__file__ = str(path)
    reader.__package__ = ''
    try:
        exec(compile(raw, str(path), 'exec'), reader.__dict__)
        unchanged()
        reader._adoption_source_digest = _owner.codec.raw_digest(raw)
        yield reader
    finally:
        unchanged()


def _reader_capture_source(_owner, reader, capture):
    _owner.require(type(capture) is dict and type(capture.get('source_identity')) is dict
            and capture['source_identity'].get('reader_raw_digest') == reader._adoption_source_digest,
            'capture bound to executed reader source', 'reader source identity changed', _owner.codec.ReasonCode.INPUT_STALE)
