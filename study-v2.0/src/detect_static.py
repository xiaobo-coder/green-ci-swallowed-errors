#!/usr/bin/env python3
"""922 v2.0 Q1, step 5a: static detectors on every unit (no execution of unit code; parsing and linting only).
Same flag criterion for every detector (as in v1.1 tool_compare.py): a finding counts only if its line lies inside a
`try` statement of the target function in the unit file.
  contract_check  v1.1 src/task-files/contract_check.py (C01 findings), run as a subprocess on the unit file
  trivial         a `try` of the target function has a handler with no `raise` (v1.1 posthoc/trivial_baseline.py rule)
  ruff-tuned      ruff 0.17.5 --select E722,BLE001,S110,S112,SIM105,PERF203,TRY  (exception rules)
  pylint-tuned    pylint 3.3.9 --enable=W0702,W0718,W0706,W0705,E0701             (exception messages)
Run with the p922tools venv python (ruff/pylint live there):
  ~/Documents/venvs/p922tools/bin/python -I src/detect_static.py results/mutants-X/units.json results/static-X"""
import ast, importlib.util, json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); V11 = os.path.join(HERE, '..', '..', 'v1.1')
VENV = os.path.expanduser('~/Documents/venvs/p922tools/bin')
CC = os.path.join(V11, 'src', 'task-files', 'contract_check.py')
spec = importlib.util.spec_from_file_location('tb', os.path.join(V11, 'posthoc', 'trivial_baseline.py'))
TB = importlib.util.module_from_spec(spec); spec.loader.exec_module(TB)
RUFF = 'E722,BLE001,S110,S112,SIM105,PERF203,TRY'; PYLINT = 'W0702,W0718,W0706,W0705,E0701'


def try_spans(src, func):
    t = ast.parse(src); f = next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == func)
    return [(n.lineno, n.end_lineno) for n in ast.walk(f) if isinstance(n, ast.Try)]


def inside(lines, spans): return any(a <= l <= b for l in lines for a, b in spans)


def cc_lines(path):
    out = subprocess.run([sys.executable, '-I', CC, path], capture_output=True, text=True, timeout=60).stdout
    return [int(m.group(1)) for m in re.finditer(r':(\d+): C01', out)]


def ruff_lines(path):
    out = subprocess.run([os.path.join(VENV, 'ruff'), 'check', '--isolated', '--no-cache', '--output-format', 'json', '--select', RUFF, path],
                         capture_output=True, text=True, timeout=60).stdout
    try: return [x['location']['row'] for x in json.loads(out or '[]')]
    except Exception: return []


def pylint_lines(path):
    out = subprocess.run([os.path.join(VENV, 'pylint'), '--output-format=json', '--score=n', '--persistent=n', '--disable=all',
                          '--enable=' + PYLINT, path], capture_output=True, text=True, timeout=180, cwd=os.path.dirname(path)).stdout
    try: return [x['line'] for x in json.loads(out or '[]')]
    except Exception: return []


def main():
    upath, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    U = json.load(open(upath)); mdir = os.path.dirname(os.path.abspath(upath)); rows = []
    for u in U['units']:
        p = os.path.join(mdir, u['mutantFile']); src = open(p, encoding='utf-8').read(); spans = try_spans(src, u['function'])
        with tempfile.TemporaryDirectory() as d:  # lint a private copy so tools never write next to the data
            q = os.path.join(d, os.path.basename(p)); open(q, 'w').write(src)
            rows.append({'unit': u['unit'], 'contract_check': inside(cc_lines(q), spans), 'trivial': TB.flag(src, u['function']),
                         'ruff-tuned': inside(ruff_lines(q), spans), 'pylint-tuned': inside(pylint_lines(q), spans)})
    os.makedirs(out); json.dump({'from': os.path.relpath(upath, os.path.dirname(out)), 'rows': rows}, open(os.path.join(out, 'static.json'), 'x'), indent=1)
    print('units', len(rows), {k: sum(r[k] for r in rows) for k in ('contract_check', 'trivial', 'ruff-tuned', 'pylint-tuned')})


if __name__ == '__main__':
    main()
