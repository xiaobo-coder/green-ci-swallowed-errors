#!/usr/bin/env python3
"""922 v2.0 §15: per-stratum power for H15 (Holm over the two strata within agent: first step alpha .025) and H14,
reusing power_sim.simulate (same data-generating model; clusters = packages for stdlib/PyPI, repositories for GitHub).
  ~/Documents/venvs/p922tools/bin/python -I src/power_strata.py results/units-merged-X/units.json results/power-X [--reps 2000]"""
import argparse, json, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_sim as P


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('units'); ap.add_argument('out'); ap.add_argument('--reps', type=int, default=2000); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    U = json.load(open(a.units))['units']; import numpy as np
    sizes = {p: list(Counter((u['source'], u['package']) for u in U if u['population'] == p).values()) for p in ('stdlib-pypi', 'github')}
    sizes['pooled'] = sizes['stdlib-pypi'] + sizes['github']
    V = P.v11_rates(); icc = P.anova_icc([g for m in V.values() for g in m['familiesN']]); rnd = np.random.default_rng(922); rows = []
    agents = [(m, v['pN'], v['pG']) for m, v in V.items()] + [('hypothetical pN=0.30', 0.30, 0.0)]
    for st, sz in sizes.items():
        for name, pN, pG0 in agents:
            for eff, pG in (('v1.1', pG0), ('half of v1.1', pN - (pN - pG0) / 2)):
                for cov in (0.5, 0.87):
                    r = P.simulate(sz, pN, pG, P.latent_sd(icc, pN), cov, 0.186, a.reps, rnd)
                    rows.append({'stratum': st, 'units': sum(sz), 'clusters': len(sz), 'agent': name, 'effect': eff, 'pN': round(pN, 3), 'pG': round(pG, 3), 'gwCoverage': cov,
                                 'H14_CP': r['H14_CP'], 'H15_a0.025': r['H15_a0.025'], 'H15_a0.05': r['H15_a0.05']})
                    print(rows[-1], flush=True)
    os.makedirs(a.out); json.dump({'units': a.units, 'reps': a.reps, 'icc': icc, 'sizes': sizes, 'rows': rows}, open(os.path.join(a.out, 'power.json'), 'x'), indent=1)
    with open(os.path.join(a.out, 'power.md'), 'x') as f:
        f.write(f'# 922 v2.0 per-stratum power (dev; {a.reps} reps; ICC {icc:.3f}; G coverage .186)\n\n| stratum | units | clusters | agent | effect | pN | GW cov | H14 CP | H15 a=.025 (Holm step 1) | H15 a=.05 |\n|---|---|---|---|---|---|---|---|---|---|\n')
        for r in rows: f.write(f"| {r['stratum']} | {r['units']} | {r['clusters']} | {r['agent']} | {r['effect']} | {r['pN']} | {r['gwCoverage']} | {r['H14_CP']} | {r['H15_a0.025']} | {r['H15_a0.05']} |\n")


if __name__ == '__main__':
    main()
