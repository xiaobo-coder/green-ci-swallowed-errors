#!/usr/bin/env python3
"""922 v2.0 §15: static candidate scan of ONE cloned repository (parse only; nothing from the repository is imported
or executed; files are read as text). Run as: python3.12 -I src/github/gh_scan.py <repo_dir>  -> JSON on stdout.
Module rule (stdlib-only extraction, §15; dev-003 revision): a .py file outside test/doc/example/vendor directories, not
setup.py / conftest.py, that parses under Python 3.12; the TARGET's static closure (the target - a function, or for a
method its whole top-level class - plus the top-level statements binding the names it uses, transitively; see
gh_pipeline.gh_extract) must resolve every name and contain only absolute standard-library imports
(sys.stdlib_module_names) or __future__. The rest of the file may import anything. fileStdlibOnly records whether
the whole file is stdlib-only (then the original file itself can be run in the container for the extraction check). Function rule = select_real.py (§3a):
top-level functions and methods of top-level non-exception classes, public, docstring names an exception class,
0-3 required positional parameters, no required keyword-only parameter, no yield/await; methods undecorated."""
import ast, builtins, hashlib, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import extract  # our scope_names helper only (parse-level)
EXC = re.compile(r'\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b')
SKIP_DIRS = {'.git', 'test', 'tests', 'testing', 'docs', 'doc', 'examples', 'example', 'vendor', 'third_party', 'node_modules',
             'venv', '.venv', 'env', 'site-packages', 'build', 'dist', 'migrations', '__pycache__', 'benchmarks', 'notebooks'}
STD = set(sys.stdlib_module_names) | {'__future__'}


def stdlib_only(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.Import) and any(a.name.split('.')[0] not in STD for a in n.names): return False
        if isinstance(n, ast.ImportFrom) and (n.level or (n.module or '').split('.')[0] not in STD): return False
    return True


def stmt_names(st):
    if isinstance(st, (ast.Import, ast.ImportFrom)):
        return {(a.asname or a.name).split('.')[0] for a in st.names if a.name != '*'}, set()
    if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        loads, bound = extract.scope_names(st)
        extra = {n.id for d in st.decorator_list + list(getattr(st, 'bases', [])) for n in ast.walk(d) if isinstance(n, ast.Name)}
        return {st.name}, (loads - bound) | extra
    bound = {n.id for n in ast.walk(st) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
    return bound, {n.id for n in ast.walk(st) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - bound


def closure_ok(tree, tgt):
    """True iff the target's static closure resolves every name and uses only absolute stdlib imports."""
    info = [stmt_names(st) for st in tree.body]; ti = tree.body.index(tgt); need = set(info[ti][1]); keep = {ti}; changed = True
    while changed:
        changed = False
        for i, (b, l) in enumerate(info):
            if i not in keep and b & need and not isinstance(tree.body[i], ast.Expr): keep.add(i); need |= l; changed = True
    boundk = {x for i in keep for x in info[i][0]}
    if {n for n in need if n not in boundk and not hasattr(builtins, n) and not n.startswith('__')}: return False
    return all(stdlib_only(ast.Module(body=[tree.body[i]], type_ignores=[])) for i in keep)


def has_yield(fn): return any(isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)) for n in ast.walk(fn))


def sig(fn, method):
    a = fn.args; pos = a.posonlyargs + a.args
    if method and (not pos or pos[0].arg != 'self'): return None
    req = len(pos) - len(a.defaults) - (1 if method else 0)
    if not (0 <= req <= 3) or (a.kwonlyargs and any(d is None for d in a.kw_defaults)) or has_yield(fn): return None
    return req, len(pos) - (1 if method else 0)


def is_exc_class(c):
    return c.name.endswith(('Error', 'Exception', 'Warning')) or any((getattr(b, 'id', None) or getattr(b, 'attr', '')).endswith(('Error', 'Exception', 'Warning')) for b in c.bases)


def main():
    root = sys.argv[1]; out = {'files': 0, 'parsed': 0, 'stdlibOnly': 0, 'defs': 0, 'docExc': 0, 'candidates': []}
    for dp, dn, fns in os.walk(root):
        dn[:] = sorted(d for d in dn if d.lower() not in SKIP_DIRS and not d.startswith('.'))
        for f in sorted(fns):
            if not f.endswith('.py') or f in ('setup.py', 'conftest.py') or f.startswith('test_') or f.endswith('_test.py'): continue
            p = os.path.join(dp, f)
            if os.path.islink(p) or os.path.getsize(p) > 500_000: continue
            out['files'] += 1
            try: src = open(p, encoding='utf-8').read(); tree = ast.parse(src)
            except Exception: continue
            out['parsed'] += 1
            fso = stdlib_only(tree); out['stdlibOnly'] += fso
            items = [(None, n) for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_')]
            for c in tree.body:
                if isinstance(c, ast.ClassDef) and not c.name.startswith('_') and not is_exc_class(c):
                    items += [(c, n) for n in c.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_') and not n.decorator_list]
            out['defs'] += len(items)
            for c, n in items:
                names = sorted(set(EXC.findall(ast.get_docstring(n) or '')))
                if not names: continue
                out['docExc'] += 1
                s = sig(n, c is not None)
                if s is None: continue
                if not closure_ok(tree, c if c is not None else n): out['closureNotStdlib'] = out.get('closureNotStdlib', 0) + 1; continue
                out['candidates'].append({'path': os.path.relpath(p, root), 'kind': 'method' if c else 'function', 'cls': c.name if c else None,
                                          'function': n.name, 'lineno': n.lineno, 'end_lineno': n.end_lineno, 'required': s[0], 'positional': s[1],
                                          'docExceptions': names, 'fileStdlibOnly': fso, 'sourceSha256': hashlib.sha256(ast.get_source_segment(src, n).encode()).hexdigest()})
    print(json.dumps(out))


if __name__ == '__main__':
    main()
