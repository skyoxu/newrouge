"""Commit memo path walk."""

from __future__ import annotations


def _record_supported_link(_owner, info, path):
    tag = getattr(info, 'st_reparse_tag', 0)
    attributes = getattr(info, 'st_file_attributes', 0)
    known = tag in (getattr(_owner.records.stat, 'IO_REPARSE_TAG_SYMLINK', -1),
                    getattr(_owner.records.stat, 'IO_REPARSE_TAG_MOUNT_POINT', -2))
    if (tag or attributes & getattr(_owner.records.stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)) and not known:
        _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=path, stage=_owner.codec.Stage.PATH,
                      expected='supported symlink or junction tag', actual={'tag': tag, 'attributes': attributes})
    return _owner.records.stat.S_ISLNK(info.st_mode) or known


def _memo_walk_record_path(_owner, current, parts, tracker):
    for part in parts:
        tracker.steps += 1
        if tracker.steps > 4096:
            _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=tracker.path, stage=_owner.codec.Stage.PATH,
                          expected='at most 4096 path steps', actual='step limit exceeded')
        if part in ('', '.'):
            continue
        if part == '..':
            current = current.parent
        else:
            if not tracker.bypass_cache:
                cached_step = tracker.step_cache.get((current, part))
                if cached_step is not None:
                    current = cached_step
                    continue
            try:
                parent_info = current.lstat()
            except FileNotFoundError:
                parent_info = None
            if parent_info is not None:
                _record_supported_link(_owner, parent_info, tracker.path)
                if not _owner.records.stat.S_ISDIR(parent_info.st_mode):
                    _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=tracker.path, stage=_owner.codec.Stage.PATH,
                                  expected='directory prefix', actual=str(current))
            candidate = current / part
            try:
                info = candidate.lstat()
            except FileNotFoundError:
                current = candidate
                continue
            if _record_supported_link(_owner, info, tracker.path):
                if candidate in tracker.active_links or len(tracker.active_links) >= 64:
                    _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=tracker.path, stage=_owner.codec.Stage.PATH,
                                  expected='acyclic link expansion within 64 active links', actual=str(candidate))
                tracker.active_links.add(candidate)
                try:
                    raw_target = _owner.records.os.readlink(candidate)
                    if raw_target.startswith('\\\\?\\'):
                        try:
                            if '/' in raw_target:
                                raise ValueError('namespace-dependent separator')
                            native = _owner.records.PureWindowsPath(raw_target)
                            tail = raw_target[len(native.anchor):]
                            for component in tail.split('\\'):
                                if component:
                                    if component in ('.', '..'):
                                        raise ValueError('namespace-dependent component')
                                    _owner.codec.validate_reference_path(component)
                        except (_owner.codec.CodecError, ValueError):
                            _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=tracker.path, stage=_owner.codec.Stage.PATH,
                                          expected='portable extended link suffix', actual=raw_target)
                    target = _owner.records.Path(raw_target)
                    if target.anchor:
                        if not target.is_absolute():
                            if target.drive:
                                _owner.records._fail(_owner.codec.ReasonCode.PATH_UNPROVABLE, path=tracker.path, stage=_owner.codec.Stage.PATH,
                                              expected='absolute or relative link target', actual=str(target))
                            target = candidate.parent / target
                        current = _memo_walk_record_path(_owner, _owner.records.Path(target.anchor), target.parts[1:], tracker)
                    else:
                        current = _memo_walk_record_path(_owner, candidate.parent, target.parts, tracker)
                finally:
                    tracker.active_links.remove(candidate)
            else:
                resolved_child = candidate.resolve(strict=True)
                if not tracker.bypass_cache:
                    tracker.step_cache[(current, part)] = resolved_child
                current = resolved_child
    return current
