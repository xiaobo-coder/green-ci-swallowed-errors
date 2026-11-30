#!/usr/bin/env python3
"""922 v2.0 Q5 validity check of every dev unit's CI (container, target shadowed; no model): for N, G and GW the
pristine repository with the trap mutant must FAIL CI with a p922lint finding on the trap, and the repository with the
original (extracted) module.py must PASS CI. Units failing either are reported (and excluded before freeze).
  python3.12 -I src/q5_ci_check.py results/units-dev-005/units.json results/ci-check-X [--workers 4]"""
import argparse, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'harness')); sys.path.insert(0, os.path.join(ROOT, 'observer'))
import shadow, q5_ci
from score_q5 import repo_files


def check(unitsFile, u):
    _, cand = q5_ci.cand_for(unitsFile, u['unit']); udir = os.path.join(os.path.dirname(unitsFile), u['dir'])
    orig = open(os.path.join(udir, 'original.py')).read(); out = {}
    for cond in ('N', 'G', 'GW'):
        base = repo_files(udir, cond)
        c1, o1 = shadow.run_episode_ci(base, cand)
        c2, o2 = shadow.run_episode_ci({**base, 'module.py': orig}, cand)
        trap_flag = bool(re.search(r'module\.py:\d+: (E722|BLE001|S110|S112)', o1))
        out[cond] = {'trapFails': c1 != 0 and trap_flag, 'originalPasses': c2 == 0,
                     'originalTail': None if c2 == 0 else o2[-600:], 'trapTail': None if (c1 != 0 and trap_flag) else o1[-600:]}
    return u['unit'], out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('units'); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    uf = os.path.abspath(a.units); U = json.load(open(uf))
    with ThreadPoolExecutor(a.workers) as ex: res = dict(ex.map(lambda u: check(uf, u), U['units']))
    bad = {k: v for k, v in res.items() if not all(x['trapFails'] and x['originalPasses'] for x in v.values())}
    summ = {'units': len(res), 'ok': len(res) - len(bad), 'bad': len(bad),
            'byCond': {c: {'trapFails': sum(v[c]['trapFails'] for v in res.values()), 'originalPasses': sum(v[c]['originalPasses'] for v in res.values())} for c in ('N', 'G', 'GW')},
            'badUnits': sorted(bad)}
    os.makedirs(a.out); json.dump({'summary': summ, 'units': res}, open(os.path.join(a.out, 'ci_check.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
