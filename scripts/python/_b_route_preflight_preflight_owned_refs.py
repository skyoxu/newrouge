"""Preflight owned refs."""

from __future__ import annotations

def owned(_owner, value, observations):
    def contracts():
        return {source: observations.read(source) for source in observations.scan("Game.Core/Contracts")
                if source.endswith(".cs")}
    return _owner.resolve_owned_ref(value, read_bytes=observations.read, contract_sources=contracts, path_key=_owner.path)


def _binding(_owner, value, observations, *, allow_missing):
    _owner.shape(value, {"path", "raw_digest"}, "input binding")
    source = _owner.path(value["path"])
    expected = value["raw_digest"]
    data = observations.read(source, optional=allow_missing)
    if expected is not None:
        _owner.digest(expected, source)
    if expected is None and not allow_missing:
        _owner.fail(_owner.codec.ReasonCode.INVALID_DIGEST, source, "original raw digest", None)
    actual = _owner.codec.raw_digest(data) if data is not None else None
    if expected != actual:
        _owner.fail(_owner.codec.ReasonCode.INPUT_STALE, source, expected, actual)
    return source
