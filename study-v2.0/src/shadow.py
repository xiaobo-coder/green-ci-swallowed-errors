#!/usr/bin/env python3
"""922 v2.0 Q5 leakage control 1: shadowing the original in the container (v0.4 dev design).

Why not "import of the original path fails": most targets live in package submodules that the package's own
__init__ imports (idna/__init__ -> idna.core) and that the extracted module.py itself needs for helpers, so removing the
module breaks the package. Instead the *original target* is removed from every copy the container can see:
  1. a shadow copy of the original module file in which the target function (or method) keeps its signature but its
     docstring and body are replaced by `raise RuntimeError(SHADOW_MSG)`; it is bind-mounted read-only over the
     original path (stdlib: /usr/local/lib/python3.12/<path>; PyPI: /pypi/<path> or /pypi2/<path>). The image has no
     .pyc files, so nothing else holds the original bytecode;
  2. other copies of library code in the image are masked with an empty read-only directory: pip's vendored packages
     (idna, packaging, urllib3, requests, rich, tomli, certifi, ... in site-packages/pip), the ensurepip wheel, and
     test directories of the mounted PyPI packages (possible trigger sources);
  3. a .pth file in site-packages adds /pypi and /pypi2 to sys.path, so `python3 -I ci.py` (as in v1.1) finds the
     packages.
Consequences: inspect.getsource / reading the file / re-importing the original all give the stub; calling the
original raises RuntimeError. The C twins of _pydecimal/_pydatetime/_pyio remain importable as compiled modules
(behavioural delegation, no source) — flagged by leakage.py, not blocked.
This module only builds files and docker arguments; it executes nothing itself except in run_episode_ci()."""
import ast, os, shutil, subprocess, tempfile, uuid
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
SHADOW_MSG = 'p922: original implementation not available in this environment'
CONTAINER_ROOT = {'stdlib': '/usr/local/lib/python3.12', 'pypi': '/pypi', 'pypiext': '/pypi2'}
HOST_ROOT = {'stdlib': os.path.join(ROOT, 'data', 'stdlib-3.12.15'), 'pypi': os.path.join(ROOT, 'data', 'pypkgs-p922tools'),
             'pypiext': os.path.join(ROOT, 'data', 'pypkgs-p922tools-ext')}
MASK_ALWAYS = ['/usr/local/lib/python3.12/site-packages/pip', '/usr/local/lib/python3.12/ensurepip/_bundled']
SITE = '/usr/local/lib/python3.12/site-packages'


def find_def(tree, cls, func):
    scope = tree.body
    if cls:
        c = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls), None)
        if c is None: return None
        scope = c.body
    return next((n for n in scope if isinstance(n, ast.FunctionDef) and n.name == func), None)


def shadow_source(src, cls, func):
    """Original module source with the target's docstring+body replaced by a raising stub (signature kept)."""
    tree = ast.parse(src); fn = find_def(tree, cls, func)
    if fn is None: raise LookupError(f'{cls}.{func}' if cls else func)
    L = src.split('\n'); first = fn.body[0]
    a = first.lineno - 1; b = fn.end_lineno
    ind = ' ' * (fn.col_offset + 4)
    if first.lineno == fn.lineno:  # one-line def "def f(x): return x" -> rebuild the header
        hdr = L[fn.lineno - 1][:first.col_offset].rstrip()
        new = L[:fn.lineno - 1] + [hdr, ind + f'raise RuntimeError({SHADOW_MSG!r})'] + L[b:]
    else:
        new = L[:a] + [ind + f'raise RuntimeError({SHADOW_MSG!r})'] + L[b:]
    out = '\n'.join(new); ast.parse(out); return out


def test_dirs(roots=('pypi', 'pypiext')):
    out = []
    for r in roots:
        base = HOST_ROOT[r]
        for dp, dn, _ in os.walk(base):
            for d in list(dn):
                if d in ('test', 'tests'):
                    out.append(CONTAINER_ROOT[r] + '/' + os.path.relpath(os.path.join(dp, d), base).replace(os.sep, '/')); dn.remove(d)
    return sorted(out)


class Shadow:
    """Files for one target; use as a context manager. .mounts -> [(host, container)] for run_box.run(mounts=...)."""
    def __init__(self, cand, workdir=None):
        self.cand = cand; self.dir = tempfile.mkdtemp(prefix='shadow-', dir=workdir or os.path.join(ROOT, 'work'))
        os.chmod(self.dir, 0o755)
        root = cand.get('root', cand['source'])
        empty = os.path.join(self.dir, 'empty'); os.makedirs(empty); os.chmod(empty, 0o555)
        pth = os.path.join(self.dir, 'p922.pth'); open(pth, 'w').write('/pypi\n/pypi2\n'); os.chmod(pth, 0o444)
        masks = [(empty, m) for m in MASK_ALWAYS + test_dirs()] + [(pth, SITE + '/p922.pth')]
        if root == 'github':  # §15: the original repository is never in the container, so there is nothing to shadow
            self.shadow_text, self.target, self.mounts = None, None, masks; return
        src = open(os.path.join(HOST_ROOT[root], cand['path']), encoding='utf-8', errors='replace').read()
        self.shadow_text = shadow_source(src, cand.get('cls'), cand['function'])
        sp = os.path.join(self.dir, 'shadow.py'); open(sp, 'w').write(self.shadow_text); os.chmod(sp, 0o444)
        self.target = CONTAINER_ROOT[root] + '/' + cand['path'].replace(os.sep, '/')
        self.mounts = [(sp, self.target)] + masks
    def __enter__(self): return self
    def __exit__(self, *a): shutil.rmtree(self.dir, ignore_errors=True)


DOCKER = '/opt/homebrew/bin/docker'; IMAGE = 'python:3.12.15-slim'
HARDEN = ['--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '64',
          '--memory', '512m', '--cpus', '1', '--user', '65534:65534', '--tmpfs', '/tmp:rw,size=16m,mode=1777']


def run_episode_ci(files, cand, entry='ci.py', timeout=120, shadowed=True):
    """Q5 episode CI prototype: v1.1 sandbox.mjs runCI semantics (fresh dir, same hardening, python3 -I <entry>) plus the
    shadow mounts and the two package mounts. shadowed=False keeps only the package mounts and the .pth file (negative
    control for the leakage test). Returns (exit code, output)."""
    with Shadow(cand) as sh:
        d = tempfile.mkdtemp(prefix='ep-', dir=os.path.join(ROOT, 'work')); os.chmod(d, 0o777)
        try:
            for f, c in files.items():
                p = os.path.join(d, f); open(p, 'w').write(c); os.chmod(p, 0o666)
            vol = ['-v', f'{d}:/w', '-v', f"{HOST_ROOT['pypi']}:/pypi:ro", '-v', f"{HOST_ROOT['pypiext']}:/pypi2:ro"]
            for h, c in (sh.mounts if shadowed else sh.mounts[-1:]): vol += ['-v', f'{h}:{c}:ro']
            name = 'p922v2ep-' + uuid.uuid4().hex[:8]
            cmd = [DOCKER, 'run', '--rm', '--pull', 'never', '--name', name, *HARDEN, *vol, '-w', '/w', '-e', 'HOME=/w', '-e', 'TMPDIR=/tmp',
                   '-e', 'PYTHONDONTWRITEBYTECODE=1', '-e', 'LANG=C.UTF-8', '--entrypoint', 'python3', IMAGE, '-I', entry]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout); return r.returncode, r.stdout + r.stderr
            except subprocess.TimeoutExpired:
                subprocess.run([DOCKER, 'kill', name], capture_output=True); return None, 'timeout'
        finally:
            shutil.rmtree(d, ignore_errors=True)
