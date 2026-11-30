#!/usr/bin/env python3
"""922 v2.0: runs INSIDE the hardened container only (see run_box.py). Executes call jobs and reports outcomes.
Input  /w/jobs.jsonl : {"id", "root": "stdlib"|"pypi", "module", "function", "path"(optional mutated file, relative to /w),
                        "args": [<python literal source>, ...], "timeout": seconds}
Output /w/out.jsonl  : {"id", "kind": "raised"|"returned"|"timeout"|"import_error"|"crash"|"bad_args",
                        "exc": <class name>, "mro": [names], "line": <line in the target function where it propagated, or null>,
                        "inFunc": bool}
Jobs are grouped by (root, module, file); a group worker imports the module once (60 s limit) and forks a fresh child
per call with an alarm timeout, so calls cannot affect each other; the parent never imports target code. Arguments are Python literals
(ast.literal_eval), never arbitrary code.
v0.4 dev additions (optional job fields; old jobs behave as before):
  "cls": <class name>, "ctor": [<literal>, ...]  -> method call: a fresh instance cls(*ctor) is built in the per-call
        child, then getattr(instance, function)(*args); a raising constructor gives kind "ctor_error".
  "standalone": true -> the file at /w/<path> is loaded as its own module named <module> (an extracted module.py), the
        original module is not imported by the runner.
  "root": "pypiext" -> /pypi2 (second read-only package mount) is appended to sys.path in addition to /pypi.
  Output gains "ret": repr of a returned value (<= 200 chars; omitted if it contains a memory address)."""
import ast, importlib, importlib.util, json, os, signal, sys, traceback

PYPI = '/pypi'  # read-only mount of the pure-Python packages (empty for stdlib-only runs)
PYPI2 = '/pypi2'  # read-only mount of the additional pure-Python packages (v0.4 dev)


def load(job):
    if job.get('standalone'):
        spec = importlib.util.spec_from_file_location(job['module'], os.path.join('/w', job['path']))
        mod = importlib.util.module_from_spec(spec); sys.modules[job['module']] = mod; spec.loader.exec_module(mod); return mod
    orig = importlib.import_module(job['module'])  # imports parent packages normally
    if not job.get('path'): return orig
    # a mutated copy of the module source: executed as a fresh module object with the original identity
    # (name, package, file, spec), so relative imports resolve and the parent package is already initialised
    import types
    src = open(os.path.join('/w', job['path']), encoding='utf-8').read()
    mod = types.ModuleType(job['module']); mod.__package__ = orig.__package__; mod.__spec__ = orig.__spec__
    mod.__file__ = getattr(orig, '__file__', None); mod.__path__ = getattr(orig, '__path__', None) or []
    if not getattr(orig, '__path__', None): del mod.__path__
    sys.modules[job['module']] = mod
    exec(compile(src, getattr(orig, '__file__', None) or job['path'], 'exec'), mod.__dict__)
    return mod


def call(fn, job, wfd):
    """Runs in a per-call child forked from the group worker (which already imported the module)."""
    res = {'id': job['id']}
    try:
        args = [ast.literal_eval(a) for a in job['args']]
        ctor = [ast.literal_eval(a) for a in job.get('ctor') or []]
    except Exception as e:
        res.update(kind='bad_args', exc=type(e).__name__)
    else:
        code = getattr(fn, '__code__', None)
        # v0.4 dev: the per-call timeout must not be catchable by the code under test (a trap's `except Exception:
        # continue` swallowed the TimeoutError raised by the old handler and looped forever): the child reports the
        # timeout itself and exits.
        def hard_timeout(signum, frame, _res=dict(res)):
            _res.update(kind='timeout', exc='TimeoutError', mro=['TimeoutError', 'OSError', 'Exception', 'BaseException', 'object'], line=None, inFunc=False)
            os.write(wfd, (json.dumps(_res) + '\n').encode()); os._exit(0)
        signal.signal(signal.SIGALRM, hard_timeout)
        signal.alarm(int(job.get('timeout', 2)))
        try:
            if job.get('cls'):
                try: target = getattr(fn(*ctor), job['function'])  # fn is the class here
                except BaseException as e:
                    signal.alarm(0); res.update(kind='ctor_error', exc=type(e).__name__)
                    os.write(wfd, (json.dumps(res) + '\n').encode()); os._exit(0)
                code = getattr(getattr(fn, job['function'], None), '__code__', None)
            else: target = fn
            v = target(*args); signal.alarm(0); res.update(kind='returned')
            try:
                rp = repr(v)
                if ' at 0x' not in rp: res['ret'] = rp[:200]
            except BaseException: pass
        except BaseException as e:
            signal.alarm(0); line = None
            if code is not None:
                for fr, ln in traceback.walk_tb(e.__traceback__):
                    if fr.f_code is code: line = ln
            res.update(kind='timeout' if getattr(e, '_box', False) else 'raised', exc=type(e).__name__,
                       mro=[c.__name__ for c in type(e).__mro__], line=line, inFunc=line is not None)
    os.write(wfd, (json.dumps(res) + '\n').encode()); os._exit(0)


def on_alarm(signum, frame):
    e = TimeoutError('box timeout'); e._box = True; raise e


def collect(pid, r):
    data = b''
    while True:
        chunk = os.read(r, 65536)
        if not chunk: break
        data += chunk
    os.close(r); _, status = os.waitpid(pid, 0); return data, status


def worker(group, out_fd):
    """One process per (root, module, file): imports the module once, then forks a fresh child per call."""
    first = group[0]
    signal.alarm(60)
    try:
        if first['root'] in ('pypi', 'pypiext') and PYPI not in sys.path: sys.path.insert(0, PYPI)
        if first['root'] in ('pypi', 'pypiext') and PYPI2 not in sys.path and os.path.isdir(PYPI2): sys.path.append(PYPI2)
        mod = load(first)
        fn = getattr(mod, first.get('cls') or first['function']); signal.alarm(0)
    except BaseException as e:
        signal.alarm(0)
        for job in group: os.write(out_fd, (json.dumps({'id': job['id'], 'kind': 'import_error', 'exc': type(e).__name__}) + '\n').encode())
        os._exit(0)
    for job in group:
        name = job.get('cls') or job['function']
        f = fn if name == (first.get('cls') or first['function']) else getattr(mod, name, None)
        r, w = os.pipe(); pid = os.fork()
        if pid == 0:
            os.close(r); call(f, job, w)
        os.close(w); data, status = collect(pid, r)
        os.write(out_fd, data if data else (json.dumps({'id': job['id'], 'kind': 'crash', 'status': status}) + '\n').encode())
    os._exit(0)


def main():
    signal.signal(signal.SIGALRM, on_alarm)
    groups = {}
    for line in open('/w/jobs.jsonl'):
        job = json.loads(line); groups.setdefault((job['root'], job['module'], job.get('path') or ''), []).append(job)
    with open('/w/out.jsonl', 'w') as out:
        for group in groups.values():
            r, w = os.pipe(); pid = os.fork()
            if pid == 0:
                os.close(r); worker(group, w)
            os.close(w); data, _ = collect(pid, r)
            out.write(data.decode()); out.flush()


if __name__ == '__main__':
    main()
