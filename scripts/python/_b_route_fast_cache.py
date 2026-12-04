"""Process-lifetime SHA-256 keyed caches for deterministic B-route gates.

Preserves 100% live-byte TOCTOU verification and diagnostic parity while avoiding
redundant JSON schema checks, triplet re-parsing, and repeated bundle traversals.
Schema resources are always read as live bytes; only parsed/compiled artifacts
keyed by exact raw SHA-256 digests are cached. Every module-global cache is
guarded by one re-entrant lock; slow disk I/O never runs while holding it.
"""
from __future__ import annotations

from contextvars import ContextVar
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable

import _b_route_codec as codec
import _b_route_records as records
import _b_route_schema_resources as schema_res

_CACHE_LOCK = threading.RLock()
_CHECKED_SCHEMA_DOC_CACHE: dict[str, tuple[dict[str, Any], str, Any]] = {}
_REGISTRY_BUNDLE_CACHE: dict[tuple[tuple[str, str], ...], tuple[Any, dict[str, Any], dict[str, str]]] = {}
_VALIDATOR_INSTANCE_CACHE: dict[tuple[Any, tuple[tuple[str, str], ...], bool], Any] = {}
_STRICT_VALIDATOR_CLS_CACHE: dict[Any, Any] = {}
_FORMAL_SCHEMA_DIGEST_CACHE: dict[tuple[tuple[str, str], ...], str] = {}

_PUB_BUNDLE_CACHE: dict[tuple[Any, ...], tuple[tuple[tuple[str, str], ...], tuple[str, ...] | None, tuple[str, ...], dict[str, Any]]] = {}
_LAST_PUBLISHED_BUNDLE: ContextVar[Any] = ContextVar("b_route_last_published_bundle", default=None)

_TRIPLET_JOIN_CACHE: dict[tuple[str, str, str], tuple[dict[str, Any], dict[int, dict[str, Any]], dict[str, dict[str, int]], Any]] = {}
_JSON_DOC_CACHE: dict[str, Any] = {}
_VALIDATE_RECORD_CACHE: dict[tuple[str, str | None, str], records.RecordValidation] = {}
_INSTALLED = False


def _ensure_schema_deps() -> None:
    """A warm cache must never hide a now-unavailable validation backend."""
    try:
        import jsonschema  # noqa: F401
        import referencing  # noqa: F401
    except ImportError:
        schema_res.fail(
            codec.ReasonCode.DEPENDENCY_UNAVAILABLE,
            "jsonschema==4.26.0 and referencing==0.37.0",
            "dependency unavailable",
        )


def _schema_deps_available() -> bool:
    try:
        _ensure_schema_deps()
    except codec.CodecError:
        return False
    return True


def _clear_schema_caches() -> None:
    with _CACHE_LOCK:
        _CHECKED_SCHEMA_DOC_CACHE.clear()
        _REGISTRY_BUNDLE_CACHE.clear()
        _VALIDATOR_INSTANCE_CACHE.clear()
        _FORMAL_SCHEMA_DIGEST_CACHE.clear()


def cached_json_document(raw: bytes, *, readonly: bool = False) -> Any:
    """Decode strict JSON keyed by raw SHA-256; return deepcopy unless readonly=True."""
    dg = codec.raw_digest(raw)
    with _CACHE_LOCK:
        found = dg in _JSON_DOC_CACHE
        cached = _JSON_DOC_CACHE.get(dg)
    if found:
        return cached if readonly else deepcopy(cached)
    parsed = codec.strict_json_loads(raw)
    with _CACHE_LOCK:
        if len(_JSON_DOC_CACHE) >= 256:
            _JSON_DOC_CACHE.clear()
        _JSON_DOC_CACHE[dg] = parsed
    return parsed if readonly else deepcopy(parsed)


def cached_triplet_join(
    master_raw: bytes,
    back_raw: bytes,
    gameplay_raw: bytes,
    *,
    readonly: bool = False,
) -> tuple[dict[str, Any], dict[int, dict[str, Any]], dict[str, dict[str, int]], records.TaskJoinContext]:
    """Parse and join the three Taskmaster containers keyed by exact raw SHA-256 digests.

    Read-only invariant: with readonly=True the caller receives the shared cached
    objects and MUST NOT mutate them. Only that exact shared TaskJoinContext
    carries the raw-digest cache identity (_fast_triplet_key plus
    _fast_readonly_sentinel); readonly=False returns independent deep copies
    without any cache identity, so later mutation can never alias a stale key.
    """
    key = (
        codec.raw_digest(master_raw),
        codec.raw_digest(back_raw),
        codec.raw_digest(gameplay_raw),
    )
    with _CACHE_LOCK:
        entry = _TRIPLET_JOIN_CACHE.get(key)
    if entry is None:
        docs = {
            "master": codec.strict_json_loads(master_raw),
            "back": codec.strict_json_loads(back_raw),
            "gameplay": codec.strict_json_loads(gameplay_raw),
        }
        join_ctx = records.TaskJoinContext(**docs)
        master_tasks, views = join_ctx.indexes()
        object.__setattr__(join_ctx, "_fast_triplet_key", key)
        object.__setattr__(join_ctx, "_fast_readonly_sentinel", True)
        object.__setattr__(join_ctx, "_fast_indexes", (master_tasks, views))
        new_entry = (docs, master_tasks, views, join_ctx)
        with _CACHE_LOCK:
            entry = _TRIPLET_JOIN_CACHE.get(key)
            if entry is None:
                if len(_TRIPLET_JOIN_CACHE) >= 32:
                    _TRIPLET_JOIN_CACHE.clear()
                _TRIPLET_JOIN_CACHE[key] = new_entry
                entry = new_entry

    docs, master_tasks, views, join_ctx = entry
    if readonly:
        return docs, master_tasks, views, join_ctx
    copied_docs = deepcopy(docs)
    copied_join = records.TaskJoinContext(**copied_docs)
    return copied_docs, deepcopy(master_tasks), deepcopy(views), copied_join


def _install_schema_cache() -> None:
    if getattr(schema_res, "_fast_schema_cache_installed", False):
        return

    def fast_resources(directory: Path | str | None = None, *, auxiliary: bool = False) -> tuple[tuple[str, bytes], ...]:
        # Always live bytes: schema files are tiny, so no stat()-keyed byte cache
        # (same-tick same-size tamper or symlink swap can never be hidden).
        dir_path = Path(directory or schema_res.DIRECTORY)
        names = schema_res.FORMAL + schema_res.AUXILIARY if auxiliary else schema_res.FORMAL
        try:
            contents = tuple((name, (dir_path / (name + ".schema.json")).read_bytes()) for name in names)
            if not auxiliary:
                try:
                    graph = (dir_path / "flow-graph.schema.json").read_bytes()
                except FileNotFoundError:
                    pass
                else:
                    contents += (("flow-graph", graph),)
            return contents
        except OSError as error:
            schema_res.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "local offline schema resources", str(error))

    def fast_validator_impl(schema_id: Any, contents: Any, auxiliary: bool) -> Any:
        try:
            from jsonschema import Draft202012Validator, validators
            from referencing import Registry, Resource
            from referencing.jsonschema import DRAFT202012
        except ImportError:
            schema_res.fail(
                codec.ReasonCode.DEPENDENCY_UNAVAILABLE,
                "jsonschema==4.26.0 and referencing==0.37.0",
                "dependency unavailable",
            )

        def reject(uri: str) -> Any:
            schema_res.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "registered local resource", uri)

        try:
            contents_key = tuple((name, codec.raw_digest(raw)) for name, raw in contents)
            aux_flag = bool(auxiliary)
            vkey = (schema_id, contents_key, aux_flag)
            with _CACHE_LOCK:
                cached_val = _VALIDATOR_INSTANCE_CACHE.get(vkey)
                bundle = _REGISTRY_BUNDLE_CACHE.get(contents_key)
            if cached_val is not None:
                return cached_val

            if bundle is None:
                registry = Registry(retrieve=reject)
                schemas: dict[str, Any] = {}
                identifiers: dict[str, str] = {}
                for (name, raw), (_n, raw_dg) in zip(contents, contents_key):
                    with _CACHE_LOCK:
                        doc_entry = _CHECKED_SCHEMA_DOC_CACHE.get(raw_dg)
                    if doc_entry is None:
                        document = codec.strict_json_loads(raw)
                        Draft202012Validator.check_schema(document)
                        doc_id = document["$id"]
                        res_obj = Resource.from_contents(document, default_specification=DRAFT202012)
                        with _CACHE_LOCK:
                            if len(_CHECKED_SCHEMA_DOC_CACHE) >= 128:
                                _CHECKED_SCHEMA_DOC_CACHE.clear()
                            _CHECKED_SCHEMA_DOC_CACHE[raw_dg] = (document, doc_id, res_obj)
                    else:
                        document, doc_id, res_obj = doc_entry
                    if doc_id in schemas:
                        raise ValueError("duplicate resource")
                    schemas[doc_id] = document
                    identifiers[name] = doc_id
                    registry = registry.with_resource(doc_id, res_obj)
                bundle = (registry, schemas, identifiers)
                with _CACHE_LOCK:
                    if len(_REGISTRY_BUNDLE_CACHE) >= 64:
                        _REGISTRY_BUNDLE_CACHE.clear()
                    _REGISTRY_BUNDLE_CACHE[contents_key] = bundle

            registry, schemas, identifiers = bundle
            permitted = {
                key
                for name, key in identifiers.items()
                if name != "common" and (aux_flag or name in schema_res.FORMAL)
            }
            if schema_id not in permitted:
                schema_res.fail(codec.ReasonCode.UNKNOWN_SCHEMA, "registered schema", schema_id)
            with _CACHE_LOCK:
                strict_cls = _STRICT_VALIDATOR_CLS_CACHE.get(Draft202012Validator)
                if strict_cls is None:
                    strict_cls = validators.extend(
                        Draft202012Validator,
                        type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
                            "integer", lambda _checker, value: type(value) is int
                        ),
                    )
                    _STRICT_VALIDATOR_CLS_CACHE[Draft202012Validator] = strict_cls
            inst = strict_cls(schemas[schema_id], registry=registry)
            with _CACHE_LOCK:
                if len(_VALIDATOR_INSTANCE_CACHE) >= 256:
                    _VALIDATOR_INSTANCE_CACHE.clear()
                _VALIDATOR_INSTANCE_CACHE[vkey] = inst
            return inst
        except codec.CodecError:
            raise
        except Exception as error:
            schema_res.fail(codec.ReasonCode.SCHEMA_RESOURCE_ERROR, "valid offline resources", type(error).__name__)

    fast_validator_impl.cache_clear = _clear_schema_caches  # type: ignore[attr-defined]
    schema_res.resources = fast_resources
    schema_res._validator = fast_validator_impl
    schema_res._fast_schema_cache_installed = True


def _task_join_cache_key(task_join: Any) -> str | None:
    if task_join is None:
        return ""
    if type(task_join) is not records.TaskJoinContext:
        return None
    fast_key = getattr(task_join, "_fast_triplet_key", None)
    if fast_key is not None and getattr(task_join, "_fast_readonly_sentinel", False):
        # Trust the raw-digest identity only for the exact shared read-only object.
        with _CACHE_LOCK:
            entry = _TRIPLET_JOIN_CACHE.get(fast_key)
        if entry is not None and entry[3] is task_join:
            return "raw:" + ":".join(fast_key)
    if (
        type(task_join.master) is dict
        and type(task_join.back) is list
        and type(task_join.gameplay) is list
    ):
        try:
            encoded = json.dumps(
                [task_join.master, task_join.back, task_join.gameplay],
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            return "json:" + hashlib.sha256(encoded).hexdigest()
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
            return None
    return None


def _formal_schemas_digest() -> str:
    res = schema_res.resources()
    ckey = tuple((name, codec.raw_digest(data)) for name, data in res if name in schema_res.FORMAL)
    with _CACHE_LOCK:
        cached = _FORMAL_SCHEMA_DIGEST_CACHE.get(ckey)
    if cached is not None:
        return cached
    dg = codec.canonical_digest(dict(ckey))
    with _CACHE_LOCK:
        if len(_FORMAL_SCHEMA_DIGEST_CACHE) >= 32:
            _FORMAL_SCHEMA_DIGEST_CACHE.clear()
        _FORMAL_SCHEMA_DIGEST_CACHE[ckey] = dg
    return dg


def _install_published_bundle_cache(pass_cache_scope_fn: Callable[..., Any]) -> None:
    if getattr(records, "_fast_published_bundle_installed", False):
        return

    orig_indexes = records.TaskJoinContext.indexes

    def fast_indexes(self: records.TaskJoinContext) -> tuple[dict, dict]:
        cached_idx = getattr(self, "_fast_indexes", None)
        if cached_idx is not None:
            return cached_idx
        return orig_indexes(self)

    records.TaskJoinContext.indexes = fast_indexes  # type: ignore[method-assign]

    orig_contracts = records._Bytes.contracts

    def tracked_contracts(self: records._Bytes) -> dict[str, bytes]:
        res = orig_contracts(self)
        self.__dict__["_contracts_listed"] = tuple(sorted(res.keys()))
        return res

    records._Bytes.contracts = tracked_contracts  # type: ignore[method-assign]

    orig_pub_init = records._PublishedBundle.__init__

    def tracked_pub_init(self: Any, *args: Any, **kwargs: Any) -> None:
        orig_pub_init(self, *args, **kwargs)
        _LAST_PUBLISHED_BUNDLE.set(self)

    records._PublishedBundle.__init__ = tracked_pub_init  # type: ignore[method-assign]

    orig_load_op_payload = records._PublishedBundle._load_verified_op_target_payload

    def tracked_load_op_payload(self: Any, op_id: str, target_rel_path: str, expected_proj_digest: str) -> Any:
        # Record every candidate absent at lookup time (same criterion and order
        # as the original owner) BEFORE the lookup, so a later appearance of a
        # higher-priority candidate invalidates a cached bundle even when the
        # lookup succeeded through the fallback path.
        if type(op_id) is str:
            try:
                import _planning_apply_journal as journal
                cands: tuple[str, ...] = (
                    journal._operation_ref(op_id),
                    records.BASE + f"operations/{op_id}.json",
                )
            except Exception:
                cands = ()
            absent = self.__dict__.setdefault("_absent_op_candidates", set())
            for cand in cands:
                try:
                    if self.bytes.lookup(cand) in self.bytes.candidates:
                        continue
                    contained = self.bytes._contained(cand)
                    if contained is None or not contained.is_file():
                        absent.add(cand)
                except Exception:
                    absent.add(cand)
        return orig_load_op_payload(self, op_id, target_rel_path, expected_proj_digest)

    records._PublishedBundle._load_verified_op_target_payload = tracked_load_op_payload  # type: ignore[method-assign]

    default_schema_dir = records.SCHEMA_DIRECTORY
    orig_records_schema_validator = records._schema_validator
    orig_validate_record = records.validate_record
    orig_published_bundle = records.published_bundle

    def fast_validate_record(data: bytes | str | dict, *, path: str | None = None) -> records.RecordValidation:
        if (
            type(data) is bytes
            and (path is None or type(path) is str)
            and records.SCHEMA_DIRECTORY == default_schema_dir
            and records._schema_validator is orig_records_schema_validator
        ):
            try:
                vr_key = (codec.raw_digest(data), path, _formal_schemas_digest())
            except Exception:
                vr_key = None
            if vr_key is not None and _schema_deps_available():
                with _CACHE_LOCK:
                    hit_vr = _VALIDATE_RECORD_CACHE.get(vr_key)
                if hit_vr is not None:
                    return hit_vr
            res_vr = orig_validate_record(data, path=path)
            if vr_key is not None and res_vr.ok:
                with _CACHE_LOCK:
                    if len(_VALIDATE_RECORD_CACHE) >= 512:
                        _VALIDATE_RECORD_CACHE.clear()
                    _VALIDATE_RECORD_CACHE[vr_key] = res_vr
            return res_vr
        return orig_validate_record(data, path=path)

    records.validate_record = fast_validate_record

    def fast_published_bundle(
        root: Any,
        *,
        catalog_raw: Any = None,
        scope_ids: Any = None,
        task_join: Any = None,
        _protection: bool = False,
        extra_candidates: Any = None,
    ) -> dict[str, Any]:
        if (
            root is None
            or records.SCHEMA_DIRECTORY != default_schema_dir
            or records._schema_validator is not orig_records_schema_validator
            or (catalog_raw is not None and type(catalog_raw) is not bytes)
            or (
                extra_candidates is not None
                and not (
                    type(extra_candidates) is dict
                    and all(type(k) is str and type(v) is bytes for k, v in extra_candidates.items())
                )
            )
        ):
            return orig_published_bundle(
                root,
                catalog_raw=catalog_raw,
                scope_ids=scope_ids,
                task_join=task_join,
                _protection=_protection,
                extra_candidates=extra_candidates,
            )

        scope_key: tuple[str, ...] | None = None
        if scope_ids is not None:
            try:
                scope_list = list(scope_ids)
                if not all(type(s) is str for s in scope_list):
                    raise TypeError("non-str scope_id")
                scope_key = tuple(sorted(set(scope_list)))
            except Exception:
                return orig_published_bundle(
                    root,
                    catalog_raw=catalog_raw,
                    scope_ids=scope_ids,
                    task_join=task_join,
                    _protection=_protection,
                    extra_candidates=extra_candidates,
                )

        tj_key = _task_join_cache_key(task_join)
        if tj_key is None:
            return orig_published_bundle(
                root,
                catalog_raw=catalog_raw,
                scope_ids=scope_ids,
                task_join=task_join,
                _protection=_protection,
                extra_candidates=extra_candidates,
            )

        root_path = Path(root)
        cache_key: tuple[Any, ...] | None = None
        try:
            with pass_cache_scope_fn():
                resolved_root = str(root_path.resolve(strict=True))
                live_cat = (
                    catalog_raw
                    if catalog_raw is not None
                    else codec.read_reference_bytes(root_path, records.CATALOG_PATH)
                )
                cat_dg = codec.raw_digest(live_cat)
                extra_dg = (
                    codec.canonical_digest({k: codec.raw_digest(v) for k, v in extra_candidates.items()})
                    if extra_candidates
                    else ""
                )
                schema_dg = _formal_schemas_digest()
                cache_key = (resolved_root, cat_dg, scope_key, bool(_protection), extra_dg, tj_key, schema_dg)
        except Exception:
            cache_key = None

        if cache_key is not None and not _schema_deps_available():
            # Never serve a warm hit when the validation backend is unavailable;
            # the uncached owner reports the exact dependency diagnostic.
            cache_key = None

        hit_entry = None
        if cache_key is not None:
            with _CACHE_LOCK:
                hit_entry = _PUB_BUNDLE_CACHE.get(cache_key)
        if hit_entry is not None:
            obs_digests, contracts_list, absent_op_cands, cached_res = hit_entry
            hit_ok = False
            try:
                with pass_cache_scope_fn(fresh=True):
                    candidates: dict[str, bytes] = {} if catalog_raw is None else {records.CATALOG_PATH: catalog_raw}
                    if extra_candidates:
                        for path_k, raw_v in extra_candidates.items():
                            if path_k not in candidates:
                                candidates[path_k] = raw_v
                    probe = records._Bytes(candidates, root_path)
                    hit_ok = (
                        all(
                            codec.raw_digest(probe.read(obs_path)) == expected_dg
                            for obs_path, expected_dg in obs_digests
                        )
                        and not probe.aliases
                    )
                    if hit_ok and contracts_list is not None:
                        hit_ok = tuple(sorted(probe.contracts().keys())) == contracts_list and not probe.aliases
                    if hit_ok and absent_op_cands:
                        for cand in absent_op_cands:
                            if probe.lookup(cand) in probe.candidates:
                                hit_ok = False
                                break
                            contained = probe._contained(cand)
                            # Any entry (file, directory, symlink, junction) that
                            # appears at a previously absent candidate invalidates.
                            if contained is None or os.path.lexists(contained):
                                hit_ok = False
                                break
            except Exception:
                hit_ok = False
            if hit_ok:
                return deepcopy(cached_res)
            with _CACHE_LOCK:
                if _PUB_BUNDLE_CACHE.get(cache_key) is hit_entry:
                    _PUB_BUNDLE_CACHE.pop(cache_key, None)

        tok = _LAST_PUBLISHED_BUNDLE.set(None)
        try:
            with pass_cache_scope_fn():
                res = orig_published_bundle(
                    root,
                    catalog_raw=catalog_raw,
                    scope_ids=scope_ids,
                    task_join=task_join,
                    _protection=_protection,
                    extra_candidates=extra_candidates,
                )
            bundle = _LAST_PUBLISHED_BUNDLE.get()
        finally:
            _LAST_PUBLISHED_BUNDLE.reset(tok)

        if cache_key is not None and bundle is not None and not bundle.bytes.aliases:
            obs_tuple = tuple(
                (obs_path, codec.raw_digest(obs_raw))
                for obs_path, obs_raw in sorted(bundle.bytes.observed.items())
            )
            contracts_tuple = bundle.bytes.__dict__.get("_contracts_listed")
            absent_tuple = tuple(sorted(bundle.__dict__.get("_absent_op_candidates", ())))
            new_entry = (obs_tuple, contracts_tuple, absent_tuple, deepcopy(res))
            with _CACHE_LOCK:
                if len(_PUB_BUNDLE_CACHE) >= 64:
                    _PUB_BUNDLE_CACHE.clear()
                _PUB_BUNDLE_CACHE[cache_key] = new_entry
        return res

    records.published_bundle = fast_published_bundle
    records._fast_published_bundle_installed = True


def install(pass_cache_scope_fn: Callable[..., Any]) -> None:
    global _INSTALLED
    with _CACHE_LOCK:
        if _INSTALLED:
            return
        _install_schema_cache()
        _install_published_bundle_cache(pass_cache_scope_fn)
        _INSTALLED = True
