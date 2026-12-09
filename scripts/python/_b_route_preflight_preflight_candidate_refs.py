"""Preflight candidate refs."""

from __future__ import annotations

def _verify_preflight_formal_candidate_bytes(_owner, observations, candidate, result, after_docs):
    _owner._references(observations, candidate)
    validations = []
    for source, raw in sorted(candidate.items()):
        if _owner.records._managed_candidate(source):
            check = _owner.records.validate_record(raw, path=source)
            validations.append(check.to_dict())
            if not check.ok:
                result["diagnostics"].append(check.diagnostic.to_dict())
    if _owner.records.CATALOG_PATH in candidate:
        # Supply the full observed overlay, never fall back to unobserved disk.
        closure = {source: raw for source, raw in observations.values.items() if raw is not None}
        closure.update(candidate)
        baseline = {source: raw for source, raw in observations.values.items()
                    if raw is not None and _owner.records._managed_candidate(source)}
        bundle = _owner.records.validate_bundle(closure, root=None, baseline=baseline or None,
                                         task_join=_owner.records.TaskJoinContext(**after_docs))
        result["candidate_validation"] = bundle.to_dict()
        if not bundle.ok:
            result["diagnostics"].append(bundle.diagnostic.to_dict())
    else:
        result["candidate_validation"] = {"mode": "single_records_only", "records": validations,
            "relationships_verified": False, "committed_verified": False,
            "limitation": "No candidate catalog: cross-record relationships remain unverified."}


def _carrier(_owner, observations, source):
    value = observations.json(source)
    _owner.shape(value, {"records"}, source)
    if type(value["records"]) is not list:
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "records array", value["records"])
    result, sources, seen = {}, {}, set()
    for row in value["records"]:
        _owner.shape(row, {"path", "source_path"}, source)
        logical, original = _owner.path(row["path"]), _owner.path(row["source_path"])
        if logical.casefold() in seen:
            _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, "unique logical paths ignoring case", logical)
        seen.add(logical.casefold())
        # A carrier describes bytes only. Registered sources can live outside
        # docs; containment is enforced without inventing a private source root.
        result[logical] = observations.read(original)
        sources[logical] = original
    return result, sources


def _references(_owner, observations, candidate):
    """Collect the explicit candidate reference closure through observed reads.

    The unique record service still owns typed-reference and bundle validation.
    Pre-catalog single records do not claim cross-record consistency.
    """
    visited = set()
    def read(source):
        source = _owner.path(source)
        observations.read(source, optional=True)  # The current target is observed even for a new candidate.
        return candidate[source] if source in candidate else observations.read(source)
    def contracts():
        paths = set(observations.scan("Game.Core/Contracts")) | set(candidate)
        return {source: read(source) for source in paths
                if source.startswith("Game.Core/Contracts/") and source.endswith(".cs")}
    def visit(source):
        if source in visited:
            return
        visited.add(source)
        raw = read(source)
        if not _owner.records._managed_candidate(source):
            return
        result = _owner.records.validate_record(raw, path=source)
        if not result.ok:
            raise _owner.codec.CodecError(result.diagnostic)
        for child in _owner.records._walk(_owner.codec.strict_json_loads(raw)):
            if type(child) is not dict:
                continue
            if set(child) == {"owner", "ref", "files"}:
                _owner.resolve_owned_ref(child, read_bytes=read, contract_sources=contracts, path_key=_owner.path)
            elif set(child) == {"path", "schema_version", "entity_id", "revision", "digest", "verification_mode", "codec_version"}:
                visit(child["path"])
    for source in candidate:
        if _owner.records._managed_candidate(source):
            visit(source)
