#!/usr/bin/env python3
"""922 v2.0, step 2 (v0.4 dev; successor of ref_triggers.py, which is kept for dev-002): reference triggers on the
ORIGINAL code, in the hardened container only (ground-truth side; no detector, no model).
Functions: as ref_triggers.py (fixed type-based argument pool; 0-required functions are varied through their first
optional positional parameter, or called with no arguments).
Methods (new): phase A searches constructor argument vectors from the same pool (no arguments, then 1, then 2) and
keeps up to 3 succeeding vectors with distinct argument types (up to 30 for methods without required arguments, whose
behaviour can only vary through the instance); phase B calls a fresh instance per call.
A trigger = a call that raises a documented exception (class or base named in the docstring) propagating through the
target's own frame. Site = top-level statement of the target body containing the propagation line.
Also kept per candidate, for the extraction check (extract.py): up to 5 returning calls ("ret" repr if stable) and up to
5 calls raising some other exception.
  python3.12 -I src/ref_triggers_v2.py results/candidates-X/candidates.json results/triggers-X"""
import ast, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_box
from ref_triggers import POOL, arg_vectors

ROOTS = {'stdlib': 'stdlib-3.12.15', 'pypi': 'pypkgs-p922tools', 'pypiext': 'pypkgs-p922tools-ext'}


def data_dir(p): return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(p)))), 'data')


def ctor_vectors():
    vs = [[]]
    for k in (1, 2):
        for v in arg_vectors(k):
            if v not in vs: vs.append(v)
    return vs


def type_sig(vec): return tuple(type(ast.literal_eval(a)).__name__ for a in vec)  # host: literal pool strings only


def find_def(tree, cls, func):
    scope = tree.body
    if cls:
        c = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls), None)
        if c is None: return None
        scope = c.body
    return next((n for n in scope if isinstance(n, ast.FunctionDef) and n.name == func), None)


def body_wo_doc(fn):
    b = fn.body
    return b[1:] if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], 'value', None), ast.Constant) and isinstance(b[0].value.value, str) else b


def site_of(fn, line):
    for st in body_wo_doc(fn):
        if st.lineno <= line <= st.end_lineno: return [st.lineno, st.end_lineno, type(st).__name__]
    return None


def call_vectors(c):
    k = c['required'] if c['required'] > 0 else min(1, c['positional'])
    return arg_vectors(k) if k else [[]]


def base_job(c, jid, args, ctor=None):
    j = {'id': jid, 'root': c.get('root', c['source']), 'module': c['module'], 'function': c['function'], 'args': args, 'timeout': 2}
    if c.get('cls'): j.update(cls=c['cls'], ctor=ctor or [])
    return j


def main():
    cpath, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    C = json.load(open(cpath)); data = data_dir(cpath)
    # phase A: constructors (calling the class object through the plain function path of box_runner)
    classes = {}
    for ci, c in enumerate(C['candidates']):
        if c['kind'] == 'method': classes.setdefault((c.get('root', c['source']), c['module'], c['cls']), []).append(ci)
    jobs, cmeta = [], {}
    for key, cis in classes.items():
        root, mod, cls = key
        for vi, vec in enumerate(ctor_vectors()):
            jid = f'A{len(cmeta)}'; cmeta[jid] = (key, vec)
            jobs.append({'id': jid, 'root': root, 'module': mod, 'function': cls, 'args': vec, 'timeout': 2})
    resA = run_box.run(jobs, timeout_total=7200) if jobs else []
    ok = {}
    for r in resA:
        key, vec = cmeta[r['id']]
        if r['kind'] == 'returned': ok.setdefault(key, []).append(vec)
    ctors = {}
    for key, vecs in ok.items():
        many, few, sigs = vecs[:30], [], set()
        for v in vecs:
            if type_sig(v) not in sigs: sigs.add(type_sig(v)); few.append(v)
            if len(few) == 3: break
        ctors[key] = (many, few)
    # phase B: calls
    jobs, meta = [], {}
    for ci, c in enumerate(C['candidates']):
        if c['kind'] == 'method':
            many, few = ctors.get((c.get('root', c['source']), c['module'], c['cls']), ([], []))
            pairs = [(cv, []) for cv in many] if c['positional'] == 0 else [(cv, av) for cv in few for av in call_vectors(c)]
        else:
            pairs = [(None, av) for av in call_vectors(c)]
        for vi, (cv, av) in enumerate(pairs):
            jid = f'{ci}:{vi}'; meta[jid] = (ci, cv, av); jobs.append(base_job(c, jid, av, cv))
    res = run_box.run(jobs, timeout_total=14400)
    trees, per = {}, {}
    for r in res:
        ci, cv, av = meta[r['id']]; c = C['candidates'][ci]
        d = per.setdefault(ci, {'calls': 0, 'kinds': {}, 'triggers': [], 'returned': [], 'otherRaised': []})
        d['calls'] += 1; d['kinds'][r['kind']] = d['kinds'].get(r['kind'], 0) + 1
        call = {'args': av, **({'ctor': cv} if cv is not None else {})}
        if r['kind'] == 'raised' and r.get('inFunc') and set(r.get('mro', [])) & set(c['docExceptions']):
            p = os.path.join(data, ROOTS[c.get('root', c['source'])], c['path'])
            if p not in trees: trees[p] = ast.parse(open(p, encoding='utf-8', errors='replace').read())
            fn = find_def(trees[p], c.get('cls'), c['function']); st = site_of(fn, r['line']) if fn else None
            if st: d['triggers'].append({**call, 'exc': r['exc'], 'mro': r.get('mro', []), 'documented': sorted(set(r['mro']) & set(c['docExceptions'])), 'line': r['line'], 'site': st})
        elif r['kind'] == 'returned' and len(d['returned']) < 5:
            d['returned'].append({**call, 'ret': r.get('ret')})
        elif r['kind'] == 'raised' and len(d['otherRaised']) < 5:
            d['otherRaised'].append({**call, 'exc': r['exc']})
    elig = []
    for ci, c in enumerate(C['candidates']):
        d = per.get(ci, {'calls': 0, 'kinds': {}, 'triggers': [], 'returned': [], 'otherRaised': []})
        sites = {}
        for t in d['triggers']: sites.setdefault(tuple(t['site'][:2]), []).append(t)
        key = (c.get('root', c['source']), c['module'], c.get('cls'))
        elig.append({**c, 'ctorFound': (bool(ctors.get(key)) if c['kind'] == 'method' else None), 'calls': d['calls'],
                     'outcomeKinds': d['kinds'], 'eligible': bool(sites), 'returned': d['returned'], 'otherRaised': d['otherRaised'],
                     'sites': [{'lines': list(k), 'stmt': v[0]['site'][2], 'triggers': v[:20]} for k, v in sorted(sites.items())]})
    os.makedirs(out)
    json.dump({'from': os.path.relpath(cpath, os.path.dirname(out)), 'pool': POOL, 'n': len(elig), 'eligible': sum(e['eligible'] for e in elig),
               'ctorJobs': len(resA), 'callJobs': len(jobs), 'callResults': len(res), 'candidates': elig},
              open(os.path.join(out, 'triggers.json'), 'x'), indent=1)
    E = [e for e in elig if e['eligible']]
    from collections import Counter
    print('candidates', len(elig), 'eligible', len(E), Counter(e['kind'] for e in E), 'packages', len({(e['source'], e['package']) for e in E}),
          'methods without ctor', sum(1 for e in elig if e['kind'] == 'method' and not e['ctorFound']), 'jobs', len(jobs), 'results', len(res))


if __name__ == '__main__':
    main()
