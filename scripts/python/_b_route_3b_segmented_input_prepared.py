"""Prepare and verify persisted segmented planning input."""

from __future__ import annotations

def load_prepared(m, root, prepared_ref: str, *, revalidate: bool = True) -> dict:
    """Load either a segmented 3B prepared.json or legacy single-turn prepared.json."""
    root = m.planning.root_path(root)
    fast = m._try_fast_revalidated_cached(root, prepared_ref, revalidate=revalidate)
    if fast is not None:
        return fast
    m._LOAD_PREPARED_CACHE.pop((str(root), prepared_ref), None)

    probe_path = m.sources.checked_path(root, prepared_ref)
    if probe_path.is_file():
        raw_obj = m.codec.strict_json_loads(probe_path.read_bytes())
        if not m.is_segmented_frozen(raw_obj):
            return m.planning.load_prepared(root, prepared_ref, revalidate=revalidate)
    else:
        return m.planning.load_prepared(root, prepared_ref, revalidate=revalidate)

    obs, frozen = _read_prepared_artifacts(m, root, prepared_ref, probe_path)
    current = _revalidate_prepared(m, root, prepared_ref, frozen) if revalidate else None
    obs.verify()
    _cache_prepared(m, root, prepared_ref, obs, current, frozen, revalidate)
    return frozen


def prepare(m, root, *, run_id: str, planning_contract: str) -> dict:
    """Prepare deterministic <=70k segmented 3B input while preserving lossless inputs.json."""
    root = m.planning.root_path(root)
    m.sources.require(type(run_id) is str and m.sources.ID.fullmatch(run_id), "run_id", "safe explicit identifier")
    m.inventory.canonical_path(run_id)
    obs, output = m.sources.Observations(root), None
    report = {
        "schema_version": m.planning.REPORT,
        "input_stage": "3b",
        "run_id": run_id,
        "stage": "prepare",
        "status": "blocked",
        "formal_adoption": False,
        "implementation_input_set": False,
        "model_dispatch_count": 0,
        "runner_dispatch_count": 0,
        "diagnostics": [],
        "invalidated_dependencies": [],
    }
    inputs = None
    try:
        inputs = m.planning.assemble(obs, planning_contract)
        identity = m.codec.canonical_digest(inputs)
        digest = identity.split(":", 1)[1]
        report.update(input_identity=identity, scope_id=inputs["contract"]["scope"]["scope_id"], attempt_id=digest)
        for home in m.planning.homes(root, run_id):
            previous = home / digest
            m.inventory.no_reparse(previous)
            if previous.exists():
                reference = previous.relative_to(root).as_posix() + "/prepared.json"
                m.load_prepared(root, reference)
                obs.verify()
                return m.codec.strict_json_loads(
                    m.codec.read_reference_bytes(root, previous.relative_to(root).as_posix() + "/report.json")
                )
        invalidated = m._prior_invalidations(root, run_id, inputs=inputs)
        relative = f"logs/ci/{m.dt.datetime.now(m.dt.timezone.utc).date().isoformat()}/b-route-planning-input/{run_id}/{digest}"
        output = m.planning.new_directory(root, relative)
        report.update(output_ref=relative, resume_ref=relative + "/prepared.json", invalidated_dependencies=invalidated)
        _write_prepared_artifacts(m, output, relative, run_id, planning_contract, inputs, identity, obs, report)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, UnicodeError, RuntimeError, ImportError) as error:
        output, failure = _record_prepare_failure(m, root, run_id, planning_contract, output, report, error)
        if failure is not None:
            return failure
    return _seal_preparation(m, root, run_id, output, report, obs, inputs)


def _read_prepared_artifacts(m, root, prepared_ref, probe_path):
    obs = m.sources.Observations(root)
    m.sources.require(probe_path.name == "prepared.json", prepared_ref, "prepared.json reference")
    prefix = probe_path.parent.relative_to(root).as_posix()
    m.sources.require("/b-route-planning-input/" in prefix, prepared_ref, "dedicated 3B namespace")
    report, event, _ = m.sources.validate_event(obs, prefix + "/report.json", stage="prepare")
    m.sources.require(
        report.get("schema_version") == m.planning.REPORT
        and report.get("input_stage") == "3b"
        and report.get("status") == "prepared"
        and event.get("exit_code") == 0,
        prepared_ref,
        "successful complete 3B event",
    )
    frozen = m.validate_segmented_frozen(obs.json(prepared_ref))
    m.sources.require(
        frozen["resume_ref"] == prepared_ref and report["input_identity"] == frozen["input_identity"],
        prepared_ref,
        "bound prepared location and report identity",
    )
    m.sources.require(
        obs.json(prefix + "/inputs.json") == frozen["inputs"]
        and obs.json(prefix + "/output-schema.json") == frozen["inputs"]["delivery"]["output_schema"],
        prepared_ref,
        "complete original inputs and output schema",
    )
    for batch in frozen["transport"]["batches"]:
        m.sources.require(
            obs.json(prefix + f"/requests/batch-{batch['ordinal']:06d}.json")
            == m.segmented_batch_template(frozen["inputs"], frozen["transport"], batch),
            prepared_ref,
            "original complete segmented request template",
        )
    rows = obs.json(prefix + "/raw-index.json")
    m.sources.require(
        isinstance(rows, list)
        and len({row["path"] for row in rows}) == len(rows)
        and {row["path"]: row["raw_digest"] for row in rows} == frozen["inputs"]["dependencies"]["files"],
        prepared_ref,
        "complete unique original raw observation denominator",
    )
    for row in rows:
        raw = obs.read(prefix + "/" + row["archive"]) if row["archive"] else None
        m.sources.require(
            (m.codec.raw_digest(raw) if raw is not None else None) == row["raw_digest"]
            and (len(raw) if raw is not None else None) == row["byte_count"],
            row["path"],
            "exact archived original bytes and count",
        )
    return obs, frozen


def _revalidate_prepared(m, root, prepared_ref, frozen):
    current = m.sources.Observations(root)
    inputs = m.planning.assemble(current, frozen["inputs"]["contract_ref"])
    m.sources.require(
        inputs == frozen["inputs"],
        prepared_ref,
        "current complete source/audit/rules/context identity",
        m.planning.changed_dependencies(frozen["inputs"]["dependencies"], inputs["dependencies"]),
    )
    m.sources.require(
        m._verify_segmented_transport_reports(inputs, frozen["transport"]),
        prepared_ref,
        "current deterministic 70k segmented transport",
    )
    m.planning._verify_current_identities(current, inputs)
    current.verify()
    return current


def _cache_prepared(m, root, prepared_ref, obs, current, frozen, revalidate):
    cache_key = (str(root), prepared_ref)
    if cache_key in m._LOAD_PREPARED_CACHE:
        m._LOAD_PREPARED_CACHE.pop(cache_key, None)
    elif len(m._LOAD_PREPARED_CACHE) >= 8:
        m._LOAD_PREPARED_CACHE.pop(next(iter(m._LOAD_PREPARED_CACHE)), None)
    m._LOAD_PREPARED_CACHE[cache_key] = {
        "revalidated": revalidate,
        "audit_fn_id": id(m.audit.verify_current_proof) if current is not None else None,
        "obs_digests": {
            k: (m.codec.raw_digest(v) if v is not None else None) for k, v in obs.files.items()
        },
        "current_digests": (
            {k: (m.codec.raw_digest(v) if v is not None else None) for k, v in current.files.items()}
            if current is not None
            else {}
        ),
        "current_globs": (
            [(tuple(w["patterns"]), m.deepcopy(w["result"])) for w in frozen["inputs"]["dependencies"]["globs"]]
            if current is not None
            else []
        ),
        "rules": m.deepcopy(frozen["inputs"]["dependencies"]["rules"]) if current is not None else None,
        "frozen_json": m.json.dumps(frozen, ensure_ascii=False),
    }


def _write_prepared_artifacts(m, output, relative, run_id, planning_contract, inputs, identity, obs, report):
    m.sources.write(
        output / "request.json",
        {"run_id": run_id, "input_stage": "3b", "planning_contract": planning_contract},
    )
    m.sources.write(output / "inputs.json", inputs)
    plan = m.plan_segmented_batches(inputs)
    frozen = {
        "schema_version": m.planning.PREPARED,
        "input_stage": "3b",
        "input_identity": identity,
        "inputs": inputs,
        "transport": plan,
        "resume_ref": relative + "/prepared.json",
    }
    m.validate_segmented_frozen(frozen)
    m.sources.write(output / "prepared.json", frozen)
    m.sources.write(output / "output-schema.json", inputs["delivery"]["output_schema"])
    for batch in plan["batches"]:
        m.sources.write(
            output / f"requests/batch-{batch['ordinal']:06d}.json",
            m.segmented_batch_template(inputs, plan, batch),
        )
    obs.verify()
    m.planning._verify_current_identities(obs, inputs)
    report.update(
        status="prepared",
        batch_count=len(plan["batches"]),
        reconstruction=plan["reconstruction"],
        reuse_reason="immutable_content_addressed_preparation",
    )


def _record_prepare_failure(m, root, run_id, planning_contract, output, report, error):
    if not report["invalidated_dependencies"]:
        report["invalidated_dependencies"] = m._prior_invalidations(root, run_id, error=error)
    if output is None:
        suffix = m.uuid.uuid4().hex
        relative = f"logs/ci/{m.dt.datetime.now(m.dt.timezone.utc).date().isoformat()}/b-route-planning-input/{run_id}/failures/{suffix}"
        try:
            output = m.planning.new_directory(root, relative)
        except OSError as persistence:
            return output, m.planning._partial_failure(root, run_id, report, persistence, root / relative)
        report.update(
            output_ref=output.relative_to(root).as_posix(),
            scope_id=report.get("scope_id", "unresolved"),
            attempt_id=suffix,
        )
    report["resume_ref"] = output.relative_to(root).as_posix() + "/report.json"
    is_capacity = isinstance(error, m.planning.CapacityBlocked) or any(
        x in str(error)
        for x in ("runner_input_too_large", "runner_context_budget_exceeded", "exceeds_70k")
    )
    if is_capacity:
        report["reason_code"] = "capacity_exceeded"
    diagnostic = (
        error.diagnostic.to_dict()
        if isinstance(error, m.codec.CodecError)
        else {
            "reason_code": "capacity_exceeded" if is_capacity else "input_stale",
            "stage": "content",
            "entity_id": planning_contract,
            "expected": "complete current planning input",
            "actual": str(error),
        }
    )
    diagnostic["resume_ref"] = report["resume_ref"]
    report["diagnostics"].append(diagnostic)
    return output, None


def _seal_preparation(m, root, run_id, output, report, obs, inputs):
    report.update(
        exit_code=0 if report["status"] == "prepared" else 1,
        event_key=[run_id, report["scope_id"], "prepare", report["attempt_id"]],
    )
    if report["status"] == "blocked":
        try:
            obs.verify()
        except (OSError, ValueError) as drift:
            diagnostic = (
                drift.diagnostic.to_dict()
                if isinstance(drift, m.codec.CodecError)
                else {"reason_code": "input_stale", "actual": str(drift)}
            )
            diagnostic["resume_ref"] = report["resume_ref"]
            report["diagnostics"].append(diagnostic)
    try:
        m.sources.write(output / "raw-index.json", m.sources.archive_observations(obs, output))
        if report["status"] == "prepared":
            m.planning._verify_current_identities(obs, inputs)
            obs.verify()
        m.sources.write(output / "report.json", report)
        artifacts = {}
        for path in sorted(output.rglob("*")):
            m.inventory.no_reparse(path)
            if path.is_file():
                artifacts[path.relative_to(output).as_posix()] = m.codec.raw_digest(
                    m.codec.read_reference_bytes(root, path.relative_to(root).as_posix())
                )
        m.sources.write(output / "event.json", {**report, "artifacts": artifacts})
    except (OSError, ValueError) as error:
        return m.planning._partial_failure(root, run_id, report, error, output)
    return report
