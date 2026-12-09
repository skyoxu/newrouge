"""Segmented runtime plan authority inspection."""

from __future__ import annotations

from pathlib import Path


def capture_plan_authority(_owner, root, *, run_id, planner, planning_contract, semantic_catalog_ref):
    """Actual source and current campaign facts before any plan/born exists.

    The returned issued object is not execution/admission permission. A saved
    plan is data; prepare_run independently captures these authorities again.
    """
    root = Path(root).absolute()
    run = _owner._homes(root, planner, run_id)
    _owner.require(not _owner.os.path.lexists(run), 'preplan_requires_fresh_namespace')
    source = _owner.capture_source(root, run_id=run_id, planner=planner, planning_contract=planning_contract,
        semantic_catalog_ref=semantic_catalog_ref)
    campaign = _owner._capture_campaign(root)
    facts, registry, entries = _owner._plan_authority_facts(root, run, source, campaign)
    obs, memberships = _owner._plan_authority_observations(root, registry, entries)
    token = _owner._PlanAuthority(_owner._SEAL)
    _owner._PLAN_AUTHORITIES[token] = {'root': root, 'run': run, 'source': source, 'campaign': campaign,
        'observations': obs, 'memberships': memberships, 'data': _owner.wire(facts)}
    _owner.verify_plan_authority(root, token)
    return token


def verify_plan_authority(_owner, root, authority):
    """Fresh close of issued source/raw/membership/epoch/fees; no dict approval."""
    _owner.require(type(authority) is _owner._PlanAuthority and authority.seal is _owner._SEAL
        and authority in _owner._PLAN_AUTHORITIES, 'genuine_preplan_authority_required')
    issued = authority._facts()
    _owner.require(issued['root'] == Path(root).absolute() and not _owner.os.path.lexists(issued['run']), 'same_fresh_preplan_namespace')
    _owner.verify_candidate_context(root, issued['source'])
    _owner._close_campaign(issued['campaign'])
    _owner._verify_plan_pins(issued)
    facts, _, _ = _owner._plan_authority_facts(issued['root'], issued['run'], issued['source'], issued['campaign'])
    _owner.require(_owner.codec.canonical_digest(facts) == _owner.codec.canonical_digest(_owner.codec.strict_json_loads(issued['data'])),
        'preplan_actual_source_funding_time_or_epoch_changed')
    _owner._verify_plan_pins(issued)
    _owner.verify_candidate_context(root, issued['source'])
    _owner._close_campaign(issued['campaign'])
    return _owner.deepcopy(facts)


def _model_bootstrap(_owner, source, runner_script):
    owner = Path(source._policy['source_root'])
    task = Path(_owner.__file__).absolute().parents[3]
    dependencies = _owner._site_package_paths(task)
    _owner.require(_owner._is_official_runner_script(runner_script), 'official_isolated_runner_script')
    runner = str(owner / 'scripts/python' / Path(runner_script).name)
    code = ('import pathlib,sys\nOWNER=pathlib.Path(' + repr(str(owner)) + ');PINS='
        + repr(source._policy['model_source_files']) + '\n' + _owner._SOURCE_BOOT)
    code += '\nsys.path[:0]=' + repr([str(owner / 'scripts/python'), str(owner / 'scripts/sc'), *dependencies]) + '\n'
    code += 'p=pathlib.Path(' + repr(runner) + ');data=source_bytes(p)\nsys.argv=[str(p),*sys.argv[1:]]\n'
    code += 'exec(compile(data,str(p),"exec"),{"__name__":"__main__","__file__":str(p),"__package__":None})\n'
    return code
