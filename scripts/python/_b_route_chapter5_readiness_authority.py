"""Resolve the committed authority references for a task."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _extract_authority_scope_for_b_task(
    m,
    root: Path,
    *,
    task_id: int,
    master_row: dict[str, Any],
    view_rows: list[dict[str, Any]],
    loaded_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any]]],
    decisions: dict[str, Any],
    planned_ref_paths: set[str],
    other_verif_paths: set[str] | None,
    extra_contract_refs: set[str] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build complete ADR/Overlay/Contract authority scope and detect missing/non-BCL issues."""
    errors: list[dict[str, Any]] = []
    overlay_refs, contract_refs, adr_refs = _collect_authority_refs(m,
        task_id, master_row, view_rows, loaded_bindings, decisions, other_verif_paths, extra_contract_refs,
    )
    overlays = _resolve_authority_overlays(m, root, overlay_refs, adr_refs, planned_ref_paths, errors)
    adrs = _resolve_authority_adrs(m, root, adr_refs, errors)
    contracts = _resolve_authority_contracts(m, root, contract_refs, planned_ref_paths, errors)
    scope = {
        "overlays": [overlays[k] for k in sorted(overlays)],
        "contracts": [contracts[k] for k in sorted(contracts)],
        "adrs": [adrs[k] for k in sorted(adrs)],
    }
    return scope, errors


def _collect_authority_refs(
    m,
    task_id, master_row, view_rows, loaded_bindings, decisions, other_verif_paths, extra_contract_refs,
):
    known_other_verif = set(other_verif_paths or ())

    overlay_refs: set[str] = set()
    contract_refs: set[str] = set(extra_contract_refs or ())
    adr_refs: set[str] = set()

    if type(master_row.get("overlay")) is str and master_row["overlay"].strip():
        overlay_refs.add(master_row["overlay"].strip().replace("\\", "/"))
    for cref in master_row.get("contractRefs") or []:
        if type(cref) is str and cref.strip():
            contract_refs.add(cref.strip().replace("\\", "/"))

    for vrow in view_rows:
        for oref in vrow.get("overlay_refs") or []:
            if type(oref) is str and oref.strip():
                overlay_refs.add(oref.strip().replace("\\", "/"))
        for cref in vrow.get("contractRefs") or []:
            if type(cref) is str and cref.strip():
                contract_refs.add(cref.strip().replace("\\", "/"))
        for aref in vrow.get("adr_refs") or []:
            if type(aref) is str and aref.strip():
                adr_refs.add(aref.strip().upper())

    for _pid, (_bref, _braw, bdoc, _mapping) in loaded_bindings.items():
        for obj in bdoc.get("implementation_objects") or []:
            if task_id not in (obj.get("responsible_task_ids") or []):
                continue
            tref = obj.get("target_ref")
            if type(tref) is not dict:
                continue
            owner = tref.get("owner")
            ref_val = str(tref.get("ref") or "").strip().replace("\\", "/")
            if not ref_val:
                continue
            if owner == "overlay":
                overlay_refs.add(ref_val)
            elif owner == "contract":
                contract_refs.add(ref_val)
            elif owner == "adr":
                adr_refs.add(ref_val)

    for link in decisions.get("acceptance_links") or []:
        if type(link) is not dict:
            continue
        for aref in link.get("authority_refs") or []:
            tok = str(aref or "").strip().replace("\\", "/")
            if not tok or tok in known_other_verif:
                continue
            if m._ADR_TOKEN_RE.fullmatch(tok):
                adr_refs.add(tok.upper())
            elif tok.startswith("docs/adr/"):
                adr_refs.add(tok)
            elif tok.startswith("docs/architecture/overlays/"):
                overlay_refs.add(tok)
            elif tok.startswith("Game.Core/Contracts/") or ("/" not in tok and "." in tok):
                contract_refs.add(tok)
    return overlay_refs, contract_refs, adr_refs



def _resolve_authority_overlays(m, root, overlay_refs, adr_refs, planned_ref_paths, errors):
    overlays: dict[str, dict[str, Any]] = {}
    for orel in sorted(overlay_refs):
        opath = root / orel
        if not opath.is_file():
            if orel in planned_ref_paths:
                overlays[orel] = {"ref": orel, "sha256": None, "planned": True}
            else:
                errors.append(
                    {
                        "finding_type": "authority_scope",
                        "status": "overlay_missing",
                        "authority_type": "overlay",
                        "authority_ref": orel,
                        "priority": "P1",
                        "return_stage": "4",
                        "reason": f"overlay file missing: {orel}",
                    }
                )
            continue
        otext = opath.read_text(encoding="utf-8")
        overlays[orel] = {"ref": orel, "sha256": "sha256:" + m._sha_text(otext), "planned": False}
        for tok in sorted(set(m._ADR_TOKEN_RE.findall(otext))):
            adr_refs.add(tok.upper())
    return overlays



def _resolve_authority_adrs(m, root, adr_refs, errors):
    adrs: dict[str, dict[str, Any]] = {}
    adr_slug_re = m.re.compile(r"^(ADR-\d{3,5})(?:-[A-Za-z0-9._-]+)?(?:\.md)?$", m.re.IGNORECASE)
    for aref in sorted(adr_refs):
        slug_m = adr_slug_re.fullmatch(aref) if "/" not in aref else None
        if m._ADR_TOKEN_RE.fullmatch(aref) or slug_m is not None:
            canonical = (slug_m.group(1) if slug_m else aref).upper()
            matches = sorted((root / "docs/adr").glob(canonical + "*.md")) if (root / "docs/adr").is_dir() else []
            if not matches:
                errors.append(
                    {
                        "finding_type": "authority_scope",
                        "status": "adr_missing",
                        "authority_type": "adr",
                        "authority_ref": canonical,
                        "priority": "P1",
                        "return_stage": "4",
                        "reason": f"ADR file missing for {canonical}",
                    }
                )
                continue
            adr_path = matches[0]
            adr_text = adr_path.read_text(encoding="utf-8")
            adrs[canonical] = {
                "ref": canonical,
                "path": adr_path.relative_to(root).as_posix(),
                "sha256": "sha256:" + m._sha_text(adr_text),
            }
        else:
            adr_path = root / aref
            if not adr_path.is_file():
                errors.append(
                    {
                        "finding_type": "authority_scope",
                        "status": "adr_missing",
                        "authority_type": "adr",
                        "authority_ref": aref,
                        "priority": "P1",
                        "return_stage": "4",
                        "reason": f"ADR file missing: {aref}",
                    }
                )
                continue
            adr_text = adr_path.read_text(encoding="utf-8")
            adrs[aref] = {
                "ref": aref,
                "path": aref,
                "sha256": "sha256:" + m._sha_text(adr_text),
            }
    return adrs



def _resolve_authority_contracts(m, root, contract_refs, planned_ref_paths, errors):
    contracts: dict[str, dict[str, Any]] = {}
    contract_sources = m.records._Bytes({}, root).contracts() if (root / "Game.Core/Contracts").is_dir() else {}
    for cref in sorted(contract_refs):
        if cref.startswith("Game.Core/Contracts/"):
            cpath = root / cref
            if not cpath.is_file():
                if cref in planned_ref_paths:
                    contracts[cref] = {"ref": cref, "path": cref, "sha256": None, "planned": True}
                else:
                    errors.append(
                        {
                            "finding_type": "authority_scope",
                            "status": "contract_missing",
                            "authority_type": "contract",
                            "authority_ref": cref,
                            "priority": "P1",
                            "return_stage": "4",
                            "reason": f"contract file missing: {cref}",
                        }
                    )
                continue
            ctext = cpath.read_text(encoding="utf-8")
            if m._GODOT_USING_RE.search(ctext):
                errors.append(
                    {
                        "finding_type": "authority_scope",
                        "status": "contract_not_bcl_only",
                        "authority_type": "contract",
                        "authority_ref": cref,
                        "priority": "P1",
                        "return_stage": "4",
                        "reason": f"Game.Core/Contracts file must be BCL-only without Godot references: {cref}",
                    }
                )
            contracts[cref] = {"ref": cref, "path": cref, "sha256": "sha256:" + m._sha_text(ctext), "planned": False}
        else:
            bound = m.contract_bindings.resolve_contract(root, cref, sources=contract_sources) if contract_sources else None
            if bound is None:
                if cref in planned_ref_paths:
                    contracts[cref] = {"ref": cref, "sha256": None, "planned": True}
                else:
                    errors.append(
                        {
                            "finding_type": "authority_scope",
                            "status": "contract_missing",
                            "authority_type": "contract",
                            "authority_ref": cref,
                            "priority": "P1",
                            "return_stage": "4",
                            "reason": f"contract reference unresolved: {cref}",
                        }
                    )
                continue
            for brow in bound.get("bindings") or []:
                bpath = root / brow["path"]
                if bpath.is_file() and m._GODOT_USING_RE.search(bpath.read_text(encoding="utf-8")):
                    errors.append(
                        {
                            "finding_type": "authority_scope",
                            "status": "contract_not_bcl_only",
                            "authority_type": "contract",
                            "authority_ref": cref,
                            "priority": "P1",
                            "return_stage": "4",
                            "reason": f"bound contract file must be BCL-only: {brow['path']}",
                        }
                    )
            contracts[cref] = {
                "ref": cref,
                "sha256": bound.get("sha256"),
                "bindings": bound.get("bindings", []),
                "planned": False,
            }
    return contracts
