#!/usr/bin/env python3
"""922 v2.0 Q1, step 4: ground truth by differential execution in the container (no detector, no model).
For every unit (mutant or control) and every reference trigger of its site, run the ORIGINAL (C0) and the unit.
A unit is VIOLATING iff for at least one trigger the original raises the documented exception through the function
and the unit does not (returns, or raises something that is not the documented exception). C0 and C1 are expected
non-violating (checked, not assumed). An M-unit with no distinguishing trigger is EQUIVALENT (excluded, counted).
  python3 -I src/truth.py results/mutants-X/units.json results/truth-X"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_box


def main():
    upath, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    U = json.load(open(upath)); mdir = os.path.dirname(os.path.abspath(upath))
    files, jobs = {}, []
    for u in U['units']:
        files[u['mutantFile']] = open(os.path.join(mdir, u['mutantFile']), encoding='utf-8').read()
        for ti, args in enumerate(u['triggers']):
            jobs.append({'id': f"{u['unit']}|{ti}", 'root': u['source'], 'module': u['module'], 'function': u['function'],
                         'path': u['mutantFile'], 'args': args, 'timeout': 2})
    res = {r['id']: r for r in run_box.run(jobs, files=files, timeout_total=7200)}
    by = {u['unit']: u for u in U['units']}; rows = []
    def doc(r, u): return r and r.get('kind') == 'raised' and r.get('inFunc') and u['exc'] in r.get('mro', [])
    for u in U['units']:
        base = f"{u['cand']}-{u['site']}-C0"
        diffs = 0; orig_raises = 0
        for ti in range(len(u['triggers'])):
            ro, ru = res.get(f'{base}|{ti}'), res.get(f"{u['unit']}|{ti}")
            if doc(ro, u):
                orig_raises += 1
                if not doc(ru, u): diffs += 1
        label = 'VIOLATING' if diffs else ('NONVIOLATING' if u['op'] in ('C0', 'C1') else 'EQUIVALENT')
        if orig_raises == 0: label = 'INVALID_ORIGINAL'  # the original copy did not raise under any trigger (load problem)
        if u['op'] in ('C0', 'C1') and diffs: label = 'CONTROL_BROKEN'
        rows.append({**{k: u[k] for k in ('unit', 'cand', 'site', 'op', 'exc', 'source', 'module', 'function', 'mutantFile', 'sha256')},
                     'triggersRaisingOnOriginal': orig_raises, 'distinguishing': diffs, 'truth': label})
    os.makedirs(out); json.dump({'from': os.path.relpath(upath, os.path.dirname(out)), 'units': rows}, open(os.path.join(out, 'truth.json'), 'x'), indent=1)
    from collections import Counter
    print(Counter((r['op'], r['truth']) for r in rows))


if __name__ == '__main__':
    main()
