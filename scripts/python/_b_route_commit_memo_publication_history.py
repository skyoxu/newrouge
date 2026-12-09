"""Commit memo publication history."""

from __future__ import annotations


def _probe_record_publication_history(_owner, root_path, catalog_raw, receipt_ref, extra_candidates, candidates, valid_extra):
    cache_key = None
    if type(catalog_raw) is bytes and type(receipt_ref) is dict and valid_extra:
        try:
            extra_dg = _owner.codec.canonical_digest(
                {k: _owner.codec.raw_digest(v) for k, v in extra_candidates.items()}
            ) if extra_candidates else ''
            cache_key = (
                str(root_path.resolve()),
                _owner.codec.raw_digest(catalog_raw),
                _owner.codec.canonical_digest(receipt_ref),
                extra_dg,
            )
        except Exception:
            cache_key = None
    hist_entry = None
    if cache_key is not None:
        with _owner._COMMIT_CACHE_LOCK:
            hist_entry = _owner._PUB_HISTORY_CACHE.get(cache_key)
    if hist_entry is not None:
        obs_digests = hist_entry
        pc_hist = _owner._PASS_CACHE.get()
        pass_hist_key = (cache_key[0], cache_key[1], cache_key[3], obs_digests) if pc_hist is not None else None
        if pass_hist_key is not None and pass_hist_key in pc_hist.setdefault('pub_hist_verified', set()):
            return cache_key, True
        all_match = False
        try:
            probe = _owner.records._Bytes(candidates, root_path)
            all_match = (
                all(
                    _owner.codec.raw_digest(probe.read(obs_path)) == expected_dg
                    for obs_path, expected_dg in obs_digests
                )
                and not probe.aliases
            )
        except Exception:
            all_match = False
        if all_match:
            if pass_hist_key is not None:
                pc_hist.setdefault('pub_hist_verified', set()).add(pass_hist_key)
            return cache_key, True
        with _owner._COMMIT_CACHE_LOCK:
            if _owner._PUB_HISTORY_CACHE.get(cache_key) is hist_entry:
                _owner._PUB_HISTORY_CACHE.pop(cache_key, None)
    return cache_key, False


def _store_record_publication_history(_owner, bundle, cache_key, extra_candidates):
    if cache_key is not None and not bundle.bytes.aliases:
        obs_tuple = tuple(
            (obs_path, _owner.codec.raw_digest(obs_raw))
            for obs_path, obs_raw in sorted(bundle.bytes.observed.items())
        )
        with _owner._COMMIT_CACHE_LOCK:
            if len(_owner._PUB_HISTORY_CACHE) >= 128:
                _owner._PUB_HISTORY_CACHE.clear()
            _owner._PUB_HISTORY_CACHE[cache_key] = obs_tuple
        if not extra_candidates:
            for rec_path, rec_val in bundle.records.items():
                if type(rec_val) is dict and rec_val.get('schema_version') == 'newrouge.b-route-commit.v1':
                    try:
                        synth_ref = {
                            'path': rec_path,
                            'schema_version': rec_val['schema_version'],
                            'entity_id': rec_val['operation_id'],
                            'revision': rec_val['revision'],
                            'digest': _owner.codec.raw_digest(bundle.bytes.read(rec_path)),
                            'verification_mode': 'raw',
                            'codec_version': None,
                        }
                        skey = (cache_key[0], cache_key[1], _owner.codec.canonical_digest(synth_ref), '')
                        with _owner._COMMIT_CACHE_LOCK:
                            if len(_owner._PUB_HISTORY_CACHE) < 128:
                                _owner._PUB_HISTORY_CACHE[skey] = obs_tuple
                    except Exception:
                        pass


def _install_record_publication_memo(_owner):
    orig_publication_history = _owner.records._publication_history

    def fast_publication_history(root, *, catalog_raw, receipt_ref, extra_candidates=None):
        if root is None:
            return orig_publication_history(
                root,
                catalog_raw=catalog_raw,
                receipt_ref=receipt_ref,
                extra_candidates=extra_candidates,
            )
        root_path = _owner.records.Path(root)
        valid_extra = extra_candidates is None or (
            type(extra_candidates) is dict
            and all(type(k) is str and type(v) is bytes for k, v in extra_candidates.items())
        )
        candidates = {_owner.records.CATALOG_PATH: catalog_raw}
        if extra_candidates:
            if isinstance(extra_candidates, _owner.records.Mapping):
                candidates.update(extra_candidates)
            else:
                return orig_publication_history(
                    root,
                    catalog_raw=catalog_raw,
                    receipt_ref=receipt_ref,
                    extra_candidates=extra_candidates,
                )
        cache_key, same_history = _probe_record_publication_history(_owner,
            root_path, catalog_raw, receipt_ref, extra_candidates, candidates, valid_extra,
        )
        if same_history:
            return None
        bundle = _owner.records._PublicationHistory(candidates, root_path, _owner.records.CATALOG_PATH, None, None)
        catalog = bundle.load(_owner.records.CATALOG_PATH)
        bundle.reference(receipt_ref)
        bundle.expand()
        bundle.relationships(catalog)
        bundle.bytes.stable()
        _store_record_publication_history(_owner, bundle, cache_key, extra_candidates)
        return None

    _owner.records._publication_history = fast_publication_history
