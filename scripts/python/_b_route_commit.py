"""One shared apply/verify/catalog-last owner. No dispatch or automatic recovery."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from copy import deepcopy
import base64
import importlib
import os
from pathlib import Path
import threading
import uuid

import _b_route_codec as codec
import _b_route_records as records
import _b_route_commit_projection as projection
import _planning_apply_journal as journal
from _b_route_operation_scope import business_guard, writer_boundary
from _planning_skill_common import atomic_json_temp_path, atomic_json_win32_paths_fit

SCHEMA = 'newrouge.b-route-commit-intent.v1'
PHASES = ('intent', 'applied', 'verified', 'publishing', 'published', 'complete')
SCHEMA_PATH = Path(__file__).resolve().parents[2] / 'docs/planning/b-route/schemas/commit-intent.schema.json'
FLAGS = {'readiness': False, 'runtime_verified': False, 'default_b_enabled': False}
def _load_default_switch():
    return importlib.import_module('_b_route_default_switch')


def _load_a_revocation():
    return importlib.import_module('_b_route_a_revocation')


_COMMIT_CACHE_LOCK = threading.RLock()
_task_doc_digest_cache = {}
_PUB_HISTORY_CACHE = {}
_PASS_CACHE = ContextVar('b_route_pass_cache', default=None)


@contextmanager
def pass_cache_scope(*, fresh=False):
    current = _PASS_CACHE.get()
    if not fresh and current is not None:
        yield current
        return
    cache = {}
    token = _PASS_CACHE.set(cache)
    try:
        yield cache
    finally:
        _PASS_CACHE.reset(token)


def _install_records_memo():
    if getattr(records, '_commit_memo_installed', False):
        return
    if not getattr(records._Bytes, '_instance_memo_installed', False):
        def fast_contained(self, path, *, _bypass_cache=False):
            if self.root is None:
                return None
            contained_cache = self.__dict__.setdefault('_inst_contained_cache', {})
            if not _bypass_cache and type(path) is str and path in contained_cache:
                return contained_cache[path]
            pc = None if _bypass_cache else _PASS_CACHE.get()
            step_cache = pc.setdefault('bytes_step', {}) if pc is not None else self.__dict__.setdefault('_inst_step_cache', {})
            try:
                root_resolved = self.__dict__.get('_inst_root_resolved')
                if root_resolved is None and pc is not None:
                    root_resolved = pc.setdefault('bytes_root', {}).get(self.root)
                    if root_resolved is not None:
                        self.__dict__['_inst_root_resolved'] = root_resolved
                if not _bypass_cache and root_resolved is not None:
                    base, base_spellings = root_resolved
                else:
                    base = self.root.resolve(strict=True)
                    base_spellings = [base]
                    spelling = str(base)
                    alternate = None
                    if base.drive:
                        if spelling.upper().startswith('\\\\?\\UNC\\'):
                            alternate = records.Path('\\\\' + spelling[8:])
                        elif spelling.startswith('\\\\?\\') and len(base.drive) == 6 and base.drive[-1] == ':':
                            alternate = records.Path(spelling[4:])
                        elif base.drive.startswith('\\\\') and not spelling.startswith('\\\\?\\'):
                            alternate = records.Path('\\\\?\\UNC\\' + spelling[2:])
                        elif len(base.drive) == 2 and base.drive[-1] == ':':
                            alternate = records.Path('\\\\?\\' + spelling)
                    if alternate is not None:
                        if not alternate.samefile(base):
                            records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                          expected='equivalent existing root spelling', actual=str(alternate))
                        base_spellings.append(alternate.resolve(strict=True))
                    self.__dict__['_inst_root_resolved'] = (base, base_spellings)
                    if pc is not None:
                        pc.setdefault('bytes_root', {})[self.root] = (base, base_spellings)
                active_links = set()
                steps = 0

                def link_kind(info):
                    tag = getattr(info, 'st_reparse_tag', 0)
                    attributes = getattr(info, 'st_file_attributes', 0)
                    known = tag in (getattr(records.stat, 'IO_REPARSE_TAG_SYMLINK', -1),
                                    getattr(records.stat, 'IO_REPARSE_TAG_MOUNT_POINT', -2))
                    if (tag or attributes & getattr(records.stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)) and not known:
                        records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                      expected='supported symlink or junction tag', actual={'tag': tag, 'attributes': attributes})
                    return records.stat.S_ISLNK(info.st_mode) or known

                def walk(current, parts):
                    nonlocal steps
                    for part in parts:
                        steps += 1
                        if steps > 4096:
                            records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                          expected='at most 4096 path steps', actual='step limit exceeded')
                        if part in ('', '.'):
                            continue
                        if part == '..':
                            current = current.parent
                        else:
                            if not _bypass_cache:
                                cached_step = step_cache.get((current, part))
                                if cached_step is not None:
                                    current = cached_step
                                    continue
                            try:
                                parent_info = current.lstat()
                            except FileNotFoundError:
                                parent_info = None
                            if parent_info is not None:
                                link_kind(parent_info)
                                if not records.stat.S_ISDIR(parent_info.st_mode):
                                    records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                                  expected='directory prefix', actual=str(current))
                            candidate = current / part
                            try:
                                info = candidate.lstat()
                            except FileNotFoundError:
                                current = candidate
                                continue
                            if link_kind(info):
                                if candidate in active_links or len(active_links) >= 64:
                                    records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                                  expected='acyclic link expansion within 64 active links', actual=str(candidate))
                                active_links.add(candidate)
                                try:
                                    raw_target = records.os.readlink(candidate)
                                    if raw_target.startswith('\\\\?\\'):
                                        try:
                                            if '/' in raw_target:
                                                raise ValueError('namespace-dependent separator')
                                            native = records.PureWindowsPath(raw_target)
                                            tail = raw_target[len(native.anchor):]
                                            for component in tail.split('\\'):
                                                if component:
                                                    if component in ('.', '..'):
                                                        raise ValueError('namespace-dependent component')
                                                    codec.validate_reference_path(component)
                                        except (codec.CodecError, ValueError):
                                            records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                                          expected='portable extended link suffix', actual=raw_target)
                                    target = records.Path(raw_target)
                                    if target.anchor:
                                        if not target.is_absolute():
                                            if target.drive:
                                                records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                                                              expected='absolute or relative link target', actual=str(target))
                                            target = candidate.parent / target
                                        current = walk(records.Path(target.anchor), target.parts[1:])
                                    else:
                                        current = walk(candidate.parent, target.parts)
                                finally:
                                    active_links.remove(candidate)
                            else:
                                resolved_child = candidate.resolve(strict=True)
                                if not _bypass_cache:
                                    step_cache[(current, part)] = resolved_child
                                current = resolved_child
                    return current

                current = base
                for part in path.split('/'):
                    current = walk(current, (part,))
                    matched = next((spelling for spelling in base_spellings
                                    if len(current.parts) >= len(spelling.parts)
                                    and records.Path(*current.parts[:len(spelling.parts)]) == spelling), None)
                    if matched is None:
                        records._fail(codec.ReasonCode.UNSAFE_PATH, path=path, stage=codec.Stage.PATH,
                                      expected='root-contained public segment target', actual=str(current))
                result = base / current.relative_to(matched)
                if type(path) is str:
                    contained_cache[path] = result
                return result
            except codec.CodecError:
                raise
            except (OSError, RuntimeError, ValueError, RecursionError) as error:
                records._fail(codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=codec.Stage.PATH,
                              expected='provable candidate path', actual=type(error).__name__)

        def fast_lookup(self, path, *, _bypass_cache=False):
            lookup_cache = self.__dict__.setdefault('_inst_lookup_cache', {})
            if not _bypass_cache and type(path) is str and path in lookup_cache:
                return lookup_cache[path]
            original = records._path(path)
            key = original
            resolved = self._contained(path, _bypass_cache=_bypass_cache)
            if resolved is not None:
                root_resolved = self.__dict__.get('_inst_root_resolved')
                base = root_resolved[0] if root_resolved is not None else self.root.resolve(strict=True)
                key = resolved.relative_to(base).as_posix()
            key = self.addresses.setdefault(records.Path(key), key)
            if key != original:
                self.aliases[path] = key
            if type(path) is str:
                lookup_cache[path] = key
            return key

        def fast_stable(self):
            self.__dict__.pop('_inst_contained_cache', None)
            self.__dict__.pop('_inst_lookup_cache', None)
            self.__dict__.pop('_inst_step_cache', None)
            self.__dict__.pop('_inst_root_resolved', None)
            with pass_cache_scope(fresh=True):
                for spelling, key in list(self.aliases.items()):
                    if self.lookup(spelling, _bypass_cache=True) != key:
                        records._fail(codec.ReasonCode.FILE_CHANGED, path=spelling, expected=key, actual='lookup target changed')
                for path, data in self.observed.items():
                    if codec.read_reference_bytes(self.root, path) != data:
                        records._fail(codec.ReasonCode.FILE_CHANGED, path=path, expected='same observed original bytes', actual='changed bytes')

        records._Bytes._contained = fast_contained
        records._Bytes.lookup = fast_lookup
        records._Bytes.stable = fast_stable
        records._Bytes._instance_memo_installed = True

    orig_publication_history = records._publication_history

    def fast_publication_history(root, *, catalog_raw, receipt_ref, extra_candidates=None):
        if root is None:
            return orig_publication_history(
                root,
                catalog_raw=catalog_raw,
                receipt_ref=receipt_ref,
                extra_candidates=extra_candidates,
            )
        root_path = records.Path(root)
        valid_extra = extra_candidates is None or (
            type(extra_candidates) is dict
            and all(type(k) is str and type(v) is bytes for k, v in extra_candidates.items())
        )
        candidates = {records.CATALOG_PATH: catalog_raw}
        if extra_candidates:
            if isinstance(extra_candidates, records.Mapping):
                candidates.update(extra_candidates)
            else:
                return orig_publication_history(
                    root,
                    catalog_raw=catalog_raw,
                    receipt_ref=receipt_ref,
                    extra_candidates=extra_candidates,
                )
        cache_key = None
        if type(catalog_raw) is bytes and type(receipt_ref) is dict and valid_extra:
            try:
                extra_dg = codec.canonical_digest(
                    {k: codec.raw_digest(v) for k, v in extra_candidates.items()}
                ) if extra_candidates else ''
                cache_key = (
                    str(root_path.resolve()),
                    codec.raw_digest(catalog_raw),
                    codec.canonical_digest(receipt_ref),
                    extra_dg,
                )
            except Exception:
                cache_key = None
        hist_entry = None
        if cache_key is not None:
            with _COMMIT_CACHE_LOCK:
                hist_entry = _PUB_HISTORY_CACHE.get(cache_key)
        if hist_entry is not None:
            obs_digests = hist_entry
            pc_hist = _PASS_CACHE.get()
            pass_hist_key = (cache_key[0], cache_key[1], cache_key[3], obs_digests) if pc_hist is not None else None
            if pass_hist_key is not None and pass_hist_key in pc_hist.setdefault('pub_hist_verified', set()):
                return None
            all_match = False
            try:
                probe = records._Bytes(candidates, root_path)
                all_match = (
                    all(
                        codec.raw_digest(probe.read(obs_path)) == expected_dg
                        for obs_path, expected_dg in obs_digests
                    )
                    and not probe.aliases
                )
            except Exception:
                all_match = False
            if all_match:
                if pass_hist_key is not None:
                    pc_hist.setdefault('pub_hist_verified', set()).add(pass_hist_key)
                return None
            with _COMMIT_CACHE_LOCK:
                if _PUB_HISTORY_CACHE.get(cache_key) is hist_entry:
                    _PUB_HISTORY_CACHE.pop(cache_key, None)
        bundle = records._PublicationHistory(candidates, root_path, records.CATALOG_PATH, None, None)
        catalog = bundle.load(records.CATALOG_PATH)
        bundle.reference(receipt_ref)
        bundle.expand()
        bundle.relationships(catalog)
        bundle.bytes.stable()
        if cache_key is not None and not bundle.bytes.aliases:
            obs_tuple = tuple(
                (obs_path, codec.raw_digest(obs_raw))
                for obs_path, obs_raw in sorted(bundle.bytes.observed.items())
            )
            with _COMMIT_CACHE_LOCK:
                if len(_PUB_HISTORY_CACHE) >= 128:
                    _PUB_HISTORY_CACHE.clear()
                _PUB_HISTORY_CACHE[cache_key] = obs_tuple
            if not extra_candidates:
                for rec_path, rec_val in bundle.records.items():
                    if type(rec_val) is dict and rec_val.get('schema_version') == 'newrouge.b-route-commit.v1':
                        try:
                            synth_ref = {
                                'path': rec_path,
                                'schema_version': rec_val['schema_version'],
                                'entity_id': rec_val['operation_id'],
                                'revision': rec_val['revision'],
                                'digest': codec.raw_digest(bundle.bytes.read(rec_path)),
                                'verification_mode': 'raw',
                                'codec_version': None,
                            }
                            skey = (cache_key[0], cache_key[1], codec.canonical_digest(synth_ref), '')
                            with _COMMIT_CACHE_LOCK:
                                if len(_PUB_HISTORY_CACHE) < 128:
                                    _PUB_HISTORY_CACHE[skey] = obs_tuple
                        except Exception:
                            pass
        return None

    records._publication_history = fast_publication_history

    if not getattr(codec, '_ref_path_memo_installed', False):
        orig_resolve_reference_path = codec.resolve_reference_path

        def fast_resolve_reference_path(root, value):
            pc = _PASS_CACHE.get()
            if pc is None:
                return orig_resolve_reference_path(root, value)
            path = codec.validate_reference_path(value)
            try:
                root_cache = pc.setdefault('ref_root', {})
                root_obj = records.Path(root)
                if root_obj in root_cache:
                    base = root_cache[root_obj]
                else:
                    base = root_obj.resolve(strict=True)
                    if not base.is_dir():
                        codec._fail(codec.ReasonCode.PATH_UNPROVABLE, codec.Stage.PATH,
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
                            codec._fail(codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH,
                                        expected='resolved path within repository', actual='root-external target')
                        seg_cache[skey] = candidate
                return candidate
            except FileNotFoundError:
                codec._fail(codec.ReasonCode.FILE_NOT_FOUND, codec.Stage.PATH,
                            expected='existing reference target', actual='missing path')
            except (OSError, RuntimeError, ValueError) as error:
                if isinstance(error, codec.CodecError):
                    raise
                codec._fail(codec.ReasonCode.PATH_UNPROVABLE, codec.Stage.PATH,
                            expected='provable contained path', actual='resolution failed')

        codec.resolve_reference_path = fast_resolve_reference_path
        codec._ref_path_memo_installed = True

    orig_task_doc_digest = records.task_document_digest

    def fast_task_doc_digest(path, raw):
        if type(path) is str and type(raw) is bytes:
            key = (path, codec.raw_digest(raw))
            with _COMMIT_CACHE_LOCK:
                found = key in _task_doc_digest_cache
                hit = _task_doc_digest_cache.get(key)
            if found:
                return hit
            res = orig_task_doc_digest(path, raw)
            with _COMMIT_CACHE_LOCK:
                if len(_task_doc_digest_cache) >= 512:
                    _task_doc_digest_cache.clear()
                _task_doc_digest_cache[key] = res
            return res
        return orig_task_doc_digest(path, raw)

    records.task_document_digest = fast_task_doc_digest

    default_schema_dir = records.SCHEMA_DIRECTORY
    orig_schema_validator = records._schema_validator
    orig_validate_schema = records._validate_schema
    _schema_ok_cache = set()

    def fast_validate_schema(value, path):
        if (
            type(value) is dict
            and type(value.get('schema_version')) is str
            and records.SCHEMA_DIRECTORY == default_schema_dir
            and records._schema_validator is orig_schema_validator
            and value['schema_version'] in codec.SCHEMA_IDENTITY_REGISTRY
            and codec.SCHEMA_IDENTITY_REGISTRY[value['schema_version']] is not None
        ):
            try:
                records._schema_validator(value['schema_version'])
            except Exception:
                return orig_validate_schema(value, path)
            try:
                digest = codec.canonical_digest(value)
            except Exception:
                return orig_validate_schema(value, path)
            key = (value['schema_version'], digest)
            if key in _schema_ok_cache:
                return None
            orig_validate_schema(value, path)
            if len(_schema_ok_cache) >= 4096:
                _schema_ok_cache.clear()
            _schema_ok_cache.add(key)
            return None
        return orig_validate_schema(value, path)

    records._validate_schema = fast_validate_schema
    import _b_route_fast_cache as fast_cache
    fast_cache.install(pass_cache_scope)
    records._commit_memo_installed = True


_install_records_memo()


_BOUNDARY = ContextVar('b_route_commit_boundary', default=None)
_READ_OPERATION_ID = ContextVar('b_route_read_operation_id', default=None)
_READ_PRESYNC_BYTES = ContextVar('b_route_read_presync_bytes', default=None)


@contextmanager
def read_operation_context(operation_id, *, pre_sync_bytes=None):
    """Allow an owning prepared/reserved operation to revalidate its own committed base."""
    token = _READ_OPERATION_ID.set(operation_id)
    presync_token = _READ_PRESYNC_BYTES.set(pre_sync_bytes)
    try:
        yield
    finally:
        _READ_PRESYNC_BYTES.reset(presync_token)
        _READ_OPERATION_ID.reset(token)


def _fail(expected, actual, code=codec.ReasonCode.CONFLICT, resume=None):
    raise codec.CodecError(codec.Diagnostic(code, codec.Stage.BUNDLE,
        expected=expected, actual=actual, resume_ref=resume))


def _require(condition, expected, actual, code=codec.ReasonCode.CONFLICT):
    if not condition:
        _fail(expected, actual, code)


def _encode(raw):
    return None if raw is None else base64.b64encode(raw).decode('ascii')


def _decode(value):
    if value is None:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        _fail('complete original bytes', 'invalid base64', codec.ReasonCode.INVALID_JSON)


def _digest(raw):
    return None if raw is None else codec.raw_digest(raw)


def _paths(operation_id):
    home = journal._operation_ref(operation_id).rsplit('/', 1)[0]
    return home + '/commit.json', home + '/commit.pending.json'


def _read(root, relative, *, optional=False):
    path = journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return codec.read_reference_bytes(root, relative)


_COMMIT_INTENT_VALIDATOR_CACHE = {}


def _schema(value):
    import _b_route_schema_resources as schemas
    # Live bytes on every call (no stat()-only key): the commit-intent schema plus
    # every resource the base plan validator consumes, keyed by exact raw digests.
    intent_raw = SCHEMA_PATH.read_bytes()
    base_contents = schemas.resources(None)
    skey = (
        str(SCHEMA_PATH), codec.raw_digest(intent_raw),
        str(schemas.DIRECTORY), tuple((name, codec.raw_digest(raw)) for name, raw in base_contents),
    )
    # A warm validator must never hide a now-unavailable validation backend.
    try:
        import jsonschema  # noqa: F401
        import referencing  # noqa: F401
    except ImportError:
        schemas.fail(codec.ReasonCode.DEPENDENCY_UNAVAILABLE,
                     'jsonschema==4.26.0 and referencing==0.37.0', 'dependency unavailable')
    with _COMMIT_CACHE_LOCK:
        validator = _COMMIT_INTENT_VALIDATOR_CACHE.get(skey)
    if validator is None:
        document = codec.strict_json_loads(intent_raw)
        validator = schemas.validator('newrouge.b-route-plan.v1').evolve(schema=document)
        with _COMMIT_CACHE_LOCK:
            if len(_COMMIT_INTENT_VALIDATOR_CACHE) >= 8:
                _COMMIT_INTENT_VALIDATOR_CACHE.clear()
            _COMMIT_INTENT_VALIDATOR_CACHE[skey] = validator
    errors = sorted(validator.iter_errors(value), key=lambda item: str(list(item.path)))
    _require(not errors, 'closed versioned commit intent', 'schema mismatch', codec.ReasonCode.SCHEMA_MISMATCH)


def _seal(value, *, _skip_schema=False):
    value = deepcopy(value)
    value['catalog_after_digest'] = _digest(_decode(value['catalog_after']))
    value['intent_digest'] = codec.canonical_digest({key: item for key, item in value.items() if key != 'intent_digest'})
    if not _skip_schema:
        _schema(value)
    return value


def _is_task_compilation(envelope):
    return envelope['schema_version'] == journal.TASK_COMPILATION_SCHEMA


def _is_chapter4_binding(envelope):
    return envelope['schema_version'] == journal.CHAPTER4_BINDING_SCHEMA


def _is_stage5_obligations(envelope):
    return envelope['schema_version'] == journal.STAGE5_OBLIGATIONS_SCHEMA


def _is_policy_switch(envelope):
    return envelope['schema_version'] == journal.POLICY_SWITCH_SCHEMA


def _is_a_revocation(envelope):
    return envelope['schema_version'] == journal.A_REVOCATION_SCHEMA


def _has_projection_targets(envelope):
    return _is_task_compilation(envelope) or (
        _is_chapter4_binding(envelope)
        and any(row.get('verification_mode') == 'task_definition_projection' for row in envelope['frozen']['targets'])
    )


def _sealed_targets(intent):
    return {row['path']: row for row in intent['receipt']['targets']}


def _target_after_raw(envelope, target, *, before_files=None):
    if _has_projection_targets(envelope) and target['verification_mode'] == 'task_definition_projection':
        _require(before_files is not None and target['path'] in before_files,
                 'sealed triplet before bytes for live status merge', target['path'])
        before_raw = _decode(before_files[target['path']])
        _require(before_raw is not None, 'existing triplet before bytes', target['path'])
        import _b_route_task_compilation as task_compilation
        return task_compilation.merge_live_triplet_bytes(target['path'], before_raw, target['after_payload'])
    return projection.serialized(target['after_payload'])


def _target_overrides(envelope, before_files):
    if not _has_projection_targets(envelope):
        return None
    overrides = {}
    for target in envelope['frozen']['targets']:
        if target['verification_mode'] != 'task_definition_projection':
            continue
        before_raw = _decode(before_files[target['path']])
        _require(before_raw is not None, 'existing live triplet file before compilation', target['path'])
        actual_before_proj = records.task_document_digest(target['path'], before_raw)
        _require(actual_before_proj == target['before_projection_digest'],
                 target['before_projection_digest'], actual_before_proj, codec.ReasonCode.INPUT_STALE)
        merged_raw = _target_after_raw(envelope, target, before_files=before_files)
        actual_after_proj = records.task_document_digest(target['path'], merged_raw)
        _require(actual_after_proj == target['after_projection_digest'],
                 target['after_projection_digest'], actual_after_proj, codec.ReasonCode.DIGEST_MISMATCH)
        overrides[target['path']] = {
            'before_digest': codec.raw_digest(before_raw),
            'after_digest': codec.raw_digest(merged_raw),
            'projection_digest': target['after_projection_digest'],
        }
    return overrides


def _target_task_join(root, envelope, before_files=None):
    if not _has_projection_targets(envelope):
        return _task_join(root)
    docs = {}
    mapping = {
        '.taskmaster/tasks/tasks.json': 'master',
        '.taskmaster/tasks/tasks_back.json': 'back',
        '.taskmaster/tasks/tasks_gameplay.json': 'gameplay',
    }
    for target in envelope['frozen']['targets']:
        key = mapping.get(target['path'].casefold())
        if key is not None:
            raw = _target_after_raw(envelope, target, before_files=before_files)
            docs[key] = codec.strict_json_loads(raw)
    if set(docs) == {'master', 'back', 'gameplay'}:
        join = records.TaskJoinContext(**docs)
        join.indexes()
        return join
    return _task_join(root)


def _classify_target(root, target, *, sealed=None):
    if sealed is not None and target['path'] in sealed:
        row = sealed[target['path']]
        return journal.classify_frozen_target(
            root, target,
            expected_before_raw_digest=row['before_digest'],
            expected_after_raw_digest=row['after_digest'],
        )
    return journal.classify_frozen_target(root, target)


_VALIDATE_LOCAL_CACHE: dict[tuple[str, str, str | None, str | None], dict | None] = {}


def validate_local(root, envelope, *, _readonly=False):
    """Validate optional local commit metadata without erasing operation history."""
    intent_ref, pending_ref = _paths(envelope['operation_id'])
    raw = _read(root, intent_ref, optional=True)
    pending = _read(root, pending_ref, optional=True)
    cache_key = (envelope['operation_id'], envelope['frozen_digest'], _digest(raw), _digest(pending))
    with _COMMIT_CACHE_LOCK:
        found = cache_key in _VALIDATE_LOCAL_CACHE
        cached = _VALIDATE_LOCAL_CACHE.get(cache_key)
    if found:
        if cached is None:
            return None
        # _readonly=True is reserved for verified read-only internal callers.
        return cached if _readonly else deepcopy(cached)
    expected_marker = {'schema_version': SCHEMA + '.pending', 'operation_id': envelope['operation_id'],
                       'frozen_digest': envelope['frozen_digest']}
    if pending is not None:
        _require(codec.strict_json_loads(pending) == expected_marker, 'exact owned pending marker', pending_ref)
    if raw is None:
        with _COMMIT_CACHE_LOCK:
            if len(_VALIDATE_LOCAL_CACHE) >= 128:
                _VALIDATE_LOCAL_CACHE.clear()
            _VALIDATE_LOCAL_CACHE[cache_key] = None
        return None
    value = codec.strict_json_loads(raw)
    _schema(value)
    _require(value == _seal(value, _skip_schema=True) and value['operation_id'] == envelope['operation_id']
             and value['frozen_digest'] == envelope['frozen_digest'], 'original operation-bound intent', intent_ref)
    frozen = envelope['frozen']
    _require(value['receipt']['operation_digest'] == envelope['frozen_digest']
             and value['receipt']['operation_id'] == envelope['operation_id'], 'receipt bound to complete frozen request', intent_ref)
    target_names = {row['path'] for row in frozen['targets']}
    _require(set(value['before_files']) == target_names | {records.CATALOG_PATH}, 'complete original before images', intent_ref)
    overrides = _target_overrides(envelope, value['before_files']) if _has_projection_targets(envelope) else None
    for target in frozen['targets']:
        if _has_projection_targets(envelope) and target['verification_mode'] == 'task_definition_projection':
            continue
        _require(_digest(_decode(value['before_files'][target['path']])) == target['before_raw_digest'],
                 'original target before bytes', target['path'])
    _require(value['catalog_before'] == value['before_files'][records.CATALOG_PATH], 'same original catalog image', intent_ref)
    expected = projection.receipt_for_frozen(operation_id=envelope['operation_id'], frozen=frozen,
        resolved_definitions=value['receipt']['resolved_definitions'],
        catalog_before=_decode(value['catalog_before']), target_overrides=overrides)
    _require(expected == value['receipt'], 'exact original receipt draft', intent_ref)
    if value['catalog_after'] is not None:
        catalog_raw = _decode(value['catalog_after'])
        checked = records.validate_record(catalog_raw, path=records.CATALOG_PATH)
        if not checked.ok:
            raise codec.CodecError(checked.diagnostic)
        catalog = codec.strict_json_loads(catalog_raw)
        old = _decode(value['publication_base'])
        if old is None:
            revision = 1
        else:
            old_checked = records.validate_record(old, path=records.CATALOG_PATH)
            if not old_checked.ok:
                raise codec.CodecError(old_checked.diagnostic)
            old_rev = codec.strict_json_loads(old).get('revision')
            _require(type(old_rev) is int and old_rev >= 1, 'positive integer publication base revision', intent_ref)
            revision = old_rev + 1
        _require(catalog['revision'] == revision, 'one catalog revision per publication', intent_ref)
        heads = {row['scope_id']: row for row in catalog['scope_heads']}
        ref = projection.reference(records.BASE + 'commits/' + envelope['operation_id'] + '.json',
                                   projection.serialized(value['receipt']))
        _require(all(key in heads and heads[key]['receipt_ref'] == ref for key in frozen['scope_ids']),
                 'all frozen scopes select one receipt', intent_ref)
    _require(value['phase'] not in ('publishing', 'published', 'complete') or value['catalog_after'] is not None,
             'durable catalog payload before publication', intent_ref)
    stored = deepcopy(value)
    with _COMMIT_CACHE_LOCK:
        if len(_VALIDATE_LOCAL_CACHE) >= 128:
            _VALIDATE_LOCAL_CACHE.clear()
        _VALIDATE_LOCAL_CACHE[cache_key] = stored
    return value


def _checkpoint(name):
    """Fault-test seam only; no environment switch or production skip path."""


def _write(root, relative, raw):
    """Only the short physical replacement holds original metadata/WRITER."""
    from _b_route_operation_scope import writer_boundary
    observed = _read(root, relative, optional=True)
    boundary = _BOUNDARY.get()
    def recheck():
        _require(_read(root, relative, optional=True) == observed,
                 'same target at atomic replacement boundary', relative, codec.ReasonCode.INPUT_STALE)
        if boundary is not None:
            boundary()
    with writer_boundary(root, recheck=recheck):
        _replace(root, relative, raw)
        if boundary is not None:
            boundary.facts[str(root / relative)] = codec.raw_digest(raw)
            for name, members in boundary.directories.items():
                directory = Path(name)
                if root / relative != directory and (root / relative).is_relative_to(directory):
                    members.add((root / relative).relative_to(directory).parts[0])
            for name, members in boundary.trees.items():
                if (root / relative).is_relative_to(root / name):
                    members.add(relative)


def _replace(root, relative, raw):
    """Flush complete bytes before one atomic replacement; never repair others."""
    path = journal._operation_path(root, relative)
    journal._operation_no_reparse(path)
    if os.name == 'nt':
        _require(atomic_json_win32_paths_fit(path), 'Win32 commit path capacity', relative,
                 codec.ReasonCode.UNSAFE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    journal._operation_no_reparse(path)
    temporary = atomic_json_temp_path(path, uuid.uuid4().hex)
    try:
        with temporary.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Shared leases exclude managed writers. Arbitrary external editors
        # are not a database transaction; the caller rechecks before this call.
        os.replace(temporary, path)
        with path.open('r+b') as stream:
            os.fsync(stream.fileno())
    finally:
        if temporary.exists():
            temporary.unlink()
    _require(_read(root, relative) == raw, 'unchanged replaced bytes', relative)


def _save(root, intent, phase=None, **changes):
    if phase is not None:
        _require(PHASES.index(phase) >= PHASES.index(intent['phase']), 'monotonic commit lifecycle', phase)
    value = _seal({**intent, **changes, 'phase': phase or intent['phase']})
    _write(root, _paths(value['operation_id'])[0], projection.serialized(value))
    return value


def _task_join(root):
    import _b_route_adoption as adoption
    return adoption._task_context(adoption.Snapshot(root))


def _receipt_path(envelope):
    return records.BASE + 'commits/' + envelope['operation_id'] + '.json'


def _candidates(root, envelope, *, before_files=None):
    return {row['path']: _target_after_raw(envelope, row, before_files=before_files) for row in envelope['frozen']['targets']}


def _draft(root, envelope, catalog_before, *, before_files=None, target_overrides=None):
    frozen = envelope['frozen']
    candidates = _candidates(root, envelope, before_files=before_files)
    bundle = records._Bundle(candidates, root, records.CATALOG_PATH, None, _target_task_join(root, envelope, before_files))
    owners = {} if catalog_before is None else {(row['kind'], row['definition_id']): row
        for row in codec.strict_json_loads(catalog_before)['definition_owners']}
    plan_ids = {row['after_payload']['plan_id'] for row in frozen['targets']
                if row['schema_version'] == 'newrouge.b-route-plan.v1'}
    owners = {key: row for key, row in owners.items() if row['plan_ref']['entity_id'] not in plan_ids}
    receipt = projection.receipt_for_frozen(operation_id=envelope['operation_id'], frozen=frozen,
        resolved_definitions=[], catalog_before=catalog_before, target_overrides=target_overrides)
    for ref in receipt['plan_refs']:
        plan = bundle.reference(ref)
        for plural, kind in (('flows', 'flow'), ('commands', 'command'), ('states', 'state')):
            for row in plan['definitions'][plural]:
                key = kind, row['id']
                owner = {'kind': kind, 'definition_id': row['id'], 'plan_ref': ref}
                _require(key not in owners or owners[key] == owner, 'one definition owner', list(key))
                owners[key] = owner
    resolved = bundle.closure(receipt['plan_refs'], receipt['binding_refs'], owners, _receipt_path(envelope))
    return projection.receipt_for_frozen(operation_id=envelope['operation_id'], frozen=frozen,
        resolved_definitions=[resolved[key] for key in sorted(resolved)], catalog_before=catalog_before,
        target_overrides=target_overrides)


def _observations(root, snapshot):
    files = {str(root / name): value for name, value in snapshot.files.items()}
    directories = {}
    if snapshot.native_capture is not None:
        for name, value in snapshot.native_capture['files'].items():
            _require(name not in files or files[name] == value, 'one observed source image', name)
            files[name] = value
        directories = deepcopy(snapshot.native_capture['directories'])
    return files, directories, deepcopy(snapshot.directories)


def _catalog_frame(root, envelope, raw, before_files, *, origins_raw=None):
    if raw is None:
        return None
    from _b_route_operation_scope import resource_scopes
    catalog = codec.strict_json_loads(raw)
    checked = records.validate_record(raw, path=records.CATALOG_PATH)
    if not checked.ok:
        raise codec.CodecError(checked.diagnostic)
    scopes = set(envelope['frozen']['scope_ids'])
    ids = {ref['entity_id'] for head in catalog['scope_heads'] for family in ('plan_refs', 'binding_refs')
           for ref in head[family] if set(resource_scopes(plan_ids=[ref['entity_id']])) & scopes}
    if not _is_policy_switch(envelope) and not _is_a_revocation(envelope):
        ids.add(envelope['frozen']['allocations']['plan_id'])
    tasks = {int(key) for key in envelope['frozen']['allocations'].get('task_definitions', {})}
    rows = [row for row in catalog['task_index'] if row['task_id'] in tasks
            or ids & {ref['entity_id'] for ref in row['plan_refs']}]
    tasks.update(row['task_id'] for row in rows)
    origin_ref = catalog['origins_ref']
    supplied_origin = origins_raw is not None
    if origins_raw is None:
        origins_raw = _read(root, origin_ref['path'])
    # Our own unpublished governance replacement is interpreted against its
    # retained exact before image; no foreign edit receives this exception.
    if not supplied_origin and origin_ref['path'] in before_files:
        original = _decode(before_files[origin_ref['path']])
        if original is not None:
            original_digest = (codec.raw_digest(original) if origin_ref['verification_mode'] == 'raw'
                               else codec.canonical_digest(codec.strict_json_loads(original)))
            if original_digest == origin_ref['digest']:
                origins_raw = original
    origins = codec.strict_json_loads(origins_raw)
    identity = codec.TypedReference.from_value(origin_ref)
    checked = records.validate_record(origins_raw, path=origin_ref['path'])
    if not checked.ok:
        raise codec.CodecError(checked.diagnostic)
    _require(codec._record_identity(origins) == (identity.schema_version, identity.entity_id, identity.revision),
             'exact original origins identity', origin_ref['path'])
    expected_digest = codec.raw_digest(origins_raw) if origin_ref['verification_mode'] == 'raw' else codec.canonical_digest(origins)
    _require(expected_digest == origin_ref['digest'], 'exact current origins reference', origin_ref['path'])
    return {'policy_ref': catalog['policy_ref'],
        'heads': [head for head in catalog['scope_heads'] if head['scope_id'] in scopes or any(
            ref['entity_id'] in ids for family in ('plan_refs', 'binding_refs') for ref in head[family])],
        'owners': [row for row in catalog['definition_owners'] if row['plan_ref']['entity_id'] in ids],
        'tasks': rows, 'origins': [row for row in origins['tasks'] if row['task_id'] in tasks]}


def _owned_paths(root, envelope):
    return {str(root / name) for name in [records.CATALOG_PATH, _receipt_path(envelope),
        *_paths(envelope['operation_id']), *(row['path'] for row in envelope['frozen']['targets'])]}


def _verify_observations(root, envelope, intent, *, published=False, initial=False):
    facts = _VerifiedFacts()
    _validated_policy_facts(intent, facts)
    if envelope['schema_version'] == journal.COMPENSATION_SCHEMA:
        import _b_route_compensation as compensation
        compensation.verify_observations(root, envelope, intent, facts=facts, published=published)
        _validated_local_facts(root, envelope, intent, facts, initial=initial)
        _capture_boundary(root, envelope, intent, facts)
        return
    if _is_task_compilation(envelope):
        import _b_route_task_compilation as task_compilation
        task_compilation.verify_observations(root, envelope, intent, facts=facts, published=published)
        _validated_local_facts(root, envelope, intent, facts, initial=initial)
        _capture_boundary(root, envelope, intent, facts)
        return
    if _is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        chapter4_binding.verify_observations(root, envelope, intent, facts=facts, published=published)
        _validated_local_facts(root, envelope, intent, facts, initial=initial)
        _capture_boundary(root, envelope, intent, facts)
        return
    if _is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        stage5_obligations.verify_observations(root, envelope, intent, facts=facts, published=published)
        _validated_local_facts(root, envelope, intent, facts, initial=initial)
        _capture_boundary(root, envelope, intent, facts)
        return
    if _is_policy_switch(envelope):
        default_switch = _load_default_switch()
        default_switch.verify_observations(root, envelope, intent, facts=facts, published=published)
        _validated_local_facts(root, envelope, intent, facts, initial=initial)
        _capture_boundary(root, envelope, intent, facts)
        return
    if _is_a_revocation(envelope):
        a_revocation = _load_a_revocation()
        a_revocation.verify_observations(root, envelope, intent, facts=facts, published=published)
        _validated_local_facts(root, envelope, intent, facts, initial=initial)
        _capture_boundary(root, envelope, intent, facts)
        return
    import _b_route_adoption_review as review
    from _b_route_frozen_native_reader import _safe
    _require(intent['policy_identity'] == review.policy_identity(), 'same reviewed current rules', 'policy changed', codec.ReasonCode.INPUT_STALE)
    # Full semantic/protocol replay belongs to execute/commit_context before
    # metadata acquisition. Here recheck the exact source-bound subject and
    # every frozen support byte at each side-effect boundary.
    subject = review.read_subject(root, envelope['operation_id'])
    reviewed = deepcopy(subject['preview'])
    reviewed['request'] = deepcopy(envelope['frozen']['request'])
    review_ref = envelope['frozen']['request'].get('host_review_ref')
    _require(type(review_ref) is dict and type(review_ref.get('path')) is str,
             'valid host review reference', envelope['operation_id'])
    review_proof = codec.strict_json_loads(_read(root, review_ref['path']))
    _require(type(review_proof) is dict and type(review_proof.get('files')) is list,
             'valid host review proof', envelope['operation_id'])
    reviewed['authority_refs'] = sorted([*reviewed['authority_refs'], review_ref,
                                        *review_proof['files']], key=lambda row: row['path'])
    _require(codec.canonical_digest(reviewed) == envelope['frozen_digest'],
             'exact independently reviewed frozen request and support closure',
             envelope['operation_id'], codec.ReasonCode.INPUT_STALE)
    affected = subject['affected_catalog']
    expected_frame = None
    if affected is not None:
        origins = codec.strict_json_loads(_decode(intent['origins_before']))
        ids = {int(key) for key in subject['task_definitions']}
        expected_frame = {'policy_ref': affected['policy_ref'], 'heads': affected['scope_heads'],
            'owners': affected['definition_owners'], 'tasks': affected['task_index'],
            'origins': [row for row in origins['tasks'] if row['task_id'] in ids]}
    else:
        _require(intent['catalog_before'] is None and intent['origins_before'] is None,
                 'genuinely absent original bootstrap catalog', envelope['operation_id'])
    original_frame = _catalog_frame(root, envelope, _decode(intent['catalog_before']), intent['before_files'],
                                   origins_raw=_decode(intent['origins_before']))
    _require(intent['catalog_frame'] == original_frame == expected_frame,
             'exact original independently reviewed affected catalog frame', envelope['operation_id'])
    required_files = {str(root / row['path']): row['raw_digest'] for row in envelope['frozen']['authority_refs']}
    required_files.update({str(root / name): expected for name, expected in
        subject['prepared']['inputs']['dependencies']['files'].items()})
    native = subject.get('native_capture')
    if native is not None:
        required_files.update(native['files'])
        _require(all(intent['directories'].get(name) == members for name, members in native['directories'].items()),
                 'complete original reviewed native directory closure', envelope['operation_id'])
    _require(all(name in intent['files'] and intent['files'][name] == expected
                 for name, expected in required_files.items()),
             'complete original reviewed source and authority closure', envelope['operation_id'])
    import _b_route_adoption as adoption
    current_tasks = adoption.Snapshot(root)
    adoption._task_context(current_tasks)
    _require(all(current_tasks.task_payloads.get(int(key)) == value for key, value in subject['task_definitions'].items()),
             'unchanged related Task definitions and joined identities', envelope['operation_id'], codec.ReasonCode.INPUT_STALE)
    # Complete qualification is performed before the first formal write. From
    # then on only this exact operation's recorded before/after transitions are
    # allowed; no older summary or caller flag substitutes for its closure.
    permitted = {str(root / row['path']): {row['before_raw_digest'], row['after_raw_digest']}
                 for row in envelope['frozen']['targets']}
    permitted[str(root / records.CATALOG_PATH)] = {_digest(_decode(intent['catalog_before']))}
    if intent['catalog_after'] is not None:
        permitted[str(root / records.CATALOG_PATH)].add(_digest(_decode(intent['catalog_after'])))
    for name, expected in intent['files'].items():
        if name == str(root / records.CATALOG_PATH):
            continue
        path = _safe(Path(name), missing=True)
        actual = _digest(path.read_bytes() if path.is_file() else None)
        _require(actual in permitted.get(name, {expected}), 'unchanged source/authority or exact owned target image', name,
                 codec.ReasonCode.INPUT_STALE)
        facts.file(name, actual)
    owned = _owned_paths(root, envelope)
    expected_frame = (_catalog_frame(root, envelope, _decode(intent['catalog_after']), intent['before_files'])
                      if published else intent['catalog_frame'])
    current_catalog = _read(root, records.CATALOG_PATH, optional=True)
    if current_catalog is not None and current_catalog not in (
            _decode(intent['catalog_before']), _decode(intent['catalog_after'])):
        _require(_catalog_frame(root, envelope, current_catalog, intent['before_files']) == expected_frame,
                 'unchanged affected scope before admitting unrelated formal additions', records.CATALOG_PATH)
        committed = records.published_bundle(root, catalog_raw=current_catalog, task_join=_task_join(root))
        owned.update(str(root / name) for name in committed['formal_paths'] if name.startswith(tuple(
            records.BASE + family + '/' for family in ('plans', 'bindings', 'commits'))))
    for name, expected in intent['directories'].items():
        path = _safe(Path(name), directory=True)
        actual = {item.name for item in path.iterdir()}
        additions = {Path(child).relative_to(path).parts[0] for child in owned
                     if Path(child).is_relative_to(path) and Path(child) != path}
        _require(set(expected) <= actual and actual - set(expected) <= additions,
                 'same directory membership plus exact owned additions', name, codec.ReasonCode.INPUT_STALE)
        facts.directories[name] = actual
    for name, expected in intent['trees'].items():
        path = journal._operation_path(root, name)
        actual = set()
        if path.exists():
            for child in path.rglob('*'):
                journal._operation_no_reparse(child)
                if child.is_file():
                    actual.add(child.relative_to(root).as_posix())
        extra = {Path(child).relative_to(root).as_posix() for child in owned}
        _require(set(expected) <= actual and actual - set(expected) <= extra,
                 'same observed tree plus exact owned additions', name, codec.ReasonCode.INPUT_STALE)
        facts.trees[name] = actual
    for target in envelope['frozen']['targets']:
        checked = journal.classify_frozen_target(root, target)
        facts.file(str(root / target['path']), checked['actual_raw_digest'])
    for ref in envelope['frozen']['authority_refs']:
        if ref['path'] == records.CATALOG_PATH:
            continue
        name = str(root / ref['path'])
        actual = _digest(_read(root, ref['path']))
        _require(actual in permitted.get(name, {ref['raw_digest']}), 'original authority binding', ref['path'], codec.ReasonCode.INPUT_STALE)
        facts.file(name, actual)
    current = _read(root, records.CATALOG_PATH, optional=True)
    if intent['catalog_after'] is None or current != _decode(intent['catalog_after']):
        _require(_catalog_frame(root, envelope, current, intent['before_files']) == expected_frame,
                 'same affected catalog semantics; unrelated publication may advance', records.CATALOG_PATH,
                 codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / records.CATALOG_PATH), _digest(current))
    _validated_local_facts(root, envelope, intent, facts, initial=initial)
    _capture_boundary(root, envelope, intent, facts)


class _VerifiedFacts:
    """Only a digest from the same read that passed its owning check enters."""
    def __init__(self):
        self.files = {}
        self.directories = {}
        self.trees = {}

    def file(self, name, digest):
        _require(name not in self.files or self.files[name] == digest,
                 'one unchanged validated observation', name, codec.ReasonCode.INPUT_STALE)
        self.files[name] = digest


def _validated_policy_facts(intent, facts):
    """Use the original policy owner's digest and its same-read resource pins."""
    import _b_route_adoption_review as review
    identity, files = review.policy_observations()
    _require(identity == intent['policy_identity'], 'same reviewed current rules',
             'policy changed', codec.ReasonCode.INPUT_STALE)
    for name, digest in files.items():
        facts.file(name, digest)


def _validated_local_facts(root, envelope, intent, facts, *, initial=False):
    """Validate and pin operation/index and owned metadata before WRITER."""
    inventory = journal.operation_inventory(root)
    operation_ref = journal._operation_ref(envelope['operation_id'])
    operation_raw = _read(root, operation_ref)
    _require(codec.strict_json_loads(operation_raw) == envelope,
             'same original operation at validation boundary', operation_ref, codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / operation_ref), codec.raw_digest(operation_raw))
    index_ref = journal.OPERATION_STORE + '/pending.json'
    index_raw = _read(root, index_ref)
    index = codec.strict_json_loads(index_raw)
    journal._operation_schema(index, 'Pending')
    expected_index = {'schema_version': journal.PENDING_SCHEMA,
                      'operations': [journal._operation_index_row(row) for row in inventory]}
    _require(index == expected_index, 'same complete validated operation/index pair', index_ref,
             codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / index_ref), codec.raw_digest(index_raw))
    intent_ref, marker_ref = _paths(envelope['operation_id'])
    current_intent = _read(root, intent_ref, optional=True)
    _require((current_intent is None if initial else
              current_intent is not None and codec.strict_json_loads(current_intent) == intent),
             'original validated intent or initial absence', intent_ref, codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / intent_ref), _digest(current_intent))
    marker = _read(root, marker_ref, optional=True)
    expected_marker = {'schema_version': SCHEMA + '.pending', 'operation_id': envelope['operation_id'],
                       'frozen_digest': envelope['frozen_digest']}
    _require(marker is None or codec.strict_json_loads(marker) == expected_marker,
             'exact owned pending marker or original absence', marker_ref, codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / marker_ref), _digest(marker))
    receipt = _read(root, _receipt_path(envelope), optional=True)
    _require(receipt is None or receipt == projection.serialized(intent['receipt']),
             'immutable validated receipt or original absence', _receipt_path(envelope), codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / _receipt_path(envelope)), _digest(receipt))


def _capture_boundary(root, envelope, intent, verified):
    """Install already validated reads; never promote a new current value.

    A foreign catalog advance fails stale at the short boundary. The next
    explicit call recomputes the projection after releasing global protection.
    """
    facts = dict(verified.files)
    directories = deepcopy(verified.directories)
    trees = deepcopy(verified.trees)
    def compare():
        from _b_route_frozen_native_reader import _safe
        for name, expected in facts.items():
            path = _safe(Path(name), missing=True)
            actual = _digest(path.read_bytes() if path.is_file() else None)
            _require(actual == expected, expected, {'path': name, 'raw_digest': actual}, codec.ReasonCode.INPUT_STALE)
        for name, expected in directories.items():
            path = _safe(Path(name), directory=True)
            _require({item.name for item in path.iterdir()} == expected,
                     'same validated directory members', name, codec.ReasonCode.INPUT_STALE)
        for name, expected in trees.items():
            path = journal._operation_path(root, name)
            actual = set()
            if path.exists():
                for child in path.rglob('*'):
                    journal._operation_no_reparse(child)
                    if child.is_file():
                        actual.add(child.relative_to(root).as_posix())
            _require(actual == expected, 'same validated tree members', name, codec.ReasonCode.INPUT_STALE)
    compare.facts = facts
    compare.directories = directories
    compare.trees = trees
    _BOUNDARY.set(compare)


def _initial(root, envelope, snapshot):
    snapshot.verify()
    before = {row['path']: _encode(_read(root, row['path'], optional=True)) for row in envelope['frozen']['targets']}
    before[records.CATALOG_PATH] = _encode(_read(root, records.CATALOG_PATH, optional=True))
    if before[records.CATALOG_PATH] is not None:
        extra_pre_sync = None
        if _is_chapter4_binding(envelope) and envelope['frozen']['refinement']['has_public_changes']:
            import _b_route_chapter4_binding as chapter4_binding
            pub_j = chapter4_binding.validate_public_sync_local(root, envelope)
            if pub_j is not None:
                extra_pre_sync = {
                    entry['path']: chapter4_binding._decode_b64(entry['before_base64'])
                    for entry in pub_j['entries']
                    if entry['before_base64'] is not None
                } or None
        elif _is_stage5_obligations(envelope) and envelope['frozen']['binding_meta']['has_public_changes']:
            import _b_route_stage5_obligations as stage5_obligations
            pub_j = stage5_obligations.validate_public_sync_local(root, envelope)
            if pub_j is not None:
                extra_pre_sync = {
                    entry['path']: stage5_obligations._decode_b64(entry['before_base64'])
                    for entry in pub_j['entries']
                    if entry['before_base64'] is not None
                } or None
        records.published_bundle(root, catalog_raw=_decode(before[records.CATALOG_PATH]),
                                 task_join=_task_join(root), extra_candidates=extra_pre_sync)
    overrides = _target_overrides(envelope, before) if _has_projection_targets(envelope) else None
    receipt = _draft(root, envelope, _decode(before[records.CATALOG_PATH]), before_files=before, target_overrides=overrides)
    origins_before = None
    if before[records.CATALOG_PATH] is not None:
        original_catalog = codec.strict_json_loads(_decode(before[records.CATALOG_PATH]))
        origins_before = _encode(_read(root, original_catalog['origins_ref']['path']))
    candidates = _candidates(root, envelope, before_files=before)
    if before[records.CATALOG_PATH] is not None:
        candidates[records.CATALOG_PATH] = _decode(before[records.CATALOG_PATH])
    # Validate the complete future bundle while all originals are still intact;
    # verify later repeats it against the actually written targets.
    projection.catalog_for_receipt(current_catalog=_decode(before[records.CATALOG_PATH]),
        receipt=receipt, candidates=candidates, task_join=_target_task_join(root, envelope, before), root=root, frozen=envelope['frozen'])
    files, directories, trees = _observations(root, snapshot)
    import _b_route_adoption_review as review
    value = _seal({'schema_version': SCHEMA, 'operation_id': envelope['operation_id'],
        'frozen_digest': envelope['frozen_digest'], 'policy_identity': review.policy_identity(),
        'phase': 'intent', 'before_files': before, 'files': files, 'directories': directories, 'trees': trees,
        'receipt': receipt, 'catalog_before': before[records.CATALOG_PATH], 'catalog_after': None,
        'origins_before': origins_before,
        'publication_base': before[records.CATALOG_PATH], 'catalog_attempts': [], 'catalog_after_digest': None,
        'catalog_frame': _catalog_frame(root, envelope, _decode(before[records.CATALOG_PATH]), before)})
    _verify_observations(root, envelope, value, initial=True)
    marker = {'schema_version': SCHEMA + '.pending', 'operation_id': envelope['operation_id'],
              'frozen_digest': envelope['frozen_digest']}
    _write(root, _paths(envelope['operation_id'])[1], projection.serialized(marker))
    _checkpoint('pending_durable')
    value = _save(root, value)
    _checkpoint('intent_durable')
    return value


def _inflight_governance_before(root, envelope, current, *, graph=None):
    """Allow an in-flight operation's exact applied mutable governance targets to keep prior terminals valid.

    Only when one validated reserved operation anchored at this exact
    catalog_before has already written its exact frozen policy/task-origins
    after-image (before replacing catalog.v1.json) may historical lineage
    validation read its exact before_files image. Any external edit or conflict
    fails closed.
    """
    inventory = journal.operation_inventory(root) if graph is None else graph['operations']
    if graph is not None:
        has_inflight = any(
            other['operation_id'] != envelope['operation_id']
            and other['state'] == 'reserved'
            and (oi := graph['intents'].get(other['operation_id'])) is not None
            and oi['phase'] in ('intent', 'applied', 'verified', 'publishing')
            for other in inventory
        )
        if not has_inflight:
            return None
    substitutions = {}
    for gov_path in (records.BASE + 'policy.v1.json', records.BASE + 'task-origins.v1.json'):
        actual_gov = _read(root, gov_path, optional=True)
        if actual_gov is None:
            continue
        actual_digest = codec.raw_digest(actual_gov)
        matches = []
        for other in inventory:
            other_id = other['operation_id']
            if other_id == envelope['operation_id']:
                continue
            if other['state'] != 'reserved':
                continue
            other_intent = validate_local(root, other) if graph is None else graph['intents'].get(other_id)
            if other_intent is None or other_intent['phase'] not in ('intent', 'applied', 'verified', 'publishing'):
                continue
            if _decode(other_intent['catalog_before']) != current:
                continue
            target = next(
                (row for row in other['frozen']['targets']
                 if row['path'] == gov_path and row['verification_mode'] == 'immutable_bytes'),
                None,
            )
            if target is None or actual_digest != target['after_raw_digest']:
                continue
            before_gov = _decode(other_intent['before_files'].get(gov_path))
            if before_gov is None or codec.raw_digest(before_gov) != target['before_raw_digest']:
                continue
            matches.append(before_gov)
        if len(matches) == 1:
            substitutions[gov_path] = matches[0]
    return substitutions or None


_RECEIPT_SERIALIZED_CACHE = {}


def _serialized_receipt_cached(operation_id: str, frozen_digest: str, receipt: dict) -> bytes:
    # The key binds the exact receipt content: different catalog_before,
    # resolved_definitions, target overrides or a tampered intent receipt can
    # never return stale serialized bytes for the same operation/frozen pair.
    rkey = (operation_id, frozen_digest, codec.canonical_digest(receipt))
    with _COMMIT_CACHE_LOCK:
        cached = _RECEIPT_SERIALIZED_CACHE.get(rkey)
    if cached is not None:
        return cached
    raw_bytes = projection.serialized(receipt)
    with _COMMIT_CACHE_LOCK:
        if len(_RECEIPT_SERIALIZED_CACHE) >= 256:
            _RECEIPT_SERIALIZED_CACHE.clear()
        _RECEIPT_SERIALIZED_CACHE[rkey] = raw_bytes
    return raw_bytes


def _publication_proven(root, envelope, intent, *, graph=None, historical=False):
    """Prove publication lineage; only completed history omits current freshness."""
    if intent is None or intent['phase'] not in ('publishing', 'published', 'complete'):
        return False
    current = _read(root, records.CATALOG_PATH, optional=True) if graph is None else graph['catalog_raw']
    if current is None:
        return False
    receipt_raw = (_read(root, _receipt_path(envelope)) if graph is None else graph['local_bytes'][_receipt_path(envelope)])
    _require(receipt_raw == _serialized_receipt_cached(envelope['operation_id'], envelope['frozen_digest'], intent['receipt']),
             'unchanged published receipt', envelope['operation_id'])
    if not _lineage_proven(root, envelope, intent, current, graph=graph):
        return False
    try:
        if historical:
            extra = _inflight_governance_before(root, envelope, current, graph=graph)
            records._publication_history(root, catalog_raw=current,
                receipt_ref=projection.reference(_receipt_path(envelope), receipt_raw),
                extra_candidates=extra)
        else:
            records.published_bundle(root, catalog_raw=current,
                scope_ids=envelope['frozen']['scope_ids'], task_join=_task_join(root))
    except codec.CodecError:
        # Missing or damaged formal evidence proves no terminal. Current
        # consumption also retains its independent freshness requirement.
        return False
    _require(_read(root, records.CATALOG_PATH) == current,
             'same catalog throughout terminal proof', records.CATALOG_PATH, codec.ReasonCode.INPUT_STALE)
    return True


def _lineage_proven(root, envelope, intent, current, *, graph=None):
    """Exact saved publication ancestry; not current-state admission."""
    # A complete phase plus an unrelated valid current chain cannot prove this
    # operation was ever published. Follow only saved publication
    # images back from the actual catalog. This also retains terminal history
    # after later legitimate revisions replace this operation's scope heads.
    required = intent['catalog_after_digest']
    observed = {_digest(current)}
    publications = []
    inventory = journal.operation_inventory(root) if graph is None else graph['operations']
    for item in inventory:
        saved = validate_local(root, item) if graph is None else graph['intents'][item['operation_id']]
        if saved is None or saved['phase'] not in ('publishing', 'published', 'complete'):
            continue
        # A successor's pending cleanup still blocks its own operation. Its
        # catalog can nevertheless prove an older operation's publication;
        # otherwise that older claim would prevent the explicit cleanup.
        saved_receipt = (_read(root, _receipt_path(item), optional=True) if graph is None
                         else graph['local_bytes'][_receipt_path(item)])
        if saved_receipt != _serialized_receipt_cached(item['operation_id'], item['frozen_digest'], saved['receipt']):
            continue
        publications.append((saved['catalog_after_digest'], _digest(_decode(saved['publication_base']))))
    while required not in observed:
        expanded = observed | {before for after, before in publications if after in observed}
        if expanded == observed:
            return False
        observed = expanded
    return True


def terminal_valid(root, envelope, intent=None, *, graph=None):
    """Prove completed publication history, independently of current consumption."""
    intent = validate_local(root, envelope) if intent is None else intent
    pending_rel = _paths(envelope['operation_id'])[1]
    pending = (graph['local_bytes'].get(pending_rel)
               if graph is not None and 'local_bytes' in graph
               else _read(root, pending_rel, optional=True))
    pub_sync_ok = True
    if _is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        pub_sync_ok = chapter4_binding.public_sync_terminal_ok(root, envelope, graph=graph)
    elif _is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        pub_sync_ok = stage5_obligations.public_sync_terminal_ok(root, envelope, graph=graph)
    return (intent is not None and intent['phase'] == 'complete'
        and pending is None
        and pub_sync_ok
        and _publication_proven(root, envelope, intent, graph=graph, historical=True))


def _result(envelope, intent, *, published=False, noop=False):
    return {'operation_id': envelope['operation_id'], 'state': intent['phase'],
        'scope_ids': envelope['frozen']['scope_ids'], 'frozen_digest': envelope['frozen_digest'],
        'resume_ref': _paths(envelope['operation_id'])[0], 'published': published, 'noop': noop,
        'formal_adoption': published, 'diagnostics': [], **FLAGS}


@contextmanager
def _original_activity(root, envelope):
    """Keep unfinished authority stable against original managed producers.

    Reuse the native activity/coordinator owners in their existing order. This
    acquires no new mutex and does not execute a verifier or dispatch work.
    """
    if envelope['schema_version'] in (journal.COMPENSATION_SCHEMA, journal.TASK_COMPILATION_SCHEMA, journal.CHAPTER4_BINDING_SCHEMA, journal.STAGE5_OBLIGATIONS_SCHEMA, journal.POLICY_SWITCH_SCHEMA, journal.A_REVOCATION_SCHEMA):
        yield
        return
    from _b_route_planning_runtime import run_location
    from _mvg_capability_recovery import operation_lock
    from _mvg_capability_checkpoint import coordinator_lock
    material = envelope['frozen']['request']['material']
    if 'origin_profile' in material:
        from _b_route_qualified_origin import activity
        with activity(material['origin_profile']):
            yield
        return
    run = run_location(root, material['planner'], material['run_id'])
    state = codec.strict_json_loads(_read(root, (run / 'run.json').relative_to(root).as_posix()))
    store = root / 'logs/ci/mvg-recovery'
    _require(type(state) is dict and type(state.get('recovery')) is dict
             and type(state['recovery'].get('store')) is str
             and Path(state['recovery']['store']).resolve() == store.resolve(), 'original local recovery owner', material['run_id'])
    with operation_lock(root, state), coordinator_lock(run):
        yield


def _step(root, envelope, intent, stage):
    if intent['phase'] == 'complete' and terminal_valid(root, envelope, intent):
        current = _read(root, records.CATALOG_PATH)
        import _b_route_adoption as adoption
        tasks = adoption.Snapshot(root)
        joined = adoption._task_context(tasks)
        records.published_bundle(root, catalog_raw=current,
            scope_ids=envelope['frozen']['scope_ids'], task_join=joined)
        tasks.verify()
        _require(_read(root, records.CATALOG_PATH) == current,
                 'same catalog throughout current terminal no-op', records.CATALOG_PATH,
                 codec.ReasonCode.INPUT_STALE)
        return _result(envelope, intent, published=True, noop=True)
    if intent['phase'] in ('published', 'complete'):
        _require(stage == 'publish', 'explicit publish to finish pending cleanup', 'pending terminal cleanup', codec.ReasonCode.PENDING)
    sealed = _sealed_targets(intent) if _has_projection_targets(envelope) else None
    if stage == 'publish' and _publication_proven(root, envelope, intent):
        _verify_observations(root, envelope, intent, published=True)
        for target in envelope['frozen']['targets']:
            _require(_classify_target(root, target, sealed=sealed)['state'] == 'after',
                     'actual published after targets before cleanup', target['path'])
        if PHASES.index(intent['phase']) < PHASES.index('published'):
            intent = _save(root, intent, 'published')
        _checkpoint('published_durable')
        if intent['phase'] != 'complete':
            intent = _save(root, intent, 'complete')
        _checkpoint('before_pending_cleanup')
        _cleanup_marker(root, envelope)
        if _is_chapter4_binding(envelope):
            import _b_route_chapter4_binding as chapter4_binding
            chapter4_binding.finalize_public_sync_cleanup(root, envelope)
        elif _is_stage5_obligations(envelope):
            import _b_route_stage5_obligations as stage5_obligations
            stage5_obligations.finalize_public_sync_cleanup(root, envelope)
        _require(terminal_valid(root, envelope), 'complete published terminal proof', envelope['operation_id'])
        return _result(envelope, intent, published=True)
    _verify_observations(root, envelope, intent)
    if stage == 'apply':
        _require(intent['phase'] in ('intent', 'applied'), 'unpublished apply lifecycle', intent['phase'])
        for index, target in enumerate(envelope['frozen']['targets']):
            _verify_observations(root, envelope, intent)
            if _classify_target(root, target, sealed=sealed)['state'] == 'before':
                _checkpoint('before_target:' + str(index))
                # Recheck after the fault seam and directly before the write.
                _verify_observations(root, envelope, intent)
                if _classify_target(root, target, sealed=sealed)['state'] == 'before':
                    _write(root, target['path'], _target_after_raw(envelope, target, before_files=intent['before_files']))
                _checkpoint('after_target:' + str(index))
        intent = _save(root, intent, 'applied')
        _checkpoint('applied_durable')
        return _result(envelope, intent)
    _require(intent['phase'] in ('applied', 'verified', 'publishing', 'published', 'complete'),
             'all targets applied before verification/publication', intent['phase'], codec.ReasonCode.UNPUBLISHED)
    for target in envelope['frozen']['targets']:
        _require(_classify_target(root, target, sealed=sealed)['state'] == 'after', 'all exact after images', target['path'])
    candidates = _candidates(root, envelope, before_files=intent['before_files'])
    current_catalog = _read(root, records.CATALOG_PATH, optional=True)
    already_published = (intent['catalog_after'] is not None
                         and (current_catalog == _decode(intent['catalog_after'])
                              or _publication_proven(root, envelope, intent)))
    publication_base = _decode(intent['publication_base']) if already_published else current_catalog
    if publication_base is not None:
        candidates[records.CATALOG_PATH] = publication_base
    catalog = projection.catalog_for_receipt(current_catalog=publication_base,
        receipt=intent['receipt'], candidates=candidates, task_join=_task_join(root), root=root, frozen=envelope['frozen'])
    catalog_raw = projection.serialized(catalog)
    if intent['catalog_after'] is not None and _decode(intent['catalog_after']) != catalog_raw:
        _require(not already_published and PHASES.index(intent['phase']) <= PHASES.index('publishing'),
                 'never replace an already-published intent', envelope['operation_id'])
        history = [*intent['catalog_attempts'], {'base': intent['publication_base'], 'after': intent['catalog_after']}]
        intent = _save(root, intent, publication_base=_encode(publication_base),
                       catalog_after=_encode(catalog_raw), catalog_attempts=history)
    receipt_raw = projection.serialized(intent['receipt'])
    receipt_before = _read(root, _receipt_path(envelope), optional=True)
    _require(receipt_before in (None, receipt_raw), 'immutable receipt path', _receipt_path(envelope))
    if receipt_before is None:
        _verify_observations(root, envelope, intent)
        _write(root, _receipt_path(envelope), receipt_raw)
    _checkpoint('receipt_durable')
    if intent['phase'] in ('applied', 'verified'):
        intent = _save(root, intent, 'verified', publication_base=_encode(publication_base), catalog_after=_encode(catalog_raw))
    _checkpoint('verified_durable')
    if stage == 'verify':
        return _result(envelope, intent)
    _require(stage == 'publish', 'known commit stage', stage)
    _verify_observations(root, envelope, intent)
    actual = _read(root, records.CATALOG_PATH, optional=True)
    _require(actual in (publication_base, catalog_raw), 'publication snapshot or exact owned catalog image', records.CATALOG_PATH)
    if intent['phase'] == 'verified':
        intent = _save(root, intent, 'publishing')
    _checkpoint('catalog_intent_durable')
    if actual != catalog_raw:
        _require(intent['phase'] in ('applied', 'verified', 'publishing'),
                 'unpublished phase before catalog replacement', intent['phase'])
        _verify_observations(root, envelope, intent)
        _require(_read(root, records.CATALOG_PATH, optional=True) == publication_base,
                 'unchanged catalog at publication boundary', records.CATALOG_PATH)
        _write(root, records.CATALOG_PATH, catalog_raw)
    _checkpoint('catalog_replaced')
    records.published_bundle(root, catalog_raw=catalog_raw, task_join=_task_join(root))
    _require(_read(root, records.CATALOG_PATH) == catalog_raw, 'same catalog after formal chain verification', records.CATALOG_PATH)
    if PHASES.index(intent['phase']) < PHASES.index('published'):
        intent = _save(root, intent, 'published')
    _checkpoint('published_durable')
    intent = _save(root, intent, 'complete')
    _checkpoint('before_pending_cleanup')
    _cleanup_marker(root, envelope)
    if _is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        chapter4_binding.finalize_public_sync_cleanup(root, envelope)
    elif _is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        stage5_obligations.finalize_public_sync_cleanup(root, envelope)
    _require(terminal_valid(root, envelope), 'complete published terminal proof', envelope['operation_id'])
    return _result(envelope, intent, published=True)


def execute(root, *, operation_id, stage):
    _require(stage in ('apply', 'verify', 'publish'), 'apply|verify|publish', stage, codec.ReasonCode.INVALID_ARGUMENT)
    journal._operation_key(operation_id)
    root = Path(root).absolute()
    boundary_token = _BOUNDARY.set(None)
    try:
        graph = journal.operation_state_graph(root)
        if operation_id in graph['resolved_by']:
            return _resolved_result(operation_id, graph['resolved_by'][operation_id])
        envelope = journal.read_operation(root, operation_id=operation_id)
        _require(envelope['state'] == 'reserved', 'original reserved operation', operation_id)
        intent = validate_local(root, envelope)
        if intent is None:
            _require(stage == 'apply', 'apply creates initial durable intent', stage, codec.ReasonCode.UNPUBLISHED)
            if _is_chapter4_binding(envelope):
                import _b_route_chapter4_binding as chapter4_binding
                with business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id):
                    if envelope['frozen']['refinement']['has_public_changes']:
                        chapter4_binding.apply_public_sync(root, operation_id=operation_id, _lease_held=True)
                    with chapter4_binding.commit_context(
                        root, operation_id=operation_id, _held_scopes=set(envelope['frozen']['scope_ids'])
                    ) as (snapshot, checked):
                        _require(checked == envelope, 'same reserved operation', operation_id)
                        intent = _initial(root, envelope, snapshot)
                        return _step(root, envelope, intent, stage)
            if _is_stage5_obligations(envelope):
                import _b_route_stage5_obligations as stage5_obligations
                with business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id):
                    if envelope['frozen']['binding_meta']['has_public_changes']:
                        stage5_obligations.apply_public_sync(root, operation_id=operation_id, _lease_held=True)
                    with stage5_obligations.commit_context(
                        root, operation_id=operation_id, _held_scopes=set(envelope['frozen']['scope_ids'])
                    ) as (snapshot, checked):
                        _require(checked == envelope, 'same reserved operation', operation_id)
                        intent = _initial(root, envelope, snapshot)
                        return _step(root, envelope, intent, stage)
            if _is_policy_switch(envelope):
                default_switch = _load_default_switch()
                ctx = default_switch.commit_context(root, operation_id=operation_id)
            elif _is_a_revocation(envelope):
                a_revocation = _load_a_revocation()
                ctx = a_revocation.commit_context(root, operation_id=operation_id)
            elif _is_task_compilation(envelope):
                import _b_route_task_compilation as task_compilation
                ctx = task_compilation.commit_context(root, operation_id=operation_id)
            else:
                import _b_route_adoption as adoption
                ctx = adoption.commit_context(root, operation_id=operation_id)
            with ctx as (snapshot, checked):
                _require(checked == envelope, 'same reserved operation', operation_id)
                with business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id,
                        compensation_frozen=envelope['frozen'] if envelope['schema_version'] == journal.COMPENSATION_SCHEMA else None):
                    intent = _initial(root, envelope, snapshot)
                    return _step(root, envelope, intent, stage)
        pub_unfinished = False
        if _is_chapter4_binding(envelope):
            import _b_route_chapter4_binding as chapter4_binding
            pub_unfinished = not chapter4_binding.public_sync_terminal_ok(root, envelope)
        elif _is_stage5_obligations(envelope):
            import _b_route_stage5_obligations as stage5_obligations
            pub_unfinished = not stage5_obligations.public_sync_terminal_ok(root, envelope)
        unfinished = (intent['phase'] != 'complete'
                      or _read(root, _paths(operation_id)[1], optional=True) is not None
                      or pub_unfinished)
        if unfinished:
            if _is_task_compilation(envelope):
                import _b_route_task_compilation as task_compilation
                task_compilation.verify_saved(root, envelope)
            elif _is_chapter4_binding(envelope):
                import _b_route_chapter4_binding as chapter4_binding
                chapter4_binding.verify_saved(root, envelope)
            elif _is_stage5_obligations(envelope):
                import _b_route_stage5_obligations as stage5_obligations
                stage5_obligations.verify_saved(root, envelope)
            elif _is_policy_switch(envelope):
                default_switch = _load_default_switch()
                default_switch.verify_saved(root, envelope)
            elif _is_a_revocation(envelope):
                a_revocation = _load_a_revocation()
                a_revocation.verify_saved(root, envelope)
            else:
                import _b_route_adoption_review as review
                review.verify_saved(root, envelope['frozen']['request'])
        with _original_activity(root, envelope) if unfinished else nullcontext():
            with business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id,
                    compensation_frozen=envelope['frozen'] if envelope['schema_version'] == journal.COMPENSATION_SCHEMA else None):
                _verify_local(root, envelope, intent)
                return _step(root, envelope, intent, stage)
    except codec.CodecError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        _fail('complete safe commit step; retained evidence', type(error).__name__,
              resume=_paths(operation_id)[0])
    finally:
        _BOUNDARY.reset(boundary_token)


def _verify_local(root, envelope, intent):
    _require(journal.read_operation(root, operation_id=envelope['operation_id']) == envelope
             and validate_local(root, envelope) == intent, 'unchanged operation and intent under lease', envelope['operation_id'])


def _cleanup_marker(root, envelope):
    marker = journal._operation_path(root, _paths(envelope['operation_id'])[1])
    expected = projection.serialized({'schema_version': SCHEMA + '.pending',
        'operation_id': envelope['operation_id'], 'frozen_digest': envelope['frozen_digest']})
    def check():
        boundary = _BOUNDARY.get()
        if boundary is not None:
            boundary()
        _require(not marker.exists() or marker.read_bytes() == expected,
                 'exact original marker before cleanup', _paths(envelope['operation_id'])[1])
    with writer_boundary(root, recheck=check):
        if marker.exists():
            marker.unlink()


def inspect_recovery(root, *, operation_id):
    """Read physical facts without creating locks, repairing logs or granting apply.

    Full saved proof replay runs before short writer leases. Initial admission
    remains execute/apply's responsibility; inspection never fabricates one.
    """
    journal._operation_key(operation_id)
    root = Path(root).absolute()
    boundary_token = _BOUNDARY.set(None)
    try:
        from _b_route_operation_scope import legacy_recovery_routes
        import _b_route_adoption_review as review
        routes = legacy_recovery_routes(root)
        graph = journal.operation_state_graph(root)
        if operation_id in graph['resolved_by']:
            return {**_resolved_result(operation_id, graph['resolved_by'][operation_id]),
                'physical_state': 'resolved_by_compensation', 'next_stage': None,
                'legacy_routes': routes, 'target_states': []}
        envelope = journal.read_operation(root, operation_id=operation_id)
        intent = validate_local(root, envelope)
        catalog = _read(root, records.CATALOG_PATH, optional=True)
        resume_ref = _paths(operation_id)[0] if intent is not None else journal._operation_ref(operation_id)
        if terminal_valid(root, envelope, intent):
            physical, next_stage, targets = 'committed_noop', None, []
        else:
            _checkpoint('recovery_before_review')
            if intent is not None:
                if _is_task_compilation(envelope):
                    import _b_route_task_compilation as task_compilation
                    task_compilation.verify_saved(root, envelope)
                elif _is_chapter4_binding(envelope):
                    import _b_route_chapter4_binding as chapter4_binding
                    chapter4_binding.verify_saved(root, envelope)
                elif _is_stage5_obligations(envelope):
                    import _b_route_stage5_obligations as stage5_obligations
                    stage5_obligations.verify_saved(root, envelope)
                elif _is_policy_switch(envelope):
                    default_switch = _load_default_switch()
                    default_switch.verify_saved(root, envelope)
                elif _is_a_revocation(envelope):
                    a_revocation = _load_a_revocation()
                    a_revocation.verify_saved(root, envelope)
                else:
                    review.verify_saved(root, envelope['frozen']['request'])
                published = _publication_proven(root, envelope, intent)
                _verify_observations(root, envelope, intent, published=published)
                receipt = _read(root, _receipt_path(envelope), optional=True)
                _require(receipt in (None, projection.serialized(intent['receipt'])),
                         'unchanged immutable recovery receipt', _receipt_path(envelope))
            else:
                published = False
                if _is_chapter4_binding(envelope):
                    pub_sync_map = {entry['path']: entry for entry in envelope['frozen']['refinement']['public_sync_entries']}
                elif _is_stage5_obligations(envelope):
                    pub_sync_map = {entry['path']: entry for entry in envelope['frozen']['binding_meta']['public_sync_entries']}
                else:
                    pub_sync_map = {}
                for ref in envelope['frozen']['authority_refs']:
                    if ref['path'] in pub_sync_map:
                        entry = pub_sync_map[ref['path']]
                        cur_sha = _digest(_read(root, ref['path'], optional=True))
                        _require(cur_sha in (entry['before_sha256'], entry['after_sha256']),
                                 {'before': entry['before_sha256'], 'after': entry['after_sha256']},
                                 cur_sha, codec.ReasonCode.INPUT_STALE)
                    else:
                        raw_auth = _read(root, ref['path'], optional=ref['path'].startswith('logs/'))
                        if not (ref['path'].startswith('logs/') and raw_auth is None):
                            _require(_digest(raw_auth) == ref['raw_digest'],
                                     'unchanged original authority before initial admission', ref['path'], codec.ReasonCode.INPUT_STALE)
            sealed = _sealed_targets(intent) if (intent is not None and _has_projection_targets(envelope)) else None
            targets = [_classify_target(root, row, sealed=sealed) for row in envelope['frozen']['targets']]
            before = sum(row['state'] == 'before' for row in targets)
            if intent is None:
                untouched = all(
                    t['state'] == 'before' or t['actual_raw_digest'] == row['before_raw_digest']
                    for t, row in zip(targets, envelope['frozen']['targets'])
                )
                _require(untouched, 'original before targets without durable intent', operation_id)
                physical, next_stage = 'untouched', 'apply'
                if (
                    (_is_chapter4_binding(envelope) and envelope['frozen']['refinement']['has_public_changes'])
                    or (_is_stage5_obligations(envelope) and envelope['frozen']['binding_meta']['has_public_changes'])
                ):
                    if _is_chapter4_binding(envelope):
                        import _b_route_chapter4_binding as pub_owner
                        pub_entries = envelope['frozen']['refinement']['public_sync_entries']
                    else:
                        import _b_route_stage5_obligations as pub_owner
                        pub_entries = envelope['frozen']['binding_meta']['public_sync_entries']
                    pub_j = pub_owner.validate_public_sync_local(root, envelope)
                    pub_j_rel, pub_p_rel = pub_owner.public_sync_paths(operation_id)
                    has_pub_p = _read(root, pub_p_rel, optional=True) is not None
                    pub_after = 0
                    pub_moved = 0
                    for entry in pub_entries:
                        cur_sha = _digest(_read(root, entry['path'], optional=True))
                        _require(cur_sha in (entry['before_sha256'], entry['after_sha256']),
                                 {'before': entry['before_sha256'], 'after': entry['after_sha256']},
                                 cur_sha, codec.ReasonCode.CONFLICT)
                        if cur_sha == entry['after_sha256']:
                            pub_after += 1
                            if entry['before_sha256'] != entry['after_sha256']:
                                pub_moved += 1
                    if pub_j is not None or has_pub_p or pub_moved > 0:
                        resume_ref = (
                            pub_j_rel if pub_j is not None
                            else (pub_p_rel if has_pub_p else journal._operation_ref(operation_id))
                        )
                        if pub_after == len(pub_entries) and pub_j is not None and pub_j['phase'] == 'applied':
                            physical = 'public_sync_applied_pre_commit'
                        else:
                            physical = 'public_sync_partial'
            elif published:
                _require(before == 0, 'all published targets still after', operation_id)
                physical, next_stage = 'published_pending_cleanup', 'publish'
            else:
                physical = 'partial' if 0 < before < len(targets) else ('untouched' if before else 'targets_after_unpublished')
                if intent['phase'] == 'intent' or before:
                    _require(intent['phase'] in ('intent', 'applied'),
                             'before target only in unapplied lifecycle', intent['phase'])
                    next_stage = 'apply'
                elif intent['phase'] == 'applied':
                    next_stage = 'verify'
                else:
                    next_stage = 'publish'
            if envelope['state'] != 'reserved':
                next_stage = 'reserve'
        _checkpoint('recovery_inspected')
        if intent is not None and physical != 'committed_noop':
            _verify_observations(root, envelope, intent,
                                 published=physical == 'published_pending_cleanup')
        _require(journal.read_operation(root, operation_id=operation_id) == envelope
                 and validate_local(root, envelope) == intent
                 and _read(root, records.CATALOG_PATH, optional=True) == catalog
                 and legacy_recovery_routes(root) == routes,
                 'same operation/intent/catalog throughout inspection', operation_id, codec.ReasonCode.INPUT_STALE)
        return {'status': 'inspected', 'operation_id': operation_id,
            'state': None if intent is None else intent['phase'],
            'physical_state': physical, 'next_stage': next_stage, 'target_states': targets,
            'scope_ids': envelope['frozen']['scope_ids'], 'frozen_digest': envelope['frozen_digest'],
            'legacy_routes': routes, 'formal_adoption': False, 'diagnostics': [],
            'resume_ref': resume_ref,
            'eligibility': 'facts only; execute rechecks original admission and leases', **FLAGS}
    except codec.CodecError:
        raise
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        _fail('complete unchanged recovery evidence', type(error).__name__, resume=_paths(operation_id)[0])
    finally:
        _BOUNDARY.reset(boundary_token)


def recover(root, *, operation_id):
    """Advance only observed missing steps through the sole commit executor."""
    journal._operation_key(operation_id)
    try:
        for _ in range(4):
            facts = inspect_recovery(root, operation_id=operation_id)
            if facts['physical_state'] == 'resolved_by_compensation':
                return facts
            if facts['legacy_routes']:
                _fail('resolve original legacy apply before B recovery', facts['legacy_routes'],
                      codec.ReasonCode.PENDING, resume=facts['legacy_routes'][0]['resume_ref'])
            if facts['physical_state'] == 'committed_noop':
                return execute(root, operation_id=operation_id, stage='publish')
            stage = facts['next_stage']
            _require(stage in ('apply', 'verify', 'publish'), 'original reserved operation before recovery',
                     stage, codec.ReasonCode.UNPUBLISHED)
            result = execute(root, operation_id=operation_id, stage=stage)
            if result['published']:
                return result
            _checkpoint('recovery_between_steps')
        _fail('bounded legal recovery stages', 'state did not converge', resume=_paths(operation_id)[0])
    except codec.CodecError:
        raise
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        _fail('complete safe recovery; original evidence retained', type(error).__name__, resume=_paths(operation_id)[0])


def read_committed(root, *, scope_ids=None, operation_id=None, _held_scopes=None):
    """Protected formal consumption; local proof logs are not clone prerequisites.

    Coordination may initialize ordinary local lock metadata. Formal files are
    never written, repaired or classified from optional trace existence.
    """
    root = Path(root).absolute()
    effective_op = operation_id if operation_id is not None else _READ_OPERATION_ID.get()
    pre_sync_bytes = _READ_PRESYNC_BYTES.get() if effective_op is not None else None
    try:
        before = _read(root, records.CATALOG_PATH)
        initial = records.published_bundle(root, catalog_raw=before, scope_ids=scope_ids,
                                           task_join=_task_join(root), _protection=True,
                                           extra_candidates=pre_sync_bytes)
        protection_scopes = initial.pop('_protection_scope_ids')
        if _held_scopes is not None:
            remaining_scopes = sorted(set(protection_scopes) - set(_held_scopes))
            guard = business_guard(root, remaining_scopes, review_only=True) if remaining_scopes else nullcontext()
        elif effective_op is not None:
            guard = business_guard(root, protection_scopes, review_only=True)
        else:
            guard = business_guard(root, protection_scopes)
        with guard:
            if effective_op is not None:
                from _b_route_operation_scope import STORE as _OP_STORE, _hash as _op_hash
                inv_by_id = {row['operation_id']: row for row in journal.operation_inventory(root)}
                if effective_op in inv_by_id:
                    _require(
                        validate_local(root, inv_by_id[effective_op]) is None,
                        'uncommitted operation before durable commit.json',
                        effective_op,
                        codec.ReasonCode.PENDING,
                    )
                requested_set = set(protection_scopes)
                for row in journal.active_operation_inventory(root):
                    other_id = row['operation_id']
                    if other_id == effective_op:
                        continue
                    other_scopes = set(row['frozen']['scope_ids'])
                    if other_scopes & requested_set:
                        resume = _OP_STORE + '/operations/' + _op_hash(other_id) + '/operation.json'
                        raise codec.CodecError(codec.Diagnostic(
                            codec.ReasonCode.PENDING, codec.Stage.BUNDLE, other_id,
                            'nonoverlapping operation', sorted(other_scopes), resume,
                        ))
            _require(_read(root, records.CATALOG_PATH) == before, 'same catalog under protection', records.CATALOG_PATH,
                     codec.ReasonCode.INPUT_STALE)
            import _b_route_adoption as adoption
            tasks = adoption.Snapshot(root)
            joined = adoption._task_context(tasks)
            result = records.published_bundle(root, catalog_raw=before, scope_ids=scope_ids,
                                              task_join=joined, _protection=True,
                                              extra_candidates=pre_sync_bytes)
            _require(result.pop('_protection_scope_ids') == protection_scopes,
                     'same validated selected business resources under protection', records.CATALOG_PATH,
                     codec.ReasonCode.INPUT_STALE)
            _checkpoint('reader_before_catalog_close')
            tasks.verify()
            _require(_read(root, records.CATALOG_PATH) == before, 'same catalog before and after relevant read',
                     records.CATALOG_PATH, codec.ReasonCode.INPUT_STALE)
            return {'status': 'committed', 'formal_adoption': True, **result, **FLAGS}
    except codec.CodecError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        _fail('complete readable committed chain', type(error).__name__, codec.ReasonCode.UNPUBLISHED)


def _resolved_result(operation_id, successor):
    return {'operation_id': operation_id, 'state': 'resolved_by', 'resolved_by': successor,
        'status': 'resolved', 'published': False, 'noop': True, 'formal_adoption': False,
        'resume_ref': _paths(successor)[0], 'diagnostics': [], **FLAGS}
