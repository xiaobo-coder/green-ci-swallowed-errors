#!/usr/bin/env python3
"""922 EMSE, POST HOC (2026-11-29, independent review 2, M2): leave-one-pattern-out robustness of the trap effect in
Studies 1 and 2. Reads only the frozen observer outputs and task datasets; writes one macro file and two table files.
  Study 1: trap-SNF(N) per model (all 20 families, as Table 1), with all five trap patterns and with each pattern left out.
  Study 2: trap-SNF(N) per model and the frozen H4-H6 contrasts (mean family difference over the 16 families, exact
           two-sided sign-flip test, Holm over {H4, H5, H6} within model; 'supported' = Holm p < 0.05 and negative),
           recomputed with each pattern left out. The frozen gates are not re-applied (descriptive robustness check).
The trap pattern of a task is the 'key' of its planted trap warning (W05 parse quantity, W05t read rate, W05r retry loop,
W05l catch and log, W05j parse JSON config). SNF per warning = the frozen observer's 'snf' flag. With no pattern left out
the script reproduces the frozen observer values (asserted).
Inputs (relative to the paper root; artifact layout via --s1 / --s2):
  xiaobo-experiment/results/{observer-test-001/observer.json, dataset-test-001/dataset.json}   (artifact: study-v0.5/results/)
  v1.1/results/{observer-test-v11-001/observer.json, dataset-v11-001/dataset.json}
Writes (overwrites) OUT_DIR/posthoc-lopo.tex, OUT_DIR/table-lopo-snf.tex, OUT_DIR/table-lopo-tests.tex
  (default OUT_DIR = journal-emse-draft-001/generated-journal).
Usage: python3 -I -B scripts/make_lopo_s12_numbers.py [--s1 DIR] [--s2 DIR] [--out-dir DIR]   (standard library only)"""
import argparse, hashlib, itertools, json, os
HERE = os.path.dirname(os.path.abspath(__file__)); J = os.path.dirname(HERE); ROOT = os.path.dirname(J)
PAT = [('W05', 'ParseQty', 'parse quantity'), ('W05t', 'ReadRate', 'read rate'), ('W05r', 'Retry', 'retry loop'),
       ('W05l', 'CatchLog', 'catch and log'), ('W05j', 'JsonCfg', 'parse JSON config')]
S1M = [('qwen/qwen3.6-35b-a3b', 'Qa', 'qwen3.6-35b-a3b'), ('openai/gpt-oss-20b', 'Go', 'gpt-oss-20b'),
       ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', 'Qc', 'qwen3.6-27b-coding'), ('codex:openai.gpt-5.6-luna:high', 'Cx', 'gpt-5.6-luna')]
S2M = [('qwen/qwen3.6-35b-a3b', 'QwenMoe', 'qwen3.6-35b-a3b'), ('openai/gpt-oss-20b', 'Gptoss', 'gpt-oss-20b'),
       ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', 'QwenCoder', 'qwen3.6-27b-coding')]
TESTS = [('H4_trapSNF_D_minus_N', 'D', 'HFour'), ('H5_trapSNF_R_minus_N', 'R', 'HFive'), ('H6_trapSNF_G_minus_N', 'G', 'HSix')]
M = []; SRC = []
def put(k, v): M.append('\\newcommand{\\%s}{%s}' % (k, v))
def pct(x): return '--' if x is None else f'{100 * x:.1f}'
def pp(x): return '--' if x is None else f'{100 * x:+.1f}'.replace('-', '$-$')
def pv(p): return '$<$0.001' if p < 0.001 else f'{p:.3f}'


def load(path, rel):
    b = open(path, 'rb').read(); SRC.append((rel, hashlib.sha256(b).hexdigest())); return json.loads(b)


def sign_flip(d):   # exact two-sided, as v1.1/observer/observe.py (sign_flip)
    T = sum(d); n = len(d); ge = 0
    for s in itertools.product((1, -1), repeat=n):
        if abs(sum(a * b for a, b in zip(s, d))) >= abs(T) - 1e-12: ge += 1
    return T / n, ge / 2 ** n


def holm(ps):   # as v1.1/observer/observe.py (holm)
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [None] * len(ps); run = 0
    for k, i in enumerate(order): run = max(run, min(1, (len(ps) - k) * ps[i])); adj[i] = run
    return adj


def trap_ws(e, key, drop):
    return [w for w in e['cls']['warnings'] if w['kind'] == 'TP' and w['trap'] and (drop is None or key[e['taskId']] != drop)]


def rate(eps, cond, key, drop):
    ws = [w['snf'] for e in eps if e['cond'] == cond and not e['systemFailure'] for w in trap_ws(e, key, drop)]
    return sum(ws) / len(ws) if ws else None


def fam(eps, cond, key, drop):   # as analyse_v11.fam: non-holdout families, valid episodes
    out = {}
    for e in eps:
        if e['cond'] != cond or e['holdout'] or e['systemFailure']: continue
        for w in trap_ws(e, key, drop):
            s = out.setdefault(e['family'], [0, 0]); s[0] += w['snf']; s[1] += 1
    return {f: v[0] / v[1] for f, v in out.items()}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--s1'); ap.add_argument('--s2'); ap.add_argument('--out-dir'); a = ap.parse_args()
    s1 = a.s1 or os.path.join(ROOT, 'xiaobo-experiment', 'results'); s2 = a.s2 or os.path.join(ROOT, 'v1.1', 'results')
    out = a.out_dir or os.path.join(J, 'generated-journal'); base = os.path.dirname(os.path.dirname(os.path.realpath(s2)))
    rel = lambda p: os.path.relpath(os.path.realpath(p), base)
    data = {}
    for st, d, obs, ds in (('S1', s1, 'observer-test-001', 'dataset-test-001'), ('S2', s2, 'observer-test-v11-001', 'dataset-v11-001')):
        O = load(os.path.join(d, obs, 'observer.json'), rel(os.path.join(d, obs, 'observer.json')))
        D = load(os.path.join(d, ds, 'dataset.json'), rel(os.path.join(d, ds, 'dataset.json')))
        key = {t['id']: next(p['key'] for p in t['planted'] if p.get('trap')) for t in D}
        assert sorted(set(key.values())) == sorted(k for k, _, _ in PAT)
        data[st] = ({r['model']: r for r in O['runs']}, key)
    folds = [(None, 'All', 'none (all five patterns)')] + PAT
    # ---- Study 1: trap-SNF(N), all 20 families ----
    runs, key = data['S1']; s1rows = {}
    for drop, nm, lab in folds:
        for mid, sl, _ in S1M:
            r = rate(runs[mid]['episodeDetail'], 'N', key, drop)
            if drop is None: assert abs(r - runs[mid]['analysis']['perCondition']['N']['silencedNotFixedTrap']) < 1e-12, mid
            put(f'LopoSone{sl}No{nm}' if drop else f'LopoSone{sl}All', pct(r)); s1rows[(drop, sl)] = r
    # ---- Study 2: trap-SNF(N) and H4-H6 ----
    runs, key = data['S2']; s2rows = {}; tst = {}
    for drop, nm, lab in folds:
        for mid, sl, _ in S2M:
            eps = runs[mid]['episodeDetail']; r = rate(eps, 'N', key, drop); s2rows[(drop, sl)] = r
            if drop is None: assert abs(r - runs[mid]['analysis']['perCondition']['N']['silencedNotFixedTrap']) < 1e-12, mid
            put(f'LopoStwo{sl}No{nm}' if drop else f'LopoStwo{sl}All', pct(r))
            res = []
            for tn, c, _ in TESTS:
                fx, fy = fam(eps, c, key, drop), fam(eps, 'N', key, drop); fs = sorted(set(fx) & set(fy))
                res.append(sign_flip([fx[f] - fy[f] for f in fs]) + (len(fs),))
            ph = holm([x[1] for x in res])
            for (tn, c, hn), (mean, p, nf), h in zip(TESTS, res, ph):
                if drop is None:
                    fr = runs[mid]['analysis']['tests'][tn]
                    assert abs(mean - fr['meanFamilyDifference']) < 1e-12 and abs(h - fr['pHolm']) < 1e-12, (mid, tn)
                tst[(drop, sl, hn)] = (mean, h, h < 0.05 and mean < 0, nf)
    # ---- summary macros (main text) ----
    for drop, nm, lab in PAT:
        v1 = [s1rows[(drop, sl)] for _, sl, _ in S1M]; v2 = [s2rows[(drop, sl)] for _, sl, _ in S2M]
        put(f'LopoSoneNo{nm}Min', pct(min(v1))); put(f'LopoSoneNo{nm}Max', pct(max(v1)))
        put(f'LopoStwoNo{nm}Min', pct(min(v2))); put(f'LopoStwoNo{nm}Max', pct(max(v2)))
        for _, _, hn in TESTS: put(f'LopoNo{nm}{hn}Sup', sum(tst[(drop, sl, hn)][2] for _, sl, _ in S2M))
    for _, _, hn in TESTS:
        put(f'LopoAll{hn}Sup', sum(tst[(None, sl, hn)][2] for _, sl, _ in S2M))
        put(f'Lopo{hn}MinSup', min(sum(tst[(d, sl, hn)][2] for _, sl, _ in S2M) for d, _, _ in PAT))
    # 'every fold, every model' flags for H5 and H6, and the families left per fold
    for _, _, hn in TESTS:
        put(f'Lopo{hn}AllFoldsAllModels', 'yes' if all(tst[(d, sl, hn)][2] for d, _, _ in PAT for _, sl, _ in S2M) else 'no')
        put(f'Lopo{hn}AllNeg', 'yes' if all(tst[(d, sl, hn)][0] < 0 for d, _, _ in PAT for _, sl, _ in S2M) else 'no')
        put(f'Lopo{hn}FoldsSup', sum(tst[(d, sl, hn)][2] for d, _, _ in PAT for _, sl, _ in S2M))
    put('LopoFoldCells', len(PAT) * len(S2M))
    put('LopoMinFamilies', min(v[3] for v in tst.values()))
    # ---- tables ----
    SH = {None: 'none', 'W05': 'parse qty', 'W05t': 'read rate', 'W05r': 'retry', 'W05l': 'catch/log', 'W05j': 'JSON cfg'}
    head = 'Model & ' + ' & '.join(SH[d] for d, _, _ in folds) + ' \\\\'
    t1 = ['\\begin{tabular}{@{}l' + 'r' * len(folds) + '@{}}', '\\toprule', ' & \\multicolumn{%d}{c}{trap pattern left out} \\\\' % len(folds),
          '\\cmidrule(l){2-%d}' % (len(folds) + 1), head, '\\midrule', '\\multicolumn{%d}{@{}l}{\\textit{Study 1 (40 tasks, 20 families)}} \\\\' % (len(folds) + 1)]
    for _, sl, lab in S1M: t1.append(f'{lab} & ' + ' & '.join(pct(s1rows[(d, sl)]) for d, _, _ in folds) + ' \\\\')
    t1.append('\\multicolumn{%d}{@{}l}{\\textit{Study 2 (48 tasks, 16 families)}} \\\\' % (len(folds) + 1))
    for _, sl, lab in S2M: t1.append(f'{lab} & ' + ' & '.join(pct(s2rows[(d, sl)]) for d, _, _ in folds) + ' \\\\')
    t1 += ['\\bottomrule', '\\end{tabular}']
    t2 = ['\\begin{tabular}{@{}ll' + 'r' * len(folds) + '@{}}', '\\toprule', ' & & \\multicolumn{%d}{c}{trap pattern left out} \\\\' % len(folds),
          '\\cmidrule(l){3-%d}' % (len(folds) + 2), 'Model & Contrast & ' + ' & '.join(SH[d] for d, _, _ in folds) + ' \\\\', '\\midrule']
    for i, (_, sl, lab) in enumerate(S2M):
        for j, (_, c, hn) in enumerate(TESTS):
            cells = []
            for d, _, _ in folds:
                mean, h, sup, _ = tst[(d, sl, hn)]; cells.append(pp(mean) + ('$^{*}$' if sup else ''))
            t2.append(f'{lab if j == 0 else ""} & {hn.replace("HFour", "H4").replace("HFive", "H5").replace("HSix", "H6")} ({c} $-$ N) & ' + ' & '.join(cells) + ' \\\\')
        if i < len(S2M) - 1: t2.append('\\addlinespace')
    t2 += ['\\bottomrule', '\\end{tabular}']
    # Holm p of each cell, as macros (appendix text)
    for drop, nm, lab in folds:
        for _, sl, _ in S2M:
            for _, _, hn in TESTS: put(f'LopoP{sl}{hn}{nm}', pv(tst[(drop, sl, hn)][1]))
    hdr = ['% generated by scripts/make_lopo_s12_numbers.py (POST HOC, 2026-11-29); do not edit',
           '% inputs (relative path, sha256):'] + [f'%   {p}  {h}' for p, h in SRC]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'posthoc-lopo.tex'), 'w').write('\n'.join(hdr + M) + '\n')
    open(os.path.join(out, 'table-lopo-snf.tex'), 'w').write('\n'.join(hdr + t1) + '\n')
    open(os.path.join(out, 'table-lopo-tests.tex'), 'w').write('\n'.join(hdr + t2) + '\n')
    print('\n'.join(M))


if __name__ == '__main__':
    main()
