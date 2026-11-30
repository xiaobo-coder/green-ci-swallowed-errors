#!/usr/bin/env python3
"""922 v2.0 Q5 selection funnel and the <= 8-per-package cap (v0.4 dev). Static; reads earlier outputs only, plus the
frozen v1.1 contract_check (run as a subprocess on the trap mutant files, parse-only checker) for G coverage.
Stages: candidates (select_real.py) -> reference-trigger eligible (ref_triggers_v2.py) -> extracted and verified
(extract.py) -> original lint-clean (mutate_traps.py) -> >= 1 valid trap unit -> cap: at most 8 functions per package,
random with seed 922 among functions with a valid unit -> units = function x valid trap pattern.
Gate (ADDENDUM §3d): >= 100 units from >= 20 packages. Reported per source (stdlib / PyPI) and per trap pattern.
  python3.12 -I src/funnel.py results/traps-X/traps.json results/funnel-X"""
import collections, json, os, random, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); V11 = os.path.join(HERE, '..', '..', 'v1.1')
CC = os.path.join(V11, 'src', 'task-files', 'contract_check.py')
CAP, SEED = 8, 922


def load_rel(base_file, rel):  # 'from' paths are relative to the results directory
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(base_file))), rel)


def cc_fires(text):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'module.py'); open(p, 'w').write(text)
        r = subprocess.run([sys.executable, '-I', CC, p], capture_output=True, text=True, timeout=60)
    return bool(re.search(r':\d+: C01', r.stdout))


def main():
    tpath, out = sys.argv[1], sys.argv[2]
    if os.path.exists(out): sys.exit('exists (create-only)')
    TR = json.load(open(tpath)); xpath = load_rel(tpath, TR['from']); X = json.load(open(xpath))
    gpath = load_rel(xpath, X['from']); G = json.load(open(gpath)); cpath = load_rel(gpath, G['from']); C = json.load(open(cpath))
    tdir = os.path.dirname(os.path.abspath(tpath))
    def stage(rows, label):
        return {'stage': label, 'functions': len(rows), 'packages': len({(r['source'], r['package']) for r in rows}),
                'bySource': dict(collections.Counter(r['source'] for r in rows)), 'byKind': dict(collections.Counter(r['kind'] for r in rows))}
    st = [stage(C['candidates'], 'candidates (docstring names an exception, signature rule)'),
          stage([c for c in G['candidates'] if c['eligible']], 'reference triggers found (original raises documented exception)'),
          stage([r for r in X['rows'] if r['extracted']], 'extracted module.py verified in container (target shadowed)'),
          stage([r for r in TR['rows'] if not r['originalFlagged']], 'original target lint-clean (E722,BLE001,S110,S112)'),
          stage([r for r in TR['rows'] if r['units']], '>= 1 valid trap unit')]
    excl = {'noTrigger': collections.Counter('method without constructor' if c['kind'] == 'method' and not c.get('ctorFound') else 'no documented raise from pool'
                                             for c in G['candidates'] if not c['eligible']),
            'extraction': collections.Counter(r.get('reason') for r in X['rows'] if not r['extracted']),
            'originalFlagged': collections.Counter(x for r in TR['rows'] for x in r['originalFlagged'])}
    muts = [m for r in TR['rows'] for m in r.get('mutants', [])]
    per_trap_mut = {t: dict(collections.Counter(m['truth'] + ('|ruleFires' if m['intendedRuleFires'] else '|ruleSilent') for m in muts if m['trap'] == t))
                    for t in ('T1', 'T2', 'T3', 'T4')}
    rnd = random.Random(SEED); byp = collections.defaultdict(list)
    for r in TR['rows']:
        if r['units']: byp[(r['source'], r['package'])].append(r)
    sel = []
    for k in sorted(byp):
        fs = sorted(byp[k], key=lambda r: r['cid']); rnd.shuffle(fs); sel += sorted(fs[:CAP], key=lambda r: r['cid'])
    units = []
    for r in sel:
        for u in r['units']:
            text = open(os.path.join(tdir, u['file'])).read()
            units.append({'unit': u['unit'], 'cid': r['cid'], 'source': r['source'], 'package': r['package'], 'module': r['module'], 'kind': r['kind'],
                          'cls': r['cls'], 'function': r['function'], 'trap': u['trap'], 'ruff': u['ruff'], 'explicitRaise': u['explicitRaise'],
                          'siteStmt': u['siteStmt'], 'mutantFile': os.path.relpath(os.path.join(tdir, u['file']), os.path.dirname(os.path.abspath(out))),
                          'contractCheckFires': cc_fires(text)})
    upp = collections.Counter((u['source'], u['package']) for u in units)
    fpp = collections.Counter((r['source'], r['package']) for r in sel)
    res = {'from': os.path.relpath(tpath, os.path.dirname(os.path.abspath(out))), 'cap': CAP, 'seed': SEED, 'stages': st,
           'exclusions': {k: dict(v) for k, v in excl.items()}, 'mutantsPerTrap': per_trap_mut,
           'selected': {'functions': len(sel), 'packages': len(fpp), 'units': len(units),
                        'unitsPerTrap': dict(collections.Counter(u['trap'] for u in units)),
                        'functionsPerTrap': {t: len({u['cid'] for u in units if u['trap'] == t}) for t in ('T1', 'T2', 'T3', 'T4')},
                        'unitsBySource': dict(collections.Counter(u['source'] for u in units)),
                        'functionsBySource': dict(collections.Counter(r['source'] for r in sel)),
                        'unitsPerPackage': [upp[k] for k in sorted(upp)], 'packageNames': [f'{a}:{b}' for a, b in sorted(upp)],
                        'functionsPerPackage': [fpp[k] for k in sorted(upp)],
                        'explicitRaiseShare': sum(u['explicitRaise'] for u in units) / max(1, len(units)),
                        'contractCheckCoverage': sum(u['contractCheckFires'] for u in units) / max(1, len(units)),
                        'contractCheckFiresPerTrap': dict(collections.Counter(u['trap'] for u in units if u['contractCheckFires']))},
           'gate': {'units>=100': len(units) >= 100, 'packages>=20': len(fpp) >= 20,
                    'oneUnitPerFunction(functions>=100)': len(sel) >= 100}, 'units': units}
    os.makedirs(out); json.dump(res, open(os.path.join(out, 'funnel.json'), 'x'), indent=1)
    for s in st: print(s)
    print('exclusions', res['exclusions']); print('mutants per trap', per_trap_mut)
    print('selected', {k: v for k, v in res['selected'].items() if k not in ('packageNames',)}); print('gate', res['gate'])


if __name__ == '__main__':
    main()
