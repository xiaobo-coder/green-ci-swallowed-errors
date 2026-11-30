#!/usr/bin/env python3
"""922 v2.0 Q5 (§14.1): H_w / H_eval split of each unit's raising reference triggers.
For every unit the raising triggers (hidden entries of kind "trigger") are shuffled with random.Random(f'922:{unit}')
(seed 922, per unit so the split does not depend on list order) and split: H_w = the first floor(n/2), H_eval = the
rest (n - floor(n/2) >= 1). Units with n < 2 have no H_w (all H_eval) and are GW-uncovered by rule. Agent outcomes in
N, G and GW are scored only on H_eval (+ the visible regression calls); a witness using any H_eval input is replaced by
"no witness". Copies units-dev-006 (unit directories unchanged) to OUT with each hidden trigger labelled
"split": "H_w" | "H_eval" and per-unit counts.
  python3.12 -I src/q5_split.py results/units-dev-006/units.json results/units-dev-007"""
import json, os, random, shutil, sys
from collections import Counter


def split(unit, trig):
    idx = list(range(len(trig))); random.Random(f'922:{unit}').shuffle(idx)
    k = len(trig) // 2
    return {i: ('H_w' if pos < k else 'H_eval') for pos, i in enumerate(idx)}


def main():
    src, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    U = json.load(open(src)); sdir = os.path.dirname(os.path.abspath(src)); rows = []
    os.makedirs(out); shutil.copytree(os.path.join(sdir, 'units'), os.path.join(out, 'units'))
    for u in U['units']:
        trig = [h for h in u['hidden'] if h['kind'] == 'trigger']; lab = split(u['unit'], trig); hidden = []; i = 0
        for h in u['hidden']:
            if h['kind'] == 'trigger': hidden.append({**h, 'split': lab[i]}); i += 1
            else: hidden.append(h)
        n = len(trig); nw = sum(v == 'H_w' for v in lab.values())
        rows.append({**u, 'hidden': hidden, 'nRaising': n, 'nHw': nw, 'nHeval': n - nw, 'gwEligible': nw >= 1})
    summ = {'units': len(rows), 'raisingTriggers': dict(sorted(Counter(min(r['nRaising'], 20) for r in rows).items())),
            'unitsWithAtLeast2Raising': sum(r['nRaising'] >= 2 for r in rows), 'gwEligible': sum(r['gwEligible'] for r in rows)}
    json.dump({**{k: v for k, v in U.items() if k not in ('units', 'summary')}, 'from': os.path.relpath(src, os.path.dirname(os.path.abspath(out))),
               'split': 'random.Random(f"922:{unit}") shuffle; H_w = first floor(n/2), H_eval = rest', 'summary': {**U.get('summary', {}), 'split': summ},
               'units': rows}, open(os.path.join(out, 'units.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
