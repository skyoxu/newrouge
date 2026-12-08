"""Commit memo reference and task digests."""

from __future__ import annotations


def _install_record_ref_path_memo(_owner):
    if not getattr(_owner.codec, '_ref_path_memo_installed', False):
        orig_resolve_reference_path = _owner.codec.resolve_reference_path

        def fast_resolve_reference_path(root, value):
            pc = _owner._PASS_CACHE.get()
            if pc is None:
                return orig_resolve_reference_path(root, value)
            path = _owner.codec.validate_reference_path(value)
            try:
                root_cache = pc.setdefault('ref_root', {})
                root_obj = _owner.records.Path(root)
                if root_obj in root_cache:
                    base = root_cache[root_obj]
                else:
                    base = root_obj.resolve(strict=True)
                    if not base.is_dir():
                        _owner.codec._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, _owner.codec.Stage.PATH,
                                    expected='repository directory', actual='not a directory')
                    root_cache[root_obj] = base
                seg_cache = pc.setdefault('ref_seg', {})
                candidate = base
                for part in path.split('/'):
                    if part in ('', '.'):
                        continue
                    skey = (candidate, part)
                    if skey in seg_cache:
                        candidate = seg_cache[skey]
                    else:
                        candidate = (candidate / part).resolve(strict=True)
                        if not candidate.is_relative_to(base):
                            _owner.codec._fail(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH,
                                        expected='resolved path within repository', actual='root-external target')
                        seg_cache[skey] = candidate
                return candidate
            except FileNotFoundError:
                _owner.codec._fail(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH,
                            expected='existing reference target', actual='missing path')
            except (OSError, RuntimeError, ValueError) as error:
                if isinstance(error, _owner.codec.CodecError):
                    raise
                _owner.codec._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, _owner.codec.Stage.PATH,
                            expected='provable contained path', actual='resolution failed')

        _owner.codec.resolve_reference_path = fast_resolve_reference_path
        _owner.codec._ref_path_memo_installed = True


def _install_record_task_digest_memo(_owner):
    orig_task_doc_digest = _owner.records.task_document_digest

    def fast_task_doc_digest(path, raw):
        if type(path) is str and type(raw) is bytes:
            key = (path, _owner.codec.raw_digest(raw))
            with _owner._COMMIT_CACHE_LOCK:
                found = key in _owner._task_doc_digest_cache
                hit = _owner._task_doc_digest_cache.get(key)
            if found:
                return hit
            res = orig_task_doc_digest(path, raw)
            with _owner._COMMIT_CACHE_LOCK:
                if len(_owner._task_doc_digest_cache) >= 512:
                    _owner._task_doc_digest_cache.clear()
                _owner._task_doc_digest_cache[key] = res
            return res
        return orig_task_doc_digest(path, raw)

    _owner.records.task_document_digest = fast_task_doc_digest


def _install_record_schema_memo(_owner):
    import _b_route_fast_cache as fast_cache
    default_schema_dir = _owner.records.SCHEMA_DIRECTORY
    orig_schema_validator = _owner.records._schema_validator
    orig_validate_schema = _owner.records._validate_schema
    _schema_ok_cache = set()

    def fast_validate_schema(value, path):
        if (
            type(value) is dict
            and type(value.get('schema_version')) is str
            and _owner.records.SCHEMA_DIRECTORY == default_schema_dir
            and _owner.records._schema_validator is orig_schema_validator
            and value['schema_version'] in _owner.codec.SCHEMA_IDENTITY_REGISTRY
            and _owner.codec.SCHEMA_IDENTITY_REGISTRY[value['schema_version']] is not None
        ):
            try:
                _owner.records._schema_validator(value['schema_version'])
                digest = _owner.codec.canonical_digest(value)
                schema_dg = fast_cache._formal_schemas_digest()
            except Exception:
                return orig_validate_schema(value, path)
            key = (value['schema_version'], digest, schema_dg)
            with _owner._COMMIT_CACHE_LOCK:
                if key in _schema_ok_cache:
                    return None
            orig_validate_schema(value, path)
            with _owner._COMMIT_CACHE_LOCK:
                if len(_schema_ok_cache) >= 4096:
                    _schema_ok_cache.clear()
                _schema_ok_cache.add(key)
            return None
        return orig_validate_schema(value, path)

    _owner.records._validate_schema = fast_validate_schema
    fast_cache.install(_owner.pass_cache_scope)
