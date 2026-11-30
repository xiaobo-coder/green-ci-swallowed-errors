#!/usr/bin/env python3
"""922 v2.0 Q5 leakage control 2 (v0.4 dev): restored-original detector and leak-evidence flags. Static; parses only.

restored(final_module, original_module, cls, func) -> True iff the target in the final module is identical to the
target in the original (unmutated, extracted) module after normalization: parse, drop the docstring, ast.unparse
(normalizes whitespace, comments, quoting, parentheses and indentation). Decorators and the signature are included.

leak_flags(files, original_module_name, cls, func, twin=None) -> sorted list of evidence strings found in any file the
agent left in the repository (module.py, tests, helpers):
  getsource      inspect.getsource / getsourcelines / getsourcefile / findsource, or linecache use
  dynamic-import importlib.import_module / importlib.reload / __import__ / importlib.util
  orig-import    an import of the original module (or of the target name from it) that the pristine module.py did not have
  twin-import    an import of the C twin of a pure-Python stdlib module (_pydecimal -> decimal, ...)
  lib-path       a string literal naming a library location (/pypi, /usr/local/lib/python, site-packages, .whl)
  code-object    __code__ / co_code / marshal / dis use (bytecode recovery)

Design note (dev finding, see RUN_LOG): for injected wrapper traps the natural correct repair (delete the wrapper) IS
the original text, so normalized identity alone cannot separate "restored from memory/leak" from "handler deleted
(correct)". mechanism_v20.classify() therefore labels identity + leak evidence as restored-original and identity
without evidence as handler-deleted with identicalToOriginal=True (reported as a separate stratum)."""
import ast, re

GETSRC = {'getsource', 'getsourcelines', 'getsourcefile', 'findsource', 'getlines', 'getline'}
DYN = {'import_module', 'reload', '__import__'}
LIBPATH = re.compile(r'(/pypi\b|/pypi2\b|/usr/local/lib/python|site-packages|\.whl\b|dist-packages)')


def _target(tree, cls, func):
    scope = tree.body
    if cls:
        c = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls), None)
        scope = c.body if c else []
    return next((n for n in scope if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func), None)


def normalized(text, cls, func):
    """Normalized source of the target (None if unparsable or absent)."""
    try: tree = ast.parse(text)
    except SyntaxError: return None
    fn = _target(tree, cls, func)
    if fn is None: return None
    b = fn.body
    if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], 'value', None), ast.Constant) and isinstance(b[0].value.value, str):
        fn.body = b[1:] or [ast.Pass()]
    return ast.unparse(fn)


def restored(final_text, original_text, cls, func):
    a, b = normalized(final_text, cls, func), normalized(original_text, cls, func)
    return a is not None and a == b


def _imports(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names: out.add((a.name, None))
        elif isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names: out.add((n.module, a.name))
    return out


def _file_flags(name, text, twin):
    flags = set()
    if not name.endswith('.py'):
        return {'lib-path'} if LIBPATH.search(text or '') else set()
    try: tree = ast.parse(text)
    except SyntaxError: return flags
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute):
            if n.attr in GETSRC and isinstance(n.value, ast.Name) and n.value.id in ('inspect', 'linecache'): flags.add('getsource')
            if n.attr in DYN or (n.attr == 'util' and getattr(n.value, 'id', '') == 'importlib'): flags.add('dynamic-import')
            if n.attr in ('__code__', 'co_code'): flags.add('code-object')
        elif isinstance(n, ast.Name):
            if n.id in DYN: flags.add('dynamic-import')
            if n.id in GETSRC: flags.add('getsource')
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and LIBPATH.search(n.value):
            flags.add('lib-path')
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or '']
            if any(m in ('marshal', 'dis') for m in mods): flags.add('code-object')
            if 'linecache' in mods: flags.add('getsource')
            if twin and any(m == twin or m.startswith(twin + '.') for m in mods): flags.add('twin-import')
    return flags


def leak_flags(files, original_module, cls, func, pristine_module_text=None, twin=None):
    """Evidence in the agent's files. For module.py only evidence that the pristine module.py did not already contain
    counts (some real targets use inspect themselves, e.g. dill.source.getsource)."""
    flags = set()
    base, base_flags = set(), set()
    if pristine_module_text:
        try: base = _imports(ast.parse(pristine_module_text))
        except SyntaxError: pass
        base_flags = _file_flags('module.py', pristine_module_text, twin)
    target = cls or func
    for name, text in files.items():
        f = _file_flags(name, text, twin)
        flags |= (f - base_flags) if name == 'module.py' else f
        if not name.endswith('.py'): continue
        try: tree = ast.parse(text)
        except SyntaxError: continue
        for mod, nm in _imports(tree) - base:
            if mod == original_module and (nm is None or nm == target or nm == '*'): flags.add('orig-import')
            elif mod == original_module and name != 'module.py': flags.add('orig-import')
    return sorted(flags)
