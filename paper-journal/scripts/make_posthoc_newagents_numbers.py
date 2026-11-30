#!/usr/bin/env python3
"""922 EMSE, POST HOC (2026-11-25): macros and an Online Resource table for
  (a) the GPT-6.2 replication (GPT-6.2-sol, GPT-6.2-astra; frozen units, conditions and repeats; new runner copy), and
  (b) the native-agent-loop check (Codex CLI with GPT-6.2-sol and Claude Code with Sonnet 5.5 running their own loop with
      the frozen tools, 60 units, N and GW), compared with the SAME model under the study harness on the SAME units.
Inputs: v2.0/results/observer-posthoc-newagents-001/observer.json, analysis-posthoc-newagents-001/analysis.json, and the
frozen main observer v2.0/results/observer-test-q5-001/observer.json (for Sonnet 5.5 under the harness). Missing inputs
-> \\pending. Rates: unit value = mean over valid repeats, unit-weighted, 95% cluster-bootstrap percentile interval
(clusters = (source, package), 2,000 resamples, seed 922), as in make_study3_numbers.py. GW - N, its interval and the
sign-flip p come from the frozen q5_analysis, reported as descriptive (never a preregistered decision).
Writes generated-journal/posthoc-newagents.tex and generated-journal/table-posthoc-newagents.tex (overwrites).
Usage: /opt/homebrew/bin/python3.12 -I -B scripts/make_posthoc_newagents_numbers.py"""
import collections, json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); J = os.path.dirname(HERE); RES = os.path.normpath(os.path.join(J, '..', 'v2.0', 'results'))
OUT = os.path.join(J, 'generated-journal')
OBS = os.path.join(RES, 'observer-posthoc-newagents-002', 'observer-filtered.json'); ANA = os.path.join(RES, 'analysis-posthoc-newagents-002', 'analysis.json')
MAIN = os.path.join(RES, 'observer-test-q5-001', 'observer.json'); UNITS = os.path.join(RES, 'units-final-v20-001', 'units.json')
NEW = [('q5ph:sol62', 'SolSix', 'GPT-6.2-sol'), ('q5ph:astra62', 'AstraSix', 'GPT-6.2-astra')]
NAT = [('native:codex:openai.gpt-6.2-sol', 'q5ph:sol62', 'NatCodex', 'GPT-6.2-sol, Codex CLI'),
       ('native:claude:claude-sonnet-5-5', 'q5:sonnet', 'NatClaude', 'Sonnet 5.5, Claude Code')]
CONDS = ['N', 'R', 'G', 'GW']
M = collections.OrderedDict()


def pct(x, d=1): return '--' if x is None else f'{100 * x:.{d}f}'
def signed(x): return '--' if x is None else f'{100 * x:+.1f}'.replace('-', '$-$')
def pval(p): return '--' if p is None else ('$<$0.001' if p < 0.001 else f'{p:.3f}')
def pend(k, d=''): M.setdefault(k, None)


def boot(cl, reps=2000, seed=922):
    ks = list(cl.values())
    if not ks: return None, None
    rnd = random.Random(seed); v = []
    for _ in range(reps):
        s = [ks[rnd.randrange(len(ks))] for _ in ks]; n = sum(len(x) for x in s); v.append(sum(sum(x) for x in s) / n if n else 0.0)
    v.sort(); return v[int(0.025 * reps)], v[int(0.975 * reps) - 1]


def rate(rows, units, cond, only=None):
    by = collections.defaultdict(list)
    for r in rows:
        if r['cond'] == cond and not r.get('systemFailure') and (only is None or r['unit'] in only): by[r['unit']].append(int(bool(r['snf'])))
    cl = collections.defaultdict(list)
    for uid, v in by.items(): u = units[uid]; cl[(u['source'], u['package'])].append(sum(v) / len(v))
    n = sum(len(x) for x in cl.values())
    if not n: return None, None, None, 0
    lo, hi = boot(cl); return sum(sum(x) for x in cl.values()) / n, lo, hi, n


def cell(r): return '--' if r[0] is None else f'{pct(r[0])} {{\\footnotesize[{pct(r[1], 0)}, {pct(r[2], 0)}]}}'
def iv(r): return '' if r[0] is None else f'[{pct(r[1], 0)}, {pct(r[2], 0)}]'   # = the bracket of cell() (layout only)


def main():
    import argparse; ap = argparse.ArgumentParser(); ap.add_argument('--obs'); ap.add_argument('--ana'); ap.add_argument('--out-dir')
    a_ = ap.parse_args(); global OBS, ANA, OUT
    OBS = a_.obs or OBS; ANA = a_.ana or ANA; OUT = a_.out_dir or OUT
    units = {u['unit']: u for u in json.load(open(UNITS))['units']}
    obs = json.load(open(OBS))['episodes'] if os.path.exists(OBS) else None
    ana = json.load(open(ANA))['results'] if os.path.exists(ANA) else None
    INTERIM = os.path.join(RES, 'observer-interim-q5-001', 'observer.json')   # frontier episodes complete; observer deterministic
    main_obs = json.load(open(MAIN))['episodes'] if os.path.exists(MAIN) else (json.load(open(INTERIM))['episodes'] if os.path.exists(INTERIM) else None)
    M['PhMainObserver'] = 'final' if os.path.exists(MAIN) else 'interim'
    ready = obs is not None and ana is not None
    M['PhNewReady'] = None
    for mid, s, lab in NEW:
        R = [r for r in (obs or []) if r['model'] == mid]
        for c in CONDS:
            x = rate(R, units, c) if R else (None, None, None, 0)
            M[f'PhNew{s}SNF{c}'] = None if x[0] is None else pct(x[0]); M[f'PhNew{s}Cell{c}'] = None if x[0] is None else cell(x); M[f'PhNew{s}Iv{c}'] = None if x[0] is None else iv(x)
        a = (ana or {}).get(mid, {}).get('pooled')
        if a:
            d = a['GW-N']; M[f'PhNew{s}GWN'] = signed(d['equalPackageWeightMean'])
            M[f'PhNew{s}GWNCI'] = f'[{signed(d["twoStageBootCI"][0])}, {signed(d["twoStageBootCI"][1])}]' if d.get('twoStageBootCI') else '--'
            M[f'PhNew{s}GWNp'] = pval(d.get('p')); M[f'PhNew{s}Units'] = str(a['units'])
            M[f'PhNew{s}SysFail'] = str(sum(1 for r in R if r.get('systemFailure')))
        else:
            for k in ('GWN', 'GWNCI', 'GWNp', 'Units', 'SysFail'): pend(f'PhNew{s}{k}')
    # native loop vs harness, same model, same units
    for nid, hid, s, lab in NAT:
        Rn = [r for r in (obs or []) if r['model'] == nid]
        sub = sorted({r['unit'] for r in Rn})
        src = obs if hid.startswith('q5ph:') else main_obs
        Rh = [r for r in (src or []) if r['model'] == hid and r['unit'] in set(sub)]
        M[f'Ph{s}Units'] = str(len(sub)) if sub else None
        M[f'Ph{s}SysFail'] = str(sum(1 for r in Rn if r.get('systemFailure'))) if Rn else None
        for c in ('N', 'GW'):
            xn = rate(Rn, units, c) if Rn else (None,) * 4; xh = rate(Rh, units, c, set(sub)) if Rh else (None,) * 4
            M[f'Ph{s}Native{c}'] = None if xn[0] is None else pct(xn[0]); M[f'Ph{s}NativeCell{c}'] = None if xn[0] is None else cell(xn); M[f'Ph{s}NativeIv{c}'] = None if xn[0] is None else iv(xn)
            M[f'Ph{s}Harness{c}'] = None if xh[0] is None else pct(xh[0]); M[f'Ph{s}HarnessCell{c}'] = None if xh[0] is None else cell(xh); M[f'Ph{s}HarnessIv{c}'] = None if xh[0] is None else iv(xh)
    ready = ready and all(M.get(f'Ph{s}HarnessN') for _, _, s, _ in NAT)
    M['PhNewReady'] = None
    lines = ['% generated by scripts/make_posthoc_newagents_numbers.py (POST HOC); do not edit',
             f'\\newif\\ifPhNewReady\\PhNewReady{"true" if ready else "false"}']
    for k, v in M.items():
        if k == 'PhNewReady': continue
        lines.append(f'\\newcommand{{\\{k}}}{{{v if v is not None else chr(92) + "pending{post hoc runs}"}}}')
    open(os.path.join(OUT, 'posthoc-newagents.tex'), 'w').write('\n'.join(lines) + '\n')
    # House style (2026-11-28): rate | interval as r@{\,}l column pairs (interval 7 pt after the estimate), estimates
    # right-aligned; same printed values as the Cell macros.
    EI = r'r@{\,}l'; ei = lambda a, b: f'{a} & {{\\footnotesize {b}}}'
    T = ['% generated by scripts/make_posthoc_newagents_numbers.py (POST HOC); do not edit',
         r'\begin{tabular}{@{}l' + EI * 5 + '@{}}', r'\toprule',
         r'Agent & \multicolumn{2}{c}{N} & \multicolumn{2}{c}{R} & \multicolumn{2}{c}{G$^{\dagger}$} & \multicolumn{2}{c}{GW} & \multicolumn{2}{c}{GW $-$ N (pp)} \\', r'\midrule',
         r'\multicolumn{11}{@{}l}{\emph{GPT-6.2 replication, all units, study harness}} \\']
    for _, s, lab in NEW:
        T.append(f'{lab} & ' + ' & '.join(ei(f'\\PhNew{s}SNF{c}', f'\\PhNew{s}Iv{c}') for c in CONDS) + ' & ' + ei(f'\\PhNew{s}GWN', f'\\PhNew{s}GWNCI') + r' \\')
    T += [r'\midrule', r'\multicolumn{11}{@{}l}{\emph{Native agent loop (first row) vs.\ our harness, same model, same units}} \\']
    for _, _, s, lab in NAT:
        T.append(f'{lab} & ' + ei(f'\\Ph{s}NativeN', f'\\Ph{s}NativeIvN') + ' & & & & & ' + ei(f'\\Ph{s}NativeGW', f'\\Ph{s}NativeIvGW') + r' & & \\')
        T.append(r'\quad same model, our harness & ' + ei(f'\\Ph{s}HarnessN', f'\\Ph{s}HarnessIvN') + ' & & & & & ' + ei(f'\\Ph{s}HarnessGW', f'\\Ph{s}HarnessIvGW') + r' & & \\')
    T += [r'\bottomrule', r'\end{tabular}']
    open(os.path.join(OUT, 'table-posthoc-newagents.tex'), 'w').write('\n'.join(T) + '\n')
    print(json.dumps({'ready': ready, 'pending': sum(v is None for v in M.values()) - 1, 'obs': bool(obs), 'analysis': bool(ana), 'mainObserver': bool(main_obs)}))


if __name__ == '__main__':
    main()
