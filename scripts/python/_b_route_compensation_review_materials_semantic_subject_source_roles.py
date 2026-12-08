"""Semantic subject source roles."""

from __future__ import annotations

def _assign_declared_semantic_source_roles(_owner, raw, role, formal):
    def read(name):
        _owner.require(name in raw, 'complete declared semantic source', name)
        return raw[name]

    def contracts():
        return {name: data for name, data in raw.items()
                if name.startswith('Game.Core/Contracts/') and name.endswith('.cs')}

    for record_path, document in formal.items():
        for locator in _owner.records._walk(document):
            if set(locator) != {'owner', 'ref', 'files'}:
                continue
            _owner.require(locator['owner'] in _owner.OWNERS, 'registered semantic source owner', locator['owner'])
            resolved = _owner.resolve_owned_ref(locator, read_bytes=read, contract_sources=contracts)
            for name in resolved:
                # Semantic use wins even when the same exact path is an
                # original owner's valid protocol/support artifact.
                role(name, 'semantic:declared_source', owner=locator['owner'], ref=locator['ref'], source=record_path)
                if locator['owner'] == 'source_manifest':
                    manifest = _owner.codec.strict_json_loads(raw[name])
                    if type(manifest) is dict and type(manifest.get('sources')) is list:
                        for source in manifest['sources']:
                            _owner.require(type(source) is dict and type(source.get('path')) is str
                                    and type(source.get('sha256')) is str,
                                    'known source-manifest entry owner', name)
                            source_name, expected = source['path'], source['sha256']
                            expected = expected if expected.startswith('sha256:') else 'sha256:' + expected
                            _owner.require(_owner.codec.raw_digest(read(source_name)) == expected,
                                    'exact manifest source bytes', source_name)
                            role(source_name, 'semantic:manifest_source', owner='source_manifest', ref=name, source=record_path)
