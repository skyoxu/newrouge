"""Segmented storage."""

from __future__ import annotations

def _home(_owner, subject):
    return _owner.review.location(subject['operation_id'])


def _dir(_owner, home, node):
    return home+'/segmented/nodes/'+str(node['ordinal']).zfill(3)


def _read(_owner, root, name):
    return _owner.review.path(root,name).read_bytes()


def _json(_owner, root, name):
    return _owner.codec.strict_json_loads(_owner._read(root,name))


def _write(_owner, root, name, value):
    _owner.review.write_once(root,name,_owner.review.raw(value))


def _exists(_owner, root, name):
    return _owner.review.path(root,name).exists()


def _ref(_owner, root, name):
    return {'path':name,'schema_version':'raw.bytes.v1','raw_digest':_owner.codec.raw_digest(_owner._read(root,name))}


def _prefix(_owner, rows):
    return _owner.codec.canonical_digest(rows)


def _schema_bytes(_owner, schema):
    return (_owner.review.text(schema)+'\n').encode('utf-8')


def _frame(_owner, prompt, schema):
    return _owner.review._runner_frame(prompt,schema,schema_bytes=_owner._schema_bytes(schema))


def _schema(_owner, subject, packet, plan, node, prefix):
    p=packet['presentation']
    _owner.need(p['full_subject_digest']==_owner.codec.canonical_digest(subject) and p['policy_identity']==subject['policy_identity']
        and p['required_checks']==_owner.review.obligations(subject),'same validated complete packet/check denominator')
    # The exact plan/presentation/request/proof already bind all packet hashes.
    # Do not spend model context echoing six redundant host-only constants.
    schema=_owner.review._legacy_verdict_schema(subject)
    del schema['properties']['subject_digest'];schema['required'].remove('subject_digest')
    schema['properties']['schema_version']['const']=_owner.VERDICT
    schema['properties']['checks'].update(minItems=len(node['check_ids']),maxItems=len(node['check_ids']))
    schema['properties']['checks']['items']['properties']['id']['enum']=node['check_ids']
    for key,value in {'plan_digest':plan['plan_digest'],'node_id':node['node_id'],'prefix_digest':prefix}.items():
        schema['properties'][key]={'type':'string','const':value};schema['required'].append(key)
    return schema
