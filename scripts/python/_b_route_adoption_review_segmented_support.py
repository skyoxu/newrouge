"""Adoption review segmented support."""

from __future__ import annotations


def _is_saved_segmented_adoption(_owner, root, subject):
    return _owner.path(root, _owner.location(subject['operation_id']) + '/segmented-plan.json').is_file()


def _assert_segmented_adoption_path_capacity(_owner, root, operation_id, plan):
    if root is None:
        return
    home = _owner.location(operation_id)
    for seg in plan['segments']:
        sid = seg['segment_id']
        probe = _owner.path(root, f"{home}/s/{sid}/w/o.json." + 'f' * 32 + '.gemini-stream.stderr.txt')
        code_units = len(str(probe).encode('utf-16-le')) // 2
        _owner.require(code_units <= 259,
                {'maximum_utf16_path_code_units': 259},
                {'path': str(probe), 'utf16_code_units': code_units},
                _owner.codec.ReasonCode.UNSAFE_PATH)


def segmented_support_names(_owner, subject):
    plan = _owner.build_segmented_adoption_plan(subject)
    names = ['subject.json', 'segmented-plan.json']
    for seg in plan['segments']:
        sid = seg['segment_id']
        names.extend([
            f's/{sid}/w/p.txt',
            f's/{sid}/w/s.json',
            f's/{sid}/req.txt',
            f's/{sid}/exec.json',
            f's/{sid}/w/o.json',
        ])
    return names


def adoption_review_artifacts(_owner, subject, *, root):
    if not _owner.segmented_adoption_required(subject):
        return {
            'subject.json': _owner.raw(subject),
            'w/prompt.txt': _owner.prompt(subject).encode('utf-8'),
            'w/schema.json': _owner.raw(_owner.verdict_schema(subject)),
            'request.txt': _owner.request_payload(subject).encode('utf-8'),
        }
    plan = _owner.build_segmented_adoption_plan(subject)
    _owner._assert_segmented_adoption_path_capacity(root, subject['operation_id'], plan)
    artifacts = {
        'subject.json': _owner.raw(subject),
        'segmented-plan.json': _owner.raw(plan['plan_record']),
    }
    for seg in plan['segments']:
        sid = seg['segment_id']
        artifacts[f's/{sid}/w/p.txt'] = seg['prompt_bytes']
        artifacts[f's/{sid}/w/s.json'] = seg['schema_bytes']
        artifacts[f's/{sid}/req.txt'] = seg['request_bytes']
    return artifacts
