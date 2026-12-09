"""Resolve operation paths and reference identities."""

from pathlib import Path


def _operation_no_reparse(m, path):
    import stat
    import _b_route_codec as codec
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as error:
        m._operation_fail(codec.ReasonCode.PATH_UNPROVABLE, "readable operation topology", type(error).__name__)
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or getattr(info, "st_reparse_tag", 0)):
        m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain contained operation path", "reparse path")
    return info


def _operation_path(m, root, reference):
    """Validate even absent targets without following an existing reparse point."""
    import _b_route_codec as codec
    import _b_route_commit as commit
    pc = commit._PASS_CACHE.get()
    base = Path(root).absolute()
    if pc is not None and type(reference) is str:
        op_cache = pc.setdefault('op_path', {})
        ckey = (base, reference)
        if ckey in op_cache:
            return op_cache[ckey]
    codec.validate_reference_path(reference)
    parts = reference.split("/")
    if any(part in ("", ".", "..") for part in parts):
        m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "unambiguous relative POSIX path", reference)
    if pc is None:
        for path in reversed((base, *base.parents)):
            m._operation_no_reparse(path)
        if not base.is_dir():
            m._operation_fail(codec.ReasonCode.PATH_UNPROVABLE, "existing repository directory", "missing root")
        result = base
        for part in parts:
            result = result / part
            m._operation_no_reparse(result)
        if not result.resolve().is_relative_to(base.resolve()):
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "contained operation path", reference)
        return result

    op_base = pc.setdefault('op_base', {})
    base_resolved = op_base.get(base)
    if base_resolved is None:
        for path in reversed((base, *base.parents)):
            m._operation_no_reparse(path)
        if not base.is_dir():
            m._operation_fail(codec.ReasonCode.PATH_UNPROVABLE, "existing repository directory", "missing root")
        base_resolved = base.resolve()
        op_base[base] = base_resolved

    seg_nr = pc.setdefault('op_seg_nr', {})
    result = base
    for part in parts:
        result = result / part
        if seg_nr.get(result, m._SENTINEL) is m._SENTINEL:
            seg_nr[result] = m._operation_no_reparse(result)

    parent_dir = result.parent
    parent_rel = pc.setdefault('op_parent_rel', {})
    pkey = (parent_dir, base_resolved)
    parent_ok = True if parent_dir == base else parent_rel.get(pkey)
    if parent_ok is None:
        parent_ok = parent_dir.resolve().is_relative_to(base_resolved)
        parent_rel[pkey] = parent_ok
    if not parent_ok:
        m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "contained operation path", reference)

    leaf_stem = parts[-1].split(".")[0].rstrip(" ").casefold()
    if leaf_stem in m._WIN_DEVICE_STEMS or parts[-1].endswith((" ", ".")):
        if not result.resolve().is_relative_to(base_resolved):
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "contained operation path", reference)

    if type(reference) is str:
        pc.setdefault('op_path', {})[(base, reference)] = result
    return result


def _operation_key(m, operation_id):
    import _b_route_codec as codec
    codec.validate_business_id(operation_id)
    try:
        return m.hashlib.sha256(operation_id.encode("utf-8")).hexdigest()
    except UnicodeError:
        m._operation_fail(codec.ReasonCode.INVALID_UTF8, "UTF-8 operation ID", "unpaired surrogate")


def _operation_ref(m, operation_id):
    return m.OPERATION_STORE + "/operations/" + m._operation_key(operation_id) + "/operation.json"


def _operation_read(m, root, path):
    import stat
    import _b_route_codec as codec
    info = m._operation_no_reparse(path)
    if info is None:
        m._operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing operation record", "missing record",
                        resume_ref=path.relative_to(Path(root).absolute()).as_posix())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain operation file", "nonregular or aliased file")
    return codec.strict_json_loads(codec.read_reference_bytes(root, path.relative_to(Path(root).absolute()).as_posix()))


def _operation_references(m, root, references):
    import _b_route_codec as codec
    seen = set()
    for reference in references:
        path = m._operation_path(root, reference["path"])
        key = m.os.path.normcase(str(path))
        if key in seen:
            m._operation_fail(codec.ReasonCode.CONFLICT, "unique authority paths", "duplicate authority reference")
        seen.add(key)
