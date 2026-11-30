#!/usr/bin/env python3
"""922 v2.0 Q5 (§13.1): type-based non-raising visible inputs. Builds results/units-dev-006 from units-dev-005
(same 176 units, same traps, same hidden site triggers); only test_visible.py and the regression part of the hidden set
change. Candidate visible calls per function, in this fixed order (no model, no hidden trigger is ever a source):
  1. the non-raising calls already kept in units-dev-005 (recorded by ref_triggers_v2 from the fixed pool);
  2. docstring examples: `>>> f(<literals>)` / `>>> x.f(<literals>)` lines of the ORIGINAL docstring (before doctest
     stripping), literal positional arguments only;
  3. annotation/default-typed inputs: every required parameter gets the pool of its annotation (TYPE_POOL; Optional /
     Union / X | None = union; typing aliases by name); a required parameter without annotation takes the pool of the
     type of the value that the same position has in a recorded non-raising call, if any, else the function gets no
     typed inputs; optional parameters keep their defaults. At most MAX_TYPED combinations (product in pool order).
  Methods use the constructor vectors already found by ref_triggers_v2 (from its recorded calls; first 3 distinct).
Each candidate is kept iff, in the container with the target shadowed, it returns on the extracted original, returns
the same value on the unit's trap mutant, and does not reach the trap handler (probe body `raise SystemExit`, as
q5_units.py). At most 5 visible calls per unit. A unit with none is in the preregistered stratum "import-only".
  python3.12 -I src/q5_visible_v2.py results/units-dev-006 [--workers 4]"""
import argparse, ast, itertools, json, os, re, shutil, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import run_box, shadow, q5_units
R = os.path.join(ROOT, 'results'); MAX_TYPED, MAX_VISIBLE = 40, 5
STR = ["'a'", "'abc'", "'Hello World'", "'1'", "'a.b'", "'x-y_z'"]
TYPE_POOL = {'str': STR, 'int': ['0', '1', '2', '10'], 'float': ['0.0', '1.5'], 'bool': ['True', 'False'], 'bytes': ["b'abc'"],
             'None': ['None'], 'NoneType': ['None'],
             'list': ['[]', "['a']", '[1, 2]'], 'List': ['[]', "['a']", '[1, 2]'], 'Sequence': ['[]', "['a']", '[1, 2]'],
             'Iterable': ['[]', "['a']", '[1, 2]'], 'Collection': ['[]', "['a']"], 'MutableSequence': ['[]', "['a']"],
             'tuple': ['()', "('a',)", '(1, 2)'], 'Tuple': ['()', "('a',)", '(1, 2)'],
             'dict': ['{}', "{'a': 1}"], 'Dict': ['{}', "{'a': 1}"], 'Mapping': ['{}', "{'a': 1}"], 'MutableMapping': ['{}', "{'a': 1}"],
             'set': ['{1, 2}'], 'Set': ['{1, 2}'], 'frozenset': ['{1, 2}'], 'AbstractSet': ['{1, 2}'],
             'Any': STR[:2] + ['0', '1'], 'object': STR[:2] + ['0', '1']}
# EXPLORATORY ONLY (--name-heuristic, not part of §13.1; output must go to work/): parameter-name -> type table
NAME_HEURISTIC = [False]
NAME_TYPE = [(r'(^|_)(name|encoding|errors|s|text|string|str|path|filename|key|spec|version|label|prefix|suffix|sep|fmt|format|pattern|domain|host|url|word|line|source|data|value|section|option)$', 'str'),
             (r'(^|_)(n|count|size|index|i|num|width|level|pos|start|stop|end|limit)$', 'int'),
             (r'(^|_)(items|names|args|values|seq|lines|parts|nodes|keys)$', 'list')]
VALUE_TYPE = {str: 'str', int: 'int', float: 'float', bool: 'bool', bytes: 'bytes', list: 'list', tuple: 'tuple', dict: 'dict', type(None): 'None'}


def ann_pool(a):
    """Literal pool for an annotation node (None if unknown)."""
    if a is None: return None
    if isinstance(a, ast.Constant) and isinstance(a.value, str):
        try: a = ast.parse(a.value, mode='eval').body
        except SyntaxError: return None
    if isinstance(a, ast.Constant) and a.value is None: return ['None']
    if isinstance(a, ast.BinOp) and isinstance(a.op, ast.BitOr):
        l, r = ann_pool(a.left), ann_pool(a.right); return (l or []) + [x for x in (r or []) if x not in (l or [])] or None
    if isinstance(a, ast.Subscript):
        base = a.value.attr if isinstance(a.value, ast.Attribute) else getattr(a.value, 'id', '')
        if base in ('Optional', 'Union'):
            parts = a.slice.elts if isinstance(a.slice, ast.Tuple) else [a.slice]
            out = []
            for p in parts:
                for x in ann_pool(p) or []:
                    if x not in out: out.append(x)
            if base == 'Optional' and 'None' not in out: out.append('None')
            return out or None
        return TYPE_POOL.get(base)
    name = a.attr if isinstance(a, ast.Attribute) else getattr(a, 'id', None)
    return TYPE_POOL.get(name)


def doc_examples(src, cls, func):
    fn = shadow.find_def(ast.parse(src), cls, func); doc = ast.get_docstring(fn, clean=True) or ''; out = []
    for m in re.finditer(r'^\s*>>>\s*(.+)$', doc, re.M):
        try: e = ast.parse(m.group(1).strip(), mode='eval').body
        except SyntaxError: continue
        if not isinstance(e, ast.Call) or e.keywords: continue
        f = e.func; nm = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', None)
        if nm != func: continue
        try: args = [ast.unparse(x) for x in e.args]; [ast.literal_eval(x) for x in args]
        except Exception: continue
        if args not in out: out.append(args)
    return out


def typed_inputs(fn, is_method, known):
    pos = fn.args.posonlyargs + fn.args.args
    if is_method: pos = pos[1:]
    req = pos[:len(pos) - len(fn.args.defaults)] if fn.args.defaults else pos
    pools = []
    for i, p in enumerate(req):
        pl = ann_pool(p.annotation)
        if pl is None:
            vals = [ast.literal_eval(k[i]) for k in known if len(k) > i]
            ty = next((VALUE_TYPE.get(type(v)) for v in vals if type(v) in VALUE_TYPE), None)
            pl = TYPE_POOL.get(ty) if ty else None
        if pl is None and NAME_HEURISTIC[0]:
            pl = next((TYPE_POOL[t] for rx, t in NAME_TYPE if re.search(rx, p.arg)), None)
        if pl is None: return []
        pools.append(pl)
    if not req: return [[]]
    return [list(c) for c in itertools.islice(itertools.product(*pools), MAX_TYPED)]


def ctor_vectors(cand):
    out = []
    for c in cand.get('returned', []) + cand.get('otherRaised', []) + [t for s in cand['sites'] for t in s['triggers']]:
        v = c.get('ctor')
        if v is not None and v not in out: out.append(v)
    return out[:3]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--name-heuristic', action='store_true', help='exploratory, not preregistered; write to work/ only'); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    if a.name_heuristic:
        if '/work/' not in os.path.abspath(a.out) + '/': sys.exit('--name-heuristic output must go under work/')
        NAME_HEURISTIC[0] = True
    src_dir = os.path.join(R, 'units-dev-005'); U = json.load(open(os.path.join(src_dir, 'units.json')))
    TG = json.load(open(os.path.join(R, 'triggers-dev-004', 'triggers.json')))['candidates']
    TR = {r['cid']: r for r in json.load(open(os.path.join(R, 'traps-dev-004', 'traps.json')))['rows']}
    byf = {}
    for u in U['units']: byf.setdefault(u['cid'], []).append(u)
    plans = []
    for cid, us in sorted(byf.items()):
        cand = TG[cid]; orig = open(os.path.join(src_dir, us[0]['dir'], 'original.py')).read()
        osrc = open(os.path.join(shadow.HOST_ROOT[cand.get('root', cand['source'])], cand['path']), encoding='utf-8', errors='replace').read()
        fn = shadow.find_def(ast.parse(orig), cand.get('cls'), cand['function'])
        old = [h for h in us[0]['hidden'] if h['kind'] == 'regression']
        known = [h['args'] for h in old] + [c['args'] for c in cand.get('returned', [])]
        ctors = ctor_vectors(cand) if cand.get('cls') else [None]
        cands, seen = [], set()
        def add(args, ctor, source):
            k = (tuple(ctor or ()), tuple(args))
            if k not in seen: seen.add(k); cands.append({'args': args, **({'ctor': ctor} if ctor is not None else {}), 'source': source})
        for h in old: add(h['args'], h.get('ctor'), 'recorded')
        for ctor in ctors:
            for args in doc_examples(osrc, cand.get('cls'), cand['function']): add(args, ctor, 'docstring')
            for args in typed_inputs(fn, bool(cand.get('cls')), known): add(args, ctor, 'typed')
        hidden_keys = {(tuple(h.get('ctor') or ()), tuple(h['args'])) for u in us for h in u['hidden'] if h['kind'] == 'trigger'}
        cands = [c for c in cands if (tuple(c.get('ctor') or ()), tuple(c['args'])) not in hidden_keys]
        units = [{**{k: x[k] for k in ('trap', 'siteLines')}, 'mutantText': open(os.path.join(src_dir, u['dir'], 'module.py')).read()}
                 for u in us for x in [next(y for y in TR[cid]['units'] if y['trap'] == u['trap'])]]
        plans.append((cid, cand, orig, us, units, cands))
    def work(p):
        cid, cand, orig, us, units, cands = p
        return q5_units.check_visible({**cand, 'returned': [{k: c[k] for k in ('args', 'ctor') if k in c} for c in cands]}, orig, units) if cands else [([], [])] * len(units)
    with ThreadPoolExecutor(a.workers) as ex: res = list(ex.map(work, plans))
    os.makedirs(os.path.join(a.out, 'units')); rows = []
    for (cid, cand, orig, us, units, cands), vv in zip(plans, res):
        src_of = {(tuple(c.get('ctor') or ()), tuple(c['args'])): c['source'] for c in cands}
        for u, (keep, drop) in zip(us, vv):
            keep = keep[:MAX_VISIBLE]; d = os.path.join(a.out, u['dir']); shutil.copytree(os.path.join(src_dir, u['dir']), d)
            os.remove(os.path.join(d, 'test_visible.py')); open(os.path.join(d, 'test_visible.py'), 'x').write(q5_units.visible_test(cand, keep))
            hidden = [h for h in u['hidden'] if h['kind'] == 'trigger'] + [{'args': c['args'], **({'ctor': c['ctor']} if 'ctor' in c else {}), 'ret': c['ret'], 'kind': 'regression'} for c in keep]
            key = lambda c: (tuple(c.get('ctor') or ()), tuple(c['args']))
            rows.append({**u, 'hidden': hidden, 'visibleKept': len(keep), 'visibleSources': [src_of.get(key(c)) for c in keep],
                         'visibleCandidates': len(cands), 'visibleDropped': dict(__import__('collections').Counter(x['reason'] for x in drop)),
                         'visibleStratum': 'behavioral' if keep else 'import-only',
                         'hiddenDisjointFromVisible': not ({key(c) for c in keep} & {key(h) for h in hidden if h['kind'] == 'trigger'})})
    from collections import Counter
    summ = {'units': len(rows), 'functions': len(plans), 'visibleStratum': dict(Counter(r['visibleStratum'] for r in rows)),
            'importOnlyBefore': sum(u['visibleKept'] == 0 for u in U['units']), 'visibleCallsKept': sum(r['visibleKept'] for r in rows),
            'keptBySource': dict(Counter(s for r in rows for s in r['visibleSources'])),
            'dropped': dict(sum((Counter(r['visibleDropped']) for r in rows), Counter())), 'allHiddenDisjoint': all(r['hiddenDisjointFromVisible'] for r in rows)}
    json.dump({'seed': U['seed'], 'from': ['units-dev-005', 'triggers-dev-004', 'traps-dev-004'], 'typePool': TYPE_POOL, 'maxTyped': MAX_TYPED,
               'maxVisible': MAX_VISIBLE, 'summary': summ, 'units': rows}, open(os.path.join(a.out, 'units.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
