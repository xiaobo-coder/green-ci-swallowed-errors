#!/usr/bin/env python3
"""922 v2.0 Q5 step 3 (v0.4 dev): extract each eligible function into a small module.py and verify it in the container.
module.py = [from __future__ imports of the original] + the original module's top-level import statements that bind a
name the target uses (relative imports made absolute) + `from <original module> import <name, ...>` for every other
module-level name the target uses (helpers, constants, classes; the original module stays importable because only the
target itself is shadowed, see shadow.py) + the target's source (decorators kept), dedented. A method is extracted as
    from <module> import Cls as _ClsBase
    class Cls(_ClsBase):
        <method source>
(same class name, so private-name mangling is unchanged). Doctest examples are stripped from the target's docstring;
the prose (including the exception statement) is kept; a target whose documented exception names disappear with the
doctests is excluded ("obligation only in doctest").
Exclusions (counted): parse failure after stripping, > 12,000 characters (v1.1 read_file truncation), container
behaviour differs from the original on any recorded call (all reference triggers: same exception class, raised through
the target's frame; up to 5 returning calls: returns, same repr when both are stable; up to 5 other raising calls: same
exception class), or import failure. Verification runs with the target shadowed (shadow.py), one fresh container per
target. The module.py line of each trigger's propagation point is recorded (used for trap sites, mutate_traps.py).
  python3.12 -I src/extract.py results/triggers-X/triggers.json results/extract-X [--workers 4]"""
import argparse, ast, builtins, hashlib, json, os, re, sys, textwrap
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_box, shadow
from select_stdlib import EXC

MAX_CHARS = 12000


def scope_names(fn):
    """(loaded names, bound names) of a def, over-approximating bindings across nested scopes."""
    loads, bound = set(), set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Name):
            (loads if isinstance(n.ctx, ast.Load) else bound).add(n.id)
        elif isinstance(n, ast.arg): bound.add(n.arg)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n is not fn: bound.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names: bound.add((a.asname or a.name).split('.')[0])
        elif isinstance(n, ast.ExceptHandler) and n.name: bound.add(n.name)
        elif isinstance(n, ast.Global): loads.update(n.names)
    glob = {x for n in ast.walk(fn) if isinstance(n, ast.Global) for x in n.names}
    return loads, bound - glob


def module_bindings(tree):
    """Names bound at module level: {name: ('import', stmt, alias) | ('other', None, None)}. Direct top-level imports
    are copied into module.py; anything else (defs, classes, assignments, imports inside top-level if/try) is imported
    from the original module."""
    out = {}
    def mark(name, v):
        if name not in out or out[name][0] != 'import': out[name] = v
    def visit(st, top):
        if isinstance(st, (ast.Import, ast.ImportFrom)):
            for a in st.names:
                if a.name != '*': mark((a.asname or a.name).split('.')[0], ('import', st, a) if top else ('other', None, None))
            return
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): mark(st.name, ('other', None, None)); return
        for n in ast.iter_child_nodes(st):
            if isinstance(n, ast.stmt): visit(n, False)
            else:
                for m in ast.walk(n):
                    if isinstance(m, ast.Name) and not isinstance(m.ctx, ast.Load): mark(m.id, ('other', None, None))
    for st in tree.body: visit(st, True)
    return out


def reindent(lines, from_col, to_col):
    """Shift code lines from column from_col to to_col; lines with less leading whitespace (string interiors) are
    left as they are, so string literal contents do not change for to_col == from_col."""
    out = []
    for l in lines:
        ws = len(l) - len(l.lstrip(' '))
        out.append(' ' * to_col + l[from_col:] if ws >= from_col and l.strip() else l)
    return out


def abs_from(st, module, is_pkg):
    if not st.level: return st.module
    parts = module.split('.') if is_pkg else module.split('.')[:-1]
    base = parts[:len(parts) - (st.level - 1)] if st.level > 1 else parts
    return '.'.join(base + ([st.module] if st.module else []))


def import_line(st, a, module, is_pkg):
    alias = f' as {a.asname}' if a.asname else ''
    if isinstance(st, ast.Import): return f'import {a.name}{alias}'
    return f'from {abs_from(st, module, is_pkg)} import {a.name}{alias}'


def strip_doctests(lines, ds_first, ds_last):
    """lines: list of the def's source lines (absolute numbering offset handled by caller via indices)."""
    out, drop = [], False
    for i, l in enumerate(lines):
        inside = ds_first <= i <= ds_last
        s = l.strip()
        if inside and (s.startswith('>>>') or (drop and s and not s.startswith(('"""', "'''")))):
            drop = True
            if i == ds_last:  # keep the closing quotes
                q = '"""' if '"""' in l else "'''"
                out.append(l[:len(l) - len(l.lstrip())] + q)
            continue
        if inside and drop and not s: drop = False
        out.append(l)
    return out


def extract(cand, src):
    """Returns (module_text, info) or (None, reason)."""
    tree = ast.parse(src); fn = shadow.find_def(tree, cand.get('cls'), cand['function'])
    if fn is None: return None, 'target not found'
    is_pkg = cand['path'].endswith('__init__.py')
    L = src.split('\n'); start = min([d.lineno for d in fn.decorator_list] + [fn.lineno]) - 1; end = fn.end_lineno
    lines = L[start:end]
    b0 = fn.body[0]
    if isinstance(b0, ast.Expr) and isinstance(getattr(b0, 'value', None), ast.Constant) and isinstance(b0.value.value, str):
        lines = strip_doctests(lines, b0.lineno - 1 - start, b0.end_lineno - 1 - start)
    body = '\n'.join(reindent(lines, fn.col_offset, 0))
    try: ftree = ast.parse(body)
    except SyntaxError: return None, 'parse failure after doctest strip'
    f2 = ftree.body[0]; doc = ast.get_docstring(f2) or ''
    if not set(EXC.findall(doc)) & set(cand['docExceptions']): return None, 'obligation only in doctest'
    loads, bound = scope_names(fn)
    mb = module_bindings(tree); own = {cand.get('cls') or cand['function']}
    imports, from_orig = [], []
    for name in sorted(loads - bound - own):
        if name in mb:
            kind, st, a = mb[name]
            if kind == 'import':
                line = import_line(st, a, cand['module'], is_pkg)
                if line not in imports: imports.append(line)
            else: from_orig.append(name)
        elif hasattr(builtins, name) or name in ('__name__', '__file__', '__doc__', '__builtins__', '__spec__', '__loader__', '__package__'):
            continue
        else: from_orig.append(name)  # star import or dynamic: import from the original (fails if absent -> excluded)
    fut = [f'from __future__ import {a.name}' for st in tree.body if isinstance(st, ast.ImportFrom) and st.module == '__future__' for a in st.names]
    head = fut + sorted(imports)
    if from_orig: head.append(f"from {cand['module']} import {', '.join(from_orig)}")
    if cand.get('cls'):
        c = cand['cls']; head.append(f"from {cand['module']} import {c} as _{c}Base")
        text = '\n'.join(head) + f'\n\n\nclass {c}(_{c}Base):\n' + '\n'.join(reindent(body.split('\n'), 0, 4)) + '\n'
    else:
        text = '\n'.join(head) + ('\n\n\n' if head else '') + body + '\n'
    try: ast.parse(text)
    except SyntaxError: return None, 'parse failure of module.py'
    if len(text) > MAX_CHARS: return None, f'too large (> {MAX_CHARS} chars)'
    return text, {'imports': len(imports), 'fromOriginal': from_orig, 'docStripped': len(lines) != end - start,
                  'chars': len(text)}


def calls_of(cand):
    """[(kind, call, expected)] all recorded calls for the extraction check."""
    out = []
    for si, s in enumerate(cand['sites']):
        for ti, t in enumerate(s['triggers']): out.append(('trigger', {**t, 'site': si, 'ti': ti}, t['exc']))
    for r in cand.get('returned', []): out.append(('returned', r, r.get('ret')))
    for r in cand.get('otherRaised', []): out.append(('other', r, r['exc']))
    return out


def job(cand, jid, call, rel):
    j = {'id': jid, 'root': cand.get('root', cand['source']), 'module': 'module', 'function': cand['function'], 'path': rel,
         'standalone': True, 'args': call['args'], 'timeout': 2}
    if cand.get('cls'): j.update(cls=cand['cls'], ctor=call.get('ctor') or [])
    return j


def matches(kind, exp, r):
    if r is None: return False
    if kind == 'trigger': return r.get('kind') == 'raised' and r.get('exc') == exp and bool(r.get('inFunc'))
    if kind == 'returned': return r.get('kind') == 'returned' and (exp is None or r.get('ret') is None or r.get('ret') == exp)
    return r.get('kind') == 'raised' and r.get('exc') == exp


def verify(cand, text):
    calls = calls_of(cand); rel = 'x/module.py'
    jobs = [job(cand, f'{k}|{i}', c, rel) for i, (k, c, _) in enumerate(calls)]
    with shadow.Shadow(cand) as sh:
        res = {r['id']: r for r in run_box.run(jobs, files={rel: text}, timeout_total=900, mounts=sh.mounts)}
    bad, lines = [], []
    for i, (k, c, exp) in enumerate(calls):
        r = res.get(f'{k}|{i}')
        if not matches(k, exp, r): bad.append({'kind': k, 'expected': exp, 'got': {x: (r or {}).get(x) for x in ('kind', 'exc', 'inFunc', 'ret')}})
        if k == 'trigger': lines.append({'site': c['site'], 'ti': c['ti'], 'moduleLine': (r or {}).get('line')})
    kinds = {(r or {}).get('kind') for r in res.values()}
    return {'nCalls': len(calls), 'mismatches': bad[:5], 'nMismatch': len(bad), 'importError': kinds == {'import_error'}, 'triggerLines': lines}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('triggers'); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    T = json.load(open(a.triggers)); rows, todo = [], []
    for ci, c in enumerate(T['candidates']):
        if not c['eligible']: continue
        src = open(os.path.join(shadow.HOST_ROOT[c.get('root', c['source'])], c['path']), encoding='utf-8', errors='replace').read()
        text, info = extract(c, src)
        row = {'cid': ci, **{k: c.get(k) for k in ('source', 'root', 'package', 'module', 'path', 'kind', 'cls', 'function', 'docExceptions', 'twinOf', 'contractCheckRecognises')}}
        if text is None: rows.append({**row, 'extracted': False, 'reason': info}); continue
        row.update(extractInfo=info, moduleSha256=hashlib.sha256(text.encode()).hexdigest()); todo.append((row, c, text)); rows.append(row)
    def work(item):
        row, c, text = item
        try: v = verify(c, text)
        except Exception as e: v = {'error': f'{type(e).__name__}: {e}'}
        return row, v
    with ThreadPoolExecutor(a.workers) as ex: results = list(ex.map(work, todo))
    os.makedirs(os.path.join(a.out, 'modules'))
    for (row, c, text), (_, v) in zip(todo, results):
        row['verify'] = v
        ok = 'error' not in v and not v['importError'] and v['nMismatch'] == 0
        row['extracted'] = ok
        if not ok: row['reason'] = 'import failure' if v.get('importError') else ('runner error' if 'error' in v else 'behaviour differs')
        d = os.path.join(a.out, 'modules', str(row['cid'])); os.makedirs(d); open(os.path.join(d, 'module.py'), 'x').write(text)
    # literal overlap of reference triggers with the (stripped) docstring: share of triggers whose every non-trivial
    # argument literal appears verbatim in the docstring (reviewer item 4: hidden-test overlap)
    for row, c, text in todo:
        doc = ast.get_docstring(shadow.find_def(ast.parse(text), c.get('cls'), c['function'])) or ''
        trig = [t for s in c['sites'] for t in s['triggers']]
        lit = [all(x in doc for x in t['args'] if len(x) > 2) and any(len(x) > 2 for x in t['args']) for t in trig]
        row['triggerLiteralInDoc'] = sum(lit) / len(lit) if lit else 0.0
    json.dump({'from': os.path.relpath(a.triggers, os.path.dirname(a.out)), 'maxChars': MAX_CHARS, 'rows': rows},
              open(os.path.join(a.out, 'extract.json'), 'x'), indent=1)
    from collections import Counter
    ok = [r for r in rows if r['extracted']]
    print('eligible', len(rows), 'extracted+verified', len(ok), 'packages', len({(r['source'], r['package']) for r in ok}),
          Counter(r.get('reason') for r in rows if not r['extracted']), Counter(r['kind'] for r in ok))


if __name__ == '__main__':
    main()
