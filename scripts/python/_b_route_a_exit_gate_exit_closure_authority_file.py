"""Exit closure authority file."""

from __future__ import annotations

def _read_declared_exit_closure_file(_owner, proof_digests, any_corrupt, diagnostics, fentry, root):
    if not isinstance(fentry, dict) or type(fentry.get("path")) is not str or type(fentry.get("raw_digest")) is not str:
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            _owner.codec.Stage.REFERENCE,
            "policy.switch_boundary.authority_refs",
            "file entry with string path and raw_digest",
            fentry,
            _owner.POLICY_PATH,
        ))
        return True, any_corrupt, None, None, None
    fpath = fentry["path"]
    declared_dg = fentry["raw_digest"]
    raw, err = _owner._safe_read_bytes(root, fpath)
    if err is not None or raw is None:
        any_corrupt = True
        diagnostics.append(err or _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.REFERENCE,
            fpath,
            declared_dg,
            "missing authority_refs file",
            _owner.POLICY_PATH,
        ))
        proof_digests.append({"path": fpath, "declared_raw_digest": declared_dg, "live_raw_digest": None})
        return True, any_corrupt, None, None, None

    live_dg = _owner.codec.raw_digest(raw)
    proof_digests.append({"path": fpath, "declared_raw_digest": declared_dg, "live_raw_digest": live_dg})
    if declared_dg != live_dg:
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.REFERENCE,
            fpath,
            declared_dg,
            live_dg,
            fpath,
        ))
        return True, any_corrupt, None, None, None
    return False, any_corrupt, fpath, raw, live_dg


def _decode_exit_closure_file(_owner, any_corrupt, diagnostics, owner_kind, fpath, raw):
    if fpath == _owner.ADR_0040_PATH or (owner_kind == "adr" and fpath.startswith("docs/adr/") and fpath.endswith(".md")):
        return True, any_corrupt, None

    try:
        doc = _owner.codec.strict_json_loads(raw)
    except _owner.codec.CodecError as exc:
        any_corrupt = True
        d = exc.diagnostic.to_dict()
        if not d.get("resume_ref"):
            d["resume_ref"] = fpath
        if not d.get("entity_id"):
            d["entity_id"] = fpath
        diagnostics.append(d)
        return True, any_corrupt, None

    if not isinstance(doc, dict):
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            fpath,
            "JSON object",
            type(doc).__name__,
            fpath,
        ))
        return True, any_corrupt, None
    return False, any_corrupt, doc


def _read_exit_closure_items(_owner, any_corrupt, diagnostics, fpath, doc):
    if fpath == _owner.REWARD_DUAL_PATH_EVIDENCE_PATH:
        if doc.get("schema_version") != "newrouge.b-route-reward-dual-path-evidence.v1":
            any_corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
                _owner.codec.Stage.SCHEMA,
                fpath,
                "newrouge.b-route-reward-dual-path-evidence.v1",
                doc.get("schema_version"),
                fpath,
            ))
        return True, any_corrupt, None

    if doc.get("schema_version") != _owner.CLOSURE_PROOF_SCHEMA:
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            fpath,
            _owner.CLOSURE_PROOF_SCHEMA,
            doc.get("schema_version"),
            fpath,
        ))
        return True, any_corrupt, None
    if set(doc.keys()) != {"schema_version", "closures"}:
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNKNOWN_FIELD,
            _owner.codec.Stage.SCHEMA,
            fpath,
            ["closures", "schema_version"],
            sorted(doc.keys()),
            fpath,
        ))
        return True, any_corrupt, None
    closures = doc.get("closures")
    if not isinstance(closures, list):
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            fpath,
            "list of governed exit closure entries",
            type(closures).__name__,
            fpath,
        ))
        return True, any_corrupt, None
    return False, any_corrupt, closures
