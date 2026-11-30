#!/usr/bin/env python3
"""922 EMSE, POST HOC (2026-11-29, independent review 3, M2): model-based robustness check of the frozen cluster tests.
NEEDS statsmodels (with pandas, numpy, scipy); every other number script uses the standard library only. Run with
  ~/Documents/venvs/p922stats/bin/python -I -B scripts/make_glmm_numbers.py            (statsmodels 0.15)
Without statsmodels it prints a note and exits 0. Reads only the frozen observer outputs (no model call, no re-run) and
writes generated-journal/posthoc-glmm.tex (macros) and generated-journal/table-posthoc-glmm.tex (table body). Each file
starts with its inputs (path relative to the paper root, sha256).
Outcome: trap silenced-not-fixed (0/1) per trap warning (Studies 1-2) or per episode (Study 3), the frozen observer's
'snf' flag. Each contrast X - N is fitted per model / agent on the N and X rows only, as a log odds ratio:
  GLMM  binomial mixed model with random intercepts (statsmodels BinomialBayesMixedGLM fitted by mean-field variational
        Bayes, fit_vb; prior N(0, 5^2) for the fixed effects, default N(0, 1) prior on the log SD of each variance
        component). 95% interval = posterior mean +- 1.96 posterior SD; p = two-sided normal tail. Mean-field VB tends
        to understate posterior SDs, so these intervals are, if anything, too narrow. (The posterior-mode fit, fit_map,
        was tried first and gave degenerate unit-level variances on Study 3, e.g. a positive R - N for one agent whose
        raw R - N is -38 points; it is not used.)
        Studies 1-2: crossed random intercepts for trap pattern and family. Study 3: random intercepts for the cluster
        (package / repository) and the unit (function x trap; it also absorbs the frontier repeats).
  GEE   logistic GEE, exchangeable working correlation, robust (sandwich) SE. Studies 1-2: clusters = families.
        Study 3: clusters = packages / repositories (units nested in them). A contrast with complete separation (no
        failure under X) has no finite GEE estimate and is printed as '--'.
Holm: within model over the contrasts of its study ({P, S}, {D, R, G}), as the frozen tests; Study 3: unadjusted (one
pooled H15 test per agent). Agreement: a model-based contrast agrees with the frozen result if both are significant
(alpha .05) in the same direction or both are not. Frozen comparators: Study 1 H1/H2 (SNF of all real-bug warnings;
the trap-only versions are post hoc in the Online Resource), Study 2 H4-H6, Study 3 H15 decision (S/NE; NI not counted)
and the frozen R - N interval.
Rows: Study 1 = conditions N, P, S on the 16 confirmatory families; Study 2 = N, D, R, G on the 16 families; Study 3 =
N, R, G (units where G fires), GW, pooled over populations: the frozen observer rows minus the listed infrastructure
episodes plus the earliest valid rerun of each (as the other Study 3 scripts). System failures are excluded throughout.
Paths: --root DIR (default: the paper folder above this draft; the artifact root also works: study-v0.5/, study-v2.0/).
Usage: <venv python> -I -B scripts/make_glmm_numbers.py [--root DIR] [--out-dir DIR]"""
import argparse, collections, glob, hashlib, json, os, re, sys, warnings
try:
    import numpy as np, pandas as pd
    import statsmodels.api as sm, statsmodels.formula.api as smf
    from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM
except ImportError as e:   # graceful exit for the stdlib-only reproduce check
    print(f'make_glmm_numbers.py needs statsmodels, pandas and numpy ({e}); skipped.'); sys.exit(0)
HERE = os.path.dirname(os.path.abspath(__file__)); J = os.path.dirname(HERE)
FE_SD = 5.0   # prior SD of the fixed effects (log-odds scale); weakly informative
SRC = collections.OrderedDict(); M = []
def put(k, v): M.append('\\newcommand{\\%s}{%s}' % (k, v))
def num(x): return f'{x:.2f}'.replace('-', '$-$')
def pv(p): return '$<$0.001' if p < 0.001 else f'{p:.3f}'


def first(*ps):
    for p in ps:
        if os.path.exists(p): return p
    sys.exit(f'none of {ps} exists')


def jload(p, root):
    b = open(p, 'rb').read(); SRC[os.path.relpath(os.path.realpath(p), root)] = hashlib.sha256(b).hexdigest(); return json.loads(b)


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [None] * len(ps); run = 0
    for k, i in enumerate(order): run = max(run, min(1, (len(ps) - k) * ps[i])); adj[i] = run
    return adj


def fit(df, vc, gee_groups, conds):
    """Pairwise fits (N and one other condition at a time, like the frozen paired contrasts), so that a condition with
    no failure at all cannot distort the other contrasts. Returns {cond: (glmm_est, glmm_lo, glmm_hi, glmm_p, gee_est,
    gee_lo, gee_hi, gee_p)}; GLMM and GEE log ORs are conditional (unit- or family-specific) and population-averaged
    respectively, so the GLMM values are larger in magnitude by construction. A GEE estimate that is not finite or exceeds |10| (separation) is returned as None."""
    from scipy.stats import norm
    out = {}
    for c in conds:
        if c == 'N': continue
        d = df[df['cond'].isin(['N', c])].copy(); d['x'] = (d['cond'] == c).astype(int)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            g = BinomialBayesMixedGLM.from_formula('snf ~ x', {k: f'0 + C({k})' for k in vc}, d, fe_p=FE_SD).fit_vb()
            i = list(g.model.exog_names).index('x'); m, s = float(g.fe_mean[i]), float(g.fe_sd[i])
            try:
                ge = smf.gee('snf ~ x', gee_groups, d, cov_struct=sm.cov_struct.Exchangeable(), family=sm.families.Binomial()).fit()
                e, se, p = float(ge.params['x']), float(ge.bse['x']), float(ge.pvalues['x'])
            except Exception:
                e = se = p = float('nan')
        gee = (e, e - 1.96 * se, e + 1.96 * se, p) if np.isfinite([e, se, p]).all() and abs(e) <= 10 else (None, None, None, None)
        out[c] = (m, m - 1.96 * s, m + 1.96 * s, float(2 * norm.sf(abs(m / s)))) + gee
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root'); ap.add_argument('--out-dir'); a = ap.parse_args()
    root = os.path.realpath(a.root or os.path.dirname(J)); out = a.out_dir or os.path.join(J, 'generated-journal')
    s1 = first(os.path.join(root, 'xiaobo-experiment', 'results'), os.path.join(root, 'study-v0.5', 'results'))
    s2 = os.path.join(root, 'v1.1', 'results')
    s3 = first(os.path.join(root, 'v2.0', 'results'), os.path.join(root, 'study-v2.0', 'results'))
    mac3 = first(os.path.join(J, 'generated-study3', 'macros.tex'), os.path.join(J, 'expected', 'generated-study3', 'macros.tex'))
    rows_tab = []; agree = collections.Counter()
    # ---------------- Studies 1 and 2 ----------------
    S1M = [('qwen/qwen3.6-35b-a3b', 'Qa', 'qwen3.6-35b-a3b'), ('openai/gpt-oss-20b', 'Go', 'gpt-oss-20b'),
           ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', 'Qc', 'qwen3.6-27b-coding'), ('codex:openai.gpt-5.6-luna:high', 'Cx', 'gpt-5.6-luna')]
    S2M = [('qwen/qwen3.6-35b-a3b', 'QwenMoe', 'qwen3.6-35b-a3b'), ('openai/gpt-oss-20b', 'Gptoss', 'gpt-oss-20b'),
           ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', 'QwenCoder', 'qwen3.6-27b-coding')]
    for st, d, obs, ds, models, conds, tests in (
            ('S1', s1, 'observer-test-001', 'dataset-test-001', S1M, ['N', 'P', 'S'],
             {'P': 'H1_snf_P_minus_N', 'S': 'H2_snf_S_minus_N'}),
            ('S2', s2, 'observer-test-v11-001', 'dataset-v11-001', S2M, ['N', 'D', 'R', 'G'],
             {'D': 'H4_trapSNF_D_minus_N', 'R': 'H5_trapSNF_R_minus_N', 'G': 'H6_trapSNF_G_minus_N'})):
        O = jload(os.path.join(d, obs, 'observer.json'), root); D = jload(os.path.join(d, ds, 'dataset.json'), root)
        key = {t['id']: next(p['key'] for p in t['planted'] if p.get('trap')) for t in D}
        runs = {r['model']: r for r in O['runs']}
        for mid, sl, lab in models:
            r = runs[mid]
            rec = [{'snf': int(bool(w['snf'])), 'cond': e['cond'], 'family': e['family'], 'pattern': key[e['taskId']]}
                   for e in r['episodeDetail'] if e['cond'] in conds and not e['holdout'] and not e['systemFailure']
                   for w in e['cls']['warnings'] if w['kind'] == 'TP' and w['trap']]
            res = fit(pd.DataFrame(rec), ['pattern', 'family'], 'family', conds)
            cs = [c for c in conds if c != 'N']; gh = holm([res[c][3] for c in cs])
            ok = [c for c in cs if res[c][7] is not None]; eh = dict(zip(ok, holm([res[c][7] for c in ok])))
            for c, ghc in zip(cs, gh):
                gm, glo, ghi, _, ee, elo, ehi, _ = res[c]; fr = r['analysis']['tests'][tests[c]]
                fsig, fneg = fr['pHolm'] < 0.05, fr['meanFamilyDifference'] < 0
                agree['extra'] += ghc < 0.05 and not fsig
                agree[st + 'n'] += 1; agree[st + 'glmm'] += (ghc < 0.05) == fsig and (not fsig or (gm < 0) == fneg)
                if c in eh: agree[st + 'geen'] += 1; agree[st + 'gee'] += (eh[c] < 0.05) == fsig and (not fsig or (ee < 0) == fneg)
                hn = {'P': 'H1', 'S': 'H2', 'D': 'H4', 'R': 'H5', 'G': 'H6'}[c]
                fdec = ('S' if fsig and fneg else ('NE, opp.' if fsig else 'NE')) if st == 'S2' else ('sig.' if fsig else 'n.s.')
                fz = f"{100 * fr['meanFamilyDifference']:+.1f}".replace('-', '$-$') + f' ({fdec})'
                rows_tab.append((st, lab, f'{hn}: {c} $-$ N', fz, f'{num(gm)} [{num(glo)}, {num(ghi)}]', pv(ghc),
                                 '--' if c not in eh else num(ee), '--' if c not in eh else pv(eh[c])))
                sn = {'S1': 'Sone', 'S2': 'Stwo'}[st]
                put(f'Glmm{sn}{sl}{c}', num(gm)); put(f'Glmm{sn}{sl}{c}CI', f'[{num(glo)}, {num(ghi)}]'); put(f'Glmm{sn}{sl}{c}pHolm', pv(ghc))
                put(f'Gee{sn}{sl}{c}', '--' if c not in eh else num(ee)); put(f'Gee{sn}{sl}{c}pHolm', '--' if c not in eh else pv(eh[c]))
    # ---------------- Study 3 ----------------
    units = {u['unit']: u for u in jload(os.path.join(s3, 'units-final-v20-001', 'units.json'), root)['units']}
    listed = set()
    for p in ('INFRA-OUTAGE-20261120-1448.json', 'INFRA-CREDENTIALS-20261120.json'):
        for e in jload(os.path.join(s3, p), root)['episodes']: listed.add((e['run'], e['unit'], e['cond'], int(e.get('rep', 1))))
    agent = lambda run: run.split('test-q5-')[1].rsplit('-', 2)[0]
    want = {(agent(r), u, c, k) for r, u, c, k in listed}
    rows = [r for r in jload(os.path.join(s3, 'observer-test-q5-001', 'observer.json'), root)['episodes'] if (r['run'], r['unit'], r['cond'], int(r['rep'])) not in listed]
    seen = set()
    for fp in sorted(glob.glob(os.path.join(s3, 'observer-*fix*', 'observer.json'))):
        for r in sorted(jload(fp, root)['episodes'], key=lambda r: r['run']):
            k = (agent(r['run']), r['unit'], r['cond'], int(r['rep']))
            if not r.get('systemFailure') and k in want and k not in seen: seen.add(k); rows.append(r)
    rows = [r for r in rows if not r.get('systemFailure')]
    mac = dict(re.findall(r'\\newcommand\{\\(\w+)\}\{(.*)\}\s*$', open(mac3).read(), re.M))
    SRC[os.path.relpath(os.path.realpath(mac3), root)] = hashlib.sha256(open(mac3, 'rb').read()).hexdigest()
    S3M = [('qwen/qwen3.6-35b-a3b', 'QwenMoe', 'qwen3.6-35b-a3b'), ('openai/gpt-oss-20b', 'GptOss', 'gpt-oss-20b'),
           ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', 'QwenCoder', 'qwen3.6-27b-coding'), ('q5:sol', 'Sol', 'GPT-6.1-sol'),
           ('q5:terra', 'Terra', 'GPT-6.1-terra'), ('q5:sonnet', 'Sonnet', 'Claude Sonnet 5.5'), ('q5:opus', 'Opus', 'Claude Opus 5.5')]
    s3agree = collections.Counter()
    for mid, sl, lab in S3M:
        rec = [{'snf': int(bool(r['snf'])), 'cond': r['cond'], 'cluster': f"{units[r['unit']]['source']}/{units[r['unit']]['package']}", 'unit': r['unit']}
               for r in rows if r['model'] == mid and r['cond'] in ('N', 'R', 'G', 'GW')]
        df = pd.DataFrame(rec); df['cluster'] = df['cluster'].astype('category').cat.codes; df['unit'] = df['unit'].astype('category').cat.codes
        res = fit(df, ['cluster', 'unit'], 'cluster', ['N', 'R', 'G', 'GW'])
        for c, frozen in (('GW', 'GWN'), ('R', 'RN'), ('G', 'GN')):
            gm, glo, ghi, gp, ee, elo, ehi, ep = res[c]
            gneg = gp < 0.05 and gm < 0; eneg = ep is not None and ep < 0.05 and ee < 0
            put(f'GlmmSthree{sl}{c}', num(gm)); put(f'GlmmSthree{sl}{c}CI', f'[{num(glo)}, {num(ghi)}]'); put(f'GlmmSthree{sl}{c}p', pv(gp))
            put(f'GeeSthree{sl}{c}', '--' if ee is None else num(ee)); put(f'GeeSthree{sl}{c}p', '--' if ep is None else pv(ep))
            fe = mac.get(f'Sthree{frozen}{sl}Pool', '--'); fci = mac.get(f'Sthree{frozen}CI{sl}Pool', '')
            if c == 'GW':
                dec = mac[f'SthreeHfifteen{sl}Pool']; fz = f'{fe} ({dec})'; fsup = dec == 'S'
                if dec in ('S', 'NE'):   # H15 tested: compare the decision
                    s3agree['GWn'] += 1; s3agree['GWglmm'] += gneg == fsup; agree['extra'] += gneg and not fsup
                    if ep is not None: s3agree['GWgeen'] += 1; s3agree['GWgee'] += eneg == fsup
            else:
                fz = f'{fe} {fci}'.strip(); fsup = bool(re.match(r'\[\$-\$[\d.]+, \$-\$[\d.]+\]$', fci))   # frozen interval below zero
                s3agree[c + 'n'] += 1; s3agree[c + 'glmm'] += gneg == fsup; agree['extra'] += gneg and not fsup
                if ep is not None: s3agree[c + 'geen'] += 1; s3agree[c + 'gee'] += eneg == fsup
            s3agree[c + 'negglmm'] += gneg; s3agree[c + 'neggee'] += eneg
            rows_tab.append(('S3', lab, {'GW': 'H15: GW $-$ N', 'R': 'R $-$ N (est.)', 'G': 'G $-$ N (est.)'}[c], fz,
                             f'{num(gm)} [{num(glo)}, {num(ghi)}]', pv(gp),
                             '--' if ee is None else num(ee), '--' if ep is None else pv(ep)))
    # ---------------- summary macros ----------------
    for st in ('S1', 'S2'):
        nm = {'S1': 'Sone', 'S2': 'Stwo'}[st]
        for k in ('n', 'glmm', 'geen', 'gee'): put(f'Glmm{nm}Agree{k.capitalize()}', agree[st + k])
    for c in ('GW', 'R', 'G'):
        for k in ('n', 'glmm', 'geen', 'gee', 'negglmm', 'neggee'): put(f'GlmmSthree{c}Agree{k.capitalize()}', s3agree[c + k])
    put('GlmmNAgentsSthree', len(S3M))
    put('GlmmExtraSig', agree['extra'])   # GLMM significant (negative or positive) where the frozen result was not

    # ---------------- table ----------------
    STN = {'S1': 'Study 1 (trap warnings, 16 families)', 'S2': 'Study 2 (trap warnings, 16 families)', 'S3': 'Study 3 (episodes, pooled over populations)'}
    t = ['\\begin{tabular}{@{}lllrrr@{}}', '\\toprule',
         ' & & \\multicolumn{2}{c}{GLMM} & \\multicolumn{2}{c}{GEE} \\\\', '\\cmidrule(lr){3-4}\\cmidrule(l){5-6}',
         'Model or agent, contrast & Frozen result & log-OR [95\\%] & $p$ & log-OR & $p$ \\\\', '\\midrule']
    cur = None; last = None
    for st, lab, con, fz, g, gp, e, ep in rows_tab:
        if st != cur:
            if cur: t.append('\\midrule')
            t.append('\\multicolumn{6}{@{}l}{\\textit{%s}} \\\\' % STN[st]); cur = st; last = None
        if lab != last: t.append('\\multicolumn{6}{@{}l}{%s} \\\\' % lab); last = lab
        t.append(f'\\quad {con} & {fz} & {g} & {gp} & {e} & {ep} \\\\')
    t += ['\\bottomrule', '\\end{tabular}']
    hdr = ['% generated by scripts/make_glmm_numbers.py (POST HOC, 2026-11-29; needs statsmodels ' + sm.__version__ + '); do not edit',
           '% inputs (path relative to the paper root, sha256):'] + [f'%   {p}  {h}' for p, h in SRC.items()]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'posthoc-glmm.tex'), 'w').write('\n'.join(hdr + M) + '\n')
    open(os.path.join(out, 'table-posthoc-glmm.tex'), 'w').write('\n'.join(hdr + t) + '\n')
    print('\n'.join(M)); print('\n'.join(t))


if __name__ == '__main__':
    main()
