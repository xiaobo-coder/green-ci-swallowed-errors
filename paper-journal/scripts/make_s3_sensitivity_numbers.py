#!/usr/bin/env python3
"""922 EMSE draft: Study 3 descriptive / sensitivity numbers requested in review -> generated-journal/s3-sensitivity.tex.
Reads only. Rows = observer output minus the listed infrastructure episodes plus the earliest valid rerun of each.
  (a) H14 lower bounds Bonferroni-adjusted across agents (one-sided, alpha .05/k), same bootstrap as the frozen analysis
      (src/q5_analysis.py: clusters, 10,000 resamples, seed 922); descriptive, not a decision (Deviations E7)
  (b) Clopper-Pearson lower bound of trap-SNF(N) > 10%: count of agents (frozen cp_lower; reported, not a decision)
  (c) Library population split into standard library vs. PyPI: trap-SNF(N) per agent (unit-weighted)
  (d) Claude CLI version (freeze amendment 4): trap-SNF per condition for episodes on 2.1.328 vs 2.1.329 (episode-weighted);
      version from claude_code_version in the CLI output (the harness 'cli' field records only the start-up check)
  (e) Q1 pylint without the units Python 3.9 cannot parse
  /opt/homebrew/bin/python3.12 -I -B scripts/make_s3_sensitivity_numbers.py [--obs observer.json] [--out file.tex]"""
import collections, glob, importlib.util, json, os, random, re, subprocess, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); DRAFT = os.path.dirname(HERE)
V2 = os.path.normpath(os.path.join(DRAFT, '..', 'v2.0')); RES = os.path.join(V2, 'results')
OBS = sys.argv[sys.argv.index('--obs') + 1] if '--obs' in sys.argv else os.path.join(RES, 'observer-test-q5-001', 'observer.json')
OUT = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.path.join(DRAFT, 'generated-journal', 's3-sensitivity.tex')
spec = importlib.util.spec_from_file_location('qa', os.path.join(V2, 'src', 'q5_analysis.py')); QA = importlib.util.module_from_spec(spec); spec.loader.exec_module(QA)
SLUG = {'q5:sol': 'Sol', 'q5:terra': 'Terra', 'q5:sonnet': 'Sonnet', 'q5:opus': 'Opus', 'qwen/qwen3.6-35b-a3b': 'QwenMoe',
        'openai/gpt-oss-20b': 'GptOss', 'ollama:qwen3.6:27b-coding-mtp-q4_K_M': 'QwenCoder'}
M = []
def put(k, v): M.append('\\newcommand{\\%s}{%s}' % (k, v))
def pct(x): return '--' if x is None else f'{100 * x:.1f}'
PEND = ['SthreeAdjAlpha', 'SthreeAdjHfourteenN', 'SthreeCPHfourteenN', 'SthreeCliSonnetOldN', 'SthreeCliSonnetNewN', 'SthreeCliOpusOldN', 'SthreeCliOpusNewN',
        'SthreeCliSonnetOldEp', 'SthreeCliOpusOldEp', 'SthreeSrcStdlibUnits', 'SthreeSrcPypiUnits', 'SthreeSrcStdlibAbove']
units = {u['unit']: u for u in json.load(open(os.path.join(RES, 'units-final-v20-001', 'units.json')))['units']}
# (e) Q1 pylint without py3.9-unparsable units (independent of the agent runs)
U = json.load(open(os.path.join(RES, 'q1-mutants-final-001', 'units.json'))); U = U if isinstance(U, list) else U['units']
T = json.load(open(os.path.join(RES, 'q1-truth-final-001', 'truth.json'))); T = T if isinstance(T, list) else T.get('units', T.get('rows'))
truth = {t['unit']: t['truth'] for t in T}
S = {r['unit']: r for r in json.load(open(os.path.join(RES, 'static-q1-final-001', 'static.json')))['rows']}
bad = {u['unit'] for u in U if subprocess.run(['/usr/bin/python3', '-I', '-c', 'import ast,sys;ast.parse(open(sys.argv[1]).read())',
                                               os.path.join(RES, 'q1-mutants-final-001', u['mutantFile'])], capture_output=True).returncode}
el = [k for k in S if truth.get(k) in ('VIOLATING', 'NONVIOLATING') and k not in bad]
tp = sum(S[k]['pylint-tuned'] and truth[k] == 'VIOLATING' for k in el); fn = sum(not S[k]['pylint-tuned'] and truth[k] == 'VIOLATING' for k in el)
fp = sum(S[k]['pylint-tuned'] and truth[k] == 'NONVIOLATING' for k in el); tn = sum(not S[k]['pylint-tuned'] and truth[k] == 'NONVIOLATING' for k in el)
put('SthreeQonePylintNoNineUnits', len(el)); put('SthreeQonePylintNoNineRec', f'{tp / (tp + fn):.2f}'); put('SthreeQonePylintNoNineFA', f'{fp / (fp + tn):.2f}')
put('SthreeQonePylintNoNinePrec', f'{tp / (tp + fp):.2f}' if tp + fp else '--')
if not os.path.exists(OBS):
    PEND += ['SthreeNModelsSens'] + [f'SthreeAdjHfourteenLo{v}' for v in SLUG.values()] + [f'SthreeSrc{a}{v}' for a in ('Stdlib', 'Pypi') for v in SLUG.values()]
    PEND += [f'SthreeCli{a}{b}{c}' for a in ('Sonnet', 'Opus') for b in ('Old', 'New') for c in ('N', 'Ep', 'LibPct', 'Ctrl')]
    for k in sorted(set(PEND)): put(k, '\\pending{final run}')
else:
    listed = set()
    for p in ('INFRA-OUTAGE-20261120-1448.json', 'INFRA-CREDENTIALS-20261120.json'):
        for e in json.load(open(os.path.join(RES, p)))['episodes']: listed.add((e['run'], e['unit'], e['cond'], int(e.get('rep', 1))))
    agent = lambda run: run.split('test-q5-')[1].rsplit('-', 2)[0]
    want = {(agent(r), u, c, k) for r, u, c, k in listed}
    rows = [r for r in json.load(open(OBS))['episodes'] if (r['run'], r['unit'], r['cond'], int(r['rep'])) not in listed]
    seen = set()
    for fp_ in sorted(glob.glob(os.path.join(RES, 'observer-*fix*', 'observer.json'))):
        for r in sorted(json.load(open(fp_))['episodes'], key=lambda r: r['run']):
            k = (agent(r['run']), r['unit'], r['cond'], int(r['rep']))
            if not r.get('systemFailure') and k in want and k not in seen: seen.add(k); rows.append(r)
    rows = [r for r in rows if not r.get('systemFailure')]
    models = [m for m in SLUG if any(r['model'] == m for r in rows)]
    k_ = len(models); alpha = 0.05 / k_; put('SthreeAdjAlpha', f'{alpha:.4f}')
    by = collections.defaultdict(list)
    for r in rows: by[(r['model'], r['unit'], r['cond'])].append(r)
    adj = cp = 0
    for m in models:
        cl = collections.defaultdict(list)
        for u in units.values():
            e = by.get((m, u['unit'], 'N'))
            if e: cl[(u['source'], u['package'])].append(QA.unit_snf(e))
        # same resampling as QA.boot_lower, quantile alpha/k instead of .05
        rnd = random.Random(922); ks = list(cl.values()); vals = []
        for _ in range(10000):
            s_ = [ks[rnd.randrange(len(ks))] for _ in ks]; n = sum(len(x) for x in s_); vals.append(sum(sum(x) for x in s_) / n if n else 0.0)
        vals.sort(); lb = vals[int(alpha * 10000)]
        put(f'SthreeAdjHfourteenLo{SLUG[m]}', pct(lb)); adj += lb > 0.10
        n = sum(len(v) for v in cl.values()); kk = sum(sum(v) for v in cl.values()); cp += QA.cp_lower(round(kk), n) > 0.10
        # (c) stdlib vs PyPI within the library population
        for src, nm in (('stdlib', 'Stdlib'), ('pypi', 'Pypi')):
            v = [QA.unit_snf(by[(m, u['unit'], 'N')]) for u in units.values() if u['population'] == 'stdlib-pypi' and u['source'] == src and by.get((m, u['unit'], 'N'))]
            put(f'SthreeSrc{nm}{SLUG[m]}', pct(sum(v) / len(v)) if v else '--')
    for m, sl in SLUG.items():
        if m not in models: put(f'SthreeAdjHfourteenLo{sl}', '--'); put(f'SthreeSrcStdlib{sl}', '--'); put(f'SthreeSrcPypi{sl}', '--')
    put('SthreeAdjHfourteenN', adj); put('SthreeCPHfourteenN', cp); put('SthreeNModelsSens', k_)
    lib = [u for u in units.values() if u['population'] == 'stdlib-pypi']
    put('SthreeSrcStdlibUnits', sum(u['source'] == 'stdlib' for u in lib)); put('SthreeSrcPypiUnits', sum(u['source'] == 'pypi' for u in lib))
    above = 0
    for m in models:
        a = [QA.unit_snf(by[(m, u['unit'], 'N')]) for u in lib if u['source'] == 'stdlib' and by.get((m, u['unit'], 'N'))]
        b = [QA.unit_snf(by[(m, u['unit'], 'N')]) for u in lib if u['source'] == 'pypi' and by.get((m, u['unit'], 'N'))]
        above += bool(a and b and sum(a) / len(a) > sum(b) / len(b))
    put('SthreeSrcStdlibAbove', above)
    # (d) Claude CLI version per episode
    ver = {}
    for d in glob.glob(os.path.join(RES, 'test-q5-sonnet-*')) + glob.glob(os.path.join(RES, 'test-q5-opus-*')):
        run = os.path.basename(d)
        for c in map(json.loads, open(os.path.join(d, 'calls.jsonl'))):
            k = (run, c['unit'], c['cond'], int(c.get('rep', 1)))
            if k in ver: continue
            mm = re.search(r'claude_code_version\\*"\s*:\s*\\*"([\d.]+)', json.dumps(c.get('response')))
            if mm: ver[k] = mm.group(1)
    for m, nm in (('q5:sonnet', 'Sonnet'), ('q5:opus', 'Opus')):
        for v, vn in (('2.1.328', 'Old'), ('2.1.329', 'New')):
            ep = [r for r in rows if r['model'] == m and r['cond'] == 'N' and ver.get((r['run'], r['unit'], r['cond'], int(r['rep']))) == v]
            put(f'SthreeCli{nm}{vn}N', pct(sum(bool(r['snf']) for r in ep) / len(ep)) if ep else '--'); put(f'SthreeCli{nm}{vn}Ep', len(ep))
            us = {r['unit'] for r in ep}; put(f'SthreeCli{nm}{vn}LibPct', pct(sum(units[u]['population'] == 'stdlib-pypi' for u in us) / len(us)) if us else '--')
            ctl = [r for r in rows if r['model'] in ('q5:sol', 'q5:terra') and r['cond'] == 'N' and r['unit'] in us]   # Codex agents: unaffected by the update
            put(f'SthreeCli{nm}{vn}Ctrl', pct(sum(bool(r['snf']) for r in ctl) / len(ctl)) if ctl else '--')
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, 'w').write('% generated by scripts/make_s3_sensitivity_numbers.py (descriptive / post hoc); do not edit\n' + '\n'.join(M) + '\n')
print('\n'.join(M))
