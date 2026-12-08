"""Verify repair projections and rehydrate compact repair drafts."""

from __future__ import annotations


def _is_def_item_in_repair_domain(m, allowed_paths: set, family: str, idx: int) -> bool:
    return any(
        len(p) >= 2 and p[:2] == ("definitions", family) and (len(p) == 2 or p[2] == idx)
        for p in allowed_paths
    )


def _slim_repair_prior_projection(m,
    prior: dict, frozen: dict, issue: dict, *, subfield_slim: bool = False
) -> dict:
    """Compact prior candidate projection preserving full repair_domain items and digest stubs elsewhere."""
    import _b_route_planning_runtime as runtime

    base_proj = m._compact_candidate_projection(prior)
    allowed_paths = runtime.repair_domain(prior, frozen, issue)
    content = m.deepcopy(base_proj["content"])
    defs = content.get("definitions")
    keep_base_keys = {
        "id",
        "proposed_owner_key",
        "requirement_ids",
        "capability_ids",
        "source_block_ids",
    }
    if isinstance(defs, dict):
        for family in ("flows", "commands", "states"):
            items = defs.get(family)
            if not isinstance(items, list):
                continue
            slim_items = []
            for idx, row in enumerate(items):
                if m._is_def_item_in_repair_domain(allowed_paths, family, idx):
                    if (
                        subfield_slim
                        and isinstance(row, dict)
                        and ("definitions", family) not in allowed_paths
                        and ("definitions", family, idx) not in allowed_paths
                    ):
                        allowed_subfields = {
                            p[3]
                            for p in allowed_paths
                            if len(p) >= 4 and p[:3] == ("definitions", family, idx)
                        }
                        slim_row = {}
                        for k, v in row.items():
                            if k in keep_base_keys or k in allowed_subfields:
                                slim_row[k] = v
                            elif isinstance(v, (dict, list)):
                                slim_row[k] = {"_subfield_stub_sha256": m.canonical_sha(v)}
                            else:
                                slim_row[k] = v
                        slim_items.append(slim_row)
                    else:
                        slim_items.append(row)
                else:
                    stub = {"id": row.get("id"), f"{family[:-1]}_sha256": m.canonical_sha(row)}
                    if "requirement_ids" in row:
                        stub["requirement_ids"] = list(row["requirement_ids"])
                    if "proposed_owner_key" in row:
                        stub["proposed_owner_key"] = row["proposed_owner_key"]
                    slim_items.append(stub)
            defs[family] = slim_items
    out = {**base_proj, "content": content, "slim_repair_projection": True}
    if subfield_slim:
        out["slim_repair_subfield"] = True
    return out


def _rehydrate_slim_repair_content(m,
    content: dict, prior_content: dict, *, allow_subfield: bool = False
) -> dict:
    """Deterministically rehydrate slim-repair digest stubs (and subfield stubs when allowed)."""
    out = m.deepcopy(content)
    if not isinstance(out, dict) or not isinstance(prior_content, dict):
        return out
    defs = out.get("definitions")
    prior_defs = prior_content.get("definitions")
    if not isinstance(defs, dict) or not isinstance(prior_defs, dict):
        return out
    for family in ("flows", "commands", "states"):
        items = defs.get(family)
        orig_items = prior_defs.get(family)
        if not isinstance(items, list) or not isinstance(orig_items, list) or len(items) != len(orig_items):
            continue
        sha_key = f"{family[:-1]}_sha256"
        allowed_stub_keys = {"id", sha_key, "requirement_ids", "proposed_owner_key"}
        for idx, (row, orig_row) in enumerate(zip(items, orig_items)):
            if not isinstance(row, dict) or not isinstance(orig_row, dict):
                continue
            if (
                sha_key in row
                and sha_key not in orig_row
                and set(row.keys()) <= allowed_stub_keys
                and row.get("id") == orig_row.get("id")
                and row.get(sha_key) == m.canonical_sha(orig_row)
                and (
                    "requirement_ids" not in row
                    or (
                        "requirement_ids" in orig_row
                        and row["requirement_ids"] == orig_row["requirement_ids"]
                    )
                )
                and (
                    "proposed_owner_key" not in row
                    or (
                        "proposed_owner_key" in orig_row
                        and row["proposed_owner_key"] == orig_row["proposed_owner_key"]
                    )
                )
            ):
                items[idx] = m.deepcopy(orig_row)
            elif allow_subfield:
                for k, v in list(row.items()):
                    if (
                        k in orig_row
                        and isinstance(v, dict)
                        and set(v.keys()) == {"_subfield_stub_sha256"}
                        and v["_subfield_stub_sha256"] == m.canonical_sha(orig_row[k])
                    ):
                        row[k] = m.deepcopy(orig_row[k])
    return out


def _contains_subfield_stub(m, value: object) -> bool:
    """Return True when any nested dict carries a slim-repair subfield stub key."""
    stack = [value]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if "_subfield_stub_sha256" in cur:
                return True
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return False


def _contains_repair_stub(m, content: object) -> bool:
    """Return True when definitions still hold slim-repair item digests or subfield stubs."""
    if not isinstance(content, dict):
        return False
    defs = content.get("definitions")
    if not isinstance(defs, dict):
        return False
    for family in ("flows", "commands", "states"):
        items = defs.get(family)
        if not isinstance(items, list):
            continue
        sha_key = f"{family[:-1]}_sha256"
        for row in items:
            if isinstance(row, dict) and sha_key in row:
                return True
    stack: list = [defs]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if "_subfield_stub_sha256" in cur or any(k in cur for k in m._REPAIR_ITEM_STUB_KEYS):
                return True
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return False


def _expected_repair_draft(m, raw_decoded: dict, prior_content: dict, root_request: dict) -> dict:
    """Deterministically derive the retained repair draft from the sealed raw decoded carrier.

    The sealed raw output keeps slim-repair stubs; the retained draft carries fully rehydrated
    content so that draft_chain[-1].content equals the proposal content. Non-slim repairs must
    never echo stubs, subfield stubs are only resolved when explicitly requested, and any stub
    left unresolved after rehydration is rejected. The raw_decoded dict is never mutated.
    """
    import _b_route_planning_runtime as runtime

    slim_fb = bool(root_request.get("slim_repair_fallback"))
    slim_sub = bool(root_request.get("slim_repair_subfield"))
    compact_pin = bool(root_request.get("compact_contract_pin"))
    if (slim_sub and not (slim_fb and compact_pin)) or (compact_pin and not slim_fb):
        raise ValueError("b_route_segmented_repair_step_invalid")
    raw_content = raw_decoded["content"]
    if not slim_fb:
        if m._contains_repair_stub(raw_content) or not runtime.same_json(
            m._rehydrate_slim_repair_content(raw_content, prior_content, allow_subfield=True),
            raw_content,
        ):
            raise ValueError("b_route_segmented_unsolicited_repair_stub")
        return raw_decoded
    if not slim_sub and m._contains_subfield_stub(raw_content):
        raise ValueError("b_route_segmented_unsolicited_repair_stub")
    rehydrated = m._rehydrate_slim_repair_content(raw_content, prior_content, allow_subfield=slim_sub)
    if m._contains_repair_stub(rehydrated):
        raise ValueError("b_route_segmented_unresolved_repair_stub")
    return {**raw_decoded, "content": rehydrated}


def _validated_review_projection_level(m, root_req: dict) -> tuple[bool, int]:
    """Validate the review scoped-projection flag and canonical projection_level."""
    scoped_val = root_req.get("scoped_proposal_projection", False)
    if type(scoped_val) is not bool:
        raise ValueError("b_route_segmented_review_materials_mismatch")
    if "projection_level" in root_req:
        lvl = root_req["projection_level"]
        if not scoped_val or type(lvl) is not int or lvl not in (2, 3):
            raise ValueError("b_route_segmented_review_materials_mismatch")
        return True, lvl
    return scoped_val, 1 if scoped_val else 0


def _validate_generation_request_flags(m, req: dict, materials: dict) -> None:
    """Enforce the strict slim-repair request flag lattice on sealed generation materials."""
    flags = ("slim_repair_fallback", "compact_contract_pin", "slim_repair_subfield")
    for key in flags:
        if key in req and (type(req[key]) is not bool or req[key] is not True):
            raise ValueError("b_route_segmented_generation_contract_changed")
    is_repair = (
        materials.get("repair_issue") is not None
        and req.get("synthesis_role") == "bounded_repair"
    )
    if "slim_repair_fallback" in req and not is_repair:
        raise ValueError("b_route_segmented_generation_contract_changed")
    if "compact_contract_pin" in req and not (is_repair and req.get("slim_repair_fallback") is True):
        raise ValueError("b_route_segmented_generation_contract_changed")
    if "slim_repair_subfield" in req and req.get("compact_contract_pin") is not True:
        raise ValueError("b_route_segmented_generation_contract_changed")
