#!/usr/bin/env python3
"""922 v2.0 Q5/Q1 population, step 1 (static, parse only; nothing is imported or executed here). Successor of
select_stdlib.py (kept unchanged for dev-001/002). Detector-independent rule, applied to every pure-Python module of
the source roots (container CPython 3.12.15 stdlib copy; pure-Python packages already installed for 922):
  - top-level `def` functions (as in select_stdlib.py), and, new in v0.4 dev, **methods** of top-level classes
    (plain `def` in the class body, no decorator, not private/dunder, class not private and not an exception class);
    a method is exercised through a constructor call with simple arguments found later in the container;
  - the docstring names at least one exception class (identifier ending in Error or Exception, custom ones included);
  - 0-3 required positional parameters (excluding self; 0 is new in v0.4 dev: such calls are varied through the
    first optional positional parameter, or for methods through the constructor arguments), no required keyword-only parameter, not async, no yield;
  - modules: as select_stdlib.py (DENY list, no private path components), plus the importable pure-Python twins of C
    modules (TWINS below; reviewer item 4.2).
Each candidate is labelled source = stdlib | pypi and package = cluster unit: stdlib top-level package/module (twins are
their own package), PyPI distribution name from the installed dist-info (attr and attrs -> attrs).
The ≤ 8-per-package cap is NOT applied here (it is applied to eligible units, see funnel.py).
Output (create-only): OUT/candidates.json.
  python3.12 -I src/select_real.py OUT stdlib=data/stdlib-3.12.15 pypi=data/pypkgs-p922tools pypiext=data/pypkgs-p922tools-ext
(root tags: stdlib | pypi | pypiext; source label: stdlib | pypi; pypiext = more already-installed pure-Python packages
copied read-only from the same venv on 2026-11-19, see data/pypkgs-p922tools-ext.SHA256SUMS)"""
import ast, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import select_stdlib as S  # reuse DENY, EXC, has_yield, contract_check regexes (unchanged)

TWINS = {'_pydecimal': 'decimal', '_pydatetime': 'datetime', '_pyio': 'io', '_strptime': 'time', '_collections_abc': 'collections.abc'}
SITE = os.path.expanduser('~/Documents/venvs/p922tools/lib/python3.9/site-packages')


def dist_map(site=SITE):
    """installed file path (relative to site-packages) -> distribution name, from the dist-info RECORD files (read only).
    File-level, so namespace packages (opentelemetry.*) map to their own distribution."""
    m = {}
    if not os.path.isdir(site): return m
    for d in sorted(os.listdir(site)):
        rec = os.path.join(site, d, 'RECORD')
        if not d.endswith('.dist-info') or not os.path.exists(rec): continue
        dist = d[:-len('.dist-info')].rsplit('-', 1)[0].lower().replace('_', '-')
        for l in open(rec):
            f = l.rsplit(',', 2)[0]
            if f.endswith('.py'): m.setdefault(f, dist)
    return m


def modules(root):
    yield from S.modules(root)
    for t in TWINS:
        p = os.path.join(root, t + '.py')
        if os.path.exists(p): yield t, p


def sig_ok(fn, method):
    a = fn.args; pos = a.posonlyargs + a.args
    req = len(pos) - len(a.defaults) - (1 if method else 0)
    if method and (not pos or pos[0].arg != 'self'): return None
    if not (0 <= req <= 3) or (a.kwonlyargs and any(d is None for d in a.kw_defaults)) or S.has_yield(fn): return None
    return req


def is_exc_class(c):
    return any((getattr(b, 'id', None) or getattr(b, 'attr', '')).endswith(('Error', 'Exception', 'Warning')) for b in c.bases) \
        or c.name.endswith(('Error', 'Exception', 'Warning'))


def ctor_required(c):
    """Required positional parameters of the class's own __init__ (None if not defined here: found in the container)."""
    for n in c.body:
        if isinstance(n, ast.FunctionDef) and n.name == '__init__':
            a = n.args; return len(a.posonlyargs + a.args) - len(a.defaults) - 1
    return None


def main():
    out, roots = sys.argv[1], [a.split('=', 1) for a in sys.argv[2:]]
    if os.path.exists(out): sys.exit('exists (create-only)')
    dm = dist_map(); cands = []
    funnel = {k: 0 for k in ('modules_seen', 'modules_parsed', 'defs_seen', 'methods_seen', 'doc_names_exc', 'signature_ok')}
    for tag, root in roots:
        for mod, path in modules(root):
            funnel['modules_seen'] += 1
            src = open(path, encoding='utf-8', errors='replace').read()
            try: tree = ast.parse(src)
            except SyntaxError: continue
            funnel['modules_parsed'] += 1
            top = mod.split('.')[0]; rel = os.path.relpath(path, root).replace(os.sep, '/')
            package = top if tag == 'stdlib' else dm.get(rel, top)
            items = [(None, n) for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_')]
            funnel['defs_seen'] += len(items)
            for c in tree.body:
                if not isinstance(c, ast.ClassDef) or c.name.startswith('_') or is_exc_class(c): continue
                ms = [(c, n) for n in c.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_') and not n.decorator_list]
                funnel['methods_seen'] += len(ms); items += ms
            for cls, node in items:
                doc = ast.get_docstring(node) or ''
                names = sorted(set(S.EXC.findall(doc)))
                if not names: continue
                funnel['doc_names_exc'] += 1
                req = sig_ok(node, cls is not None)
                if req is None: continue
                funnel['signature_ok'] += 1
                cc = sorted({n for rx in S.CC.OBLIG for n in rx.findall(doc)})
                cands.append({'source': 'stdlib' if tag == 'stdlib' else 'pypi', 'root': tag, 'package': package, 'module': mod, 'path': os.path.relpath(path, root),
                              'kind': 'method' if cls else 'function', 'cls': cls.name if cls else None,
                              'ctorRequired': ctor_required(cls) if cls else None, 'function': node.name,
                              'lineno': node.lineno, 'end_lineno': node.end_lineno, 'required': req, 'positional': len(node.args.posonlyargs + node.args.args) - (1 if cls else 0), 'docExceptions': names,
                              'contractCheckRecognises': bool(cc), 'twinOf': TWINS.get(mod),
                              'sourceSha256': hashlib.sha256(ast.get_source_segment(src, node).encode()).hexdigest()})
    os.makedirs(out)
    json.dump({'roots': {t: os.path.basename(os.path.abspath(r)) for t, r in roots}, 'funnel': funnel, 'n': len(cands),
               'candidates': cands}, open(os.path.join(out, 'candidates.json'), 'x'), indent=1)
    from collections import Counter
    print(json.dumps(funnel), 'candidates', len(cands), Counter(c['kind'] for c in cands), Counter(c['source'] for c in cands),
          'packages', len({(c['source'], c['package']) for c in cands}), 'unmappedPyPI', sorted({c['package'] for c in cands if c['source'] == 'pypi' and '-' not in c['package'] and c['package'] not in dm.values()}))


if __name__ == '__main__':
    main()
