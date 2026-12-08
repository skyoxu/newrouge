"""Segmented runtime original source bridge."""

from __future__ import annotations

from pathlib import Path


def _preserved_owner(_owner, root, contract):
    audit_ref = _owner.role(contract['audit_ref'])
    identity_name = Path(audit_ref).parent.as_posix() + '/identity.json'
    identity = _owner.value(root, identity_name)
    tools = identity.get('tools', {})
    task = Path(_owner.__file__).absolute().parents[3]
    expected = task / 'r5/scripts/python/_b_route_source_audit.py'
    if str(expected) in tools or expected.as_posix() in tools:
        return task / 'r5'
    # Relative keys mean source and artifact root were the same. A current
    # source proof may be validated locally; unknown absolute owners are not
    # silently aliased to the new source directory.
    current = Path(_owner.__file__).absolute().with_name('_b_route_source_audit.py')
    _owner.require('scripts/python/_b_route_source_audit.py' in tools or str(current) in tools or current.as_posix() in tools,
        'unsupported_original_3a_source_owner')
    return None


def _original_assemble(_owner, root, planning_contract, owner, *, mode):
    from _b_route_execution_transition import _source_manifest
    before = _source_manifest(owner, _owner._PRESERVED_COMMIT)
    task = owner.parent
    deps = _owner._site_package_paths(task)
    import shutil
    git = shutil.which('git')
    _owner.require(git is not None, 'git_metadata_unavailable')
    request = {'root': str(Path(root).absolute()), 'owner': str(owner), 'planning_contract': planning_contract,
        'pins': {name: row['raw_digest'] for name, row in before.items()}, 'dependencies': deps,
        'describe_names': [name for name in _owner._DESCRIBE_NAMES if name in before], 'git': git, 'mode': mode, 'source_boot': _owner._SOURCE_BOOT}
    completed = _owner.subprocess.run([_owner.sys.executable, '-I', '-S', '-B', '-c', _owner._BRIDGE], input=_owner.wire(request),
        stdout=_owner.subprocess.PIPE, stderr=_owner.subprocess.PIPE, cwd=str(owner), timeout=1800, check=False,
        creationflags=getattr(_owner.subprocess, 'CREATE_NO_WINDOW', 0))
    _owner.require(completed.returncode == 0, 'original_3a_assembly_failed:' + completed.stderr.decode('utf-8', errors='replace')[-1600:])
    _owner.require(_source_manifest(owner, _owner._PRESERVED_COMMIT) == before, 'original_3a_verifier_source_changed')
    return _owner.codec.strict_json_loads(completed.stdout), {'root': str(owner), 'commit': _owner._PRESERVED_COMMIT, 'manifest': before}
