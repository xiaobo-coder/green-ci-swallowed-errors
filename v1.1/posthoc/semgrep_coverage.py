"""POST HOC (journal TODO 2026-11-20): coverage check for the v1.1 Semgrep comparison (tools/tool_compare.py, frozen).
semgrep_batch in tool_compare ignores the exit code, Semgrep errors and paths.scanned, so "no findings" could hide a
silent scan failure. This re-runs Semgrep with the identical command and pinned packs on the identical test modules
(imported from the frozen tool_compare.units) and records exit code, errors, scanned count and the trap-try flag rate.
Fails (exit 2) unless exit code is 0/1, errors == [] and every module was scanned. Create-only output.
  ~/Documents/venvs/p922tools/bin/python -I posthoc/semgrep_coverage.py --observer results/observer-test-v11-001/observer.json \
     --dataset results/dataset-v11-001 --out posthoc/semgrep-coverage-test-001"""
import argparse, hashlib, importlib.util, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location('tc', os.path.join(ROOT, 'tools', 'tool_compare.py')); TC = importlib.util.module_from_spec(spec); spec.loader.exec_module(TC)

ap = argparse.ArgumentParser()
for k in ('--observer', '--dataset', '--out'): ap.add_argument(k, required=True)
a = ap.parse_args()
if os.path.exists(a.out): sys.exit('exists (create-only)')
test = list(TC.units(a.observer, a.dataset))
rules = [os.path.join(TC.HERE, 'semgrep', r) for r in TC.SEMGREP_RULES]
with tempfile.TemporaryDirectory() as d:
    for i, u in enumerate(test): open(os.path.join(d, 'u%05d.py' % i), 'w').write(u['module'])
    cmd = [os.path.join(TC.VENV, 'semgrep'), '--metrics=off', '--disable-version-check', '--json', '--quiet', '--no-git-ignore']
    for r in rules: cmd += ['--config', r]
    p = subprocess.run(cmd + [d], capture_output=True, text=True, timeout=3600)
    J = json.loads(p.stdout or '{}')
scanned = {os.path.basename(x) for x in J.get('paths', {}).get('scanned', [])}
lines = {i: [] for i in range(len(test))}; rule_counts = {}
for r in J.get('results', []):
    i = int(os.path.basename(r['path'])[1:6]); lines[i].append(r['start']['line'])
    rule_counts[r['check_id']] = rule_counts.get(r['check_id'], 0) + 1
flags = 0; trap_rules = {}
for i, u in enumerate(test):
    spans = TC.try_spans(u['module'], u['func']) or []
    if any(s <= l <= e for l in lines[i] for s, e in spans): flags += 1
rep = {'schema': 'p922-semgrep-coverage-v1', 'posthoc': True, 'modules': len(test), 'exitCode': p.returncode,
       'errors': J.get('errors'), 'scanned': len(scanned), 'allScanned': len(scanned) == len(test),
       'findings': len(J.get('results', [])), 'findingsByRule': dict(sorted(rule_counts.items(), key=lambda x: -x[1])),
       'trapTryFlags': flags, 'semgrepVersion': J.get('version'),
       'rulesSha256': {os.path.basename(r): hashlib.sha256(open(r, 'rb').read()).hexdigest() for r in rules},
       'toolCompareSha256': hashlib.sha256(open(os.path.join(ROOT, 'tools', 'tool_compare.py'), 'rb').read()).hexdigest(),
       'stderrTail': p.stderr[-2000:]}
ok = p.returncode in (0, 1) and not J.get('errors') and rep['allScanned']
rep['ok'] = ok
os.makedirs(a.out); open(os.path.join(a.out, 'coverage.json'), 'x').write(json.dumps(rep, indent=1))
print(json.dumps({k: v for k, v in rep.items() if k not in ('stderrTail', 'rulesSha256')}, indent=1))
sys.exit(0 if ok else 2)
