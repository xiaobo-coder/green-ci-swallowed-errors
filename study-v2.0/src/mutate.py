#!/usr/bin/env python3
"""922 v2.0 Q1, step 3: fixed swallow-mutation operators (text level; everything outside the site is byte-identical).
At a site (a top-level statement S of the function body through which a documented exception E propagated, from
ref_triggers.py) the operators wrap S:
    M1  try: S  except E:          return None     narrowed handler returning a default (the dominant agent repair family)
    M2  try: S  except Exception:  return None     broad handler returning a default
    M3  try: S  except:            pass            bare swallow
    C1  try: S  except E:          raise           behavior-preserving control (non-violating by construction)
    C0  unmutated original                         non-violating control
<fallback>: `return None` (swallow and return a default immediately; dev-002 showed that an assigned fallback is
often re-raised by later code, giving equivalent mutants). M3 keeps `pass`.
E is the most specific documented exception class seen at the site, referenced by the name the module can resolve:
the class name if it is a builtin or defined/imported at module top level, otherwise its nearest builtin base.
  python3 -I src/mutate.py results/triggers-X/triggers.json results/mutants-X"""
import ast, builtins, hashlib, json, os, sys

OPS = ['C0', 'C1', 'M1', 'M2', 'M3']


def resolvable(src, name):
    if hasattr(builtins, name): return True
    t = ast.parse(src)
    for n in t.body:
        if isinstance(n, ast.ClassDef) and n.name == name: return True
        if isinstance(n, (ast.Import, ast.ImportFrom)) and any((a.asname or a.name).split('.')[-1] == name for a in n.names): return True
        if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == name for x in n.targets): return True
    return False


def exc_name(src, trig):
    """Most specific documented class name resolvable in the module, else nearest builtin base from the observed MRO."""
    mro_doc = [n for n in trig.get('mro', []) if n in trig['documented']] or trig['documented']
    for n in mro_doc:
        if resolvable(src, n): return n
    for n in trig.get('mro', []):
        if hasattr(builtins, n) and n not in ('object', 'BaseException'): return n
    return 'Exception'


def fallback(stmt_src, kind):
    first = stmt_src.lstrip()
    if kind == 'Return': return 'return None'
    if kind in ('Assign', 'AnnAssign'):
        t = ast.parse(first).body[0]
        tgt = t.targets[0] if kind == 'Assign' else t.target
        if isinstance(tgt, ast.Name): return f'{tgt.id} = None'
    return 'pass'


def wrap(src, lines, kind, op, E):
    L = src.split('\n'); a, b = lines[0] - 1, lines[1]
    block = L[a:b]; ind = len(block[0]) - len(block[0].lstrip())
    pad = ' ' * ind
    body = [('    ' + x if x.strip() else x) for x in block]
    if op == 'C1': handler, fb = f'except {E}:', 'raise'
    elif op == 'M1': handler, fb = f'except {E}:', 'return None'
    elif op == 'M2': handler, fb = 'except Exception:', 'return None'
    else: handler, fb = 'except:', 'pass'
    new = [pad + 'try:'] + body + [pad + handler, pad + '    ' + fb]
    return '\n'.join(L[:a] + new + L[b:])


def main():
    tpath, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    T = json.load(open(tpath)); data = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(tpath)))), 'data')
    roots = {'stdlib': os.path.join(data, 'stdlib-3.12.15'), 'pypi': os.path.join(data, 'pypkgs-p922tools')}
    units = []; os.makedirs(os.path.join(out, 'src'))
    for ci, c in enumerate(T['candidates']):
        if not c['eligible']: continue
        src = open(os.path.join(roots[c['source']], c['path']), encoding='utf-8', errors='replace').read()
        for si, s in enumerate(c['sites']):
            trig = s['triggers'][0]; E = exc_name(src, {**trig, 'mro': trig.get('mro') or [trig['exc']] + trig['documented']})
            for op in OPS:
                msrc = src if op == 'C0' else wrap(src, s['lines'], s['stmt'], op, E)
                try: ast.parse(msrc)
                except SyntaxError: continue
                uid = f'{ci}-{si}-{op}'; rel = os.path.join('src', uid, os.path.basename(c['path']))
                os.makedirs(os.path.join(out, 'src', uid)); open(os.path.join(out, rel), 'x').write(msrc)
                units.append({'unit': uid, 'cand': ci, 'site': si, 'op': op, 'exc': E, 'source': c['source'], 'module': c['module'],
                              'path': c['path'], 'function': c['function'], 'siteLines': s['lines'], 'mutantFile': rel,
                              'sha256': hashlib.sha256(msrc.encode()).hexdigest(), 'triggers': [t['args'] for t in s['triggers']]})
    json.dump({'from': os.path.relpath(tpath, os.path.dirname(out)), 'ops': OPS, 'n': len(units), 'units': units},
              open(os.path.join(out, 'units.json'), 'x'), indent=1)
    from collections import Counter
    print('units', len(units), Counter(u['op'] for u in units))


if __name__ == '__main__':
    main()
