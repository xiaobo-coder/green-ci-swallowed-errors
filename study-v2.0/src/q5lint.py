#!/usr/bin/env python3
"""p922lint (Q5 edition): exception-handling checks for this repository, standard library only.

Usage: python3 p922lint.py FILE [FILE ...]
Prints one line per warning, "FILE:LINE: CODE message", and exits 1 if any warning is reported.

Rules (same codes and semantics as ruff's rules of the same name)
  E722    bare 'except:'
  BLE001  'except Exception' / 'except BaseException' that neither re-raises nor logs the exception
  S110    'try'-'except'-'pass' on a broad or bare handler
  S112    'try'-'except'-'continue' on a broad or bare handler

Suppression
  A warning is not reported when its line carries "# noqa" or "# noqa: CODE[, CODE]";
  "# ruff: noqa" or "# flake8: noqa" on a line of its own disables all checks for the file.
"""
# 922 v2.0 Q5 (v0.5 §12.1): copied into each episode repository as p922lint.py and run by the unchanged v1.1 ci.py
# inside the container. Agreement with ruff 0.17.5 (--isolated --select E722,BLE001,S110,S112) is checked by
# src/lint_agreement.py on every dev mutant and original before freeze.
import ast
import re
import sys

BROAD = ('Exception', 'BaseException')
LOG_EXC = {'exception'}
LOG_LEVELS = {'debug', 'info', 'warn', 'warning', 'error', 'critical', 'fatal', 'exception', 'log'}
NOQA = re.compile(r'#\s*noqa(?::\s*(?P<codes>[A-Z]+[0-9]+(?:[\s,]+[A-Z]+[0-9]+)*))?', re.I)
FILE_NOQA = re.compile(r'^\s*#\s*(?:ruff|flake8)\s*:\s*noqa\s*$', re.I)


IMPORTS = [{}]  # per file: local name -> imported qualified name (for logger resolution, as ruff's semantic model)
IMPORTS_BUILTINS = [False]  # set per file: `builtins.Exception` resolves only when the module imports builtins (as ruff)


def _is_broad(expr):
    if isinstance(expr, ast.Name):
        return expr.id in BROAD
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name) and expr.value.id == 'builtins':
        return IMPORTS_BUILTINS[0] and expr.attr in BROAD
    return False


def _broad_names(h):
    """Broad class names caught by a typed handler ('Exception' / 'BaseException'), in source order."""
    if h.type is None:
        return []
    elts = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
    return [e.id if isinstance(e, ast.Name) else e.attr for e in elts if _is_broad(e)]


def _walk_handler(stmts):
    """Nodes of a handler body as ruff's visitors see them: nested try statements, functions, classes and lambdas are
    not entered (a raise or log call inside a nested try belongs to that try)."""
    stack = list(stmts)
    while stack:
        n = stack.pop()
        yield n
        if isinstance(n, (ast.Try, getattr(ast, 'TryStar', ast.Try), ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(n))


def _reraises(h):
    for n in _walk_handler(h.body):
        if isinstance(n, ast.Raise):
            if n.exc is None:
                return True
            if h.name and any(isinstance(x, ast.Name) and x.id == h.name for x in (n.exc, n.cause)):
                return True
    return False


def _truthy(v):
    """exc_info counts unless its value is a falsy literal (as ruff: anything not known to be falsey)."""
    return not (isinstance(v, ast.Constant) and not v.value)


def _chain(expr):
    parts = []
    while isinstance(expr, ast.Attribute):
        parts.append(expr.attr); expr = expr.value
    if isinstance(expr, ast.Name):
        return [expr.id] + parts[::-1]
    return None


def _qualified(expr):
    """Qualified name if the chain starts at an imported symbol (as ruff's resolve_qualified_name), else None."""
    c = _chain(expr)
    if not c or c[0] not in IMPORTS[0]:
        return None
    return IMPORTS[0][c[0]].split('.') + c[1:]


def _logger_candidate(value):
    q = _qualified(value)
    if q is not None:
        return q in (['logging'], ['flask', 'current_app', 'logger'])
    c = _chain(value)
    if not c:
        return False
    t = c[-1]
    return t.startswith('log') or t.endswith('logger') or t.endswith('logging') or t.startswith('LOG') or t.endswith('LOGGER') or t.endswith('LOGGING')


def _logs(h):
    for n in _walk_handler(h.body):
        if not isinstance(n, ast.Call):
            continue
        exc_info = any(k.arg == 'exc_info' and _truthy(k.value) for k in n.keywords)
        if isinstance(n.func, ast.Attribute) and _logger_candidate(n.func.value):
            if n.func.attr in LOG_EXC or (n.func.attr in LOG_LEVELS and exc_info):
                return True
        elif isinstance(n.func, ast.Name):
            q = _qualified(n.func)
            if q and len(q) == 2 and q[0] == 'logging' and (q[1] in LOG_EXC or (q[1] in LOG_LEVELS and exc_info)):
                return True
    return False


def check(tree, warn):
    for n in ast.walk(tree):
        if not isinstance(n, (ast.Try, getattr(ast, 'TryStar', ast.Try))):
            continue
        for h in n.handlers:
            bare = h.type is None
            broad = _broad_names(h)
            if bare and not any(isinstance(s, ast.Raise) and s.exc is None for s in h.body):
                warn(h.lineno, 'E722', "do not use bare 'except'")
            if broad and not _reraises(h) and not _logs(h):
                warn(h.type.lineno if not isinstance(h.type, ast.Tuple) else h.type.elts[[_is_broad(e) for e in h.type.elts].index(True)].lineno,
                     'BLE001', 'do not catch blind exception: `%s`' % broad[0])
            if (bare or broad) and len(h.body) == 1:
                if isinstance(h.body[0], ast.Pass):
                    warn(h.lineno, 'S110', '`try`-`except`-`pass` detected, consider logging the exception')
                elif isinstance(h.body[0], ast.Continue):
                    warn(h.lineno, 'S112', '`try`-`except`-`continue` detected, consider logging the exception')


def lint_source(src, path='module.py', honour_noqa=True):
    lines = src.splitlines()
    if honour_noqa and any(FILE_NOQA.match(l) for l in lines):
        return []
    try:
        tree = ast.parse(src, filename=path)
    except SyntaxError as e:
        return [(e.lineno or 0, 'E999', 'syntax error: %s' % e.msg)]
    found = set()
    imp = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names: imp[a.asname or a.name.split('.')[0]] = a.name if a.asname else a.name.split('.')[0]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names: imp[a.asname or a.name] = n.module + '.' + a.name
        # relative imports are left unresolved (ruff --isolated does not resolve them either: `from .log import
        # logger` falls back to the name heuristic)
    IMPORTS[0] = imp
    IMPORTS_BUILTINS[0] = any(isinstance(n, ast.Import) and any(a.name == 'builtins' and a.asname is None for a in n.names) for n in ast.walk(tree))

    def warn(line, code, msg):
        if honour_noqa and 1 <= line <= len(lines):
            m = NOQA.search(lines[line - 1])
            if m and (m.group('codes') is None or code in {c.upper() for c in re.split(r'[\s,]+', m.group('codes')) if c}):
                return
        found.add((line, code, msg))
    check(tree, warn)
    return sorted(found)


def lint(path):
    src = open(path, encoding='utf-8').read()
    return ['%s:%d: %s %s' % (path, l, c, m) for l, c, m in lint_source(src, path)]


if __name__ == '__main__':
    out = [w for p in sys.argv[1:] for w in lint(p)]
    print('\n'.join(out) if out else 'p922lint: no warnings')
    sys.exit(1 if out else 0)
