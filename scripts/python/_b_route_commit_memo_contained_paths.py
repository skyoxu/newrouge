"""Commit memo contained paths."""

from __future__ import annotations

from _b_route_commit_contained_path_state import ContainedPathWalk
import _b_route_commit_memo_path_walk as _memo_path_walk


def _memo_record_root_spellings(_owner, self, path, pc, _bypass_cache):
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
                alternate = _owner.records.Path('\\\\' + spelling[8:])
            elif spelling.startswith('\\\\?\\') and len(base.drive) == 6 and base.drive[-1] == ':':
                alternate = _owner.records.Path(spelling[4:])
            elif base.drive.startswith('\\\\') and not spelling.startswith('\\\\?\\'):
                alternate = _owner.records.Path('\\\\?\\UNC\\' + spelling[2:])
            elif len(base.drive) == 2 and base.drive[-1] == ':':
                alternate = _owner.records.Path('\\\\?\\' + spelling)
        if alternate is not None:
            if not alternate.samefile(base):
                _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=_owner.codec.Stage.PATH,
                              expected='equivalent existing root spelling', actual=str(alternate))
            base_spellings.append(alternate.resolve(strict=True))
        self.__dict__['_inst_root_resolved'] = (base, base_spellings)
        if pc is not None:
            pc.setdefault('bytes_root', {})[self.root] = (base, base_spellings)
    return base, base_spellings


def _install_record_byte_memo(_owner):
    if not getattr(_owner.records._Bytes, '_instance_memo_installed', False):
        def fast_contained(self, path, *, _bypass_cache=False):
            if self.root is None:
                return None
            contained_cache = self.__dict__.setdefault('_inst_contained_cache', {})
            if not _bypass_cache and type(path) is str and path in contained_cache:
                return contained_cache[path]
            pc = None if _bypass_cache else _owner._PASS_CACHE.get()
            step_cache = pc.setdefault('bytes_step', {}) if pc is not None else self.__dict__.setdefault('_inst_step_cache', {})
            try:
                base, base_spellings = _memo_record_root_spellings(_owner, self, path, pc, _bypass_cache)
                tracker = ContainedPathWalk(path, _bypass_cache, step_cache)
                current = base
                for part in path.split('/'):
                    current = _memo_path_walk._memo_walk_record_path(_owner, current, (part,), tracker)
                    matched = next((spelling for spelling in base_spellings
                                    if len(current.parts) >= len(spelling.parts)
                                    and _owner.records.Path(*current.parts[:len(spelling.parts)]) == spelling), None)
                    if matched is None:
                        _owner.records._fail(_owner.codec.ReasonCode.UNSAFE_PATH, path=path, stage=_owner.codec.Stage.PATH,
                                      expected='root-contained public segment target', actual=str(current))
                result = base / current.relative_to(matched)
                if type(path) is str:
                    contained_cache[path] = result
                return result
            except _owner.codec.CodecError:
                raise
            except (OSError, RuntimeError, ValueError, RecursionError) as error:
                _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=_owner.codec.Stage.PATH,
                              expected='provable candidate path', actual=type(error).__name__)

        def fast_lookup(self, path, *, _bypass_cache=False):
            lookup_cache = self.__dict__.setdefault('_inst_lookup_cache', {})
            if not _bypass_cache and type(path) is str and path in lookup_cache:
                return lookup_cache[path]
            original = _owner.records._path(path)
            key = original
            resolved = self._contained(path, _bypass_cache=_bypass_cache)
            if resolved is not None:
                root_resolved = self.__dict__.get('_inst_root_resolved')
                base = root_resolved[0] if root_resolved is not None else self.root.resolve(strict=True)
                key = resolved.relative_to(base).as_posix()
            key = self.addresses.setdefault(_owner.records.Path(key), key)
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
            with _owner.pass_cache_scope(fresh=True):
                for spelling, key in list(self.aliases.items()):
                    if self.lookup(spelling, _bypass_cache=True) != key:
                        _owner.records._fail(_owner.codec.ReasonCode.FILE_CHANGED, path=spelling, expected=key, actual='lookup target changed')
                for path, data in self.observed.items():
                    if _owner.codec.read_reference_bytes(self.root, path) != data:
                        _owner.records._fail(_owner.codec.ReasonCode.FILE_CHANGED, path=path, expected='same observed original bytes', actual='changed bytes')

        _owner.records._Bytes._contained = fast_contained
        _owner.records._Bytes.lookup = fast_lookup
        _owner.records._Bytes.stable = fast_stable
        _owner.records._Bytes._instance_memo_installed = True
