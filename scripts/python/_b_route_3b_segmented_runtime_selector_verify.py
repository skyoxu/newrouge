"""Reconstruct and verify segmented selector materials."""

from __future__ import annotations

from pathlib import Path


def _selector_cache_lookup(m, runtime, index, root, run_dir, state, materials, workspace, aliases,
                           step, ledger, frozen, check_originals):
    sel_cache_key = None
    if index == 0:
        try:
            dep_files = [
                run_dir / "analysis-input/b-route-prepared.json",
                workspace / "accepted-seed.json",
            ]
            for alias in aliases:
                dep_files.append(workspace / f"{alias}.json")
            sidecar_file = workspace / m.SELECTOR_FULL_SIDECAR_NAME
            if sidecar_file.is_file():
                dep_files.append(sidecar_file)
            for label in runtime.labels(state):
                adm = step["admissions"][label]
                for k in ("proposal_path", "proof_path", "execution_path"):
                    dep_files.append(m.sources.checked_path(run_dir, adm[k]))
                dep_files.append(
                    m.sources.checked_path(run_dir, adm["workspace"]) / "capability-append/append-ledger.json"
                )
            if all(p.is_file() for p in dep_files):
                ledger_step_sig = m.canonical_sha(
                    {
                        "binding": ledger.get("binding"),
                        "order": ledger.get("order"),
                        "index": step.get("order_index"),
                        "aliases": step.get("aliases"),
                        "admissions": step.get("admissions"),
                    }
                )
                sel_cache_key = (
                    str(root.resolve()),
                    str(run_dir.resolve()),
                    str(workspace.resolve()),
                    state.get("runtime_identity"),
                    state.get("run_id"),
                    ledger_step_sig,
                    m.canonical_sha(state.get("reopen_contexts") or []),
                    frozen["input_identity"],
                    check_originals,
                    m.wire.text(materials),
                    tuple((str(p), m.file_sha(p)) for p in dep_files),
                )
                cached_expected = m._cache_get(m._CHECKED_SELECTOR_MATERIALS_CACHE, sel_cache_key)
                if cached_expected is not None:
                    return sel_cache_key, m.deepcopy(cached_expected)
        except Exception:
            sel_cache_key = None
    return sel_cache_key, None


def segmented_selector_prompt(m, materials: dict, *, work=None) -> str:
    prompt_key = m.canonical_sha(materials) if work is None else None
    if prompt_key is not None:
        cached = m._cache_get(m._SELECTOR_PROMPT_CACHE, prompt_key)
        if cached is not None:
            return cached
    aliases = list(materials["identity"]["candidates"])
    if materials.get("tournament_synthesis"):
        bracket_winner = materials["pairwise_verdicts"]["bracket_winner"]
        instruction = (
            "Synthesize the final admitted candidate selection across "
            + ", ".join(aliases)
            + " from verified pairwise tournament verdicts in pairwise_verdicts, candidate_summaries, and "
            "comparison_denominator (bound to full_materials_sha256). accepted_seed is read-only context and is "
            "never a candidate or fallback. All candidates passed machine and independent semantic admission; "
            "return only viable reviews, no additional hard veto. You MUST select pairwise_verdicts.bracket_winner ("
            + str(bracket_winner)
            + ") at rank 1 (selected == bracket_winner) and assign unique consecutive ranks 1.."
            + str(len(aliases))
            + " with grounded rationales. No tools."
        )
    elif materials.get("tournament_mode"):
        instruction = (
            "Tournament index for admitted increments "
            + ", ".join(aliases)
            + " bound to segmented-selector-materials.json via full_materials_sha256 and comparison_denominator. "
            "accepted_seed is read-only context and is never a candidate or fallback. Return strict selection JSON "
            "with unique consecutive ranks; the winner ranks 1. No tools."
        )
    else:
        instruction = (
            "Compare only the admitted increments in "
            + ", ".join(alias + ".json" for alias in aliases)
            + ". accepted-seed.json is read-only context and is never a candidate or fallback. "
            "All candidates share the same frozen input and base. Do not demand future Capability coverage. "
            "Rank source fidelity, journey coherence, affected handoffs, verification feasibility and cumulative impact. "
            "Select one candidate without mixing. Read comparison-context.json for complete authoritative source, "
            "ledger, proposals, accounting, constraints and contexts. All candidates passed machine and independent "
            "semantic admission; return only viable reviews, no additional hard veto. Blind order/labels convey no "
            "quality. Return strict selection JSON with unique consecutive ranks; the winner ranks 1. No tools."
        )
    rendered = m.wire.render(
        instruction,
        materials,
        materials.get("wire_delivery", m.wire.CURRENT_SCHEMA),
        compact_schema=m.compact.ATOM_SCHEMA,
        work=work,
    )
    if prompt_key is not None:
        m._bounded_put(m._SELECTOR_PROMPT_CACHE, prompt_key, rendered, 16)
    return rendered


def _reconstruct_selector_expected_and_full(m,
    root: Path,
    run_dir: Path,
    state: dict,
    index: int,
    workspace: Path,
    *,
    check_originals: bool = True,
) -> tuple[dict, dict, dict[str, dict]]:
    import _b_route_planning_runtime as runtime
    from _mvg_capability_selection import candidate_artifacts, selection_identity

    frozen = runtime.frozen_input(root, state, check_originals=check_originals)
    units = runtime.scopes(state, run_dir / "analysis-input")
    if type(index) is not int or not (0 <= index < len(units)):
        raise ValueError("b_route_selector_scope_index_invalid")
    ledger = state["capability_selection"]
    selected = ledger.get("selected", [])
    current = ledger.get("current")
    step = current if current is not None and current["order_index"] == index else selected[index]
    aliases = step["aliases"]
    runtime.check_selector_aliases(state, aliases)

    base, prefix = runtime.seed(state, run_dir / "analysis-input"), []
    for prior_index, prior in enumerate(selected[:index]):
        proposal, proof, _ = candidate_artifacts(
            root,
            run_dir,
            state,
            units,
            prior_index,
            base,
            prefix,
            prior["admissions"][prior["selected_candidate"]],
            check_originals=check_originals,
        )
        base = proposal
        prefix.append(proof["records"][-1])
    proposals: dict[str, dict] = {}
    proofs: dict[str, dict] = {}
    for label in runtime.labels(state):
        prop_val, proof_val, _ = candidate_artifacts(
            root,
            run_dir,
            state,
            units,
            index,
            base,
            prefix,
            step["admissions"][label],
            check_originals=check_originals,
        )
        proposals[label] = prop_val
        proofs[label] = proof_val
    identity = selection_identity(state, units[index], index, base, step["admissions"], aliases)
    public = {key: value for key, value in identity.items() if key != "candidates"}
    public["candidates"] = {
        alias: {key: value for key, value in row.items() if key != "lineage"}
        for alias, row in identity["candidates"].items()
    }
    expected_effective, full_materials = m._segmented_selector_full_and_effective(
        state,
        frozen,
        units[index],
        public,
        base,
        proposals,
        aliases,
        workspace,
        persist_sidecar=False,
    )
    return expected_effective, full_materials, proofs


def _build_tournament_synthesis_materials(m, index_materials: dict, pairwise_verdicts: dict) -> dict:
    synth = {
        k: m.deepcopy(v)
        for k, v in index_materials.items()
        if k != "materials_identity"
    }
    synth["tournament_mode"] = True
    synth["tournament_synthesis"] = True
    synth["pairwise_verdicts"] = m.deepcopy(pairwise_verdicts)
    synth["materials_identity"] = m.canonical_sha(synth)
    return synth


def check_segmented_selector_materials(m,
    root: Path,
    run_dir: Path,
    state: dict,
    materials: dict,
    workspace: Path,
    *,
    check_originals: bool = True,
) -> dict:
    import _b_route_planning_runtime as runtime

    frozen = runtime.frozen_input(root, state, check_originals=check_originals)
    units = runtime.scopes(state, run_dir / "analysis-input")
    index = materials["identity"]["order_index"]
    if type(index) is not int or not (0 <= index < len(units)):
        raise ValueError("b_route_selector_scope_index_invalid")
    if (
        materials.get("segmented_selector_policy") != m.SEGMENTED_SELECTOR_POLICY
        or materials.get("input_compact_policy") != m.compact.ATOM_SCHEMA
    ):
        raise ValueError("b_route_segmented_selector_policy_invalid")
    ledger = state["capability_selection"]
    selected = ledger.get("selected", [])
    current = ledger.get("current")
    step = current if current is not None and current["order_index"] == index else selected[index]
    aliases = step["aliases"]
    runtime.check_selector_aliases(state, aliases)

    sel_cache_key, cached_expected = _selector_cache_lookup(
        m, runtime, index, root, run_dir, state, materials, workspace, aliases, step, ledger, frozen, check_originals)
    if cached_expected is not None:
        return cached_expected

    expected, _, _ = m._reconstruct_selector_expected_and_full(
        root, run_dir, state, index, workspace, check_originals=check_originals
    )
    if materials.get("tournament_synthesis"):
        if not expected.get("tournament_mode") or not isinstance(materials.get("pairwise_verdicts"), dict):
            raise ValueError("b_route_segmented_selector_tournament_unactivated")
        expected_target = m._build_tournament_synthesis_materials(expected, materials["pairwise_verdicts"])
    else:
        expected_target = expected
    if m.wire.text(materials) != m.wire.text(expected_target):
        raise ValueError("b_route_segmented_selector_materials_changed")
    if sel_cache_key is not None:
        m._bounded_put(m._CHECKED_SELECTOR_MATERIALS_CACHE, sel_cache_key, m.deepcopy(expected_target), 16)
    return expected_target
