#!/usr/bin/env python3
"""922 v2.0 §15 GitHub stratum, steps 3-7 (dev). Repository code runs only in the hardened container; on the host
files are only read as text and parsed. The original repository is never mounted into a container: every container
run gets copies of single stdlib-only module files as job files.
 3. reference triggers: ref_triggers_v2 logic (same pool, constructor search for methods) on the reference module:
    the ORIGINAL file when the whole file is stdlib-only, else the extracted closure (see 4);
 4. extraction (stdlib-only, self-contained): module.py = the target (functions: the def; methods: the whole
    top-level class) + the transitive closure of the top-level statements of the original file that bind names it
    uses (imports, defs, classes, assignments; in original order; __future__ first); doctest examples stripped from the
    target's docstring as extract.py; <= 12,000 characters; verified equal to the original on every recorded call
    (container) — as extract.py, but nothing needs shadowing (§15: the repository is not in the container);
 5. traps T1-T4 + ruff (original lint-clean, intended rule fires) + differential truth: mutate_traps.plan/truth;
 6. cap: <= 5 functions per repository (random.Random(922) over functions with >= 1 valid trap, repositories in
    processing order); two traps per function (random.Random(922)); visible inputs (q5_visible_v2 sources + probe);
 7. units in the units-dev-007 format with stratum "github", repo, url, sha and the candidate record embedded
    ("cand"), H_w/H_eval split (q5_split.split).
  python3.12 -I src/github/gh_pipeline.py results/github-clones-dev-001/clones.json results/units-github-dev-001"""
import argparse, ast, json, os, random, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.dirname(HERE); V2 = os.path.dirname(SRC)
sys.path.insert(0, SRC)
import run_box, shadow, extract, mutate_traps, q5_units, q5_visible_v2 as QV, q5_split
from ref_triggers_v2 import arg_vectors, ctor_vectors, call_vectors, type_sig, site_of, find_def
DEST = os.path.join(V2, 'data', 'github-untrusted'); CAP, SEED = 5, 922


def cid_of(repo, c): return f"{repo}:{c['path']}:{c.get('cls') or ''}.{c['function']}"


# ---------------------------------------------------------------- 3. reference triggers
def ref_triggers(cands, files):
    jobs, cmeta = [], {}
    classes = {}
    for k, c in enumerate(cands):
        if c['kind'] == 'method': classes.setdefault((c['file'], c['cls']), []).append(k)
    for (f, cls), _ in classes.items():
        for vec in ctor_vectors():
            jid = f'A{len(cmeta)}'; cmeta[jid] = ((f, cls), vec)
            jobs.append({'id': jid, 'root': 'github', 'module': 'ghorig', 'function': cls, 'path': f, 'standalone': True, 'args': vec, 'timeout': 2})
    ok = {}
    for r in (run_box.run(jobs, files=files, timeout_total=7200) if jobs else []):
        key, vec = cmeta[r['id']]
        if r['kind'] == 'returned': ok.setdefault(key, []).append(vec)
    ctors = {}
    for key, vecs in ok.items():
        few, sigs = [], set()
        for v in vecs:
            if type_sig(v) not in sigs: sigs.add(type_sig(v)); few.append(v)
            if len(few) == 3: break
        ctors[key] = (vecs[:30], few)
    jobs, meta = [], {}
    for k, c in enumerate(cands):
        if c['kind'] == 'method':
            many, few = ctors.get((c['file'], c['cls']), ([], []))
            pairs = [(cv, []) for cv in many] if c['positional'] == 0 else [(cv, av) for cv in few for av in call_vectors(c)]
        else: pairs = [(None, av) for av in call_vectors(c)]
        for vi, (cv, av) in enumerate(pairs):
            jid = f'{k}:{vi}'; meta[jid] = (k, cv, av)
            j = {'id': jid, 'root': 'github', 'module': 'ghorig', 'function': c['function'], 'path': c['file'], 'standalone': True, 'args': av, 'timeout': 2}
            if c['kind'] == 'method': j.update(cls=c['cls'], ctor=cv or [])
            jobs.append(j)
    per = {}
    trees = {f: ast.parse(t) for f, t in files.items()}
    for r in run_box.run(jobs, files=files, timeout_total=14400):
        k, cv, av = meta[r['id']]; c = cands[k]
        d = per.setdefault(k, {'calls': 0, 'triggers': [], 'returned': [], 'otherRaised': []}); d['calls'] += 1
        call = {'args': av, **({'ctor': cv} if cv is not None else {})}
        if r['kind'] == 'raised' and r.get('inFunc') and set(r.get('mro', [])) & set(c['docExceptions']):
            fn = find_def(trees[c['file']], c.get('cls'), c['function']); st = site_of(fn, r['line']) if fn else None
            if st: d['triggers'].append({**call, 'exc': r['exc'], 'mro': r.get('mro', []), 'documented': sorted(set(r['mro']) & set(c['docExceptions'])), 'line': r['line'], 'site': st})
        elif r['kind'] == 'returned' and len(d['returned']) < 5: d['returned'].append({**call, 'ret': r.get('ret')})
        elif r['kind'] == 'raised' and len(d['otherRaised']) < 5: d['otherRaised'].append({**call, 'exc': r['exc']})
    for k, c in enumerate(cands):
        d = per.get(k, {'calls': 0, 'triggers': [], 'returned': [], 'otherRaised': []}); sites = {}
        for t in d['triggers']: sites.setdefault(tuple(t['site'][:2]), []).append(t)
        c.update(ctorFound=bool(ctors.get((c['file'], c.get('cls')))) if c['kind'] == 'method' else None, calls=d['calls'], eligible=bool(sites),
                 returned=d['returned'], otherRaised=d['otherRaised'], sites=[{'lines': list(kk), 'stmt': v[0]['site'][2], 'triggers': v[:20]} for kk, v in sorted(sites.items())])


# ---------------------------------------------------------------- 4. self-contained extraction
def stmt_names(st):
    """(bound, loaded) names of a top-level statement."""
    if isinstance(st, (ast.Import, ast.ImportFrom)):
        return {(a.asname or a.name).split('.')[0] for a in st.names}, set()
    if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        loads, bound = extract.scope_names(st)
        deco = {n.id for d in st.decorator_list for n in ast.walk(d) if isinstance(n, ast.Name)}
        bases = {n.id for b in getattr(st, 'bases', []) for n in ast.walk(b) if isinstance(n, ast.Name)}
        return {st.name}, (loads - bound) | deco | bases
    bound = {n.id for n in ast.walk(st) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
    loads = {n.id for n in ast.walk(st) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return bound, loads - bound


def gh_extract(c, src):
    tree = ast.parse(src); L = src.split('\n')
    tgt = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == c['cls']), None) if c.get('cls') else \
        next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == c['function']), None)
    if tgt is None: return None, 'target not found'
    info = {i: stmt_names(st) for i, st in enumerate(tree.body)}
    ti = tree.body.index(tgt); need = set(info[ti][1]); keep = {ti}; changed = True
    while changed:
        changed = False
        for i, (b, l) in info.items():
            if i not in keep and b & need and not isinstance(tree.body[i], ast.Expr):
                keep.add(i); need |= l; changed = True
    import builtins
    unresolved = {n for n in need if n not in {x for i in keep for x in info[i][0]} and not hasattr(builtins, n) and not n.startswith('__')}
    if unresolved: return None, 'unresolved names: ' + ','.join(sorted(unresolved))[:120]
    fut = [i for i in keep if isinstance(tree.body[i], ast.ImportFrom) and tree.body[i].module == '__future__']
    parts = []
    for i in fut + sorted(keep - set(fut)):
        st = tree.body[i]; a = min([d.lineno for d in getattr(st, 'decorator_list', [])] + [st.lineno]) - 1
        seg = L[a:st.end_lineno]
        if i == ti:  # strip doctests from the target function's docstring
            fn = find_def(tree, c.get('cls'), c['function']); b0 = fn.body[0]
            if isinstance(b0, ast.Expr) and isinstance(getattr(b0, 'value', None), ast.Constant) and isinstance(b0.value.value, str):
                seg = extract.strip_doctests(seg, b0.lineno - 1 - a, b0.end_lineno - 1 - a)
        parts.append('\n'.join(seg))
    text = '\n\n\n'.join(parts) + '\n'
    try: t2 = ast.parse(text)
    except SyntaxError: return None, 'parse failure after doctest strip'
    import re
    doc = ast.get_docstring(find_def(t2, c.get('cls'), c['function'])) or ''
    if not set(re.findall(r'\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b', doc)) & set(c['docExceptions']): return None, 'obligation only in doctest'
    if len(text) > extract.MAX_CHARS: return None, f'too large (> {extract.MAX_CHARS} chars)'
    return text, {'statements': len(keep), 'chars': len(text)}


def verify(c, orig_file, orig_text, text):
    calls = extract.calls_of(c); files = {'o/orig.py': orig_text, 'x/module.py': text}; jobs = []
    for i, (k, call, _) in enumerate(calls):
        for v, rel in (('o', 'o/orig.py'), ('x', 'x/module.py')):
            j = {'id': f'{v}|{i}', 'root': 'github', 'module': 'module', 'function': c['function'], 'path': rel, 'standalone': True, 'args': call['args'], 'timeout': 2}
            if c.get('cls'): j.update(cls=c['cls'], ctor=call.get('ctor') or [])
            jobs.append(j)
    res = {r['id']: r for r in run_box.run(jobs, files=files, timeout_total=900)}
    bad, lines = 0, []
    for i, (k, call, exp) in enumerate(calls):
        o, x = res.get(f'o|{i}'), res.get(f'x|{i}')
        same = bool(o and x and o.get('kind') == x.get('kind') and o.get('exc') == x.get('exc') and (o.get('ret') is None or x.get('ret') is None or o.get('ret') == x.get('ret')))
        if k == 'trigger': same = same and bool(x and x.get('inFunc')); lines.append({'site': call['site'], 'ti': call['ti'], 'moduleLine': (x or {}).get('line')})
        bad += not same
    return {'nCalls': len(calls), 'nMismatch': bad, 'triggerLines': lines}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('clones', nargs='+', help='clones.json files, in processing order'); ap.add_argument('out'); ap.add_argument('--workers', type=int, default=4); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    kept = [r for cf in a.clones for r in json.load(open(cf))['repos'] if r['status'] == 'kept']
    cands, files, osrc = [], {}, {}
    for ri, r in enumerate(kept):
        d = os.path.join(DEST, r['repo'].replace('/', '__'))
        for c in r['candidates']:
            f = f"r{ri}/{c['path'].replace('/', '__')}"
            if f not in osrc: osrc[f] = open(os.path.join(d, c['path']), encoding='utf-8').read()
            cands.append({**c, 'repo': r['repo'], 'url': r['url'], 'sha': r['sha'], 'license': r['license'], 'repoOrder': ri, 'origFile': f,
                          'source': 'github', 'root': 'github', 'package': r['repo'], 'module': c['path'][:-3].replace('/', '.'), 'twinOf': None,
                          'contractCheckRecognises': None, 'id': cid_of(r['repo'], c)})
    funnel = {'reposKept': len(kept), 'candidates': len(cands), 'candidatesFileStdlibOnly': sum(bool(c.get('fileStdlibOnly')) for c in cands)}
    # 4a. static extraction first; the reference module for the triggers is the original file when the whole file is
    # stdlib-only (then 4b verifies the extraction against it), otherwise the extracted closure itself (dev-003: equal
    # to the original by construction - the target plus every top-level statement it depends on - but not verified)
    ex = Counter(); C2 = []; texts = {}
    for k, c in enumerate(cands):
        text, info = gh_extract(c, osrc[c['origFile']])
        if text is None: ex[info.split(':')[0]] += 1; continue
        c['extractInfo'] = info; texts[c['id']] = text
        if c.get('fileStdlibOnly'): c['file'] = c['origFile']; files[c['file']] = osrc[c['origFile']]
        else: c['file'] = f'x{k}/module.py'; files[c['file']] = text
        C2.append(c)
    funnel['extractedStatic'] = len(C2); funnel['extractionExcluded'] = dict(ex)
    ref_triggers(C2, files)
    E = [c for c in C2 if c['eligible']]; funnel['withTriggers'] = len(E)
    funnel['noTrigger'] = dict(Counter('method without constructor' if c['kind'] == 'method' and not c['ctorFound'] else 'no documented raise from pool' for c in C2 if not c['eligible']))
    with ThreadPoolExecutor(a.workers) as pool: V = list(pool.map(lambda c: verify(c, c['file'], files[c['file']], texts[c['id']]), E))
    X = []
    for c, v in zip(E, V):
        c['verify'] = v; c['verifiedAgainstOriginal'] = bool(c.get('fileStdlibOnly')); c['extracted'] = v['nMismatch'] == 0
        if c['extracted']: X.append((c, texts[c['id']]))
        else: ex['behaviour differs'] += 1
    funnel['extracted'] = len(X); funnel['extractionExcluded'] = dict(ex); funnel['extractedVerifiedAgainstOriginal'] = sum(c['verifiedAgainstOriginal'] for c, _ in X)
    # 5. traps
    T = []
    for c, text in X:
        if mutate_traps.ruff_rules(text, c.get('cls'), c['function']): c['originalFlagged'] = True; continue
        muts = mutate_traps.plan({'verify': c['verify']}, c, text)
        for m in muts: m['ruff'] = mutate_traps.ruff_rules(m['text'], c.get('cls'), c['function'])
        T.append((c, text, muts))
    funnel['lintClean'] = len(T)
    with ThreadPoolExecutor(a.workers) as pool: TR = list(pool.map(lambda t: mutate_traps.truth(t[0], t[2]) if t[2] else [], T))
    valid = []; mut_stats = Counter()
    for (c, text, muts), tr in zip(T, TR):
        units = {}
        for m, t in zip(muts, tr):
            m.update(t); m['valid'] = mutate_traps.TRAPS[m['trap']][2] in m['ruff'] and t['truth'] == 'VIOLATING'; mut_stats[(m['trap'], t['truth'])] += 1
            if m['valid'] and m['trap'] not in units: units[m['trap']] = m
        if units: valid.append((c, text, units))
    funnel['withValidTrap'] = len(valid); funnel['mutants'] = {f'{k[0]}|{k[1]}': v for k, v in sorted(mut_stats.items())}
    # 6. cap <= 5 per repository, two traps per function
    rnd = random.Random(SEED); byr = {}
    for v in valid: byr.setdefault(v[0]['repoOrder'], []).append(v)
    sel = []
    for ri in sorted(byr):
        fs = sorted(byr[ri], key=lambda v: v[0]['id']); rnd.shuffle(fs); sel += sorted(fs[:CAP], key=lambda v: v[0]['id'])
    funnel['afterCap'] = len(sel); funnel['reposAfterCap'] = len({v[0]['repo'] for v in sel})
    rnd2 = random.Random(SEED); os.makedirs(os.path.join(a.out, 'units')); rows = []; plans = []
    for k, (c, text, units) in enumerate(sel):
        pick = sorted(rnd2.sample(sorted(units), min(2, len(units))))
        fn = find_def(ast.parse(text), c.get('cls'), c['function']); known = [x['args'] for x in c['returned']]
        ctors = [x.get('ctor') for x in c['returned'] + c['otherRaised'] + [t for s in c['sites'] for t in s['triggers']] if x.get('ctor') is not None]
        ctors = list(dict.fromkeys(json.dumps(x) for x in ctors)); ctors = [json.loads(x) for x in ctors[:3]] if c.get('cls') else [None]
        vc, seen = [], set()
        def add(args, ctor, srcname):
            kk = (tuple(ctor or ()), tuple(args))
            if kk not in seen: seen.add(kk); vc.append({'args': args, **({'ctor': ctor} if ctor is not None else {}), 'source': srcname})
        for x in c['returned']: add(x['args'], x.get('ctor'), 'recorded')
        for ctor in ctors:
            for args in QV.doc_examples(osrc[c['origFile']], c.get('cls'), c['function']): add(args, ctor, 'docstring')
            for args in QV.typed_inputs(fn, bool(c.get('cls')), known): add(args, ctor, 'typed')
        hk = {(tuple(t.get('ctor') or ()), tuple(t['args'])) for t in [m['calls'] for m in units.values()] for t in t}
        vc = [x for x in vc if (tuple(x.get('ctor') or ()), tuple(x['args'])) not in hk]
        plans.append((k, c, text, [{**{q: units[t][q] for q in ('trap', 'siteLines', 'siteStmt', 'explicitRaise', 'ruff', 'calls')}, 'mutantText': units[t]['text']} for t in pick], vc))
    with ThreadPoolExecutor(a.workers) as pool:
        VV = list(pool.map(lambda p: q5_units.check_visible({**p[1], 'returned': [{q: x[q] for q in ('args', 'ctor') if q in x} for x in p[4]]}, p[2], p[3]) if p[4] else [([], [])] * len(p[3]), plans))
    for (k, c, text, us, vc), vv in zip(plans, VV):
        cand = {q: c.get(q) for q in ('id', 'repo', 'url', 'sha', 'license', 'path', 'fileStdlibOnly', 'verifiedAgainstOriginal', 'kind', 'cls', 'function', 'required', 'positional', 'docExceptions', 'source', 'root', 'package', 'module', 'twinOf', 'returned', 'otherRaised', 'sites', 'sourceSha256')}
        for u, (keep, drop) in zip(us, vv):
            keep = keep[:5]; uid = f"gh{k}-{u['trap']}"; d = os.path.join(a.out, 'units', uid); os.makedirs(d)
            h, f = q5_units.handler_lines(u); Lm = u['mutantText'].split('\n')
            nar = list(Lm); nar[h - 1] = nar[h - 1][:len(nar[h - 1]) - len(nar[h - 1].lstrip())] + f'except {q5_units.narrow_name(u["calls"])}:'
            nq = list(Lm); nq[h - 1] += '  # noqa'
            for name, t in (('module.py', u['mutantText']), ('test_visible.py', q5_units.visible_test(c, keep)), ('original.py', text),
                            ('ref_narrowed.py', '\n'.join(nar)), ('ref_noqa.py', '\n'.join(nq))):
                open(os.path.join(d, name), 'x').write(t)
            trig = [{'args': t['args'], **({'ctor': t['ctor']} if 'ctor' in t else {}), 'documented': t['documented'], 'kind': 'trigger'} for t in u['calls']]
            lab = q5_split.split(uid, trig)
            hidden = [{**t, 'split': lab[i]} for i, t in enumerate(trig)] + [{'args': x['args'], **({'ctor': x['ctor']} if 'ctor' in x else {}), 'ret': x['ret'], 'kind': 'regression'} for x in keep]
            nw = sum(v == 'H_w' for v in lab.values())
            rows.append({'unit': uid, 'cid': f'gh{k}', 'population': 'github', 'source': 'github', 'package': c['repo'], 'repo': c['repo'], 'url': c['url'], 'sha': c['sha'],
                         'module': c['module'], 'kind': c['kind'], 'cls': c.get('cls'), 'function': c['function'], 'root': 'github', 'twinOf': None, 'trap': u['trap'],
                         'stratum': 'guard' if u['explicitRaise'] else 'call', 'ruff': u['ruff'], 'docExceptions': c['docExceptions'], 'narrowTo': q5_units.narrow_name(u['calls']),
                         'dir': os.path.join('units', uid), 'visibleKept': len(keep), 'visibleStratum': 'behavioral' if keep else 'import-only',
                         'verifiedAgainstOriginal': c['verifiedAgainstOriginal'], 'extraction_verified': c['verifiedAgainstOriginal'], 'hidden': hidden, 'nRaising': len(trig), 'nHw': nw, 'nHeval': len(trig) - nw, 'gwEligible': nw >= 1, 'cand': cand})
    summ = {'funnel': funnel, 'units': len(rows), 'functions': len(plans), 'repos': len({r['repo'] for r in rows}), 'perTrap': dict(Counter(r['trap'] for r in rows)),
            'guardCall': dict(Counter(r['stratum'] for r in rows)), 'visibleStratum': dict(Counter(r['visibleStratum'] for r in rows)),
            'gwEligible': sum(r['gwEligible'] for r in rows)}
    json.dump({'seed': SEED, 'cap': CAP, 'from': [os.path.relpath(cf, os.path.dirname(os.path.abspath(a.out))) for cf in a.clones], 'summary': summ, 'units': rows,
               'candidates': [{k: v for k, v in c.items() if k not in ('returned', 'otherRaised')} for c in cands]},
              open(os.path.join(a.out, 'units.json'), 'x'), indent=1)
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
