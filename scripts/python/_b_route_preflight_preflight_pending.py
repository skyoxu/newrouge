"""Preflight pending."""

from __future__ import annotations

def _pending(_owner, observations):
    raw = observations.read(_owner.PENDING, optional=True)
    if raw is None:
        return {"state": "absent", "scope": None, "resume_ref": None}, []
    marker = _owner.codec.strict_json_loads(raw)
    _owner.shape(marker, {"run_id", "journal_path"}, _owner.PENDING)
    run_id = _owner.text(marker["run_id"], _owner.PENDING)
    if _owner.re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", run_id) is None:
        _owner.fail(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.PENDING, "portable original Capability run ID", run_id)
    journal_path = _owner.path(marker["journal_path"])
    journal = observations.json(journal_path)
    if type(journal) is not dict or journal.get("schema_version") != "newrouge.planning-apply-journal.v1":
        _owner.fail(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, journal_path, "newrouge.planning-apply-journal.v1", "unknown old journal")
    # The old journal does not contain scope_id. Inspect every original target
    # and authority but never invent scope or call its recovery writer.
    if type(journal.get("entries")) is not list or type(journal.get("authority_inputs")) is not dict:
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, journal_path, "old journal entries and authority inputs", "damaged journal")
    for row in journal["entries"]:
        if type(row) is not dict or "path" not in row:
            _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, journal_path, "old target row", row)
        observations.read(_owner.path(row["path"]), optional=True)
    for source in journal["authority_inputs"]:
        observations.read(_owner.path(source), optional=True)
    resume = "py -3 scripts/python/dev_cli.py plan-capabilities --stage apply --run-id " + run_id + " --confirm"
    diagnostic = _owner.codec.Diagnostic(_owner.codec.ReasonCode.PENDING, _owner.codec.Stage.BUNDLE, run_id,
        "resolved original Capability apply; old journal has no scope_id",
        {"marker": _owner.PENDING, "journal_path": journal_path, "scope": "unknown"}, resume).to_dict()
    return {"state": "pending_unknown_scope", "scope": None, "run_id": run_id,
            "journal_path": journal_path, "resume_ref": resume}, [diagnostic]
