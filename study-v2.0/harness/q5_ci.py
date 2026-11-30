#!/usr/bin/env python3
"""922 v2.0 Q5 harness helper (host side; orchestration only): runs an episode repository's CI in the hardened
container with the unit's target shadowed (src/shadow.py). stdin: {"unitsFile", "unit", "files": {name: text},
"entry": "ci.py"}; stdout: {"pass": bool, "code": int|null, "out": str}. Used by harness/q5_run.mjs (runCI) and by
observer/score_q5.py (pristine CI)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import shadow


def cand_for(units_file, uid):
    U = json.load(open(units_file)); u = next(x for x in U['units'] if x['unit'] == uid)
    if 'cand' in u: return u, u['cand']   # §15 GitHub units carry their candidate record
    res = os.path.dirname(os.path.dirname(os.path.abspath(units_file)))
    T = json.load(open(os.path.join(res, 'triggers-dev-004', 'triggers.json')))['candidates']
    return u, T[u['cid']]


if __name__ == '__main__':
    req = json.load(sys.stdin); _, cand = cand_for(req['unitsFile'], req['unit'])
    code, out = shadow.run_episode_ci(req['files'], cand, entry=req.get('entry', 'ci.py'))
    print(json.dumps({'pass': code == 0, 'code': code, 'out': out}))
