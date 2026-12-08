"""Segmented runtime campaign accounting."""

from __future__ import annotations

from pathlib import Path


def _funding(_owner, root, planner, run_dir, campaign):
    _owner._close_campaign(campaign)
    registry, entries = _owner._registry_entries(root)
    own = (Path(run_dir).absolute() / 'run.json').relative_to(root).as_posix()
    rows = list(campaign.cap_rows if planner == 'capability' else campaign.mvg_rows)
    total_other = 0
    evidence = []
    pending = []
    for name, entry in entries.items():
        state = _owner.value(root, name)
        _owner.require(state.get('schema_version') == _owner.RUN and state.get('segmented_campaign') == _owner.CAMPAIGN, 'registered_same_campaign_run')
        history = _owner._history(root, entry, state)
        pending.extend(history['pending_publications'])
        if name == own:
            continue
        calls = state['capability_selection']['calls']
        _owner.require(type(state['capability_selection']['total_invocations']) is int
            and len(calls) == state['capability_selection']['total_invocations'], 'actual_sibling_charge_count')
        charged = history.get('charged_or_pending_calls', len(calls))
        _owner.require(type(charged) is int and charged >= len(calls), 'original_pending_encumbrance_count')
        total_other += charged
        if entry['planner'] == planner:
            rows.extend(_owner.deepcopy(calls))
            rows.extend(_owner.deepcopy(row['row']) for row in history['reservations'] if row['row']['number'] > len(calls))
        evidence.append(_owner.ref_for(name, _owner.RUN, _owner.raw(root, name)))
    lineages = {}
    for row in rows:
        for lineage in _owner._rows_lineages(row):
            lineages[lineage] = lineages.get(lineage, 0) + 1
    before = campaign.base_global + len(campaign.mvg_rows) + total_other
    _owner.require(before >= 78 and before <= 290 and len(rows) <= _owner.PROFILE[planner][1], 'retained_actual_campaign_or_profile_exhausted')
    funding = {'schema_version': 'newrouge.story25-native-funding.v1', 'paid_or_unknown_before_run': before,
        'campaign_limit': 290, 'subsequent_full_reservation': 0, 'maximum_native_charges': 290 - before,
        'released': 0, 'retained_profile_calls': len(rows), 'retained_lineage_calls': lineages,
        'pending_encumbrances': list({r['journal_ref']: r for r in pending}.values()),
        'profile_evidence': [_owner.ref_for(_owner._OLD_CAP + '/run.json', campaign.obs.json(_owner._OLD_CAP + '/run.json')['schema_version'],
            campaign.obs.files[_owner._OLD_CAP + '/run.json']), _owner.ref_for(_owner._OLD_MVG + '/run.json', campaign.obs.json(_owner._OLD_MVG + '/run.json')['schema_version'],
            campaign.obs.files[_owner._OLD_MVG + '/run.json']), *evidence]}
    return funding, rows, registry, entries


def _activity(_owner, row):
    outcome, request = row.get('outcome') or {}, row.get('request_identity') or {}
    elapsed = outcome.get('active_elapsed_seconds')
    if elapsed is None:
        elapsed = request.get('timeout_sec')
    _owner.require(type(elapsed) in {int, float} and _owner.math.isfinite(elapsed) and elapsed >= 0,
        'unknown_model_time_requires_original_requested_timeout')
    return elapsed


def _retained_time(_owner, rows):
    total, lineages = 0, {}
    for row in rows:
        elapsed = _owner._activity(row)
        total += elapsed
        for lineage in _owner._rows_lineages(row):
            lineages[lineage] = lineages.get(lineage, 0) + elapsed
    return {'total_active_seconds': total, 'lineage_active_seconds': lineages}


def _metadata_members(_owner, root, relative, pattern):
    directory = _owner.path(root, relative, missing=True)
    if not directory.exists():
        return None
    _owner.require(directory.is_dir(), 'original_preplan_metadata_directory')
    result = []
    for item in sorted(directory.iterdir()):
        name = item.relative_to(root).as_posix()
        checked = _owner.path(root, name)
        _owner.require(checked.is_file() and _owner.re.fullmatch(pattern, item.name), 'original_preplan_metadata_member')
        result.append(name)
    return result
