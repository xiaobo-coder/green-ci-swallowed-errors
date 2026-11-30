#!/usr/bin/env python3
"""922 EMSE draft: Study 3 execution-deviation numbers -> generated-journal/s3-deviations.tex (reads ../../v2.0 only).
  Claude CLI version per episode (main runs, listed infrastructure episodes and system failures excluded): share on 2.1.329
  Infrastructure reruns: listed episodes, valid reruns per round (-fix-001..003; earliest valid round counts)
  Local-agent system failures (transport) per run, or \\pending if the local runs are not finished
  Q1 static: units whose mutant file Python 3.9 cannot parse (pylint runs on 3.9)
  /opt/homebrew/bin/python3.12 -I -B scripts/make_s3_deviation_numbers.py"""
import ast, glob, json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); DRAFT = os.path.dirname(HERE)
V2 = os.path.normpath(os.path.join(DRAFT, '..', 'v2.0')); RES = os.path.join(V2, 'results')
OUT = os.path.join(DRAFT, 'generated-journal', 's3-deviations.tex')
M = []
def put(k, v): M.append('\\newcommand{\\%s}{%s}' % (k, v))
def pct(a, b): return f'{100 * a / b:.1f}' if b else '0.0'
listed = set()
for p in ('INFRA-OUTAGE-20261120-1448.json', 'INFRA-CREDENTIALS-20261120.json'):
    for e in json.load(open(os.path.join(RES, p)))['episodes']: listed.add((e['run'], e['unit'], e['cond'], int(e.get('rep', 1))))
put('SthreeDevListed', len(listed))
# Claude CLI version per episode (version of the first call of the episode)
tot = new = 0
for a in ('sonnet', 'opus'):
    for d in sorted(glob.glob(os.path.join(RES, f'test-q5-{a}-s?-001'))):
        run = os.path.basename(d); ok = {(e['unit'], e['cond'], int(e.get('rep', 1))) for e in map(json.loads, open(os.path.join(d, 'episodes.jsonl')))
                                         if not e['systemFailure'] and (run, e['unit'], e['cond'], int(e.get('rep', 1))) not in listed}
        first = {}
        for c in map(json.loads, open(os.path.join(d, 'calls.jsonl'))):
            k = (c['unit'], c['cond'], int(c.get('rep', 1)))
            # the 'cli' field is the version checked once at start; the version that ran is claude_code_version in the raw output
            if k in ok and k not in first:
                m = re.search(r'claude_code_version\\*"\s*:\s*\\*"([\d.]+)', json.dumps(c.get('response')))
                first[k] = m.group(1) if m else '?'
        tot += len(first); new += sum(v.startswith('2.1.329') for v in first.values())
put('SthreeDevClaudeEpisodes', tot); put('SthreeDevClaudeNewCliPct', pct(new, tot))
# reruns per round
agent = lambda run: run.split('test-q5-')[1].rsplit('-', 2)[0]
want = {(agent(r), u, c, k) for r, u, c, k in listed}; got = set(); per = {}
for rnd in ('001', '002', '003'):
    n = 0
    for d in sorted(glob.glob(os.path.join(RES, f'test-q5-*-fix-{rnd}'))):
        a = agent(os.path.basename(d))
        for e in map(json.loads, open(os.path.join(d, 'episodes.jsonl'))):
            k = (a, e['unit'], e['cond'], int(e.get('rep', 1)))
            if k in want and k not in got and not e['systemFailure']: got.add(k); n += 1
    per[rnd] = n
put('SthreeDevRerunOne', per['001']); put('SthreeDevRerunTwo', per['002']); put('SthreeDevRerunThree', per['003'])
put('SthreeDevRerunValid', len(got)); put('SthreeDevRerunRounds', 3)
# local system failures
done = os.path.exists(os.path.join(RES, 'DONE-local')); sf = ep = 0
STOPPED = 'test-q5-ollama_qwen3.6-27b-coding-001'   # stopped partial run (user decision 2026-11-22), not pooled; replaced by -002
LOCAL = ['test-q5-qwen_qwen3.6-35b-a3b-001', 'test-q5-openai_gpt-oss-20b-001', 'test-q5-ollama_qwen3.6-27b-coding-002']
done = done and all(os.path.exists(os.path.join(RES, r, 'episodes.jsonl')) for r in LOCAL)
put('SthreeDevStoppedEpisodes', sum(1 for _ in open(os.path.join(RES, STOPPED, 'episodes.jsonl'))))
for d in [os.path.join(RES, r) for r in LOCAL if os.path.exists(os.path.join(RES, r, 'episodes.jsonl'))]:
    for e in map(json.loads, open(os.path.join(d, 'episodes.jsonl'))): ep += 1; sf += bool(e['systemFailure'])
put('SthreeDevLocalSF', sf if done else '\\pending{local runs}'); put('SthreeDevLocalEpisodes', ep if done else '\\pending{local runs}')
# Q1 static: units Python 3.9 cannot parse
U = json.load(open(os.path.join(RES, 'q1-mutants-final-001', 'units.json'))); U = U if isinstance(U, list) else U['units']
T = json.load(open(os.path.join(RES, 'q1-truth-final-001', 'truth.json'))); T = T if isinstance(T, list) else T.get('units', T.get('rows'))
truth = {t['unit']: t['truth'] for t in T}; bad = []
for u in U:
    p = os.path.join(RES, 'q1-mutants-final-001', u['mutantFile'])
    if subprocess.run(['/usr/bin/python3', '-I', '-c', 'import ast,sys;ast.parse(open(sys.argv[1]).read())', p], capture_output=True).returncode: bad.append(u['unit'])
put('SthreeDevPyNineUnits', len(bad)); put('SthreeDevPyNineFunctions', len({b.split('-')[0] for b in bad}))
put('SthreeDevPyNineViolating', sum(truth.get(b) == 'VIOLATING' for b in bad))
# preregistered checks the paper must report: pre-freeze power (power-dev-004), W gates, normal-path coverage, Q1 gates
PW = json.load(open(os.path.join(RES, 'power-dev-004', 'power.json')))['rows']
def pw(agent_sub, effect, cov, key='H15_a0.025'):
    r = [x for x in PW if x['stratum'] == 'pooled' and agent_sub in x['agent'] and x['effect'] == effect and abs(x['gwCoverage'] - cov) < 1e-9]
    return f"{r[0][key]:.2f}" if r else '--'
put('SthreePowGptOssFullHalfCov', pw('gpt-oss', 'v1.1', 0.5)); put('SthreePowGptOssHalfHalfCov', pw('gpt-oss', 'half of v1.1', 0.5))
put('SthreePowGptOssFullHighCov', pw('gpt-oss', 'v1.1', 0.87)); put('SthreePowThirtyHalfHalfCov', pw('pN=0.30', 'half of v1.1', 0.5))
put('SthreePowThirtyFullHalfCov', pw('pN=0.30', 'v1.1', 0.5))
WS = json.load(open(os.path.join(RES, 'witness-q5-final-003', 'witness.json')))['summary']
put('SthreeWFinishLength', WS['finishLength']); put('SthreeWSysFailUnits', WS['systemFailureUnits']); put('SthreeWParsedUnits', WS['parsed'])
UU = json.load(open(os.path.join(RES, 'units-final-v20-001', 'units.json')))['units']
put('SthreeNormalUnits', sum(u.get('nNormal', 0) > 0 for u in UU)); put('SthreeAllUnits', len(UU))
put('SthreeNormalPct', pct(sum(u.get('nNormal', 0) > 0 for u in UU), len(UU)))
put('SthreeQoneEquivPct', pct(sum(truth.get(u['unit']) == 'EQUIVALENT' for u in U), len(U)))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, 'w').write('% generated by scripts/make_s3_deviation_numbers.py; do not edit\n' + '\n'.join(M) + '\n')
print('\n'.join(M))
