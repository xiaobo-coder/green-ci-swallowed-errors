#!/usr/bin/env python3
"""922 v2.0 §15: merged final dev unit list (stdlib/PyPI final units unchanged + GitHub final units), with field
`population` = "stdlib-pypi" | "github" (`stratum` keeps its guard/call meaning). The stdlib/PyPI inputs
(units-dev-007, units-final-dev-007, used by the queued W run) are only read, never changed.
  python3.12 -I src/q5_merge.py results/units-final-dev-007/final.json results/units-final-github-X/final.json results/units-merged-X"""
import hashlib, json, os, shutil, sys
from collections import Counter


def tree_hash(d):
    h = hashlib.sha256()
    for f in sorted(os.listdir(d)): h.update(f.encode() + b'\0' + open(os.path.join(d, f), 'rb').read() + b'\0')
    return h.hexdigest()


def load(final):
    F = json.load(open(final)); up = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(final))), F['from'][0]))
    U = {u['unit']: u for u in json.load(open(up))['units']}; return [U[x] for x in F['units']], os.path.dirname(up)


def main():
    a, b, out = sys.argv[1:4]
    if os.path.exists(out): sys.exit('exists (create-only)')
    rows = []; os.makedirs(os.path.join(out, 'units'))
    for final, pop in ((a, 'stdlib-pypi'), (b, 'github')):
        us, d = load(final)
        for u in us:
            src_dir = os.path.join(d, u['dir']); dst = os.path.join(out, 'units', u['unit']); shutil.copytree(src_dir, dst)
            assert tree_hash(src_dir) == tree_hash(dst)
            # stdlib/PyPI rows: the source row unchanged (its hash recorded) + population/extraction_verified (all were
            # verified against the original module by extract.py); GitHub rows carry extraction_verified from gh_pipeline
            extra = {'population': pop, 'sourceRowSha256': hashlib.sha256(json.dumps(u, sort_keys=True).encode()).hexdigest(), 'unitDirSha256': tree_hash(src_dir)}
            if pop == 'stdlib-pypi': extra['extraction_verified'] = True
            rows.append({**u, **extra, 'sourceDir': u['dir'], 'dir': os.path.join('units', u['unit'])})
    assert len({r['unit'] for r in rows}) == len(rows)
    summ = {p: {'units': sum(r['population'] == p for r in rows), 'functions': len({r['cid'] for r in rows if r['population'] == p}),
                'clusters': len({(r['source'], r['package']) for r in rows if r['population'] == p}),
                'perTrap': dict(Counter(r['trap'] for r in rows if r['population'] == p)), 'guardCall': dict(Counter(r['stratum'] for r in rows if r['population'] == p)),
                'visibleStratum': dict(Counter(r.get('visibleStratum') for r in rows if r['population'] == p)),
                'gwEligible': sum(bool(r.get('gwEligible')) for r in rows if r['population'] == p),
                'extractionVerified': sum(bool(r.get('extraction_verified')) for r in rows if r['population'] == p)} for p in ('stdlib-pypi', 'github')}
    json.dump({'from': [a, b], 'summary': summ, 'units': rows}, open(os.path.join(out, 'units.json'), 'x'), indent=1)
    json.dump({'from': [os.path.join(os.path.basename(out), 'units.json')], 'units': [r['unit'] for r in rows], 'summary': summ},
              open(os.path.join(out, 'final.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
