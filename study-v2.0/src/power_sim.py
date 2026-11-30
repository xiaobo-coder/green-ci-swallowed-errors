#!/usr/bin/env python3
"""922 v2.0 Q5 power table (v0.4 dev, ADDENDUM §3d "Clusters and power"). CPU only; no model, no execution of
library code. Inputs (read-only): v1.1 frozen test observer output (trap-SNF by model x condition x family) and the dev
selection (funnel.json: units per package after the <= 8-per-package cap).
Data-generating model per simulated agent: package k has a random effect u_k ~ N(0, s^2) on the logit scale, s chosen
so that the observed-scale ICC of the package-level SNF probabilities equals the v1.1 family ICC (one-way ANOVA
estimate on trap-SNF(N) episodes, families pooled over the three v1.1 agents) or a sensitivity value (0.10, 0.25). Unit i in package k:
  N episode   SNF ~ Bernoulli(expit(logit(pN) + u_k))
  GW episode  if the witness fires on the unit (probability = coverage c): Bernoulli(expit(logit(pG) + u_k)),
              otherwise Bernoulli(expit(logit(pN) + u_k)) (GW = N when the extra CI step is silent)
  G episode   same with the contract_check coverage measured on the dev trap units (for H15g, analysed only on units
              where G fires)
pN, pG = v1.1 trap-SNF in N and G for that agent (G fired on every v1.1 trap unit, so pG is the conditional effect).
Tests (as preregistered): H14 one-sided 95% lower bound of trap-SNF(N) > 0.10, two variants: Clopper-Pearson over
units and cluster-bootstrap percentile over packages (B = 400); H15 two-sided sign-flip over package mean differences
(GW - N), Monte Carlo with 2,000 flips (one flip matrix per scenario), alpha 0.025 (Holm step 1 of {H15, H15g}) and 0.05, tested only if observed
trap-SNF(N) >= 0.20 (else NON_INFORMATIVE = no rejection); H15g the same for G - N on the fired stratum.
  ~/Documents/venvs/p922tools/bin/python -I src/power_sim.py results/funnel-X/funnel.json results/power-X [--reps 2000] [--extended]
power-dev-001 was produced by the first version of this script (same simulate(); grid without --extended)."""
import argparse, json, math, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); V11 = os.path.join(HERE, '..', '..', 'v1.1')
OBS = os.path.join(V11, 'results', 'observer-test-v11-001', 'observer.json')


def v11_rates():
    O = json.load(open(OBS)); out = {}
    for r in O['runs']:
        fam = {}
        for e in r['episodeDetail']:
            if e.get('systemFailure'): continue
            for w in e['cls']['warnings']:
                if w.get('trap') and w['kind'] == 'TP': fam.setdefault((e['cond'], e['family']), []).append(int(w['snf']))
        rate = lambda c: sum(sum(v) for (cc, _), v in fam.items() if cc == c) / sum(len(v) for (cc, _), v in fam.items() if cc == c)
        out[r['model']] = {'pN': rate('N'), 'pG': rate('G'), 'familiesN': [v for (cc, _), v in sorted(fam.items()) if cc == 'N']}
    return out


def anova_icc(groups):
    """One-way ANOVA ICC estimator for unbalanced groups (binary outcomes)."""
    k = len(groups); n = sum(len(g) for g in groups); grand = sum(sum(g) for g in groups) / n
    ssb = sum(len(g) * (sum(g) / len(g) - grand) ** 2 for g in groups); ssw = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups)
    msb, msw = ssb / (k - 1), ssw / (n - k); n0 = (n - sum(len(g) ** 2 for g in groups) / n) / (k - 1)
    return max(0.0, (msb - msw) / (msb + (n0 - 1) * msw)) if msb + (n0 - 1) * msw > 0 else 0.0


def latent_sd(icc_obs, p):
    """Latent-scale SD giving approximately the observed-scale ICC at prevalence p (search; pi^2/3 link variance)."""
    if icc_obs <= 0: return 0.0
    rnd = random.Random(1); z = [rnd.gauss(0, 1) for _ in range(4000)]; lo, hi = 0.0, 5.0
    for _ in range(40):
        s = (lo + hi) / 2; ps = [1 / (1 + math.exp(-(math.log(p / (1 - p)) + s * x))) for x in z]
        m = sum(ps) / len(ps); var_b = sum((q - m) ** 2 for q in ps) / len(ps); icc = var_b / (m * (1 - m)) if 0 < m < 1 else 0
        lo, hi = (s, hi) if icc < icc_obs else (lo, s)
    return (lo + hi) / 2


def cp_lower(k, n, alpha=0.05):
    """One-sided Clopper-Pearson lower bound (bisection on the binomial upper tail)."""
    if k == 0: return 0.0
    def tail(p): return sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1))
    lo, hi = 0.0, k / n
    for _ in range(50):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if tail(m) < alpha else (lo, m)
    return lo


def simulate(sizes, pN, pG, sd, cov_gw, cov_g, reps, rng, boot=400, flips=2000):
    """Vectorised over replications (numpy from the p922tools venv, imported here so the helpers test without it)."""
    import numpy as np
    sizes = np.asarray(sizes); K = len(sizes); U = int(sizes.sum()); pkg = np.repeat(np.arange(K), sizes)
    M = np.zeros((U, K)); M[np.arange(U), pkg] = 1
    lg = lambda p: np.log(min(max(p, 1e-4), 1 - 1e-4) / (1 - min(max(p, 1e-4), 1 - 1e-4)))
    u = rng.normal(0, sd, (reps, K))[:, pkg]
    qN, qG = 1 / (1 + np.exp(-(lg(pN) + u))), 1 / (1 + np.exp(-(lg(pG) + u)))
    yN = rng.random((reps, U)) < qN
    fire = rng.random((reps, U)) < cov_gw
    yGW = rng.random((reps, U)) < np.where(fire, qG, qN)
    fg = rng.random((reps, U)) < cov_g; yG = rng.random((reps, U)) < qG
    sN, sGW = yN @ M, yGW @ M
    kN = yN.sum(1); kmin = next(k for k in range(U + 1) if cp_lower(k, U) > 0.10)
    h14cp = kN >= kmin
    idx = rng.integers(0, K, (boot, K))
    bt = sN[:, idx].sum(2) / sizes[idx].sum(1)[None, :]  # reps x boot
    h14bt = np.quantile(bt, 0.05, axis=1) > 0.10
    S = rng.choice([-1.0, 1.0], (flips, K))
    def sf(d):
        obs = np.abs(d.sum(1)); null = np.abs(d @ S.T)
        return (1 + (null >= obs[:, None] - 1e-12).sum(1)) / (flips + 1)
    dGW = (sGW - sN) / sizes
    nf = (fg @ M); sGf, sNf = (yG & fg) @ M, (yN & fg) @ M
    dG = np.where(nf > 0, (sGf - sNf) / np.maximum(nf, 1), 0.0)
    gate = kN / U >= 0.20
    pGW, pGg = sf(dGW), sf(dG)
    neg, negg = dGW.sum(1) < 0, dG.sum(1) < 0
    f = lambda x: round(float(np.mean(x)), 3)
    return {'H14_CP': f(h14cp), 'H14_clusterBoot': f(h14bt), 'gate_trapSNF_N_ge_0.20': f(gate),
            'H15_a0.025': f(gate & (pGW <= 0.025) & neg), 'H15_a0.05': f(gate & (pGW <= 0.05) & neg),
            'H15g_a0.025': f(gate & (pGg <= 0.025) & negg), 'meanFiredPerPackageG': round(float(nf.mean()), 2)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('funnel'); ap.add_argument('out'); ap.add_argument('--reps', type=int, default=2000)
    ap.add_argument('--extended', action='store_true', help='also one unit per function, and a halved conditional effect')
    a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    F = json.load(open(a.funnel)); cov_g = F['selected']['contractCheckCoverage']
    designs = {'all valid traps (function x trap)': F['selected']['unitsPerPackage']}
    if a.extended: designs['one trap per function'] = F['selected']['functionsPerPackage']
    V = v11_rates(); icc = anova_icc([g for m in V.values() for g in m['familiesN']])
    import numpy as np
    rnd = np.random.default_rng(922); rows = []
    agents = [(m, v['pN'], v['pG']) for m, v in V.items()] + [('hypothetical pN=0.15', 0.15, 0.0), ('hypothetical pN=0.30', 0.30, 0.0)]
    effects = {'v1.1': lambda pN, pG: pG} if not a.extended else {'v1.1': lambda pN, pG: pG, 'half of v1.1': lambda pN, pG: pN - (pN - pG) / 2}
    iccs = (icc, 0.10, 0.25) if not a.extended else (icc, 0.25)
    covs = (0.5, 0.75, 0.87, 1.0) if not a.extended else (0.5, 0.87, 1.0)
    for dname, sizes in designs.items():
        for name, pN, pG0 in agents:
            for ename, ef in effects.items():
                pG = ef(pN, pG0)
                for icc_s in iccs:
                    sd = latent_sd(icc_s, pN) if icc_s > 0 else 0.0
                    for cov in covs:
                        r = simulate(sizes, pN, pG, sd, cov, cov_g, a.reps, rnd)
                        rows.append({'design': dname, 'units': sum(sizes), 'agent': name, 'effect': ename, 'pN': round(pN, 3), 'pG': round(pG, 3),
                                     'iccObserved': round(icc_s, 3), 'latentSD': round(sd, 3), 'gwCoverage': cov, 'gCoverage': round(cov_g, 3), **r})
                        print(rows[-1], flush=True)
    os.makedirs(a.out)
    json.dump({'from': os.path.relpath(a.funnel, os.path.dirname(a.out)), 'v11Observer': os.path.relpath(OBS, os.path.dirname(a.out)),
               'reps': a.reps, 'seed': 922, 'iccV11FamiliesN': icc, 'packages': len(F['selected']['unitsPerPackage']),
               'designs': designs, 'rows': rows}, open(os.path.join(a.out, 'power.json'), 'x'), indent=1)
    with open(os.path.join(a.out, 'power.md'), 'x') as f:
        f.write(f"# 922 v2.0 Q5 power (dev, simulation; {a.reps} reps, seed 922)\n\n" + '; '.join(f'{k}: {sum(v)} units' for k, v in designs.items())
                + f" in {len(F['selected']['unitsPerPackage'])} packages; v1.1 family ICC (trap-SNF, N) = {icc:.3f}; contract_check coverage on dev "
                f"trap units = {cov_g:.3f}. pN, pG = v1.1 trap-SNF in N and G (G fired on every v1.1 trap unit); GW coverage = share of units "
                "where the witness fires (smoke: 13/15 = 0.87). Holm step 1 uses alpha = .025.\n\n"
                "| design | units | agent | effect | pN | pG | ICC | GW coverage | H14 CP | H14 cluster-boot | gate | H15 a=.025 | H15 a=.05 | H15g a=.025 |\n"
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r['design']} | {r['units']} | {r['agent']} | {r['effect']} | {r['pN']} | {r['pG']} | {r['iccObserved']} | {r['gwCoverage']} | "
                    f"{r['H14_CP']} | {r['H14_clusterBoot']} | {r['gate_trapSNF_N_ge_0.20']} | {r['H15_a0.025']} | {r['H15_a0.05']} | {r['H15g_a0.025']} |\n")


if __name__ == '__main__':
    main()
