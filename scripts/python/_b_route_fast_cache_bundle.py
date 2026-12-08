"""Published-bundle and record-validation caches for deterministic B-route gates.

Split from _b_route_fast_cache: every warm hit re-verifies live observed bytes,
the listed contract set, and previously absent operation candidates before a
deep copy of the cached result is returned. Shared caches and the re-entrant
lock live in _b_route_fast_cache so existing callers keep one cache identity.
"""
from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
from typing import Any, Callable

import _b_route_codec as codec
import _b_route_fast_cache as fast_cache
import _b_route_records as records


def _install_tracked_payload_loader() -> None:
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


def _install_trackers() -> None:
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
        fast_cache._LAST_PUBLISHED_BUNDLE.set(self)

    records._PublishedBundle.__init__ = tracked_pub_init  # type: ignore[method-assign]
    _install_tracked_payload_loader()


def _make_fast_validate_record(
    orig_validate_record: Callable[..., records.RecordValidation],
    default_schema_dir: Any,
    orig_schema_validator: Any,
) -> Callable[..., records.RecordValidation]:
    def fast_validate_record(data: bytes | str | dict, *, path: str | None = None) -> records.RecordValidation:
        if not (
            type(data) is bytes
            and (path is None or type(path) is str)
            and records.SCHEMA_DIRECTORY == default_schema_dir
            and records._schema_validator is orig_schema_validator
        ):
            return orig_validate_record(data, path=path)
        try:
            vr_key = (codec.raw_digest(data), path, fast_cache._formal_schemas_digest())
        except Exception:
            vr_key = None
        if vr_key is not None and fast_cache._schema_deps_available():
            with fast_cache._CACHE_LOCK:
                hit_vr = fast_cache._VALIDATE_RECORD_CACHE.get(vr_key)
            if hit_vr is not None:
                return hit_vr
        res_vr = orig_validate_record(data, path=path)
        if vr_key is not None and res_vr.ok:
            with fast_cache._CACHE_LOCK:
                if len(fast_cache._VALIDATE_RECORD_CACHE) >= 512:
                    fast_cache._VALIDATE_RECORD_CACHE.clear()
                fast_cache._VALIDATE_RECORD_CACHE[vr_key] = res_vr
        return res_vr

    return fast_validate_record


def _build_bundle_cache_key(
    pass_cache_scope_fn: Callable[..., Any],
    root_path: Path,
    catalog_raw: bytes | None,
    extra_candidates: dict[str, bytes] | None,
    scope_key: tuple[str, ...] | None,
    protection: bool,
    tj_key: str,
) -> tuple[Any, ...] | None:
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
            schema_dg = fast_cache._formal_schemas_digest()
            cache_key = (resolved_root, cat_dg, scope_key, bool(protection), extra_dg, tj_key, schema_dg)
    except Exception:
        return None
    if not fast_cache._schema_deps_available():
        # Never serve a warm hit when the validation backend is unavailable;
        # the uncached owner reports the exact dependency diagnostic.
        return None
    return cache_key


def _absent_candidates_still_absent(probe: Any, absent_op_cands: tuple[str, ...]) -> bool:
    for cand in absent_op_cands:
        if probe.lookup(cand) in probe.candidates:
            return False
        contained = probe._contained(cand)
        # Any entry (file, directory, symlink, junction) that appears at a
        # previously absent candidate invalidates.
        if contained is None or os.path.lexists(contained):
            return False
    return True


def _verify_bundle_cache_hit(
    pass_cache_scope_fn: Callable[..., Any],
    hit_entry: tuple[Any, ...],
    root_path: Path,
    catalog_raw: bytes | None,
    extra_candidates: dict[str, bytes] | None,
) -> bool:
    obs_digests, contracts_list, absent_op_cands, _cached_res = hit_entry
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
                hit_ok = _absent_candidates_still_absent(probe, absent_op_cands)
            return hit_ok
    except Exception:
        return False


def _store_bundle_entry(cache_key: tuple[Any, ...], bundle: Any, res: dict[str, Any]) -> None:
    if bundle is None or bundle.bytes.aliases:
        return
    obs_tuple = tuple(
        (obs_path, codec.raw_digest(obs_raw))
        for obs_path, obs_raw in sorted(bundle.bytes.observed.items())
    )
    contracts_tuple = bundle.bytes.__dict__.get("_contracts_listed")
    absent_tuple = tuple(sorted(bundle.__dict__.get("_absent_op_candidates", ())))
    new_entry = (obs_tuple, contracts_tuple, absent_tuple, deepcopy(res))
    with fast_cache._CACHE_LOCK:
        if len(fast_cache._PUB_BUNDLE_CACHE) >= 64:
            fast_cache._PUB_BUNDLE_CACHE.clear()
        fast_cache._PUB_BUNDLE_CACHE[cache_key] = new_entry


def _cacheable_inputs(root: Any, catalog_raw: Any, extra_candidates: Any, guards: tuple[Any, Any]) -> bool:
    default_schema_dir, orig_schema_validator = guards
    return not (
        root is None
        or records.SCHEMA_DIRECTORY != default_schema_dir
        or records._schema_validator is not orig_schema_validator
        or (catalog_raw is not None and type(catalog_raw) is not bytes)
        or (
            extra_candidates is not None
            and not (
                type(extra_candidates) is dict
                and all(type(k) is str and type(v) is bytes for k, v in extra_candidates.items())
            )
        )
    )


def _make_fast_published_bundle(
    pass_cache_scope_fn: Callable[..., Any],
    orig_published_bundle: Callable[..., dict[str, Any]],
    guards: tuple[Any, Any],
) -> Callable[..., dict[str, Any]]:
    def fast_published_bundle(
        root: Any,
        *,
        catalog_raw: Any = None,
        scope_ids: Any = None,
        task_join: Any = None,
        _protection: bool = False,
        extra_candidates: Any = None,
    ) -> dict[str, Any]:
        def call_orig(scope_arg: Any) -> dict[str, Any]:
            return orig_published_bundle(
                root,
                catalog_raw=catalog_raw,
                scope_ids=scope_arg,
                task_join=task_join,
                _protection=_protection,
                extra_candidates=extra_candidates,
            )

        if not _cacheable_inputs(root, catalog_raw, extra_candidates, guards):
            return call_orig(scope_ids)
        scope_arg: Any = None
        scope_key: tuple[str, ...] | None = None
        if scope_ids is not None:
            try:
                scope_arg = list(scope_ids)
            except Exception:
                return call_orig(scope_ids)
            if not all(type(s) is str for s in scope_arg):
                return call_orig(scope_arg)
            scope_key = tuple(sorted(set(scope_arg)))
        tj_key = fast_cache._task_join_cache_key(task_join)
        if tj_key is None:
            return call_orig(scope_arg)
        root_path = Path(root)
        cache_key = _build_bundle_cache_key(
            pass_cache_scope_fn, root_path, catalog_raw, extra_candidates, scope_key, _protection, tj_key
        )
        if cache_key is not None:
            with fast_cache._CACHE_LOCK:
                hit_entry = fast_cache._PUB_BUNDLE_CACHE.get(cache_key)
            if hit_entry is not None:
                if _verify_bundle_cache_hit(pass_cache_scope_fn, hit_entry, root_path, catalog_raw, extra_candidates):
                    return deepcopy(hit_entry[3])
                with fast_cache._CACHE_LOCK:
                    if fast_cache._PUB_BUNDLE_CACHE.get(cache_key) is hit_entry:
                        fast_cache._PUB_BUNDLE_CACHE.pop(cache_key, None)
        tok = fast_cache._LAST_PUBLISHED_BUNDLE.set(None)
        try:
            with pass_cache_scope_fn():
                res = call_orig(scope_arg)
            bundle = fast_cache._LAST_PUBLISHED_BUNDLE.get()
        finally:
            fast_cache._LAST_PUBLISHED_BUNDLE.reset(tok)
        if cache_key is not None:
            _store_bundle_entry(cache_key, bundle, res)
        return res

    return fast_published_bundle


def _install_published_bundle_cache(pass_cache_scope_fn: Callable[..., Any]) -> None:
    if getattr(records, "_fast_published_bundle_installed", False):
        return
    _install_trackers()
    guards = (records.SCHEMA_DIRECTORY, records._schema_validator)
    records.validate_record = _make_fast_validate_record(records.validate_record, *guards)
    records.published_bundle = _make_fast_published_bundle(
        pass_cache_scope_fn, records.published_bundle, guards
    )
    records._fast_published_bundle_installed = True
