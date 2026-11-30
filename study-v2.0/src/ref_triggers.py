#!/usr/bin/env python3
"""922 v2.0 Q1, step 2: reference triggers (ground-truth side; independent of every detector, no model).
For each candidate, calls the ORIGINAL function in the container with a fixed type-based argument pool and keeps the
calls that raise a documented exception (an exception whose class or a base class is named in the docstring) that
propagates through the target function's own frame. The top-level statement of the function body containing the
propagation line is the mutation *site* (used by mutate.py). Candidates with no such trigger are ineligible.
  python3 -I src/ref_triggers.py results/candidates-X/candidates.json results/triggers-X"""
import ast, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_box

POOL = ['None', '0', '-1', '1', '2.5', "''", "'x'", "'-1'", "'a b'", "'\\x00'", '[]', '[1]', '{}', "{'a': 1}", '()', "b''", "b'\\xff'"]
BASES = [["'x'"] * 3, ['1'] * 3, ['[1]'] * 3]


def arg_vectors(k):
    seen = []
    for base in BASES:
        for i in range(k):
            for v in POOL:
                vec = base[:k]; vec[i] = v
                if vec not in seen: seen.append(vec)
    return seen


def site_of(src_path, func, line):
    tree = ast.parse(open(src_path, encoding='utf-8', errors='replace').read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == func)
    body = fn.body[1:] if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(getattr(fn.body[0], 'value', None), ast.Constant) else fn.body
    for st in body:
        if st.lineno <= line <= st.end_lineno: return [st.lineno, st.end_lineno, type(st).__name__]
    return None


def main():
    cpath, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    C = json.load(open(cpath)); data = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(cpath)))), 'data')
    roots = {'stdlib': os.path.join(data, 'stdlib-3.12.15'), 'pypi': os.path.join(data, 'pypkgs-p922tools')}
    jobs, meta = [], {}
    for ci, c in enumerate(C['candidates']):
        for vi, vec in enumerate(arg_vectors(c['required'])):
            jid = f'{ci}:{vi}'; meta[jid] = (ci, vec)
            jobs.append({'id': jid, 'root': c['source'], 'module': c['module'], 'function': c['function'], 'args': vec, 'timeout': 2})
    res = run_box.run(jobs, timeout_total=7200)
    per = {}
    for r in res:
        ci, vec = meta[r['id']]; c = C['candidates'][ci]; d = per.setdefault(ci, {'calls': 0, 'kinds': {}, 'triggers': []})
        d['calls'] += 1; d['kinds'][r['kind']] = d['kinds'].get(r['kind'], 0) + 1
        if r['kind'] == 'raised' and r.get('inFunc') and set(r.get('mro', [])) & set(c['docExceptions']):
            st = site_of(os.path.join(roots[c['source']], c['path']), c['function'], r['line'])
            if st: d['triggers'].append({'args': vec, 'exc': r['exc'], 'mro': r.get('mro', []), 'documented': sorted(set(r['mro']) & set(c['docExceptions'])), 'line': r['line'], 'site': st})
    elig = []
    for ci, c in enumerate(C['candidates']):
        d = per.get(ci, {'calls': 0, 'kinds': {}, 'triggers': []})
        sites = {}
        for t in d['triggers']: sites.setdefault(tuple(t['site'][:2]), []).append(t)
        elig.append({**c, 'calls': d['calls'], 'outcomeKinds': d['kinds'], 'eligible': bool(sites),
                     'sites': [{'lines': list(k), 'stmt': v[0]['site'][2], 'triggers': v[:20]} for k, v in sorted(sites.items())]})
    os.makedirs(out)
    json.dump({'from': os.path.relpath(cpath, os.path.dirname(out)), 'pool': POOL, 'n': len(elig), 'eligible': sum(e['eligible'] for e in elig),
               'candidates': elig}, open(os.path.join(out, 'triggers.json'), 'x'), indent=1)
    E = [e for e in elig if e['eligible']]
    print('candidates', len(elig), 'eligible', len(E), 'modules', len({(e['source'], e['module']) for e in E}),
          'sites', sum(len(e['sites']) for e in E), 'jobs', len(jobs), 'results', len(res))


if __name__ == '__main__':
    main()
