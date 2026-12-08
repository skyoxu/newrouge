"""Verification scope scope record loading."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _err(_owner, code: codec.ReasonCode, expected: Any, actual: Any, entity: str | None, stage: codec.Stage) -> codec.CodecError:
    return _owner.codec.CodecError(_owner.codec.Diagnostic(code, stage, entity, expected, actual, None))


def _elapsed(_owner, started: float) -> float:
    return round(max(0.0, _owner.time.monotonic() - started), 6)


def _now(_owner) -> str:
    return _owner.datetime.datetime.now(_owner.datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _impl(_owner, test: Any) -> bool:
    return type(test) is dict and test.get("state", test.get("status")) == "implemented"


def _planned_flow(_owner, flow: dict) -> bool:
    return any(flow.get(k) in ("planned", "future", "out_of_scope_future")
               for k in ("state", "status", "availability"))


def _int_or_none(_owner, value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _strings(_owner, values: Iterable[Any]) -> list[str]:
    return sorted({v for v in values if type(v) is str and v.strip()})


def _disguised_reason(_owner, reason: str) -> bool:
    """Return True when a delta reason is trivial or disguises a failing/missing/unlaunchable test as a scope change."""
    if len(_owner.re.sub(r"\s", "", reason)) < _owner.MIN_DELTA_REASON_CHARS:
        return True
    tokens = _owner.re.findall(r"[a-z0-9]+", reason.lower())
    if _owner.FORBIDDEN_REASON_TOKENS & set(tokens):
        return True
    compact = "".join(tokens)
    if any(stem in compact for stem in _owner.FORBIDDEN_REASON_STEMS):
        return True
    joined = "_" + "_".join(tokens) + "_"
    return any(f"_{phrase}_" in joined or joined.startswith(f"_{phrase}") for phrase in _owner.FORBIDDEN_REASON_PHRASES) \
        or "n/a" in reason.lower()


def _manual_checks(_owner, value: Any) -> list[str]:
    if type(value) is str and value.strip():
        return [value.strip()]
    if type(value) is list:
        return _owner._strings(value)
    if type(value) is dict and value.get("applicability", "applicable") == "applicable":
        checks = _owner._strings(value.get("checks") or value.get("responsibilities") or [])
        if not checks and type(value.get("responsibility")) is str and value["responsibility"].strip():
            checks = [value["responsibility"].strip()]
        return checks
    return []


def _ref_ok(_owner, ref: Any, schema: str) -> bool:
    if type(ref) is not dict or set(ref) != _owner.REF_KEYS or ref.get("schema_version") != schema:
        return False
    if type(ref["revision"]) is not int or ref["revision"] < 1:
        return False
    if type(ref["digest"]) is not str or not _owner.closure.DIGEST_RE.fullmatch(ref["digest"]):
        return False
    if any(type(ref[k]) is not str or not ref[k].strip() for k in ("path", "entity_id")):
        return False
    mode, version = ref["verification_mode"], ref["codec_version"]
    return (mode == "raw" and version is None) or (mode == "canonical" and version == _owner.codec.CODEC_VERSION)


def _load_records(_owner, ctx: _Ctx) -> None:
    loaded = ctx.read_json(_owner.CATALOG_PATH)
    if loaded is None:
        ctx.gap(f"catalog:{_owner.CATALOG_PATH}", "catalog_missing")
        return
    if loaded is False or type(loaded[0]) is not dict or loaded[0].get("schema_version") != _owner.closure.CATALOG_SCHEMA:
        ctx.gap(f"catalog:{_owner.CATALOG_PATH}", "catalog_unreadable")
        return
    plan_refs: dict[str, dict] = {}
    binding_refs: dict[tuple[str, str, int], dict] = {}
    for head in loaded[0].get("scope_heads") or []:
        if type(head) is not dict:
            ctx.gap(f"catalog:{_owner.CATALOG_PATH}", "malformed_catalog_scope_head")
            continue
        for ref in head.get("plan_refs") or []:
            if not _owner._ref_ok(ref, _owner.PLAN_SCHEMA):
                ctx.gap(f"catalog:{_owner.CATALOG_PATH}", "malformed_catalog_plan_ref")
                continue
            current = plan_refs.get(ref["entity_id"])
            if current is None or ref["revision"] > current["revision"]:
                plan_refs[ref["entity_id"]] = ref
        for ref in head.get("binding_refs") or []:
            if not _owner._ref_ok(ref, _owner.BINDING_SCHEMA):
                ctx.gap(f"catalog:{_owner.CATALOG_PATH}", "malformed_catalog_binding_ref")
                continue
            binding_refs[(ref["entity_id"], ref["path"], ref["revision"])] = ref
    for pid in sorted(plan_refs):
        rel = _owner.closure._try_path(plan_refs[pid]["path"])
        loaded_plan = ctx.read_json(rel) if rel else False
        if not loaded_plan or type(loaded_plan[0]) is not dict:
            ctx.gap(f"plan:{pid}", "plan_unreadable")
            continue
        doc, raw = loaded_plan
        if doc.get("schema_version") != _owner.PLAN_SCHEMA or doc.get("plan_id") != pid:
            ctx.gap(f"plan:{pid}", "plan_identity_mismatch")
            continue
        ctx.plans[pid] = {"plan_id": pid, "revision": _owner._int_or_none(doc.get("revision")), "path": rel,
                          "raw_digest": _owner.codec.raw_digest(raw), "doc": doc}
    for key in sorted(binding_refs):
        pid = key[0]
        rel = _owner.closure._try_path(binding_refs[key]["path"])
        loaded_binding = ctx.read_json(rel) if rel else False
        if not loaded_binding or type(loaded_binding[0]) is not dict:
            ctx.gap(f"binding:{pid}:{key[1]}", "binding_unreadable")
            continue
        doc, raw = loaded_binding
        if doc.get("schema_version") != _owner.BINDING_SCHEMA or doc.get("plan_id") != pid:
            ctx.gap(f"binding:{pid}:{key[1]}", "binding_identity_mismatch")
            continue
        rec = {"plan_id": pid, "stage": doc.get("stage") if type(doc.get("stage")) is str else "unknown",
               "binding_revision": _owner._int_or_none(doc.get("binding_revision")), "path": rel,
               "raw_digest": _owner.codec.raw_digest(raw), "doc": doc}
        ctx.binding_docs.append(rec)
        if rec["stage"] == "5":
            current = ctx.bindings.get(pid)
            if current is None or (rec["binding_revision"] or 0) >= (current["binding_revision"] or 0):
                ctx.bindings[pid] = rec
    ctx.plan_refs = [plan_refs[p] for p in sorted(plan_refs)]
    ctx.binding_refs = [binding_refs[k] for k in sorted(binding_refs)]


def _load_manifests(_owner, ctx: _Ctx, active: list[str], cumulative: list[str]) -> None:
    files, _dirs, safe = _owner.closure._safe_listdir(ctx.root, _owner.MANIFEST_DIR)
    if not safe:
        ctx.gap(f"manifest_dir:{_owner.MANIFEST_DIR}", "manifest_dir_unsafe")
    baseline = {f"{_owner.MANIFEST_DIR}/{name}" for name in files if name.endswith(".json")} | set(cumulative)
    bound: set[str] = set()
    for pid in sorted(ctx.bindings):
        for ref in ctx.bindings[pid]["doc"].get("manifest_refs") or []:
            paths, valid = _owner.closure._owned_paths(ref)
            if not valid:
                ctx.gap(f"plan:{pid}", "unresolved_manifest_ref")
            bound.update(paths)
    active_set = set(active) | bound
    for rel in sorted(baseline | active_set):
        loaded = ctx.read_json(rel)
        if not loaded or type(loaded[0]) is not dict or loaded[0].get("schema_version") != _owner.closure.MVG_SCHEMA:
            ctx.gap(f"manifest:{rel}", "manifest_unreadable")
            continue
        doc, raw = loaded
        mvg_id = doc.get("mvg_id") if type(doc.get("mvg_id")) is str and doc["mvg_id"].strip() else Path(rel).stem
        roles = (["active"] if rel in active_set else []) + (["baseline"] if rel in baseline else [])
        ctx.manifests[rel] = {"path": rel, "mvg_id": mvg_id, "sha256": _owner.mvg_manifest.manifest_sha256(raw),
                              "roles": roles, "doc": doc}
    ctx.baseline_paths = sorted(baseline)
    ctx.active_paths = sorted(active_set)
