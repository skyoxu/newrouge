"""Input set task refs."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_input_set_overlay_evidence as _overlay_evidence


def _gather_task_ref_lists(_owner, task_rows, extra_adr_refs, extra_overlay_refs, extra_contract_refs, entity_id):
    adr_refs: list[str] = list(extra_adr_refs)
    overlay_refs: list[str] = list(extra_overlay_refs)
    contract_refs: list[str] = list(extra_contract_refs)

    for row in task_rows:
        for field in ("adr_refs", "adrRefs"):
            vals = row.get(field)
            if type(vals) is list:
                for val in vals:
                    if type(val) is str and val.strip():
                        adr_refs.append(val.strip())
        ov_single = row.get("overlay")
        if type(ov_single) is str and ov_single.strip():
            overlay_refs.append(ov_single.strip())
        ov_list = row.get("overlay_refs")
        if type(ov_list) is list:
            for val in ov_list:
                if type(val) is str and val.strip():
                    overlay_refs.append(val.strip())
        if "contractRefs" in row and row["contractRefs"] is not None:
            c_list = row["contractRefs"]
            if type(c_list) is not list:
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_REFERENCE,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected="list of nonempty contract reference strings in contractRefs",
                    actual=c_list,
                    resume_ref="Game.Core/Contracts",
                )
            for val in c_list:
                if type(val) is not str or not val.strip() or val != val.strip():
                    _owner._fail(
                        _owner.codec.ReasonCode.INVALID_REFERENCE,
                        stage=_owner.codec.Stage.REFERENCE,
                        entity_id=entity_id,
                        expected="nonempty unpadded contract reference string in contractRefs",
                        actual=val,
                        resume_ref="Game.Core/Contracts",
                    )
                contract_refs.append(val)
    return adr_refs, overlay_refs, contract_refs


def _observe_task_adrs(_owner, observations, adr_refs, items, entity_id):
    adr_dir_files: list[str] | None = None
    seen_adrs: set[str] = set()
    adr_slug_re = _owner.re.compile(r"^(ADR-\d{3,5})(?:-[A-Za-z0-9._-]+)?(?:\.md)?$", _owner.re.IGNORECASE)
    for adr_ref in sorted(set(adr_refs)):
        slug_match = adr_slug_re.fullmatch(adr_ref) if "/" not in adr_ref else None
        if _owner._ADR_ID_RE.fullmatch(adr_ref) or slug_match is not None:
            if adr_dir_files is None:
                adr_dir_files = [
                    p for p in observations.scan("docs/adr") if p.endswith(".md")
                ]
            stem = adr_ref[:-3] if adr_ref.lower().endswith(".md") else adr_ref
            exact_cand = f"docs/adr/{stem}.md".casefold()
            id_prefix = f"docs/adr/{slug_match.group(1) if slug_match else adr_ref}".casefold()
            matches = [p for p in adr_dir_files if p.casefold() == exact_cand]
            if not matches:
                matches = [
                    p
                    for p in adr_dir_files
                    if p.casefold() == id_prefix + ".md" or p.casefold().startswith(id_prefix + "-")
                ]
            if not matches:
                _owner._fail(
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected=f"existing ADR document for {adr_ref}",
                    actual=adr_ref,
                    resume_ref="docs/adr",
                )
            resolved_paths = matches
        else:
            resolved_paths = [_owner.preflight.path(adr_ref.partition("#")[0])]
        for adr_path in resolved_paths:
            if adr_path in seen_adrs:
                continue
            seen_adrs.add(adr_path)
            raw = observations.read(adr_path)
            dg = _owner.codec.raw_digest(raw)
            items[("adr", adr_path)] = _owner._make_item(
                category="adr",
                locator=adr_path,
                raw_digest=dg,
                normalization_mode="raw_bytes",
                codec_version=_owner.codec.CODEC_VERSION,
                normalized_digest=dg,
                return_stage="4",
                details={"path": adr_path},
            )


def _observe_task_contract_refs(_owner, root, observations, contract_refs, items, entity_id):
    if contract_refs:
        contract_files = [
            p for p in observations.scan("Game.Core/Contracts") if p.endswith(".cs")
        ]
        contract_sources = {p: observations.read(p) for p in contract_files}
        for cref in sorted(set(contract_refs)):
            if type(cref) is not str or not cref.strip() or cref != cref.strip():
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_REFERENCE,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected="nonempty unpadded contract reference",
                    actual=cref,
                    resume_ref="Game.Core/Contracts",
                )
            resolver_ref = cref
            if "/" in cref or "\\" in cref:
                try:
                    resolver_ref = _owner.preflight.path(cref)
                except _owner.codec.CodecError:
                    _owner._fail(
                        _owner.codec.ReasonCode.INVALID_REFERENCE,
                        stage=_owner.codec.Stage.REFERENCE,
                        entity_id=entity_id,
                        expected="safe canonical contract path under Game.Core/Contracts/**",
                        actual=cref,
                        resume_ref="Game.Core/Contracts",
                    )
            bound = _owner.contract_bindings.resolve_contract(root, resolver_ref, sources=contract_sources)
            if bound is None:
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_REFERENCE,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected="existing contract declaration in Game.Core/Contracts/**",
                    actual=cref,
                    resume_ref="Game.Core/Contracts",
                )
            for row in bound["bindings"]:
                c_path = _owner.preflight.path(row["path"])
                raw = contract_sources[c_path]
                dg = _owner.codec.raw_digest(raw)
                items[("contract", c_path)] = _owner._make_item(
                    category="contract",
                    locator=c_path,
                    raw_digest=dg,
                    normalization_mode="raw_bytes",
                    codec_version=_owner.codec.CODEC_VERSION,
                    normalized_digest=dg,
                    return_stage="4",
                    details={"path": c_path, "resolved_from": cref},
                )


def _collect_task_adrs_overlays_contracts(
    _owner,
    *,
    root: Path,
    observations: preflight.Observations,
    task_rows: list[dict[str, Any]],
    extra_adr_refs: list[str],
    extra_overlay_refs: list[str],
    extra_contract_refs: list[str],
    items: dict[tuple[str, str], dict[str, Any]],
    entity_id: str,
) -> None:
    """Resolve and record ADRs, Overlays (with path checks), and Game.Core/Contracts/**."""
    adr_refs, overlay_refs, contract_refs = _gather_task_ref_lists(_owner,
        task_rows, extra_adr_refs, extra_overlay_refs, extra_contract_refs, entity_id,
    )
    _overlay_evidence._observe_task_overlay_refs(_owner, root, observations, overlay_refs, adr_refs, items, entity_id)
    _observe_task_adrs(_owner, observations, adr_refs, items, entity_id)
    _observe_task_contract_refs(_owner, root, observations, contract_refs, items, entity_id)
