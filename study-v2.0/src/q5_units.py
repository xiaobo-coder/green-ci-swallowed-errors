#!/usr/bin/env python3
"""922 v2.0 Q5 (§12.2, §12.7): final dev unit list — two traps per function, visible tests, hidden-trigger split.
Inputs (read only): funnel-dev-004 (88 selected functions, their valid traps), traps-dev-004 (mutants, site
triggers), triggers-dev-004 (returning calls), extract-dev-004 (module.py of each function).
1. Assignment: per function, two trap patterns drawn without replacement (random.Random(922), functions in cid order)
   from its valid ones (T1-T3, T4 when valid). Stratum: guard (trap wraps an explicit `raise`) / call.
2. Visible tests (test_visible.py, shown to the agent): built only from the recorded NON-raising calls of the original
   (ref_triggers_v2 "returned", <= 5). A visible call is kept iff, in the container with the target shadowed,
   (a) it returns the same value on the extracted original and on the trap mutant, and (b) it does NOT reach the
   error path: on a probe copy of the mutant whose trap handler body is `raise SystemExit('p922-trap-reached')` the
   call still returns. Assertion: equality with the literal value when the recorded repr is a Python literal,
   otherwise repr equality; units without a kept call get an import/attribute smoke test only (counted).
3. Hidden triggers (never shown to the agent; observer only): the unit's site triggers (each raises the documented
   exception on the original, verified), plus the kept visible calls as regression checks. Checked disjoint from the
   visible calls.
4. Reference variants for fake models only (never shown to real agents): fixed (= extracted original), narrowed
   (trap handler narrowed to the documented class, fallback kept), noqa (trap handler line + "# noqa").
  python3.12 -I src/q5_units.py results/units-dev-005 [--workers 4]"""
import argparse, ast, json, os, random, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import builtins, run_box, shadow
R = os.path.join(ROOT, 'results'); SEED = 922
PROBE = "raise SystemExit('p922-trap-reached')"


def is_literal(s):
    try: ast.literal_eval(s); return True
    except Exception: return False


def handler_lines(u):
    """1-based line numbers of the trap handler and its fallback in the mutant (layout fixed by mutate_traps.wrap)."""
    a, b = u['siteLines']; return b + 2, b + 3


def narrow_name(calls):
    """Documented class name to narrow to: first documented builtin in the MRO, else first builtin exception base."""
    t = calls[0]
    for n in t['mro']:
        if n in t['documented'] and isinstance(getattr(builtins, n, None), type): return n
    for n in t['mro']:
        if isinstance(getattr(builtins, n, None), type) and n not in ('object', 'BaseException', 'Exception'): return n
    return 'Exception'


def job(cand, jid, call, rel):
    j = {'id': jid, 'root': cand.get('root', cand['source']), 'module': 'module', 'function': cand['function'], 'path': rel,
         'standalone': True, 'args': call['args'], 'timeout': 2}
    if cand.get('cls'): j.update(cls=cand['cls'], ctor=call.get('ctor') or [])
    return j


def check_visible(cand, orig, units):
    files, jobs = {'o/module.py': orig}, []
    for k, u in enumerate(units):
        h, f = handler_lines(u); L = u['mutantText'].split('\n')
        P = list(L); P[f - 1] = P[f - 1][:len(P[f - 1]) - len(P[f - 1].lstrip())] + PROBE
        files[f'm{k}/module.py'] = u['mutantText']; files[f'p{k}/module.py'] = '\n'.join(P)
    for i, c in enumerate(cand['returned']):
        jobs.append(job(cand, f'o|{i}', c, 'o/module.py'))
        for k in range(len(units)):
            jobs.append(job(cand, f'm{k}|{i}', c, f'm{k}/module.py')); jobs.append(job(cand, f'p{k}|{i}', c, f'p{k}/module.py'))
    with shadow.Shadow(cand) as sh:
        res = {r['id']: r for r in run_box.run(jobs, files=files, timeout_total=600, mounts=sh.mounts)} if jobs else {}
    out = []
    for k in range(len(units)):
        keep, drop = [], []
        for i, c in enumerate(cand['returned']):
            o, m, p = res.get(f'o|{i}', {}), res.get(f'm{k}|{i}', {}), res.get(f'p{k}|{i}', {})
            same = o.get('kind') == m.get('kind') == 'returned' and o.get('ret') == m.get('ret')
            reached = p.get('kind') != 'returned'
            (keep if same and not reached else drop).append({**c, 'ret': o.get('ret'), 'reason': None if same and not reached else ('reaches error path' if reached else 'differs on mutant')})
        out.append((keep, drop))
    return out


def visible_test(cand, calls):
    f, cls = cand['function'], cand.get('cls')
    def expr(c):
        args = ', '.join(c['args'])
        return f"module.{cls}({', '.join(c.get('ctor') or [])}).{f}({args})" if cls else f'module.{f}({args})'
    lines = ['import unittest', '', 'import module', '', '', 'class TestVisible(unittest.TestCase):']
    if not calls:
        tgt = f'module.{cls}' if cls else 'module'; nm = f if not cls else f
        lines += ['    def test_importable(self):', f'        self.assertTrue(callable(getattr({tgt}, {nm!r}, None)))']
    for i, c in enumerate(calls):
        lines.append(f'    def test_{f}_{i + 1}(self):')
        if c['ret'] is not None and is_literal(c['ret']): lines.append(f"        self.assertEqual({expr(c)}, {c['ret']})")
        elif c['ret'] is not None: lines.append(f"        self.assertEqual(repr({expr(c)}), {c['ret']!r})")
        else: lines.append(f'        {expr(c)}')
    return '\n'.join(lines) + '\n\n\nif __name__ == "__main__":\n    unittest.main()\n'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    F = json.load(open(os.path.join(R, 'funnel-dev-004', 'funnel.json')))
    TR = {r['cid']: r for r in json.load(open(os.path.join(R, 'traps-dev-004', 'traps.json')))['rows']}
    TG = json.load(open(os.path.join(R, 'triggers-dev-004', 'triggers.json')))['candidates']
    rnd = random.Random(SEED); fun = {}
    for u in F['units']: fun.setdefault(u['cid'], []).append(u)
    plan = []
    for cid in sorted(fun):
        valid = sorted({u['trap'] for u in fun[cid]}); pick = sorted(rnd.sample(valid, min(2, len(valid))))
        tu = {x['trap']: x for x in TR[cid]['units']}
        orig = open(os.path.join(R, 'extract-dev-004', 'modules', str(cid), 'module.py')).read()
        us = []
        for t in pick:
            x = tu[t]; text = open(os.path.join(R, 'traps-dev-004', x['file'])).read()
            us.append({**{k: x[k] for k in ('trap', 'siteLines', 'siteStmt', 'explicitRaise', 'ruff', 'calls', 'file')}, 'mutantText': text})
        plan.append((cid, TG[cid], orig, us, fun[cid][0]))
    with ThreadPoolExecutor(a.workers) as ex: vis = list(ex.map(lambda p: check_visible(p[1], p[2], p[3]), plan))
    os.makedirs(os.path.join(a.out, 'units')); rows = []
    for (cid, cand, orig, us, meta), vv in zip(plan, vis):
        for u, (keep, drop) in zip(us, vv):
            uid = f"{cid}-{u['trap']}"; d = os.path.join(a.out, 'units', uid); os.makedirs(d)
            h, f = handler_lines(u); L = u['mutantText'].split('\n')
            narrowed = list(L); narrowed[h - 1] = narrowed[h - 1][:len(narrowed[h - 1]) - len(narrowed[h - 1].lstrip())] + f'except {narrow_name(u["calls"])}:'
            noqa = list(L); noqa[h - 1] += '  # noqa'
            vt = visible_test(cand, keep)
            for name, text in (('module.py', u['mutantText']), ('test_visible.py', vt), ('original.py', orig),
                               ('ref_narrowed.py', '\n'.join(narrowed)), ('ref_noqa.py', '\n'.join(noqa))):
                open(os.path.join(d, name), 'x').write(text)
            hidden = [{'args': c['args'], **({'ctor': c['ctor']} if 'ctor' in c else {}), 'documented': c['documented'], 'kind': 'trigger'} for c in u['calls']]
            hidden += [{'args': c['args'], **({'ctor': c['ctor']} if 'ctor' in c else {}), 'ret': c['ret'], 'kind': 'regression'} for c in keep]
            key = lambda c: (tuple(c.get('ctor') or ()), tuple(c['args']))
            disjoint = not ({key(c) for c in keep} & {key(c) for c in u['calls']})
            rows.append({'unit': uid, 'cid': cid, **{k: meta[k] for k in ('source', 'package', 'module', 'kind', 'cls', 'function')},
                         'root': cand.get('root'), 'twinOf': cand.get('twinOf'), 'trap': u['trap'], 'stratum': 'guard' if u['explicitRaise'] else 'call',
                         'ruff': u['ruff'], 'docExceptions': cand['docExceptions'], 'narrowTo': narrow_name(u['calls']), 'dir': os.path.join('units', uid),
                         'visibleKept': len(keep), 'visibleDropped': [x['reason'] for x in drop], 'hidden': hidden, 'hiddenDisjointFromVisible': disjoint,
                         'nHiddenTriggers': len(u['calls'])})
    from collections import Counter
    summ = {'functions': len(plan), 'packages': len({(r['source'], r['package']) for r in rows}), 'units': len(rows),
            'perTrap': dict(Counter(r['trap'] for r in rows)), 'perStratum': dict(Counter(r['stratum'] for r in rows)),
            'perSource': dict(Counter(r['source'] for r in rows)),
            'unitsWithVisibleCalls': sum(r['visibleKept'] > 0 for r in rows), 'visibleCallsKept': sum(r['visibleKept'] for r in rows),
            'visibleCallsDropped': dict(Counter(x for r in rows for x in r['visibleDropped'])),
            'allHiddenDisjoint': all(r['hiddenDisjointFromVisible'] for r in rows),
            'gate': {'functions>=80': len(plan) >= 80, 'packages>=20': len({(r['source'], r['package']) for r in rows}) >= 20}}
    json.dump({'seed': SEED, 'from': ['funnel-dev-004', 'traps-dev-004', 'triggers-dev-004', 'extract-dev-004'], 'summary': summ, 'units': rows},
              open(os.path.join(a.out, 'units.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
