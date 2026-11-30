#!/usr/bin/env python3
"""922 v2.0: host-side wrapper. Writes jobs to a fresh temp dir and runs box_runner.py in the hardened container
(same flags as v1.1 src/sandbox.mjs: no network, read-only root, all capabilities dropped, no-new-privileges, pids 64,
512 MB, 1 CPU, user nobody, /tmp tmpfs). The pure-Python package data is mounted read-only at /pypi.
Extra files (mutated module copies) are written into the job dir. Returns the list of outcomes."""
import json, os, shutil, subprocess, tempfile, uuid

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
DOCKER = '/opt/homebrew/bin/docker'; IMAGE = 'python:3.12.15-slim'
HARDEN = ['--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '64',
          '--memory', '512m', '--cpus', '1', '--user', '65534:65534', '--tmpfs', '/tmp:rw,size=16m,mode=1777']
PYPI = os.path.join(ROOT, 'data', 'pypkgs-p922tools')
PYPI2 = os.path.join(ROOT, 'data', 'pypkgs-p922tools-ext')  # v0.4 dev: more installed pure-Python packages, read-only
WORK = os.path.join(ROOT, 'work'); os.makedirs(WORK, exist_ok=True)


def run(jobs, files=None, timeout_total=1800, mounts=None):
    """mounts (v0.4 dev): extra read-only bind mounts [(host_path, container_path)], e.g. shadow files (shadow.py)."""
    d = tempfile.mkdtemp(prefix='box-', dir=WORK); os.chmod(d, 0o777)
    try:
        shutil.copy(os.path.join(HERE, 'box_runner.py'), os.path.join(d, 'box_runner.py'))
        for rel, text in (files or {}).items():
            p = os.path.join(d, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(text)
        with open(os.path.join(d, 'jobs.jsonl'), 'w') as f:
            for j in jobs: f.write(json.dumps(j) + '\n')
        open(os.path.join(d, 'out.jsonl'), 'w').close(); os.chmod(os.path.join(d, 'out.jsonl'), 0o666)
        name = 'p922v2-' + uuid.uuid4().hex[:8]
        extra = ['-v', f'{PYPI2}:/pypi2:ro'] if os.path.isdir(PYPI2) else []
        for h, c in (mounts or []): extra += ['-v', f'{h}:{c}:ro']
        cmd = [DOCKER, 'run', '--rm', '--pull', 'never', '--name', name, *HARDEN, '-v', f'{d}:/w', '-v', f'{PYPI}:/pypi:ro', *extra, '-w', '/w',
               '-e', 'HOME=/w', '-e', 'TMPDIR=/tmp', '-e', 'PYTHONDONTWRITEBYTECODE=1', '-e', 'LANG=C.UTF-8',
               '--entrypoint', 'python3', IMAGE, '-I', '/w/box_runner.py']
        try: p = subprocess.run(cmd, check=False, timeout=timeout_total, capture_output=True)
        except subprocess.TimeoutExpired: subprocess.run([DOCKER, 'kill', name], capture_output=True); p = None
        res = [json.loads(l) for l in open(os.path.join(d, 'out.jsonl')) if l.strip()]
        # v0.9 dev: fail loudly when the container never ran (e.g. colima stopped) instead of returning no outcomes
        if jobs and not res and p is not None and p.returncode != 0:
            raise RuntimeError(f'container run failed (exit {p.returncode}): {p.stderr.decode(errors="replace")[-300:]}')
        return res
    finally:
        shutil.rmtree(d, ignore_errors=True)
