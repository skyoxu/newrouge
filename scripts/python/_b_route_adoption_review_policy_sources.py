"""Adoption review policy sources."""

from __future__ import annotations

from _b_route_adoption_review_policy_host_files import POLICY_HOST_FILES
from _b_route_adoption_review_policy_workflow_files import POLICY_WORKFLOW_FILES


def policy_identity(_owner):
    return _owner.policy_observations()[0]


def policy_observations(_owner):
    """Return the original identity and pins from the very same byte reads."""
    import _b_route_schema_resources as resources
    names = POLICY_HOST_FILES + POLICY_WORKFLOW_FILES
    resolved_paths = {name: _owner._script_file(name) for name in names}
    intent_path = _owner._repo_root() / 'docs/planning/b-route/schemas/commit-intent.schema.json'
    historical_authority = _owner._script_file('qualified-historical-owner-authority.v1.json')
    v3_authority = _owner._script_file('qualified-historical-owner-authority.v2.json')

    # Always live bytes: policy identity is a pure digest over exact file bytes.
    for name, file_path in resolved_paths.items():
        _owner.require(file_path.is_file(), 'pinned policy owner module exists', name)
    sources = {name: _owner.codec.raw_digest(file_path.read_bytes()) for name, file_path in resolved_paths.items()}
    schemas = {name: _owner.codec.raw_digest(data) for name, data in resources.resources(auxiliary=True)}
    intent_digest = _owner.codec.raw_digest(intent_path.read_bytes())
    historical_authority_digest = _owner.codec.raw_digest(historical_authority.read_bytes())
    v3_authority_digest = _owner.codec.raw_digest(v3_authority.read_bytes())
    identity = _owner.codec.canonical_digest({'python': _owner.sys.version, 'sources': sources,
        'schemas': {**schemas, 'commit-intent.schema.json': intent_digest},
        'host_resources': {'qualified-historical-owner-authority.v1.json': historical_authority_digest,
            'qualified-historical-owner-authority.v2.json': v3_authority_digest}})
    files = {str(file_path): digest for name, file_path in resolved_paths.items() for digest in (sources[name],)}
    files.update({str(resources.DIRECTORY / (name + '.schema.json')): digest for name, digest in schemas.items()})
    files[str(intent_path)] = intent_digest
    files[str(historical_authority)] = historical_authority_digest
    files[str(v3_authority)] = v3_authority_digest
    return identity, files
