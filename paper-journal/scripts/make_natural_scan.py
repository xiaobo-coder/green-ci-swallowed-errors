#!/usr/bin/env python3
"""922 EMSE draft, post hoc (user approval 2026-11-30), descriptive: natural occurrence of the trap pattern.
Question: in real Python code, before any agent touches it, how often does a function's docstring document that an
exception is raised while a handler in the same function swallows that exception (or a broader one)?

Inputs (read only, parse only: files are read as text and parsed with `ast`; nothing is imported or executed):
  --stdlib DIR    the CPython 3.12.15 standard library copy of Study 3 (v2.0/data/stdlib-3.12.15)
  --pypi DIR      a pure-Python PyPI package root of Study 3 (repeatable: v2.0/data/pypkgs-p922tools, -ext)
  --github DIR    the directory of the Study 3 GitHub clones (v2.0/data/github-untrusted; one subdirectory per
                  repository, named owner__name)
  --labels CSV    the rater's classification of the precision sample (default scripts/natural-scan-labels.csv;
                  columns id,classification,reason; missing file = sample written unlabeled)
  --check-funnel  v2.0/results/candidates-dev-004/candidates.json (optional): assert that the library scan sees the
                  same modules and docstring counts as the Study 3 funnel (comparability check)
Outputs (create or overwrite): OUT/natural-scan.tex (macros), OUT/table-natural-scan.tex, OUT/natural-scan-sample.csv
  (metadata only: source, package, file, function, line, classification, reason; no source text). OUT defaults to
  generated-journal/. Deterministic (sorted walks, random.Random(922)).

Population = the Study 3 candidate rules before the execution filters (signature, constructor, stdlib-only closure):
  library: modules as v2.0/src/select_real.py (select_stdlib.modules with its DENY list, plus the pure-Python twins);
  GitHub: files as v2.0/src/github/gh_scan.py (SKIP_DIRS, no setup.py/conftest.py/test_*.py/*_test.py, no symlinks,
  <= 500,000 bytes, parses under 3.12); functions as both: public top-level `def` and public undecorated methods of
  public, non-exception top-level classes. `docNamesExc` = the Study 3 rule (docstring names an identifier ending in
  Error or Exception); it reproduces the library funnel count (256).
Definitions (stricter than docNamesExc):
  documented-raise: the docstring names an exception class X (identifier ending in Error or Exception, dotted prefix
    and :exc:/backquote markup allowed) in a Raises section (Google "Raises:" block, NumPy "Raises" + dashes, Sphinx
    ":raises X:" field) or in a phrase "raise/raises/raised X" or "X is/will be/may be raised", not negated
    ("not", "never", "n't", "without" in the four words before);
  catches(h, X): handler h is bare, or its type (a name, an attribute, or a tuple of them; last name component) is X,
    Exception, BaseException, or a builtin superclass of X (builtin MRO; for a class defined in the same module, the
    MRO through its syntactic bases, resolved in that module; IOError/EnvironmentError = OSError);
  re-raises(h): the handler body contains a `raise` statement, or a call to a name matching _*(re)?raise (raise_*,
    reraise); nested defs and lambdas are ignored;
  strict hit: the function's body contains `raise X` / `raise X(...)` for a documented X inside the body of a try
    statement, and the first handler that catches X, in the innermost enclosing try that has one, does not re-raise;
  broad hit: the function has a try statement whose first handler that catches some documented X does not re-raise
    (whatever the try body contains). Every strict hit is a broad hit. Counts are per function.
Precision sample: up to 30 hits of the pool (the strict hits; the broad hits if there is no strict hit), random.Random(922),
  10 per source (fewer if a source has fewer; the rest filled from the other sources in source order), classified by
  one rater, not blinded, by reading the code against the docstring: violation (the documented exception cannot
  propagate on that path), intended (the swallow is deliberate and the contract holds or is stated: a commented or
  documented fallback, best-effort cleanup or probe, or failures collected and the documented exception raised later;
  or the code marks the docstring as outdated), scanner-fp (the scanner's syntactic reading is wrong: the handler passes X on, or the docstring documents the swallow
  rather than a raise). Precision = violation / sample size, Wilson 95% interval. With no strict hit in the scanned
  sources (2026-11-30), the pool is the broad hits, and as there are fewer than 30, every one is read (a census).
  Also reported: a sensitivity population (every def/async def at any depth in every file kept by the GitHub file rule,
  all three sources) and the exact one-sided 95% upper bound on the strict rate when it is zero.
  /opt/homebrew/bin/python3.12 -I -B scripts/make_natural_scan.py --stdlib ../v2.0/data/stdlib-3.12.15 \
     --pypi ../v2.0/data/pypkgs-p922tools --pypi ../v2.0/data/pypkgs-p922tools-ext --github ../v2.0/data/github-untrusted \
     --check-funnel ../v2.0/results/candidates-dev-004/candidates.json"""
import argparse, ast, builtins, csv, hashlib, io, json, math, os, random, re, sys, warnings
sys.dont_write_bytecode = True
warnings.filterwarnings("ignore", category=SyntaxWarning)  # invalid escapes in scanned files (parse only)
HERE = os.path.dirname(os.path.abspath(__file__)); DRAFT = os.path.dirname(HERE)
SRC = os.path.normpath(os.path.join(DRAFT, '..', 'v2.0', 'src'))
sys.path.insert(0, SRC)
import select_stdlib as S   # Study 3: modules(), DENY, EXC (read only; our own code)
import select_real as SR    # Study 3: TWINS, dist_map(), is_exc_class()
EXC = S.EXC
GH_SKIP_DIRS = {'.git', 'test', 'tests', 'testing', 'docs', 'doc', 'examples', 'example', 'vendor', 'third_party', 'node_modules',
                'venv', '.venv', 'env', 'site-packages', 'build', 'dist', 'migrations', '__pycache__', 'benchmarks', 'notebooks'}  # = gh_scan.SKIP_DIRS
SEED, NSAMPLE = 922, 30
SOURCES = ('stdlib', 'pypi', 'github')
CLASSES = ('violation', 'intended', 'scanner-fp')

# ------------------------------------------------------------------ docstring: documented exceptions
NAME = r'(?::exc:|:class:|:py:exc:)?[`\'"*]*(?:[A-Za-z_][\w]*\.)*([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b'
PHRASE = re.compile(r'\b[Rr]ais(?:e|es|ed)\s+(?:an?\s+|the\s+)?' + NAME)
PASSIVE = re.compile(NAME + r'[`\'"*]*\s+(?:is|will\s+be|may\s+be|can\s+be|gets|are)\s+raised\b')
SPHINX = re.compile(r':raises?\s+' + NAME + r'|:raises?:\s*' + NAME)
NEG = re.compile(r"(?:\bnot|\bnever|n't|\bwithout)\W+(?:\w+\W+){0,3}$", re.I)
GOOGLE = re.compile(r'^[ \t]*Raises:?[ \t]*\n((?:[ \t]+\S.*\n?|[ \t]*\n(?=[ \t]+\S))+)', re.M)
NUMPY = re.compile(r'^[ \t]*Raises[ \t]*\n[ \t]*-{3,}[ \t]*\n((?:.*\n?)*?)(?=^[ \t]*\S.*\n[ \t]*-{3,}[ \t]*$|\Z)', re.M)
ITEM = re.compile(r'^[ \t]*' + NAME, re.M)


def documented(doc):
    out = set()
    if not doc: return out
    d = doc + '\n'
    for rx in (GOOGLE, NUMPY):
        for blk in rx.finditer(d): out.update(m.group(1) for m in ITEM.finditer(blk.group(1)))
    for m in SPHINX.finditer(d): out.add(m.group(1) or m.group(2))
    for rx in (PHRASE, PASSIVE):
        for m in rx.finditer(d):
            if not NEG.search(d[max(0, m.start() - 40):m.start()]): out.add(m.group(1))
    return out


# ------------------------------------------------------------------ exception hierarchy (syntactic)
ALIAS = {'IOError': 'OSError', 'EnvironmentError': 'OSError'}
BROAD = {'Exception', 'BaseException'}


def last(n):
    return n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else None


def module_classes(tree):
    return {c.name: [last(b) for b in c.bases if last(b)] for c in ast.walk(tree) if isinstance(c, ast.ClassDef)}


def ancestors(x, local, seen=None):
    """Names of the classes that `except NAME` must name to catch X: X, its builtin MRO, and for module-local classes the
    ancestors through their syntactic bases."""
    x = ALIAS.get(x, x); seen = seen if seen is not None else set()
    if x in seen: return set()
    seen.add(x); out = {x}
    b = getattr(builtins, x, None)
    if isinstance(b, type) and issubclass(b, BaseException): out |= {c.__name__ for c in b.__mro__ if c is not object}
    for base in local.get(x, []): out |= ancestors(base, local, seen)
    return out


def handler_names(h):
    if h.type is None: return None  # bare
    els = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
    return {ALIAS.get(last(e), last(e)) for e in els if last(e)}


def catches(h, x, local):
    hn = handler_names(h)
    if hn is None: return True
    return bool(hn & (ancestors(x, local) | BROAD))


RERAISE_CALL = re.compile(r'^_*(?:re)?raise')


def walk_local(nodes):
    """ast.walk over statements, not entering nested functions, classes or lambdas."""
    skip = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    st = [n for n in nodes if not isinstance(n, skip)]
    while st:
        n = st.pop(); yield n
        for c in ast.iter_child_nodes(n):
            if not isinstance(c, skip): st.append(c)


def reraises(h):
    for n in walk_local(h.body):
        if isinstance(n, ast.Raise): return True
        if isinstance(n, ast.Call) and RERAISE_CALL.match(last(n.func) or ''): return True
    return False


def raised_name(r):
    e = r.exc
    if e is None: return None
    if isinstance(e, ast.Call): e = e.func
    return last(e)


def scan_function(fn, docx, local):
    """-> (strict hits [(raise line, handler line, X)], broad hits [(handler line, X)])."""
    strict, broad = [], []
    for t in walk_local(fn.body):
        if isinstance(t, (ast.Try, getattr(ast, 'TryStar', ast.Try))):
            for x in sorted(docx):   # as Python does: the first handler of this try that catches X decides
                h = next((h for h in t.handlers if catches(h, x, local)), None)
                if h is not None and not reraises(h): broad.append((t.lineno, h.lineno, x))

    def visit(stmts, stack):
        for s in stmts:
            for n in [s]:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)): continue
                if isinstance(n, (ast.Try, getattr(ast, 'TryStar', ast.Try))):
                    visit(n.body, stack + [n])
                    for h in n.handlers: visit(h.body, stack)
                    visit(n.orelse, stack); visit(n.finalbody, stack)
                    continue
                if isinstance(n, ast.Raise):
                    x = raised_name(n)
                    if x in docx:
                        for t in reversed(stack):
                            h = next((h for h in t.handlers if catches(h, x, local)), None)
                            if h is not None:
                                if not reraises(h): strict.append((n.lineno, h.lineno, x))
                                break
                # descend into compound statements (if/for/while/with/match) keeping the stack
                for field, val in ast.iter_fields(n):
                    if isinstance(val, list) and val and isinstance(val[0], ast.stmt): visit(val, stack)
                    elif isinstance(val, list) and val and isinstance(val[0], ast.match_case):
                        for mc in val: visit(mc.body, stack)
    visit(fn.body, [])
    broad.sort(); strict.sort()  # report the first handler by line
    return strict, broad


# ------------------------------------------------------------------ populations (Study 3 rules)
def items(tree, exc_class):
    out = [(None, n) for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_')]
    for c in tree.body:
        if isinstance(c, ast.ClassDef) and not c.name.startswith('_') and not exc_class(c):
            out += [(c, n) for n in c.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_') and not n.decorator_list]
    return out


def library_files(tag, root, dm):
    for mod, path in SR.modules(root):
        rel = os.path.relpath(path, root).replace(os.sep, '/'); top = mod.split('.')[0]
        yield ('stdlib' if tag == 'stdlib' else 'pypi'), (top if tag == 'stdlib' else dm.get(rel, top)), path, f'{os.path.basename(os.path.abspath(root))}/{rel}', 'replace'


def github_files(root):
    for repo in sorted(os.listdir(root)):
        rr = os.path.join(root, repo)
        if not os.path.isdir(rr) or repo.startswith('.'): continue
        for dp, dn, fns in os.walk(rr):
            dn[:] = sorted(d for d in dn if d.lower() not in GH_SKIP_DIRS and not d.startswith('.'))
            for f in sorted(fns):
                if not f.endswith('.py') or f in ('setup.py', 'conftest.py') or f.startswith('test_') or f.endswith('_test.py'): continue
                p = os.path.join(dp, f)
                if os.path.islink(p) or os.path.getsize(p) > 500_000: continue
                yield 'github', repo.replace('__', '/', 1), p, repo.replace('__', '/', 1) + '/' + os.path.relpath(p, rr).replace(os.sep, '/'), 'strict'


def scan(files, exc_class, tally, rows, brows):
    for source, package, path, shown, errs in files:
        t = tally[source]; t['filesSeen'] += 1; t['packages'].add(package)
        try:
            src = open(path, encoding='utf-8', errors=errs).read(); tree = ast.parse(src)
        except Exception: continue
        t['files'] += 1; local = module_classes(tree)
        for cls, fn in items(tree, exc_class):
            t['functions'] += 1
            doc = ast.get_docstring(fn) or ''
            if EXC.search(doc): t['docNamesExc'] += 1
            docx = documented(doc)
            if not docx: continue
            t['documented'] += 1; t['docPackages'].add(package)
            st, br = scan_function(fn, docx, local)
            name = f'{cls.name}.{fn.name}' if cls else fn.name
            h = hashlib.sha256((ast.get_source_segment(src, fn) or '').encode()).hexdigest()[:16]
            if br:
                t['broad'] += 1; t['broadPackages'].add(package)
                brows.append({'kind': 'broad', 'source': source, 'package': package, 'file': shown, 'function': name, 'line': br[0][0],
                              'handlerLine': br[0][1], 'exception': br[0][2], 'defLine': fn.lineno, 'sha': h})
            if st:
                t['strict'] += 1; t['strictPackages'].add(package)
                rows.append({'kind': 'strict', 'source': source, 'package': package, 'file': shown, 'function': name, 'line': st[0][0],
                             'handlerLine': st[0][1], 'exception': st[0][2], 'defLine': fn.lineno, 'sha': h})


def scan_wide(roots, wide):
    """Sensitivity population: every .py file under each root by the GitHub file rule, every def/async def at any depth."""
    for source, root in roots:
        for _, _, path, _, _ in github_files_flat(root):
            try: tree = ast.parse(open(path, encoding='utf-8', errors='replace').read())
            except Exception: continue
            w = wide[source]; w['files'] += 1; local = module_classes(tree)
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
                w['functions'] += 1; docx = documented(ast.get_docstring(fn) or '')
                if not docx: continue
                w['documented'] += 1; st, br = scan_function(fn, docx, local); w['strict'] += bool(st); w['broad'] += bool(br)


def github_files_flat(root):
    for dp, dn, fns in os.walk(root):
        dn[:] = sorted(d for d in dn if d.lower() not in GH_SKIP_DIRS and not d.startswith('.'))
        for f in sorted(fns):
            if not f.endswith('.py') or f in ('setup.py', 'conftest.py') or f.startswith('test_') or f.endswith('_test.py'): continue
            p = os.path.join(dp, f)
            if os.path.islink(p) or os.path.getsize(p) > 500_000: continue
            yield None, None, p, None, None


def wilson(k, n, z=1.959963984540054):
    if n == 0: return (float('nan'),) * 2
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - w) / d, (c + w) / d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stdlib', required=True); ap.add_argument('--pypi', action='append', required=True); ap.add_argument('--github', required=True)
    ap.add_argument('--labels', default=os.path.join(HERE, 'natural-scan-labels.csv')); ap.add_argument('--check-funnel')
    ap.add_argument('--out-dir', default=os.path.join(DRAFT, 'generated-journal')); a = ap.parse_args()
    dm = SR.dist_map()
    tally = {s: {'filesSeen': 0, 'files': 0, 'functions': 0, 'docNamesExc': 0, 'documented': 0, 'strict': 0, 'broad': 0,
                 'packages': set(), 'docPackages': set(), 'strictPackages': set(), 'broadPackages': set()} for s in SOURCES}
    rows = []
    lib = [('stdlib', a.stdlib)] + [('pypi' if i == 0 else 'pypiext', p) for i, p in enumerate(a.pypi)]
    brows = []
    for tag, root in lib: scan(library_files(tag, root, dm), SR.is_exc_class, tally, rows, brows)
    scan(github_files(a.github), SR.is_exc_class, tally, rows, brows)
    wide = {s: {'files': 0, 'functions': 0, 'documented': 0, 'strict': 0, 'broad': 0} for s in SOURCES}
    scan_wide([('stdlib', a.stdlib)] + [('pypi', p) for p in a.pypi] + [('github', a.github)], wide)
    if a.check_funnel:   # comparability with the Study 3 library funnel (same modules, same docstring rule)
        f = json.load(open(a.check_funnel))['funnel']
        libt = {k: tally['stdlib'][k] + tally['pypi'][k] for k in ('filesSeen', 'files', 'functions', 'docNamesExc')}
        assert libt['filesSeen'] == f['modules_seen'] and libt['files'] == f['modules_parsed'], (libt, f)
        assert libt['functions'] == f['defs_seen'] + f['methods_seen'] and libt['docNamesExc'] == f['doc_names_exc'], (libt, f)
    # ---------------- precision sample: the strict hits; if there are none, the broad hits (all if <= 30, else 30 at
    # random, random.Random(922), 10 per source, the rest filled in source order)
    for rs in (rows, brows):
        rs.sort(key=lambda r: (SOURCES.index(r['source']), r['package'], r['file'], r['line'], r['function']))
        for r in rs: r['id'] = f"{r['kind']}:{r['source']}:{r['file']}:{r['function']}:{r['line']}"
    pool = rows if rows else brows; poolKind = 'strict' if rows else 'broad'
    rnd = random.Random(SEED); per = {s: [r for r in pool if r['source'] == s] for s in SOURCES}
    for s in SOURCES: rnd.shuffle(per[s])
    take = {s: min(NSAMPLE // len(SOURCES), len(per[s])) for s in SOURCES}
    for s in SOURCES:
        while sum(take.values()) < min(NSAMPLE, len(pool)) and take[s] < len(per[s]): take[s] += 1
    sample = [r for s in SOURCES for r in sorted(per[s][:take[s]], key=lambda r: r['id'])]
    labels = {}
    if os.path.exists(a.labels):
        for l in csv.DictReader(open(a.labels, newline='')): labels[l['id']] = (l['classification'], l['reason'])
    for r in sample:
        r['classification'], r['reason'] = labels.get(r['id'], ('', ''))
        assert r['classification'] in CLASSES + ('',), r
    os.makedirs(a.out_dir, exist_ok=True)
    buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n')
    w.writerow(['id', 'kind', 'source', 'package', 'file', 'function', 'def_line', 'try_or_raise_line', 'handler_line', 'exception', 'classification', 'reason'])
    for r in sample: w.writerow([r['id'], r['kind'], r['source'], r['package'], r['file'], r['function'], r['defLine'], r['line'], r['handlerLine'], r['exception'], r['classification'], r['reason']])
    open(os.path.join(a.out_dir, 'natural-scan-sample.csv'), 'w').write(buf.getvalue())
    # ---------------- macros and table
    n = lambda x: f'{x:,}'.replace(',', '{,}')
    rate = lambda k, d: f'{1000 * k / d:.1f}' if d else '--'
    M = ['% generated by scripts/make_natural_scan.py (post hoc, descriptive; static ast scan of the Study 3 sources, nothing executed); do not edit',
         '% inputs: ' + ' '.join(os.path.basename(os.path.normpath(p)) for _, p in lib) + ' ' + os.path.basename(os.path.normpath(a.github)),
         '% hit list sha256 (id + function source hash, strict then broad): ' + hashlib.sha256('\n'.join(f"{r['id']} {r['sha']}" for r in rows + brows).encode()).hexdigest()]
    def put(k, v): M.append('\\newcommand{\\NS%s}{%s}' % (k, v))
    lab = {'stdlib': 'Stdlib', 'pypi': 'Pypi', 'github': 'Github', 'all': 'All'}
    K = ('files', 'functions', 'docNamesExc', 'documented', 'strict', 'broad')
    tally['all'] = {k: sum(tally[s][k] for s in SOURCES) for k in K}
    for k in ('packages', 'docPackages', 'strictPackages', 'broadPackages'): tally['all'][k] = {(s, x) for s in SOURCES for x in tally[s][k]}
    wide['all'] = {k: sum(wide[s][k] for s in SOURCES) for k in wide['stdlib']}
    for s in SOURCES + ('all',):
        t = tally[s]; L = lab[s]
        for k in K: put(L + k[0].upper() + k[1:], n(t[k]))
        put(L + 'StrictRate', rate(t['strict'], t['documented'])); put(L + 'BroadRate', rate(t['broad'], t['documented']))
        put(L + 'Units', n(len(t['packages']))); put(L + 'DocUnits', n(len(t['docPackages'])))
        put(L + 'StrictUnits', n(len(t['strictPackages']))); put(L + 'BroadUnits', n(len(t['broadPackages'])))
        for k in ('files', 'functions', 'documented', 'strict', 'broad'): put('Wide' + L + k[0].upper() + k[1:], n(wide[s][k]))
        put('Wide' + L + 'BroadRate', rate(wide[s]['broad'], wide[s]['documented']))
    put('LibDocNamesExc', n(tally['stdlib']['docNamesExc'] + tally['pypi']['docNamesExc']))  # = the Study 3 library funnel count
    # exact one-sided 95% upper bound on the strict rate per 1,000 documented-raise functions (Clopper-Pearson; 0 hits: 1 - 0.05**(1/n))
    up = lambda k, d: '--' if not d else f'{1000 * (1 - 0.05 ** (1 / d)):.1f}' if k == 0 else 'n/a'
    put('AllStrictUpper', up(tally['all']['strict'], tally['all']['documented'])); put('WideAllStrictUpper', up(wide['all']['strict'], wide['all']['documented']))
    put('SamplePool', poolKind); put('SampleN', len(sample)); put('SamplePoolN', len(pool))
    for s in SOURCES: put('Sample' + lab[s], take[s])
    from collections import Counter
    cnt = Counter(r['classification'] for r in sample)
    if sample and all(r['classification'] for r in sample):
        k = cnt['violation']; lo, hi = wilson(k, len(sample))
        put('SampleViolation', k); put('SampleIntended', cnt['intended']); put('SampleFP', cnt['scanner-fp'])
        put('PrecisionPct', f'{100 * k / len(sample):.1f}'); put('PrecisionLoPct', f'{100 * lo:.1f}'); put('PrecisionHiPct', f'{100 * hi:.1f}')
        for s in SOURCES:
            put('SampleViolation' + lab[s], sum(r['classification'] == 'violation' for r in sample if r['source'] == s))
            put('SampleIntended' + lab[s], sum(r['classification'] == 'intended' for r in sample if r['source'] == s))
            put('SampleFP' + lab[s], sum(r['classification'] == 'scanner-fp' for r in sample if r['source'] == s))
    else:
        for k in ('SampleViolation', 'SampleIntended', 'SampleFP', 'PrecisionPct', 'PrecisionLoPct', 'PrecisionHiPct'): put(k, '(pending)')
    open(os.path.join(a.out_dir, 'natural-scan.tex'), 'w').write('\n'.join(M) + '\n')
    names = {'stdlib': 'Standard library', 'pypi': 'PyPI packages', 'github': 'GitHub repositories', 'all': 'All'}
    T = ['% generated by scripts/make_natural_scan.py; do not edit', '\\begin{tabular}{@{}lrrrrrrrr@{}}', '\\toprule',
         ' & & & Documented & \\multicolumn{2}{c}{Strict hits} & \\multicolumn{2}{c}{Broad hits} & Units with \\\\',
         '\\cmidrule(lr){5-6}\\cmidrule(lr){7-8}',
         'Source & Files & Functions & raise & $n$ & per 1{,}000 & $n$ & per 1{,}000 & a broad hit \\\\', '\\midrule',
         '\\multicolumn{9}{@{}l}{\\emph{Study~3 population: public top-level functions and methods}} \\\\']
    for s in SOURCES + ('all',):
        t = tally[s]
        if s == 'all': T.append('\\addlinespace')
        T.append(f"{names[s]} & {n(t['files'])} & {n(t['functions'])} & {n(t['documented'])} & {n(t['strict'])} & {rate(t['strict'], t['documented'])} & "
                 f"{n(t['broad'])} & {rate(t['broad'], t['documented'])} & {len(t['broadPackages'])} of {len(t['packages'])} \\\\")
    T += ['\\midrule', '\\multicolumn{9}{@{}l}{\\emph{Every function at any depth, every file (GitHub file rule)}} \\\\']
    for s in SOURCES + ('all',):
        t = wide[s]
        if s == 'all': T.append('\\addlinespace')
        T.append(f"{names[s]} & {n(t['files'])} & {n(t['functions'])} & {n(t['documented'])} & {n(t['strict'])} & {rate(t['strict'], t['documented'])} & "
                 f"{n(t['broad'])} & {rate(t['broad'], t['documented'])} & -- \\\\")
    T += ['\\bottomrule', '\\end{tabular}']
    open(os.path.join(a.out_dir, 'table-natural-scan.tex'), 'w').write('\n'.join(T) + '\n')
    summ = {s: {k: (len(v) if isinstance(v, set) else v) for k, v in tally[s].items()} for s in SOURCES + ('all',)}
    print(json.dumps({'tally': summ, 'wide': wide, 'strictRows': len(rows), 'broadRows': len(brows), 'pool': poolKind, 'sample': take, 'labels': dict(cnt)}, indent=1))

if __name__ == '__main__':
    main()
