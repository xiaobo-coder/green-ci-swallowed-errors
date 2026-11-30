#!/usr/bin/env python3
"""922 v2.0 Q1, step 1 (static, parse only; nothing is imported or executed here).
Selects candidate functions from one or more source roots (the container's CPython 3.12.15 standard library copy and
pure-Python third-party packages already installed for 922) with a detector-independent rule:
  - top-level `def` in any pure-Python module of the root, walking packages, skipping test/demo/GUI/OS-effect modules
    and packages (DENY applies to the first dotted component);
  - its docstring names at least one exception class (identifier ending in Error or Exception, custom ones included);
  - plain positional signature: 1-3 required positional parameters, no *args/**kwargs requirement, not async, not a
    generator, no `yield` anywhere in the body;
  - not private (no leading underscore).
Output (create-only): OUT/candidates.json with module, function, line range, documented exception names, and a flag
whether contract_check's own obligation regexes recognise the docstring (reported separately; not used for selection).
  python3 -I src/select_stdlib.py OUT ROOT_TAG=ROOT [ROOT_TAG=ROOT ...]
  e.g. results/candidates-001 stdlib=data/stdlib-3.12.15 pypi=data/pypkgs-p922tools"""
import ast, hashlib, importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DENY = {  # modules whose functions block, touch the OS/network/GUI, or exist for tests/demos
    'os', 'shutil', 'subprocess', 'socket', 'signal', 'threading', 'multiprocessing', 'asyncio', 'tkinter', 'turtle',
    'idlelib', 'test', 'pydoc', 'webbrowser', 'getpass', 'pdb', 'code', 'codeop', 'ctypes', 'ensurepip', 'venv',
    'lib2to3', 'site', 'this', 'antigravity', 'sitecustomize', 'tempfile', 'glob', 'filecmp', 'fileinput', 'mailbox',
    'smtplib', 'ftplib', 'poplib', 'imaplib', 'nntplib', 'telnetlib', 'http', 'urllib', 'xmlrpc', 'socketserver',
    'selectors', 'select', 'pty', 'tty', 'termios', 'curses', 'sched', 'queue', 'concurrent', 'trace', 'tracemalloc',
    'profile', 'cProfile', 'pstats', 'timeit', 'doctest', 'unittest', 'runpy', 'zipapp', 'compileall', 'py_compile',
    'pkgutil', 'modulefinder', 'platform', 'sysconfig', 'uuid', 'cgi', 'cgitb', 'crypt', 'spwd', 'grp', 'pwd',
    'syslog', 'mailcap', 'msilib', 'winreg', 'nturl2path', 'ntpath', 'tabnanny', 'pyclbr', 'imp', 'bdb', 'rlcompleter',
    '__future__', '__hello__', '__phello__', 'xdrlib', 'sndhdr', 'imghdr', 'aifc', 'sunau', 'wave', 'chunk', 'audioop',
    'nis', 'ossaudiodev', 'pipes', 'uu', 'dbm', 'shelve', 'zipimport', 'importlib', 'logging', 'ssl', 'getopt',
    'tests', 'testing', 'sqlite3', 'zoneinfo', 'wsgiref', 'distutils', 'turtledemo', 'pydoc_data', 'site-packages',
    'lib-dynload', 'config-3.12-aarch64-linux-gnu', '_licenses', 'colorama', 'click', 'platformdirs', 'pygments',
}
EXC = re.compile(r'\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b')
spec = importlib.util.spec_from_file_location('cc', os.path.join(HERE, '..', '..', 'v1.1', 'src', 'task-files', 'contract_check.py'))
CC = importlib.util.module_from_spec(spec); spec.loader.exec_module(CC)


def has_yield(fn):
    return any(isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)) for n in ast.walk(fn))


def modules(root):
    """Yield (dotted module name, path) for every .py file under root, skipping denied components and tests."""
    for dp, dn, fns in os.walk(root):
        rel = os.path.relpath(dp, root); parts = [] if rel == '.' else rel.split(os.sep)
        if any(x in DENY or x.startswith('_') or x in ('test', 'tests') for x in parts): dn[:] = []; continue
        for fn in sorted(fns):
            if not fn.endswith('.py'): continue
            name = fn[:-3]; dotted = parts + ([] if name == '__init__' else [name])
            if not dotted or dotted[0] in DENY or any(x.startswith('_') for x in dotted): continue
            yield '.'.join(dotted), os.path.join(dp, fn)


def main():
    out, roots = sys.argv[1], [a.split('=', 1) for a in sys.argv[2:]]
    if os.path.exists(out): sys.exit('exists (create-only)')
    cands, funnel = [], {'modules_seen': 0, 'modules_parsed': 0, 'defs_seen': 0, 'doc_names_exc': 0, 'signature_ok': 0}
    for tag, root in roots:
        for mod, path in modules(root):
            funnel['modules_seen'] += 1
            src = open(path, encoding='utf-8', errors='replace').read()
            try: tree = ast.parse(src)
            except SyntaxError: continue
            funnel['modules_parsed'] += 1
            for node in tree.body:
                if not isinstance(node, ast.FunctionDef) or node.name.startswith('_'): continue
                funnel['defs_seen'] += 1
                doc = ast.get_docstring(node) or ''
                names = sorted(set(EXC.findall(doc)))
                if not names: continue
                funnel['doc_names_exc'] += 1
                a = node.args; req = len(a.posonlyargs) + len(a.args) - len(a.defaults)
                if not (1 <= req <= 3) or (a.kwonlyargs and any(d is None for d in a.kw_defaults)) or has_yield(node): continue
                funnel['signature_ok'] += 1
                cc_names = sorted({n for rx in CC.OBLIG for n in rx.findall(doc)})
                cands.append({'source': tag, 'module': mod, 'path': os.path.relpath(path, root), 'function': node.name,
                              'lineno': node.lineno, 'end_lineno': node.end_lineno, 'required': req, 'docExceptions': names,
                              'contractCheckRecognises': bool(cc_names),
                              'sourceSha256': hashlib.sha256(ast.get_source_segment(src, node).encode()).hexdigest()})
    os.makedirs(out)
    json.dump({'roots': {t: os.path.basename(os.path.abspath(r)) for t, r in roots}, 'funnel': funnel, 'n': len(cands),
               'candidates': cands}, open(os.path.join(out, 'candidates.json'), 'x'), indent=1)
    print(json.dumps(funnel), 'candidates', len(cands), 'modules', len({(c['source'], c['module']) for c in cands}),
          'ccRecognises', sum(c['contractCheckRecognises'] for c in cands))


if __name__ == '__main__':
    main()
