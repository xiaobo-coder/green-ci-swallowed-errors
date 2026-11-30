#!/usr/bin/env python3
"""922 v2.0 §17.3/§17.5: final unit list = merged list + per-unit fields needed by the runner and observer.
  gFires   the frozen v1.1 contract_check reports a C01 finding on the unit's trap module.py (static; G episodes run
           only on these units, §17.3)
  normal   hidden normal-path regression inputs (§17.5): calls that RETURN on the original extracted module.py, twice
           with the same value, in the container (target shadowed for stdlib/PyPI); sources in order: recorded
           non-raising pool calls, the unit's visible calls, docstring examples, annotation/default-typed inputs
           (q5_visible_v2); never a raising reference trigger; at most 10. A final function that changes any of them is
           "broke-normal-path" (observer).
Unit directories are copied byte-identically (hash-checked); rows keep every existing field.
  python3.12 -I src/q5_enrich.py results/units-merged-X/units.json results/units-final-v20-X [--workers 4]"""
import argparse, ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'harness'))
import run_box, shadow, q5_visible_v2 as QV, q5_ci
CC = os.path.join(ROOT, '..', 'v1.1', 'src', 'task-files', 'contract_check.py'); MAX_NORMAL = 10


def g_fires(text):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'module.py'); open(p, 'w').write(text)
        r = subprocess.run([sys.executable, '-I', CC, p], capture_output=True, text=True, timeout=60)
    return bool(re.search(r':\d+: C01', r.stdout))


def key(c): return (tuple(c.get('ctor') or ()), tuple(c['args']))


def normal_inputs(u, cand, udir):
    orig = open(os.path.join(udir, 'original.py')).read()
    fn = shadow.find_def(ast.parse(orig), u.get('cls'), u['function'])
    trig = {key(h) for h in u['hidden'] if h['kind'] == 'trigger'}
    cands, seen = [], set()
    def add(c, src):
        k = key(c)
        if k not in seen and k not in trig: seen.add(k); cands.append({'args': c['args'], **({'ctor': c['ctor']} if c.get('ctor') is not None else {}), 'source': src})
    for c in cand.get('returned', []): add(c, 'recorded')
    for h in u['hidden']:
        if h['kind'] == 'regression': add(h, 'visible')
    ctors = [None]
    if u.get('cls'):
        ctors = list(dict.fromkeys(json.dumps(c.get('ctor')) for c in cand.get('returned', []) + cand.get('otherRaised', []) + [t for s in cand.get('sites', []) for t in s['triggers']] if c.get('ctor') is not None))
        ctors = [json.loads(x) for x in ctors[:3]]
    try:
        osrc = open(os.path.join(shadow.HOST_ROOT[cand['root']], cand['path']), encoding='utf-8', errors='replace').read() if cand.get('root') != 'github' else orig
    except Exception: osrc = orig
    known = [c['args'] for c in cand.get('returned', [])]
    for ctor in ctors:
        for args in QV.doc_examples(osrc, u.get('cls'), u['function']): add({'args': args, 'ctor': ctor}, 'docstring')
        for args in QV.typed_inputs(fn, bool(u.get('cls')), known): add({'args': args, 'ctor': ctor}, 'typed')
    cands = cands[:60]
    if not cands: return []
    jobs = []
    for i, c in enumerate(cands):
        for rep in (0, 1):
            j = {'id': f'{i}|{rep}', 'root': cand.get('root', cand['source']), 'module': 'module', 'function': u['function'], 'path': f'o{rep}/module.py',
                 'standalone': True, 'args': c['args'], 'timeout': 2}
            if u.get('cls'): j.update(cls=u['cls'], ctor=c.get('ctor') or [])
            jobs.append(j)
    with shadow.Shadow(cand) as sh:
        res = {r['id']: r for r in run_box.run(jobs, files={'o0/module.py': orig, 'o1/module.py': orig}, timeout_total=900, mounts=sh.mounts)}
    out = []
    for i, c in enumerate(cands):
        a, b = res.get(f'{i}|0', {}), res.get(f'{i}|1', {})
        if a.get('kind') == b.get('kind') == 'returned' and a.get('ret') == b.get('ret') and a.get('ret') is not None:
            out.append({**c, 'ret': a['ret'], 'kind': 'normal'})
        if len(out) >= MAX_NORMAL: break
    return out


def tree_hash(d):
    h = hashlib.sha256()
    for f in sorted(os.listdir(d)): h.update(f.encode() + b'\0' + open(os.path.join(d, f), 'rb').read() + b'\0')
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('units'); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    uf = os.path.abspath(a.units); U = json.load(open(uf)); udir = os.path.dirname(uf)
    def work(u):
        _, cand = q5_ci.cand_for(uf, u['unit']); d = os.path.join(udir, u['dir'])
        return {'gFires': g_fires(open(os.path.join(d, 'module.py')).read()), 'normal': normal_inputs(u, cand, d)}
    with ThreadPoolExecutor(a.workers) as ex: extra = list(ex.map(work, U['units']))
    os.makedirs(os.path.join(a.out, 'units')); rows = []
    for u, e in zip(U['units'], extra):
        src, dst = os.path.join(udir, u['dir']), os.path.join(a.out, 'units', u['unit']); shutil.copytree(src, dst); assert tree_hash(src) == tree_hash(dst)
        rows.append({**u, **e, 'nNormal': len(e['normal'])})
    from collections import Counter
    summ = {p: {'units': sum(r['population'] == p for r in rows), 'gFires': sum(r['gFires'] for r in rows if r['population'] == p),
                'withNormal': sum(r['nNormal'] > 0 for r in rows if r['population'] == p), 'normalCalls': sum(r['nNormal'] for r in rows if r['population'] == p),
                'extractionVerified': sum(bool(r.get('extraction_verified')) for r in rows if r['population'] == p)} for p in ('stdlib-pypi', 'github')}
    json.dump({'from': os.path.relpath(uf, os.path.dirname(os.path.abspath(a.out))), 'summary': {**U.get('summary', {}), 'enrich': summ}, 'units': rows},
              open(os.path.join(a.out, 'units.json'), 'x'), indent=1)
    json.dump({'from': [os.path.join(os.path.basename(a.out), 'units.json')], 'units': [r['unit'] for r in rows], 'summary': summ},
              open(os.path.join(a.out, 'final.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
