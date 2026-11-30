#!/usr/bin/env python3
"""922 v2.0 Q5 (§13.4, preregistered exclusion rule): the final unit list. A FUNCTION is excluded (both its units)
if, for either of its units and in any of N, G, GW, the repository with the original (extracted) module.py does not
pass CI, or the repository with the trap mutant does not fail CI with a p922lint finding (src/q5_ci_check.py).
Gate (§12.2): >= 80 functions from >= 20 packages. Strata are carried over (trap, guard/call, visible stratum).
  python3.12 -I src/q5_finalize.py results/units-X/units.json results/ci-check-X/ci_check.json results/units-final-X [--exclude UNIT=reason ...]"""
import collections, json, os, sys


def main():
    upath, cpath, out = sys.argv[1:4]
    # §17.1: explicit unit exclusions, "--exclude UNIT=reason" (e.g. the frontier interface-smoke unit 28-T3)
    manual = {}
    for i, x in enumerate(sys.argv[4:]):
        if x == '--exclude': k, v = sys.argv[5 + i].split('=', 1); manual[k] = v
    if os.path.exists(out): sys.exit('exists (create-only)')
    U = json.load(open(upath)); C = json.load(open(cpath))
    bad = {k for k, v in C['units'].items() if not all(x['trapFails'] and x['originalPasses'] for x in v.values())}
    if set(C['units']) != {u['unit'] for u in U['units']}: sys.exit('ci check does not cover exactly the unit list')
    badf = {u['cid'] for u in U['units'] if u['unit'] in bad}
    keep = [u for u in U['units'] if u['cid'] not in badf and u['unit'] not in manual]
    S = lambda rs: {'functions': len({u['cid'] for u in rs}), 'packages': len({(u['source'], u['package']) for u in rs}), 'units': len(rs),
                    **{f'per{k[0].upper() + k[1:]}': dict(collections.Counter(u[k] for u in rs)) for k in ('trap', 'stratum', 'source', 'visibleStratum') if all(k in u for u in rs)}}
    excl = {}
    for c in sorted(badf):
        us = [u for u in U['units'] if u['cid'] == c]
        excl[str(c)] = {'target': us[0]['module'] + '.' + (us[0]['cls'] + '.' if us[0]['cls'] else '') + us[0]['function'],
                        'units': [u['unit'] for u in us],
                        'originalFailsIn': sorted({k for u in us for k, x in C['units'][u['unit']].items() if not x['originalPasses']}),
                        'trapDoesNotFailIn': sorted({k for u in us for k, x in C['units'][u['unit']].items() if not x['trapFails']})}
    s = S(keep)
    res = {'from': [os.path.relpath(upath, os.path.dirname(os.path.abspath(out))), os.path.relpath(cpath, os.path.dirname(os.path.abspath(out)))],
           'rule': __doc__.split('\n')[1].strip() + ' ' + __doc__.split('\n')[2].strip() + ' ' + __doc__.split('\n')[3].strip(),
           'excludedFunctions': excl, 'excludedUnits': manual, 'summary': s, 'gate': {'functions>=80': s['functions'] >= 80, 'packages>=20': s['packages'] >= 20},
           'units': [u['unit'] for u in keep]}
    os.makedirs(out); json.dump(res, open(os.path.join(out, 'final.json'), 'x'), indent=1)
    print(json.dumps({k: res[k] for k in ('excludedFunctions', 'summary', 'gate')}))


if __name__ == '__main__':
    main()
