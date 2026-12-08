"""Verify and cache segmented request materials and paid output."""

from __future__ import annotations

from pathlib import Path


def _verify_materials_phase(m, runtime, state, frozen, materials, schema_on_disk):
    if materials["phase"] == "generation":
        req = materials["root_request"]
        expected_schema = m.segmented_provider_generation_schema(
            frozen,
            stage=req["stage"],
            ordinal=req["ordinal"],
            parent_draft_identities=req["parent_draft_identities"],
        )
        exp_contract, exp_target = m._generation_contract_for_request(req)
        if (
            not runtime.same_json(schema_on_disk, expected_schema)
            or not runtime.same_json(materials.get("content_contract"), exp_contract)
            or not runtime.same_json(materials.get("final_content_target"), exp_target)
        ):
            raise ValueError("b_route_segmented_generation_contract_changed")
        m._validate_generation_request_flags(req, materials)
    elif materials["phase"] == "independent_admission":
        m._validated_review_projection_level(materials["root_request"])
        directive = runtime.reopen_directive(state, frozen, materials.get("generation", 1))
        seg_directive = (
            directive
            if materials["root_request"]["obligation_range"][0] == 0
            else None
        )
        expected_schema = m.segmented_indexed_review_schema(
            state,
            frozen,
            proposal_sha256=materials["proposal"]["proposal_sha256"],
            seg_obligations=materials["obligations"],
            seg_sources=materials["qualified_sources"],
            directive=seg_directive,
        )
        if not runtime.same_json(schema_on_disk, expected_schema):
            raise ValueError("b_route_segmented_review_schema_mismatch")
    else:
        raise ValueError("b_route_segmented_materials_phase_invalid")


def cached_admission_machine(m,
    root: Path, state: dict, proposal: dict, *, check_originals: bool = True
) -> list[dict]:
    """Cache deterministic candidate.check while always running live frozen_input checks."""
    import _b_route_planning_runtime as runtime
    import _b_route_sources as sources

    frozen = runtime.frozen_input(root, state, check_originals=check_originals)
    prepared_ref = runtime.descriptor(state)["prepared_ref"]
    raw_index_path = Path(root) / Path(prepared_ref).parent / "raw-index.json"
    raw_index_sha = m.file_sha(raw_index_path) if raw_index_path.is_file() else None
    policy = runtime.machine_business_policy(state)
    key = (
        str(Path(root).resolve()),
        state.get("runtime_identity"),
        prepared_ref,
        raw_index_sha,
        frozen["input_identity"],
        m.canonical_sha(proposal),
        policy,
    )
    cached = m._cache_get(m._ADMISSION_MACHINE_CACHE, key)
    if cached is not None:
        return m.deepcopy(cached)
    if policy is not None:
        store = m.candidate.frozen_bytes(root, prepared_ref, frozen, sources.Observations(root))
        runtime.immutable_candidate_checks(proposal, frozen, store)
    result = runtime.machine(root, state, proposal, check_originals=False)
    m._bounded_put(m._ADMISSION_MACHINE_CACHE, key, m.deepcopy(result), 32)
    return result


def _segmented_append_machine(m, root: Path, state: dict, proposal: dict) -> list[dict]:
    """Convert candidate CodecError into a machine issue so run_capability_append can replace cleanly."""
    import _b_route_planning_runtime as runtime

    try:
        return runtime.admission_machine(root, state, proposal)
    except m.codec.CodecError as exc:
        diagnostic = exc.diagnostic
        identity = {
            "reason": diagnostic.reason_code.value,
            "entity": diagnostic.entity_id,
            "expected": diagnostic.expected,
        }
        return [
            {
                "code": "b_route_machine:" + m.canonical_sha(identity),
                "path": "candidate:" + str(diagnostic.entity_id or "content"),
                "detail": diagnostic.to_dict(),
            }
        ]


def _segmented_append_repairability(m,
    before: dict, frozen: dict, issue: dict, *, root: Path, state: dict
) -> bool:
    """Return False on CodecError so immutable-projection or schema failures trigger fresh slot replacement."""
    import _b_route_planning_runtime as runtime

    try:
        return bool(runtime.repair_is_local(before, frozen, issue, root=root, state=state))
    except m.codec.CodecError:
        return False


def _segmented_repair_scope_errors(m,
    root: Path, state: dict, before: dict, after: dict, issue: dict, **kwargs
) -> list[str]:
    """Reject a repair draft on CodecError instead of aborting the append run."""
    import _b_route_planning_runtime as runtime

    try:
        return runtime.repair_scope_errors(root, state, before, after, issue, **kwargs)
    except m.codec.CodecError:
        return ["repair_new_machine_issue"]


def _segmented_machine_repair_errors(m, root: Path, state: dict, before: dict, after: dict) -> list[str]:
    """Reject a machine repair draft on CodecError instead of aborting the append run."""
    import _b_route_planning_runtime as runtime

    try:
        return runtime.machine_repair_errors(root, state, before, after)
    except m.codec.CodecError:
        return ["repair_new_machine_issue"]


def _cached_decode_generation_carrier(m, raw_value: dict) -> dict:
    import _b_route_planning_runtime as runtime

    key = m.canonical_sha(raw_value)
    cached = m._cache_get(m._DECODED_CARRIER_CACHE, key)
    if cached is not None:
        return cached
    decoded = runtime.decode_generation_carrier(raw_value)
    m._bounded_put(m._DECODED_CARRIER_CACHE, key, decoded, 192)
    return decoded


def _cached_json_and_sha(m, path: Path) -> tuple[dict, str]:
    raw_sha = m.file_sha(path)
    key = (str(path), raw_sha)
    cached = m._cache_get(m._DISK_JSON_SHA_CACHE, key)
    if cached is not None:
        return cached[0], cached[1]
    obj = m.load_json(path)
    c_sha = m.canonical_sha(obj)
    if path.stat().st_size <= 1_000_000:
        m._bounded_put(m._DISK_JSON_SHA_CACHE, key, (obj, c_sha), 32)
    return obj, c_sha


def _cached_read_prompt(m, prompt_text: str, delivery, *, readonly: bool = False) -> dict:
    key = (m.codec.raw_digest(prompt_text.encode("utf-8")), str(delivery))
    cached = m._cache_get(m._WIRE_PROMPT_CACHE, key)
    if cached is not None:
        return cached if readonly else m.deepcopy(cached)
    parsed = m.wire.read_prompt(prompt_text, delivery)
    m._bounded_put(m._WIRE_PROMPT_CACHE, key, m.deepcopy(parsed), 192)
    return parsed


def _verified_call_output(m, binding: dict, *, readonly: bool = False) -> dict:
    import _b_route_planning_runtime as runtime

    out_path = Path(binding["output_path"])
    s_path = Path(binding["schema_path"])
    if out_path.is_file() and s_path.is_file():
        key = (
            binding.get("binding_sha256"),
            m.canonical_sha(binding),
            str(out_path),
            m.file_sha(out_path),
            str(s_path),
            m.file_sha(s_path),
        )
        cached = m._cache_get(m._VERIFIED_CALL_CACHE, key)
        if cached is not None:
            return cached if readonly else m.deepcopy(cached)
    else:
        key = None
    raw_value = runtime.verify_call(binding)
    if key is not None:
        m._bounded_put(m._VERIFIED_CALL_CACHE, key, m.deepcopy(raw_value), 192)
    return raw_value


def verify_segmented_materials(m,
    binding: dict, state: dict, frozen: dict, *, readonly: bool = False
) -> dict:
    """Verify wire-rendered segmented materials from a captured binding."""
    import _b_route_planning_runtime as runtime

    p_path = Path(binding["prompt_path"])
    s_path = Path(binding["schema_path"])
    cache_key = None
    if p_path.is_file() and s_path.is_file():
        cache_key = (
            str(p_path),
            m.file_sha(p_path),
            str(s_path),
            m.file_sha(s_path),
            state.get("runtime_identity"),
            state.get("run_id"),
            runtime.wire_delivery(state),
            frozen.get("input_identity"),
            m.canonical_sha(frozen.get("reopen") or {}),
            m.canonical_sha(state.get("reopen") or {}),
        )
        cached = m._cache_get(m._VERIFIED_MATERIALS_CACHE, cache_key)
        if cached is not None:
            return cached if readonly else m.deepcopy(cached)

    prompt_bytes = p_path.read_bytes()
    prompt = prompt_bytes.decode("utf-8")
    schema_on_disk = m.codec.strict_json_loads(s_path.read_bytes())
    content_key = (
        m.codec.raw_digest(prompt_bytes),
        m.canonical_sha(schema_on_disk),
        state.get("runtime_identity"),
        state.get("run_id"),
        runtime.wire_delivery(state),
        frozen.get("input_identity"),
        m.canonical_sha(frozen.get("reopen") or {}),
        m.canonical_sha(state.get("reopen") or {}),
    )
    cached_by_content = m._cache_get(m._VERIFIED_MATERIALS_CACHE, content_key)
    if cached_by_content is not None:
        if cache_key is not None:
            m._bounded_put(m._VERIFIED_MATERIALS_CACHE, cache_key, cached_by_content, 256)
        return cached_by_content if readonly else m.deepcopy(cached_by_content)

    materials = m.wire.read_prompt(prompt, runtime.wire_delivery(state))
    if materials.get("segmented_runtime_policy") != m.SEGMENTED_RUNTIME_POLICY:
        raise ValueError("b_route_segmented_materials_policy_missing")
    expected_identity = m.canonical_sha({k: v for k, v in materials.items() if k != "materials_identity"})
    if (
        materials.get("materials_identity") != expected_identity
        or materials.get("root_input_identity") != frozen["input_identity"]
        or materials.get("runtime_identity") != state["runtime_identity"]
        or materials.get("run_id") != state["run_id"]
    ):
        raise ValueError("b_route_segmented_materials_identity_changed")
    if not runtime.same_json(materials.get("actual_output_schema"), schema_on_disk):
        raise ValueError("b_route_segmented_materials_schema_changed")
    if prompt != runtime.materials_prompt(materials):
        raise ValueError("b_route_segmented_materials_prompt_changed")
    _verify_materials_phase(m, runtime, state, frozen, materials, schema_on_disk)
    stored = m.deepcopy(materials)
    m._bounded_put(m._VERIFIED_MATERIALS_CACHE, content_key, stored, 256)
    if cache_key is not None:
        m._bounded_put(m._VERIFIED_MATERIALS_CACHE, cache_key, stored, 256)
    return stored if readonly else materials
