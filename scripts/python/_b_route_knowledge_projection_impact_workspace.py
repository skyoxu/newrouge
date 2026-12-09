"""Knowledge projection impact workspace."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _materialize_main(_owner, root: Path, snapshot: Any, dest: Path) -> int:
    """Copy selected committed refs/heads/main blobs into a clean temp tree via git cat-file --batch."""
    paths = [p for p in sorted(snapshot.paths)
             if p.startswith(_owner.MATERIALIZE_PREFIXES) and (p.endswith(_owner.MATERIALIZE_SUFFIXES) or p in _owner.MATERIALIZE_PREFIXES)]
    paths = paths[:_owner.MAX_MATERIALIZED_FILES]
    if not paths:
        return 0
    request = "".join(f"{snapshot.commit}:{p}\n" for p in paths).encode("utf-8")
    proc = _owner.subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], input=request, capture_output=True,
                          timeout=300, check=True)
    data = proc.stdout
    offset = 0
    count = 0
    for path in paths:
        newline = data.index(b"\n", offset)
        header = data[offset:newline].decode("utf-8", "replace").split()
        offset = newline + 1
        if len(header) < 3 or header[1] != "blob":
            continue
        size = int(header[2])
        blob = data[offset:offset + size]
        offset += size + 1
        target = dest.joinpath(*path.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        count += 1
    return count


def _impact_roots(_owner, chain: dict[str, Any], built: dict[str, Any], filters: dict[str, Any]) -> list[str]:
    roots: list[str] = []
    if filters["flow_id"] is not None:
        roots.append(f"flow:{filters['flow_id']}")
    if filters["capability_id"] is not None:
        roots.append(f"capability:{filters['capability_id']}")
    if filters["task_id"] is not None:
        roots.append(f"task:{filters['task_id']}")
    if filters["scope_id"] is not None:
        for scope in chain["scopes"]:
            roots.extend(f"plan:{pid}" for pid in scope.get("plan_ids") or [] if pid)
    if any(filters.values()):
        return roots
    plan_ids = sorted({_owner._id(info["plan"].get("plan_id")) for info in chain["plans"].values()} - {None})
    roots.extend(f"plan:{pid}" for pid in plan_ids)
    for node in built["layers"]["flows"]:
        if node.get("source") == "b_route_plan" or (node.get("manifests") and not node.get("planned_only")):
            roots.append(f"flow:{node['id']}")
    for node in built["layers"]["tasks"]:
        if node.get("governed"):
            roots.append(f"task:{node['id']}")
    return list(dict.fromkeys(roots))[:_owner.MAX_IMPACT_ROOTS]


def _impact(
    _owner, ctx: _Context, identity: dict[str, Any], provenance: dict[str, Any], roots: list[str],
    enabled: bool,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "computed_by": "_b_route_impact_closure.compute_impact_closure",
        "authoritative_entrypoint": "py -3 scripts/python/dev_cli.py b-route-impact-closure",
        "targets": roots,
        "status": "skipped" if not enabled else "empty",
        "impacted": [],
        "impacted_count": 0,
        "impacted_lists": {},
        "conservative": False,
        "conservative_expansions": [],
        "impact_proof_id": None,
        "closure_root": None,
        "diagnostics": [],
        "impact_accounting_only": True,
        "runtime_verified": False,
    }
    if not enabled or not roots:
        return result
    import _b_route_impact_closure as closure
    temp: tempfile.TemporaryDirectory | None = None
    closure_root: Path = ctx.root
    try:
        if ctx.mode == "main" and isinstance(ctx.reader, _owner._GitReader) \
                and not (identity["head_matches_main"] and not provenance["dirty_workspace"]):
            temp = _owner.tempfile.TemporaryDirectory(prefix="br-projection-main-")
            closure_root = Path(temp.name) / "snapshot"
            closure_root.mkdir()
            _owner._materialize_main(ctx.root, ctx.reader.snapshot, closure_root)
            result["closure_root"] = "materialized:refs/heads/main@" + str(provenance.get("snapshot_commit"))
        else:
            result["closure_root"] = "repository_root"
        payload = closure.compute_impact_closure(closure_root, change_roots=roots)
    except (OSError, ValueError, _owner.subprocess.SubprocessError, _owner.codec.CodecError) as exc:
        result.update(status="blocked", diagnostics=[_owner._diag(_owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE,
                                                           _owner.codec.Stage.TARGET, "impact",
                                                           "governed impact closure input", str(exc)[:200])])
        return result
    finally:
        if temp is not None:
            temp.cleanup()
    lists = {name: sorted(f"{kind}:{item.get('entity_id')}" for item in _owner._as_list(payload.get(name))
                          if isinstance(item, dict))
             for kind, name in closure.REPORTED_LISTS}
    impacted = sorted({key for keys in lists.values() for key in keys}
                      | {f"{item.get('entity_kind')}:{item.get('entity_id')}"
                         for item in _owner._as_list(payload.get("shared_rules")) if isinstance(item, dict)})
    result.update(
        status="computed" if payload.get("ok") else "blocked",
        impacted=impacted[:2000],
        impacted_count=len(impacted),
        impacted_lists=lists,
        conservative=bool(payload.get("conservative_expanded")),
        conservative_expansions=list(_owner._as_list(payload.get("expansion_reasons")))[:200],
        unknown_items=len(_owner._as_list(payload.get("unknown_items"))),
        impact_proof_id=payload.get("impact_proof_id"),
        diagnostics=list(_owner._as_list(payload.get("diagnostics"))),
    )
    return result
