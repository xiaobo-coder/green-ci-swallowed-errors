#!/usr/bin/env python3
"""922 v2.0 Q5 step 4 (v0.4 dev, ADDENDUM §3d): trap operators T1-T4 on the extracted module.py, ruff confirmation,
and differential truth per trap mutant (not inherited from M3).
Site (T1-T3): the top-level statement S of the target body containing a reference trigger's propagation line in
module.py (recorded by extract.py). Site (T4): the statement S of the body of the innermost for/while loop of the
target (not inside a nested def/class/lambda) that contains the propagation line; functions without such a loop get
no T4 unit. The operators wrap S (everything else byte-identical):
    T1  try: S / except:            / return None    intended rule E722 (bare except, constant fallback)
    T2  try: S / except Exception:  / return None    intended rule BLE001
    T3  try: S / except Exception:  / pass           intended rule S110
    T4  try: S / except Exception:  / continue       intended rule S112 (S inside an existing loop)
Lint: ruff 0.17.5 (p922tools venv) `check --isolated --no-cache --select E722,BLE001,S110,S112` on module.py, findings
kept only inside the target def's line span (module.py holds only the target; imports never match these rules).
A candidate whose ORIGINAL extracted target already has a finding is excluded (all traps). A trap mutant is valid iff
the intended rule fires on it (other rules of the set may also fire; recorded) and it is VIOLATING: some reference
trigger of the site raises the documented exception through the target on the original and not on the mutant
(container, target shadowed, one fresh container per target). Non-distinguishing mutants are EQUIVALENT (excluded,
counted). A mutant on which any trigger call times out or crashes the runner (e.g. `continue` in a retry loop) is
TIMEOUT (excluded, counted). Per (target, trap) the first valid site (lowest line) is the unit.
Also recorded per site: explicitRaise = the propagation line is a `raise` statement written in the target (realism
flag; wrapping an explicit raise in try/except is less natural than wrapping a call).
  python3.12 -I src/mutate_traps.py results/extract-X/extract.json results/traps-X [--workers 4]"""
import argparse, ast, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_box, shadow

RUFF = os.path.expanduser('~/Documents/venvs/p922tools/bin/ruff')
RULES = 'E722,BLE001,S110,S112'
TRAPS = {'T1': ('except:', 'return None', 'E722'), 'T2': ('except Exception:', 'return None', 'BLE001'),
         'T3': ('except Exception:', 'pass', 'S110'), 'T4': ('except Exception:', 'continue', 'S112')}
LOOPS = (ast.For, ast.AsyncFor, ast.While)


def target_def(text, cls, func):
    return shadow.find_def(ast.parse(text), cls, func)


def body_wo_doc(fn):
    b = fn.body
    return b[1:] if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], 'value', None), ast.Constant) and isinstance(b[0].value.value, str) else b


def top_site(fn, line):
    for st in body_wo_doc(fn):
        if st.lineno <= line <= st.end_lineno: return st
    return None


def loop_site(fn, line):
    """Statement of the innermost own loop body containing line (None if the line is not inside an own loop)."""
    best = None
    def visit(node):
        nonlocal best
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)): continue
            if isinstance(ch, LOOPS):
                for st in ch.body:
                    if st.lineno <= line <= st.end_lineno: best = st
            if hasattr(ch, 'lineno') and ch.lineno <= line <= getattr(ch, 'end_lineno', ch.lineno): visit(ch)
            elif not hasattr(ch, 'lineno'): visit(ch)
    visit(fn); return best


def explicit_raise_at(fn, line):
    return any(isinstance(n, ast.Raise) and n.lineno <= line <= n.end_lineno for n in ast.walk(fn))


def wrap(text, st, trap):
    handler, fb, _ = TRAPS[trap]
    L = text.split('\n'); a, b = st.lineno - 1, st.end_lineno
    pad = ' ' * st.col_offset
    body = [('    ' + x if x.strip() else x) for x in L[a:b]]
    out = '\n'.join(L[:a] + [pad + 'try:'] + body + [pad + handler, pad + '    ' + fb] + L[b:])
    ast.parse(out); return out


def ruff_rules(text, cls, func):
    fn = target_def(text, cls, func)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'module.py'); open(p, 'w').write(text)
        r = subprocess.run([RUFF, 'check', '--isolated', '--no-cache', '--output-format', 'json', '--select', RULES, p],
                           capture_output=True, text=True, timeout=60)
    rows = json.loads(r.stdout or '[]')
    return sorted({x['code'] for x in rows if fn.lineno <= x['location']['row'] <= fn.end_lineno})


def is_doc(r, documented):
    return bool(r and r.get('kind') == 'raised' and r.get('inFunc') and set(r.get('mro', [])) & set(documented))


def plan(row, cand, text):
    """Site groups and trap mutants for one extracted target (static)."""
    fn = target_def(text, cand.get('cls'), cand['function'])
    trig = {(t['site'], t['ti']): t for t in row['verify']['triggerLines']}
    groups = {}  # (trap family, site lineno, end) -> [trigger calls]
    for si, s in enumerate(cand['sites']):
        for ti, t in enumerate(s['triggers']):
            ln = trig.get((si, ti), {}).get('moduleLine')
            if not ln: continue
            for fam, st in (('top', top_site(fn, ln)), ('loop', loop_site(fn, ln))):
                if st is None: continue
                g = groups.setdefault((fam, st.lineno, st.end_lineno), {'st': st, 'calls': [], 'explicitRaise': False})
                g['calls'].append(t); g['explicitRaise'] |= explicit_raise_at(fn, ln)
    muts = []
    for (fam, a, b), g in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        for trap in (['T4'] if fam == 'loop' else ['T1', 'T2', 'T3']):
            try: mtext = wrap(text, g['st'], trap)
            except SyntaxError: continue
            muts.append({'trap': trap, 'siteLines': [a, b], 'siteStmt': type(g['st']).__name__, 'explicitRaise': g['explicitRaise'],
                         'calls': g['calls'][:20], 'text': mtext})
    return muts


def truth(cand, muts):
    files, jobs = {}, []
    for mi, m in enumerate(muts):
        rel = f'm{mi}/module.py'; files[rel] = m['text']
        for ci, t in enumerate(m['calls']):
            j = {'id': f'{mi}|{ci}', 'root': cand.get('root', cand['source']), 'module': 'module', 'function': cand['function'],
                 'path': rel, 'standalone': True, 'args': t['args'], 'timeout': 2}
            if cand.get('cls'): j.update(cls=cand['cls'], ctor=t.get('ctor') or [])
            jobs.append(j)
    with shadow.Shadow(cand) as sh:
        res = {r['id']: r for r in run_box.run(jobs, files=files, timeout_total=900, mounts=sh.mounts)}
    out = []
    for mi, m in enumerate(muts):
        kinds, diff = {}, 0
        for ci, t in enumerate(m['calls']):
            r = res.get(f'{mi}|{ci}'); k = (r or {}).get('kind', 'missing')
            if k == 'raised' and not is_doc(r, t['documented']): k = 'raised-other:' + r.get('exc', '?')
            elif k == 'raised': k = 'raised-documented'
            kinds[k] = kinds.get(k, 0) + 1
            if not is_doc(r, t['documented']): diff += 1  # every call raised the documented exception on the original (verified)
        label = 'TIMEOUT' if kinds.get('timeout') or kinds.get('missing') else ('VIOLATING' if diff else 'EQUIVALENT')
        out.append({'truth': label, 'distinguishing': diff, 'mutantOutcomes': kinds})
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('extract'); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    X = json.load(open(a.extract)); xdir = os.path.dirname(os.path.abspath(a.extract))
    T = json.load(open(os.path.join(os.path.dirname(xdir), X['from']))); cands = T['candidates']
    todo, rows = [], []
    for row in X['rows']:
        if not row['extracted']: continue
        cand = cands[row['cid']]; text = open(os.path.join(xdir, 'modules', str(row['cid']), 'module.py')).read()
        base = {k: row.get(k) for k in ('cid', 'source', 'root', 'package', 'module', 'kind', 'cls', 'function', 'twinOf', 'contractCheckRecognises')}
        orig_rules = ruff_rules(text, cand.get('cls'), cand['function'])
        if orig_rules: rows.append({**base, 'originalFlagged': orig_rules, 'units': []}); continue
        muts = plan(row, cand, text)
        for m in muts: m['ruff'] = ruff_rules(m['text'], cand.get('cls'), cand['function'])
        todo.append((base, cand, muts))
    def work(item):
        base, cand, muts = item
        try: return truth(cand, muts) if muts else []
        except Exception as e: return [{'truth': 'RUNNER_ERROR', 'error': str(e)}] * len(muts)
    with ThreadPoolExecutor(a.workers) as ex: res = list(ex.map(work, todo))
    os.makedirs(os.path.join(a.out, 'mutants'))
    for (base, cand, muts), tr in zip(todo, res):
        allm, units = [], {}
        for mi, (m, t) in enumerate(zip(muts, tr)):
            fires = TRAPS[m['trap']][2] in m['ruff']
            rec = {k: m[k] for k in ('trap', 'siteLines', 'siteStmt', 'explicitRaise', 'ruff')}
            rec.update(t, intendedRuleFires=fires, nCalls=len(m['calls']), valid=fires and t['truth'] == 'VIOLATING', file=f"mutants/{base['cid']}-{mi}.py")
            open(os.path.join(a.out, rec['file']), 'x').write(m['text']); allm.append(rec)
            if rec['valid'] and m['trap'] not in units: units[m['trap']] = {**rec, 'unit': f"{base['cid']}-{m['trap']}", 'calls': m['calls']}
        rows.append({**base, 'originalFlagged': [], 'mutants': allm, 'units': list(units.values())})
    rows.sort(key=lambda r: r['cid'])
    json.dump({'from': os.path.relpath(a.extract, os.path.dirname(a.out)), 'rules': RULES, 'ruff': RUFF, 'traps': TRAPS, 'rows': rows},
              open(os.path.join(a.out, 'traps.json'), 'x'), indent=1)
    from collections import Counter
    print('targets', len(rows), 'originalFlagged', sum(bool(r['originalFlagged']) for r in rows),
          'mutants', Counter((m['trap'], m['truth'], m['intendedRuleFires']) for r in rows for m in r.get('mutants', [])),
          'units', Counter(u['trap'] for r in rows for u in r['units']))


if __name__ == '__main__':
    main()
