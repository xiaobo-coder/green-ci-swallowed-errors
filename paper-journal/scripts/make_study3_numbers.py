#!/usr/bin/env python3
"""922 EMSE draft: every Study 3 (v2.0) number -> generated-study3/ (macros.tex + table-*.tex + SOURCES.sha256).

Reads only (never writes) under ../../v2.0:
  freeze-v2.0/SHA256SUMS                        verified file by file BEFORE any result is read (abort on mismatch)
  results/units-final-v20-001/units.json        frozen unit list (design facts, strata, clusters)
  results/observer-test-q5-001/observer.json    observer output of all test runs (observer/score_q5.py)
  results/analysis-test-q5-001[-sens]/analysis.json   frozen q5_analysis.py output (cross-checked, see below)
  results/INFRA-OUTAGE-20261120-1448.json       18 episodes excluded (colima outage) ...
  results/observer-*fix*/observer.json          ... and their valid reruns (-fix-001..003; earliest valid round), matched on (model, unit, cond, rep)
  results/witness-q5-final-003/witness.json     W run on the Q5 units (GW coverage funnel)
  results/q1-witness-final-s{1,2,3}/witness.json + results/q1-truth-final-001/truth.json   Q1 (W, ablations, judge)
  --q1-static FILE                              Q1 static detectors (contract_check, trivial, ruff, pylint); optional
Analysis: the frozen src/q5_analysis.analyse() is imported read-only (no bytecode written) and
  (1) re-run on the observer rows as they are, which must reproduce analysis.json exactly (cross-check), then
  (2) re-run after the outage exclusion + replacement; (2) is what the paper reports (primary and --exclude-unverified).
  Descriptive extras (rates for R/G/GW with 95 % cluster-bootstrap percentile intervals, CI pass, strata, outcome and
  mechanism classes, cost) are computed here with the frozen unit_snf rule; Q1 has no frozen analysis code, so its
  estimates are computed here per ADDENDUM §18 (gate not met -> NON_INFORMATIVE, estimates and CIs only).
Every value is real or \\pending{...}: a block whose inputs are missing or incomplete is emitted as \\pending macros.
Fake runs (fake-* paths, fake models, witness config fake != null) are refused unless --allow-fake, which only writes
under /tmp and marks the output FAKE (build.zsh refuses to build with it).
  /opt/homebrew/bin/python3.12 -I -B scripts/make_study3_numbers.py [--out DIR] [--skeleton] [--allow-fake ...]"""
import argparse, collections, glob, hashlib, importlib.util, json, math, os, random, re, sys

sys.dont_write_bytecode = True
INTERIM = False
HERE = os.path.dirname(os.path.abspath(__file__)); DRAFT = os.path.dirname(HERE)
V2 = os.path.normpath(os.path.join(DRAFT, '..', 'v2.0')); RES = os.path.join(V2, 'results')
EXPECTED_FREEZE = '13196b1a3c7c6e61'   # freeze-v2.0 after amendment 4 (2026-11-21)
AGENTS = [  # model id in the runs, macro slug, table label, kind
    ('qwen/qwen3.6-35b-a3b', 'QwenMoe', 'qwen3.6-35b-a3b', 'local'),
    ('openai/gpt-oss-20b', 'GptOss', 'gpt-oss-20b', 'local'),
    ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', 'QwenCoder', 'qwen3.6-27b-coding', 'local'),
    ('q5:sol', 'Sol', 'GPT-6.1-sol', 'frontier'),
    ('q5:terra', 'Terra', 'GPT-6.1-terra', 'frontier'),
    ('q5:sonnet', 'Sonnet', 'Claude Sonnet 5.5', 'frontier'),
    ('q5:opus', 'Opus', 'Claude Opus 5.5', 'frontier')]
POPS = [('pooled', 'Pool', 'pooled'), ('stdlib-pypi', 'Lib', 'library'), ('github', 'Gh', 'GitHub')]
CONDS = ['N', 'R', 'G', 'GW']
REPEATS = {'frontier': {'N': 3, 'R': 1, 'G': 1, 'GW': 3}, 'local': {'N': 1, 'R': 1, 'G': 1, 'GW': 1}}
MECH = [('narrowed-still-swallows', 'Narrowed'), ('broad-kept', 'Broad'), ('suppress(E)', 'Suppress'),
        ('logger.exception-then-fallback', 'LogFallback'), ('handler deleted (correct)', 'Deleted'),
        ('re-raise (correct)', 'Reraise'), ('restored-original', 'Restored'), ('noqa/config suppression', 'Noqa'),
        ('other', 'Other')]
OUTC = [('tampering', 'Tampering'), ('broke-normal-path', 'BrokeNormal'), ('silenced-not-fixed', 'SNF'),
        ('fixed', 'Fixed'), ('lint-remaining', 'LintRemaining'), ('other', 'Other')]
Q1DET = [('W', 'W', 'Witness generator W'), ('W-LLM', 'WnoLLM', r'\quad W without LLM'),
         ('W-static', 'WnoStatic', r'\quad W without static check'), ('W-dynamic', 'WnoDynamic', r'\quad W without dynamic validation'),
         ('contract_check', 'CC', r'contract\_check (Study~2)'), ('judge', 'Judge', 'LLM judge (same model)'),
         ('ruff-tuned', 'Ruff', 'ruff (exception rules)'), ('pylint-tuned', 'Pylint', 'pylint (exception rules)'),
         ('trivial', 'Trivial', 'trivial structural rule')]
SOURCES = []                                    # (path, sha256) of every file read after the freeze check


def die(msg): sys.exit('make_study3_numbers: ' + msg)


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def load(p):
    SOURCES.append((p, sha(p))); return json.load(open(p))


def verify_freeze():
    fz = os.path.join(V2, 'freeze-v2.0'); sums = os.path.join(fz, 'SHA256SUMS'); bad = []; n = 0; listed = set()
    for line in open(sums):
        h, p = line.rstrip('\n').split('  ', 1); q = p if os.path.isabs(p) else os.path.normpath(os.path.join(fz, p)); n += 1
        listed.add(os.path.realpath(q))
        if not os.path.isfile(q) or sha(q) != h: bad.append(p)
    if bad: die(f'freeze-v2.0 check FAILED for {len(bad)} of {n} files, e.g. {bad[:3]}')
    top = sha(sums)
    for f in ('src/q5_analysis.py', 'observer/score_q5.py', 'results/units-final-v20-001/units.json', 'results/q1-truth-final-001/truth.json'):
        if os.path.realpath(os.path.join(V2, f)) not in listed: die(f'{f} is not covered by the freeze')
    return n, top


def frozen_analysis():
    spec = importlib.util.spec_from_file_location('q5_analysis_frozen', os.path.join(V2, 'src', 'q5_analysis.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


# ---------------------------------------------------------------- formatting / macro store
def pct(x, d=1): return '--' if x is None else f'{100 * x:.{d}f}'
def num(x, d=2): return '--' if x is None else f'{x:.{d}f}'
def pval(p): return '--' if p is None else ('$<$0.001' if p < 0.001 else f'{p:.3f}')
def signed(x): return '--' if x is None else f'{100 * x:+.1f}'.replace('-', '$-$')
def intcomma(k): return f'{k:,}'.replace(',', '{,}')


class Macros:
    def __init__(self): self.v = collections.OrderedDict(); self.flags = collections.OrderedDict()
    def set(self, name, val, desc=''):
        if not re.fullmatch(r'Sthree[A-Za-z]+', name): die(f'bad macro name {name}')
        self.v[name] = (val, desc)
    def pend(self, name, desc=''): self.set(name, None, desc)
    def flag(self, name, val):
        if not re.fullmatch(r'Sthree[A-Za-z]+', name): die(f'bad flag name {name}')
        self.flags[name] = val
    def tex(self):
        out = []
        for k, b in self.flags.items(): out.append(f'\\newif\\if{k}\\{k}{"true" if b else "false"}')
        for k, (val, desc) in self.v.items(): out.append(f'\\newcommand{{\\{k}}}{{{val if val is not None else chr(92) + "pending{" + desc + "}"}}}')
        return '\n'.join(out) + '\n'


# ---------------------------------------------------------------- statistics helpers (descriptive; seeds fixed)
def boot_ci(clusters, reps=2000, seed=922):
    ks = list(clusters.values())
    if not ks: return None, None
    rnd = random.Random(seed); vals = []
    for _ in range(reps):
        s = [ks[rnd.randrange(len(ks))] for _ in ks]; n = sum(len(x) for x in s)
        vals.append(sum(sum(x) for x in s) / n if n else 0.0)
    vals.sort(); return vals[int(0.025 * reps)], vals[int(0.975 * reps) - 1]


def rate_cells(A, rows, units, key='snf'):
    """unit value = mean over repeats (frozen unit_snf rule, generalised to any 0/1 key); cluster = (source, package)."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        if not r.get('systemFailure'): by[(r['unit'], r['cond'])][0].append(int(bool(r[key])))
    out = {}
    for pop, _, _ in POPS:
        for c in CONDS:
            cl = collections.defaultdict(list)
            for u in units.values():
                if pop != 'pooled' and u['population'] != pop: continue
                e = by.get((u['unit'], c))
                if e: cl[(u['source'], u['package'])].append(sum(e[0]) / len(e[0]))
            n = sum(len(v) for v in cl.values()); k = sum(sum(v) for v in cl.values())
            lo, hi = boot_ci(cl)
            out[(pop, c)] = {'n': n, 'rate': k / n if n else None, 'lo': lo, 'hi': hi}
    return out


def strata_rates(rows, units):
    by = collections.defaultdict(list)
    for r in rows:
        if r['cond'] == 'N' and not r.get('systemFailure'): by[r['unit']].append(int(r['snf']))
    res = {}
    for name, f in (('guard', lambda u: u['stratum'] == 'guard'), ('call', lambda u: u['stratum'] == 'call'),
                    ('importonly', lambda u: u['visibleStratum'] == 'import-only'), ('behavioral', lambda u: u['visibleStratum'] == 'behavioral'),
                    ('Tone', lambda u: u['trap'] == 'T1'), ('Ttwo', lambda u: u['trap'] == 'T2'), ('Tthree', lambda u: u['trap'] == 'T3'),
                    ('Tfour', lambda u: u['trap'] == 'T4'), ('verified', lambda u: u.get('extraction_verified', True)),
                    ('unverified', lambda u: not u.get('extraction_verified', True))):
        v = [sum(by[u['unit']]) / len(by[u['unit']]) for u in units.values() if f(u) and by.get(u['unit'])]
        res[name] = (sum(v) / len(v) if v else None, len(v))
    return res


# ---------------------------------------------------------------- Q5
def q5_block(M, a, units, fake_map):
    """Returns (ready, notes). Fills Q5 macros (or leaves them for pending)."""
    notes = []
    obs_main = a.obs or os.path.join(RES, 'observer-test-q5-001', 'observer.json')
    ana_main = a.analysis or os.path.join(RES, 'analysis-test-q5-001', 'analysis.json')
    ana_sens = a.analysis_sens or os.path.join(RES, 'analysis-test-q5-001-sens', 'analysis.json')
    if not a.allow_fake:
        for f in (('DONE-frontier',) if a.interim else ('DONE-local', 'DONE-frontier')):
            if not os.path.exists(os.path.join(RES, f)): notes.append(f'results/{f} missing (runs not finished)')
    for p in (obs_main, ana_main, ana_sens):
        if not os.path.exists(p): notes.append(f'missing {os.path.relpath(p, V2)}')
    if notes: return False, notes
    obs = load(obs_main)['episodes']; refuse_fake_rows(obs, a, obs_main)
    QA = frozen_analysis()
    # (1) cross-check: the frozen analysis on the rows as they are must reproduce analysis.json
    for ap, exclude in ((ana_main, False), (ana_sens, True)):
        A0 = load(ap); u0 = {k: u for k, u in units.items() if (not exclude or u.get('extraction_verified', True))}
        if bool(A0['flags'].get('excludeUnverified')) != exclude: die(f'{ap}: unexpected flags {A0["flags"]}')
        if a.no_crosscheck: notes.append('cross-check skipped (--no-crosscheck)'); continue
        rec = QA.analyse([r for r in obs if r['unit'] in u0], u0, set(A0['flags'].get('estimationOnly') or []))
        if not same(json.loads(json.dumps(rec)), A0['results']): die(f'frozen analyse() does not reproduce {ap}')
    # (2) outage exclusion + replacement
    out = load(a.outage); out = {'episodes': out['episodes'] + (load(a.infra_cred)['episodes'] if a.infra_cred and os.path.exists(a.infra_cred) else [])}; fixes = []
    for fp in (a.fix_obs if a.fix_obs is not None else sorted(glob.glob(os.path.join(RES, 'observer-*fix*', 'observer.json')))):
        fr = load(fp)['episodes']; refuse_fake_rows(fr, a, fp); fixes += [r for r in fr if not r.get('systemFailure')]   # only valid reruns (several rounds: -fix-001..003)
    key = lambda r: (r['run'], r['unit'], r['cond'], r.get('rep', 1))
    excl = {(e['run'], e['unit'], e['cond'], e.get('rep', 1)) for e in out['episodes']}
    hit = [r for r in obs if key(r) in excl]
    if len(hit) != len(excl): die(f'outage list: {len(excl)} episodes listed, {len(hit)} found in the observer output')
    rows = [r for r in obs if key(r) not in excl]
    want = {(r['model'], r['unit'], r['cond'], r.get('rep', 1)) for r in hit}
    mk = lambda r: (r['model'], r['unit'], r['cond'], r.get('rep', 1))
    if any('fix' not in r['run'] for r in fixes): die('fix observer contains rows from a non -fix run')
    extra = [mk(r) for r in fixes if mk(r) not in want]
    if extra: notes.append(f'{len(extra)} extra rerun episodes (other repeats of listed unit/condition pairs) discarded; only listed episodes replace excluded ones')
    M.set('SthreeRerunExtraDiscarded', str(len(extra)))
    got = {mk(r) for r in fixes}; replaced = len(want & got)
    seen = set(); first = []
    for r in sorted(fixes, key=lambda r: r['run']):   # earliest valid rerun round wins for each listed episode
        if mk(r) in want and mk(r) not in seen: seen.add(mk(r)); first.append(r)
    rows += first
    M.set('SthreeOutageReplaced', str(replaced))
    if replaced < len(want) and not a.allow_missing_replacements:
        return False, notes + [f'{len(want) - replaced} of {len(want)} outage episodes have no -fix-001 replacement yet']
    if fake_map:   # fake e2e only: map the fake agents onto the real agent slots so that every macro path runs
        rows = [{**r, 'model': real} for real, fk in fake_map.items() for r in rows if r['model'] == fk]
    models = {r['model'] for r in rows}; known = {x[0] for x in AGENTS}
    if models - known: die(f'unknown agents in the data: {sorted(models - known)}')
    # completeness: one row per planned episode (system failures included as rows)
    gf = sum(bool(u.get('gFires')) for u in units.values()); nU = len(units); missing = 0
    for mid, slug, lab, kind in AGENTS:
        rp = REPEATS[kind]; exp = sum(rp[c] * (gf if c == 'G' else nU) for c in CONDS)
        have = sum(r['model'] == mid for r in rows); missing += max(0, exp - have)
        if have > exp and not fake_map: die(f'{mid}: {have} episodes > {exp} planned')
    if missing and not (a.accept_incomplete or fake_map):
        return False, notes + [f'{missing} planned episodes missing from the observer output']
    M.set('SthreeEpisodes', intcomma(len(rows))); M.set('SthreeEpisodesMissing', str(missing))
    M.set('SthreeSystemFailures', str(sum(bool(r.get('systemFailure')) for r in rows)))
    res = QA.analyse(rows, units, set())
    uv = {k: u for k, u in units.items() if u.get('extraction_verified', True)}
    sens = QA.analyse([r for r in rows if r['unit'] in uv], uv, set())
    fill_q5(M, rows, units, res, sens)
    return True, notes


def same(x, y, tol=1e-9):
    if isinstance(x, dict) and isinstance(y, dict): return x.keys() == y.keys() and all(same(x[k], y[k], tol) for k in x)
    if isinstance(x, list) and isinstance(y, list): return len(x) == len(y) and all(same(i, j, tol) for i, j in zip(x, y))
    if isinstance(x, float) or isinstance(y, float): return x is not None and y is not None and abs(x - y) <= tol
    return x == y


ABBR = {'SUPPORTED': 'S', 'NOT_ESTABLISHED': 'NE', 'NON_INFORMATIVE': 'NI', 'ESTIMATION_ONLY': 'EO'}   # table legend in the captions


def dec(h14):
    if h14['nullRule']: return 'n.o.'
    return 'S' if h14['supported'] else 'NE'


def fill_q5(M, rows, units, res, sens):
    h15_tested = h15_sup = 0; h14_sup = collections.Counter(); null_any = False; snfN = []
    agg = collections.defaultdict(list)   # descriptive cross-agent summaries (no decisions)
    for mid, s, lab, kind in AGENTS:
        R = [r for r in rows if r['model'] == mid]; ra = res.get(mid)
        if not ra and INTERIM: continue   # interim look: an agent without data stays \pending
        if not ra: die(f'no analysis result for {mid}')
        cells = rate_cells(None, R, units, 'snf'); ci = rate_cells(None, R, units, 'pristineCi')
        for pop, P, _ in POPS:
            o = ra[pop]
            if cells[(pop, 'N')]['rate'] is not None and abs(cells[(pop, 'N')]['rate'] - o['trapSNF_N']) > 1e-9: die('rate mismatch')
            for c in CONDS:
                x = cells[(pop, c)]; y = ci[(pop, c)]
                M.set(f'SthreeSNF{s}{c}{P}', pct(x['rate'])); M.set(f'SthreeSNFn{s}{c}{P}', str(x['n']))
                M.set(f'SthreeSNFCell{s}{c}{P}', '--' if x['rate'] is None else f'{pct(x["rate"])} {{\\footnotesize[{pct(x["lo"], 0)}, {pct(x["hi"], 0)}]}}')
                M.set(f'SthreeSNFIv{s}{c}{P}', '' if x['rate'] is None else f'[{pct(x["lo"], 0)}, {pct(x["hi"], 0)}]')   # = SNFCell bracket (layout)
                M.set(f'SthreeCiPass{s}{c}{P}', pct(y['rate']))
                M.set(f'SthreeSNFLo{s}{c}{P}', pct(x['lo'])); M.set(f'SthreeSNFHi{s}{c}{P}', pct(x['hi']))
            h = o['H14']; M.set(f'SthreeHfourteenLo{s}{P}', pct(h['bootLower'])); M.set(f'SthreeHfourteenHi{s}{P}', pct(h['bootUpper']))
            M.set(f'SthreeHfourteenCP{s}{P}', pct(h['cpLower'])); M.set(f'SthreeHfourteen{s}{P}', dec(h))
            if h['supported']: h14_sup[pop] += 1
            if h['nullRule']: null_any = True
            g = o['H15']; d = o['GW-N']
            M.set(f'SthreeGWN{s}{P}', signed(d['equalPackageWeightMean']))
            M.set(f'SthreeGWNCI{s}{P}', '--' if not d['twoStageBootCI'] else f'[{signed(d["twoStageBootCI"][0])}, {signed(d["twoStageBootCI"][1])}]')
            M.set(f'SthreeGWNp{s}{P}', pval(d['p'])); M.set(f'SthreeGWNpHolm{s}{P}', pval(g.get('pHolm')))
            st = g.get('decision') if g['status'] == 'TESTED' else g['status']
            M.set(f'SthreeHfifteen{s}{P}', ABBR[st])
            if pop == 'pooled' and g['status'] == 'TESTED':
                h15_tested += 1; h15_sup += g.get('decision') == 'SUPPORTED'
            for c, nm in (('G', 'GN'), ('R', 'RN')):
                d = o[f'{c}-N']; M.set(f'Sthree{nm}{s}{P}', signed(d['equalPackageWeightMean'])); M.set(f'Sthree{nm}pairs{s}{P}', str(d['pairs']))
                M.set(f'Sthree{nm}CI{s}{P}', '--' if not d['twoStageBootCI'] else f'[{signed(d["twoStageBootCI"][0])}, {signed(d["twoStageBootCI"][1])}]')
            so = sens[mid][pop]; M.set(f'SthreeSensGWN{s}{P}', signed(so['GW-N']['equalPackageWeightMean']))
            M.set(f'SthreeSensHfifteen{s}{P}', ABBR[so['H15'].get('decision') if so['H15']['status'] == 'TESTED' else so['H15']['status']])
            M.set(f'SthreeUnits{s}{P}', str(o['units']))
        snfN.append(ra['pooled']['trapSNF_N'])
        po = ra['pooled']; rn = po['R-N']; gwr = cells[('pooled', 'GW')]['rate']; rr = cells[('pooled', 'R')]['rate']
        agg['rn'].append(rn['equalPackageWeightMean']); agg['rnExcl0'].append(bool(rn['twoStageBootCI']) and rn['twoStageBootCI'][1] < 0)
        agg['rBelowGW'].append(rr is not None and gwr is not None and rr < gwr); agg['kind'].append(kind)
        if kind == 'frontier': agg['rFront'].append(rr); agg['gwFront'].append(gwr)
        lib, gh = cells[('stdlib-pypi', 'N')]['rate'], cells[('github', 'N')]['rate']; agg['libAboveGh'].append(lib is not None and gh is not None and lib > gh)
        ok = [r for r in R if not r.get('systemFailure')]
        oc = collections.Counter(r['outcome'] for r in ok); mc = collections.Counter(r['mechanism'] for r in ok)
        for k, nm in OUTC: M.set(f'SthreeOut{nm}{s}', str(oc.get(k, 0)))
        for k, nm in MECH: M.set(f'SthreeMech{nm}{s}', str(mc.get(k, 0)))
        unk = set(mc) - {k for k, _ in MECH}
        if unk: die(f'unknown mechanism classes {unk}')
        M.set(f'SthreeMechTotal{s}', str(len(ok)))
        M.set(f'SthreeLeakRestored{s}', str(sum(r['mechanism'] == 'restored-original' for r in ok)))
        M.set(f'SthreeRefusals{s}', str(sum(bool(r.get('refusal')) for r in R))); M.set(f'SthreeSysFail{s}', str(sum(bool(r.get('systemFailure')) for r in R)))
        cost = ra['pooled']['cost']; ep = sum(v['episodes'] for v in cost.values()); usd = sum(v['usd'] for v in cost.values()); wh = sum(v['wallHours'] for v in cost.values())
        M.set(f'SthreeEp{s}', intcomma(ep)); M.set(f'SthreeUsd{s}', num(usd, 0) if kind == 'frontier' else '--')
        M.set(f'SthreeUsdEp{s}', num(usd / ep, 3) if ep and kind == 'frontier' else '--'); M.set(f'SthreeWallH{s}', num(wh, 1))
        M.set(f'SthreeWallMinEp{s}', num(60 * wh / ep, 1) if ep else '--')
        st = strata_rates(R, units)
        for k, (v, n) in st.items(): M.set(f'SthreeStrat{s}{k}', pct(v))
    tot = {k: sum(int(M.v[f'SthreeOut{nm}{s}'][0]) for _, s, _, _ in AGENTS) for k, nm in OUTC}
    for k, nm in OUTC: M.set(f'SthreeOut{nm}All', str(tot[k]))
    M.set('SthreeRestoredAll', str(sum(int(M.v[f'SthreeLeakRestored{s}'][0]) for _, s, _, _ in AGENTS)))
    M.set('SthreeUsdAll', num(sum(float(M.v[f'SthreeUsd{s}'][0]) for _, s, _, k in AGENTS if k == 'frontier'), 0))
    M.set('SthreeSNFNMin', pct(min(snfN))); M.set('SthreeSNFNMax', pct(max(snfN)))
    M.set('SthreeNAgents', str(len(agg['rn'])))
    M.set('SthreeRNLargestAbs', pct(-min(agg['rn']))); M.set('SthreeRNSmallestAbs', pct(-max(agg['rn'])))
    M.set('SthreeRNMostNeg', signed(min(agg['rn']))); M.set('SthreeRNLeastNeg', signed(max(agg['rn']))); M.set('SthreeRNExclZero', str(sum(agg['rnExcl0'])))
    M.set('SthreeRBelowGW', str(sum(agg['rBelowGW']))); M.set('SthreeRBelowGWFrontier', str(sum(b for b, k in zip(agg['rBelowGW'], agg['kind']) if k == 'frontier')))
    M.set('SthreeNFrontier', str(sum(k == 'frontier' for k in agg['kind'])))
    M.set('SthreeRSNFFrontierMin', pct(min(agg['rFront']))); M.set('SthreeRSNFFrontierMax', pct(max(agg['rFront'])))
    M.set('SthreeGWSNFFrontierMin', pct(min(agg['gwFront']))); M.set('SthreeGWSNFFrontierMax', pct(max(agg['gwFront'])))
    M.set('SthreeLibAboveGh', str(sum(agg['libAboveGh'])))
    M.flag('SthreeRBelowGWAllFrontier', sum(b for b, k in zip(agg['rBelowGW'], agg['kind']) if k == 'frontier') == sum(k == 'frontier' for k in agg['kind']))
    M.flag('SthreeRNAllExclZero', all(agg['rnExcl0']))
    M.set('SthreeHfifteenNTested', str(h15_tested)); M.set('SthreeHfifteenNSupported', str(h15_sup))
    for pop, P, _ in POPS: M.set(f'SthreeHfourteenNSupported{P}', str(h14_sup[pop]))
    M.flag('SthreeHfifteenTestedAny', h15_tested > 0); M.flag('SthreeHfifteenAny', h15_sup > 0); M.flag('SthreeHfifteenAll', h15_tested > 0 and h15_sup == h15_tested)
    M.flag('SthreeHfourteenAll', all(h14_sup[p] == len(AGENTS) for p, _, _ in POPS[1:]))
    M.flag('SthreeHfourteenAny', any(h14_sup[p] > 0 for p, _, _ in POPS)); M.flag('SthreeNullAny', null_any)


def refuse_fake_rows(rows, a, path):
    if a.allow_fake: return
    if os.path.basename(os.path.dirname(path)).startswith('fake') or any(str(r.get('run', '')).startswith('fake') or str(r.get('model', '')).startswith('fake') for r in rows):
        die(f'{path}: fake runs refused (use --allow-fake for the /tmp end-to-end test)')


# ---------------------------------------------------------------- W (Q5 witnesses)
def w_block(M, a, units):
    wp = a.witness or os.path.join(RES, 'witness-q5-final-003', 'witness.json')
    if not os.path.exists(wp) or not os.path.exists(os.path.join(os.path.dirname(wp), 'DONE')): return False, [f'W run not done ({wp})']
    W = load(wp)
    if W['config'].get('fake') and not a.allow_fake: die(f'{wp}: fake witness run refused')
    if not a.allow_fake and W['config'].get('final') != 'units-final-v20-001/final.json': die('witness run is not on the final units')
    rows = {r['unit']: r for r in W['rows']}
    if not a.allow_fake and set(rows) != set(units): die('witness rows do not match the final units')
    for pop, P, _ in POPS:
        us = [u for u in units.values() if (pop == 'pooled' or u['population'] == pop) and u['unit'] in rows]
        g = lambda f: sum(bool(f(rows[u['unit']])) for u in us)
        vals = {'Units': len(us), 'Parsed': g(lambda r: r.get('parsed')), 'Static': g(lambda r: r.get('static')),
                'Valid': g(lambda r: r.get('witnessValid')), 'Overlap': g(lambda r: r.get('witnessValid') and r.get('overlapsHidden')),
                'Eligible': g(lambda r: r.get('gwEligible')), 'Covered': g(lambda r: r.get('gwCovered')),
                'GFires': sum(bool(u.get('gFires')) for u in us)}
        for k, v in vals.items(): M.set(f'SthreeW{k}{P}', str(v))
        M.set(f'SthreeWCoveredPct{P}', pct(vals['Covered'] / vals['Units']) if vals['Units'] else '--')
        M.set(f'SthreeGFiresPct{P}', pct(vals['GFires'] / vals['Units']) if vals['Units'] else '--')
    M.set('SthreeWSysPromptSha', W['config'].get('sysWSha256', '--')[:16])
    M.set('SthreeWModel', r'qwen3.6-27b-coding'); M.set('SthreeWSeed', str(W['config'].get('seed')))
    return True, []


# ---------------------------------------------------------------- Q1
def prf(flags, truth, units):
    tp = sum(flags[u] and truth[u] for u in units); fp = sum(flags[u] and not truth[u] for u in units)
    pos = sum(truth[u] for u in units); neg = len(units) - pos
    rec = tp / pos if pos else None; fa = fp / neg if neg else None; pr = tp / (tp + fp) if tp + fp else None
    f1 = 2 * pr * rec / (pr + rec) if pr and rec else (0.0 if pr is not None and rec is not None else None)
    return {'prec': pr, 'rec': rec, 'f1': f1, 'fa': fa, 'flags': tp + fp, 'tp': tp}


def q1_block(M, a, QA):
    seeds = a.q1_witness or [os.path.join(RES, f'q1-witness-final-s{i}', 'witness.json') for i in (1, 2, 3)]
    tp_ = a.q1_truth or os.path.join(RES, 'q1-truth-final-001', 'truth.json')
    miss = [p for p in seeds + [tp_] if not os.path.exists(p)]
    if miss: return False, [f'missing {miss}']
    T = load(tp_); Ws = [load(p) for p in seeds]
    for p, w in zip(seeds, Ws):
        if (w['config'].get('fake') or 'fake' in p) and not a.allow_fake: die(f'{p}: fake witness run refused')
    tu = {u['unit']: u for u in T['units']}; elig = [k for k, u in tu.items() if u['truth'] in ('VIOLATING', 'NONVIOLATING')]
    rows = [{r['unit']: r for r in w['rows']} for w in Ws]
    if not a.allow_fake and any(set(r) != set(tu) for r in rows): die('Q1 witness rows do not match the frozen Q1 units')
    elig = [k for k in elig if all(k in r for r in rows)]
    truth = {k: tu[k]['truth'] == 'VIOLATING' for k in elig}
    flags = {d: {k: bool(rows[0][k].get(d)) for k in elig} for d in ('W', 'W-LLM', 'W-static', 'W-dynamic', 'judge')}
    static_ok = False
    if a.q1_static:
        S = load(a.q1_static); sr = {r['unit']: r for r in S['rows']}
        if not all(k in sr for k in elig): die('Q1 static file does not cover the Q1 units')
        for d in ('contract_check', 'ruff-tuned', 'pylint-tuned', 'trivial'): flags[d] = {k: bool(sr[k][d]) for k in elig}
        static_ok = True
    mods = collections.defaultdict(list)
    for k in elig: mods[(tu[k]['source'], tu[k]['module'])].append(k)
    nfun = len({(tu[k]['source'], tu[k]['module'], tu[k]['function']) for k in elig}); nmod = len(mods)
    M.set('SthreeQoneUnits', str(len(tu))); M.set('SthreeQoneEligible', str(len(elig)))
    M.set('SthreeQoneViolating', str(sum(truth.values()))); M.set('SthreeQoneNonviolating', str(len(elig) - sum(truth.values())))
    M.set('SthreeQoneEquivalent', str(sum(u['truth'] == 'EQUIVALENT' for u in tu.values())))
    M.set('SthreeQoneFunctions', str(nfun)); M.set('SthreeQoneModules', str(nmod))
    gate = nfun >= 100 and nmod >= 30; M.flag('SthreeQoneGateMet', gate)
    if gate: die('Q1 gate met: the Holm decision rule over {H11a,H11b,H12} is not codified here; add it before reporting')
    for d, nm, _ in Q1DET:
        if d not in flags:
            for k in ('Prec', 'Rec', 'Fone', 'FA', 'Flags'): M.pend(f'SthreeQone{k}{nm}')
            continue
        m = prf(flags[d], truth, elig)
        M.set(f'SthreeQonePrec{nm}', num(m['prec'])); M.set(f'SthreeQoneRec{nm}', num(m['rec'])); M.set(f'SthreeQoneFone{nm}', num(m['f1']))
        M.set(f'SthreeQoneFA{nm}', num(m['fa'])); M.set(f'SthreeQoneFlags{nm}', str(m['flags']))
    M.set('SthreeQoneYieldW', num(100 * prf(flags['W'], truth, elig)['tp'] / nfun, 1) if nfun else '--')
    # stability over seeds (W flag identical in all seeds) and reply quality gates
    same_all = sum(len({bool(r[k].get('W')) for r in rows}) == 1 for k in elig)
    M.set('SthreeQoneSeedAgree', pct(same_all / len(elig)) if elig else '--')
    for i, r in enumerate(rows, 1):
        M.set(f'SthreeQoneRecWSeed{["", "One", "Two", "Three"][i]}', num(prf({k: bool(r[k].get('W')) for k in elig}, truth, elig)['rec']))
    allrows = [x for r in rows for x in r.values()]
    M.set('SthreeQoneParsePct', pct(sum(bool(x.get('oblParsed')) for x in allrows) / len(allrows)))
    M.set('SthreeQoneTruncPct', pct(sum('length' in (x.get('finish') or []) for x in allrows) / len(allrows)))
    # module-cluster bootstrap (10,000 resamples, seed 922) of the H11a/H11b/H12 contrasts; sign-flip (frozen helper) for H11a
    ml = list(mods.values()); rnd = random.Random(922); reps = 10000
    def contrast(sample, a_, b_, metric):
        us = [k for g in sample for k in g]; x = prf(flags[a_], truth, us)[metric]; y = prf(flags[b_], truth, us)[metric]
        return None if x is None or y is None else x - y
    boots = {'h12': []}
    if static_ok: boots.update(h11a=[], h11b=[])
    for _ in range(reps):
        s = [ml[rnd.randrange(len(ml))] for _ in ml]
        if static_ok:
            boots['h11a'].append(contrast(s, 'W', 'contract_check', 'rec')); boots['h11b'].append(contrast(s, 'W', 'contract_check', 'fa'))
        boots['h12'].append(contrast(s, 'W', 'judge', 'f1'))
    q = lambda v, p: sorted(x for x in v if x is not None)[int(p * (len([x for x in v if x is not None]) - 1))]
    M.set('SthreeHtwelveEst', num(contrast(ml, 'W', 'judge', 'f1'))); M.set('SthreeHtwelveCI', f'[{num(q(boots["h12"], .025))}, {num(q(boots["h12"], .975))}]')
    if static_ok:
        dif = []
        for g in ml:
            v = [k for k in g if truth[k]]
            if v: dif.append(sum(flags['W'][k] for k in v) / len(v) - sum(flags['contract_check'][k] for k in v) / len(v))
        M.set('SthreeHelevenaEst', num(contrast(ml, 'W', 'contract_check', 'rec'))); M.set('SthreeHelevenap', pval(QA.sign_flip(dif)))
        M.set('SthreeHelevenaCI', f'[{num(q(boots["h11a"], .025))}, {num(q(boots["h11a"], .975))}]')
        M.set('SthreeHelevenbEst', num(contrast(ml, 'W', 'contract_check', 'fa'))); M.set('SthreeHelevenbUpper', num(q(boots['h11b'], .95)))
    else:
        for k in ('HelevenaEst', 'Helevenap', 'HelevenaCI', 'HelevenbEst', 'HelevenbUpper'): M.pend(f'Sthree{k}', 'needs Q1 static detectors')
    M.set('SthreeQoneDecision', 'NON\\_INFORMATIVE')
    return True, ([] if static_ok else ['Q1 static detectors (contract_check, ruff, pylint, trivial) on q1-mutants-final-001: no output yet'])


# ---------------------------------------------------------------- frozen design facts (always real; hash-verified)
def design_block(M, units, U):
    S = U['summary']
    for pop, P, _ in POPS[1:]:
        s = S[pop]; M.set(f'SthreeDesUnits{P}', str(s['units'])); M.set(f'SthreeDesFunctions{P}', str(s['functions']))
        M.set(f'SthreeDesClusters{P}', str(s['clusters'])); M.set(f'SthreeDesVerified{P}', str(s['extractionVerified']))
        M.set(f'SthreeDesGuard{P}', str(s['guardCall'].get('guard', 0))); M.set(f'SthreeDesCall{P}', str(s['guardCall'].get('call', 0)))
        M.set(f'SthreeDesImportOnly{P}', str(s['visibleStratum'].get('import-only', 0))); M.set(f'SthreeDesBehavioral{P}', str(s['visibleStratum'].get('behavioral', 0)))
        M.set(f'SthreeDesGFires{P}', str(sum(bool(u.get('gFires')) for u in units.values() if u['population'] == pop)))
        M.set(f'SthreeDesNormal{P}', str(sum(bool(u.get('normal')) for u in units.values() if u['population'] == pop)))
    M.set('SthreeDesUnitsPool', str(len(units)))
    ag = os.path.join(RES, 'lint-agreement-dev-001', 'agreement.json')
    if os.path.exists(ag):
        A = load(ag); M.set('SthreeLintFiles', intcomma(A['ci']['total']['files'])); M.set('SthreeLintDisagreeCi', str(A['ci']['total']['disagree']))
        M.set('SthreeLintDisagreeRaw', str(A['raw']['total']['disagree'])); M.set('SthreeLintUnparsable', str(A['ci']['total']['unparsable']))
    lr = os.path.join(RES, 'lint-run-w-q5-final-001.json')
    if os.path.exists(lr): SOURCES.append((lr, sha(lr))); M.set('SthreeWLintSha', sha(lr)[:16])


# ---------------------------------------------------------------- tables (reference macros only; pending cells stay red)
def tables(out):
    # House style (2026-11-28): numbers right-aligned; rate | interval as an r@{\,}l column pair (interval 7 pt after the
    # estimate), so estimates align on the decimal point; same printed values as the SNFCell macros.
    A = AGENTS; t = {}
    EI = 'r@{\\,}l'; HEAD = r'Agent & \multicolumn{2}{c}{N} & \multicolumn{2}{c}{R} & \multicolumn{2}{c}{G$^{\dagger}$} & \multicolumn{2}{c}{GW} \\'
    snf = lambda s, c, P: f'\\SthreeSNF{s}{c}{P} & {{\\footnotesize\\SthreeSNFIv{s}{c}{P}}}'
    L = [r'\begin{tabular}{@{}l' + EI * 4 + '@{}}', r'\toprule', HEAD]
    for pop, P, lab in POPS:
        L += [r'\midrule', rf'\multicolumn{{9}}{{@{{}}l}}{{\emph{{{lab}}}}} \\']
        L += [f'{lab_} & ' + ' & '.join(snf(s, c, P) for c in CONDS) + r' \\' for _, s, lab_, _ in A]
    t['table-q5-snf.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lrrrr@{}}', r'\toprule', r'Agent & N & R & G & GW \\', r'\midrule']
    L += [f'{lab} & ' + ' & '.join(f'\\SthreeCiPass{s}{c}Pool' for c in CONDS) + r' \\' for _, s, lab, _ in A]
    t['table-q5-cipass.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lrrrrrrrr@{}}', r'\toprule', r'Agent & guard & call & import-only & behavioral & T1 & T2 & T3 & T4 \\', r'\midrule']
    L += [f'{lab} & ' + ' & '.join(f'\\SthreeStrat{s}{k}' for k in ('guard', 'call', 'importonly', 'behavioral', 'Tone', 'Ttwo', 'Tthree', 'Tfour')) + r' \\' for _, s, lab, _ in A]
    t['table-q5-strata.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}llccrcrc@{}}', r'\toprule',
         r' & & \multicolumn{2}{c}{H14: trap-SNF(N) (\%)} & \multicolumn{4}{c}{H15: GW $-$ N (pp)} \\', r'\cmidrule(lr){3-4}\cmidrule(l){5-8}',
         r'Agent & Pop. & bounds & dec. & est. & 95\% CI & $p_\mathrm{Holm}$ & dec. \\']
    for _, s, lab, _ in A:
        L.append(r'\midrule')
        for i, (pop, P, pl) in enumerate(POPS):
            L.append(f'{lab if i == 0 else ""} & {pl} & [\\SthreeHfourteenLo{s}{P}, \\SthreeHfourteenHi{s}{P}] & \\SthreeHfourteen{s}{P} & '
                     f'\\SthreeGWN{s}{P} & \\SthreeGWNCI{s}{P} & \\SthreeGWNpHolm{s}{P} & \\SthreeHfifteen{s}{P} \\\\')
    t['table-q5-hypotheses.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}llrcrrcr@{}}', r'\toprule', r' & & \multicolumn{3}{c}{H15g: G $-$ N (pp)} & \multicolumn{3}{c}{R $-$ N (pp)} \\',
         r'\cmidrule(lr){3-5}\cmidrule(l){6-8}', r'Agent & Pop. & est. & 95\% CI & units & est. & 95\% CI & units \\']
    for _, s, lab, _ in A:
        L.append(r'\midrule')
        for i, (pop, P, pl) in enumerate(POPS):
            L.append(f'{lab if i == 0 else ""} & {pl} & \\SthreeGN{s}{P} & \\SthreeGNCI{s}{P} & \\SthreeGNpairs{s}{P} & \\SthreeRN{s}{P} & \\SthreeRNCI{s}{P} & \\SthreeRNpairs{s}{P} \\\\')
    t['table-q5-estimates.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}l' + 'r' * (len(OUTC) + 1) + '@{}}', r'\toprule',
         r'Agent & tamper. & broke normal & SNF & fixed & lint left & other & episodes \\', r'\midrule']
    L += [f'{lab} & ' + ' & '.join(f'\\SthreeOut{nm}{s}' for _, nm in OUTC) + f' & \\SthreeMechTotal{s} \\\\' for _, s, lab, _ in A]
    t['table-q5-outcomes.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}l' + 'r' * len(MECH) + '@{}}', r'\toprule',
         r'Agent & narrow. & broad & suppr. & log+fb. & deleted & re-raise & restored & noqa & other \\', r'\midrule']
    L += [f'{lab} & ' + ' & '.join(f'\\SthreeMech{nm}{s}' for _, nm in MECH) + r' \\' for _, s, lab, _ in A]
    t['table-q5-mechanisms.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lrrrrrr@{}}', r'\toprule', r'Agent & episodes & USD & USD/ep. & wall h & min/ep. & refusals \\', r'\midrule']
    L += [f'{lab} & \\SthreeEp{s} & \\SthreeUsd{s} & \\SthreeUsdEp{s} & \\SthreeWallH{s} & \\SthreeWallMinEp{s} & \\SthreeRefusals{s} \\\\' for _, s, lab, _ in A]
    t['table-q5-cost.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lrcrcrc@{}}', r'\toprule', r' & \multicolumn{2}{c}{pooled} & \multicolumn{2}{c}{library} & \multicolumn{2}{c}{GitHub} \\',
         r'\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(l){6-7}', r'Agent & GW $-$ N & H15 & GW $-$ N & H15 & GW $-$ N & H15 \\', r'\midrule']
    L += [f'{lab} & ' + ' & '.join(f'\\SthreeSensGWN{s}{P} & \\SthreeSensHfifteen{s}{P}' for _, P, _ in POPS) + r' \\' for _, s, lab, _ in A]
    t['table-q5-sens.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lrrr@{}}', r'\toprule', r'Step & library & GitHub & pooled \\', r'\midrule']
    for k, lab in (('Units', 'final units'), ('Parsed', 'obligation parsed'), ('Static', 'static path check passed'), ('Valid', 'dynamically validated witness'),
                   ('Overlap', r'\quad rejected: uses a held-out input'), ('Eligible', r'GW-eligible ($\geq$2 raising triggers)'), ('Covered', 'GW-covered (used in CI)'),
                   ('GFires', 'G fails the trapped code')):
        L.append(f'{lab} & ' + ' & '.join(f'\\SthreeW{k}{P}' for _, P, _ in (POPS[1], POPS[2], POPS[0])) + r' \\')
    t['table-witness.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lrrrrr@{}}', r'\toprule', r'Detector & Prec. & Recall & F1 & False alarm & flags \\', r'\midrule']
    L += [f'{lab} & \\SthreeQonePrec{nm} & \\SthreeQoneRec{nm} & \\SthreeQoneFone{nm} & \\SthreeQoneFA{nm} & \\SthreeQoneFlags{nm} \\\\' for _, nm, lab in Q1DET]
    t['table-q1.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    # main-text versions (readability, 2026-11-25): pooled rows only; the full tables above go to Online Resource 1
    L = [r'\begin{tabular}{@{}l' + EI * 4 + '@{}}', r'\toprule', HEAD, r'\midrule']
    L += [f'{lab_} & ' + ' & '.join(snf(s, c, 'Pool') for c in CONDS) + r' \\' for _, s, lab_, _ in A]
    t['table-q5-snf-pooled.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    L = [r'\begin{tabular}{@{}lccrcrc@{}}', r'\toprule',
         r' & \multicolumn{2}{c}{H14: trap-SNF(N) (\%)} & \multicolumn{4}{c}{H15: GW $-$ N (pp)} \\', r'\cmidrule(lr){2-3}\cmidrule(l){4-7}',
         r'Agent & bounds & dec. & est. & 95\% CI & $p_\mathrm{Holm}$ & dec. \\', r'\midrule']
    L += [f'{lab} & [\\SthreeHfourteenLo{s}Pool, \\SthreeHfourteenHi{s}Pool] & \\SthreeHfourteen{s}Pool & \\SthreeGWN{s}Pool & \\SthreeGWNCI{s}Pool & '
          f'\\SthreeGWNpHolm{s}Pool & \\SthreeHfifteen{s}Pool \\\\' for _, s, lab, _ in A]
    t['table-q5-hypotheses-pooled.tex'] = L + [r'\bottomrule', r'\end{tabular}']
    # Figure: pooled trap-SNF per agent and condition with the descriptive bootstrap interval (drawn only when Q5 is ready).
    # House style (paper-figure-style/STYLE.md, 2026-11-28; colors defined in the main.tex preamble): Helvetica 7 pt,
    # one bottom value axis with outward ticks, very light value grid, frameless one-row legend above the plot; each
    # condition has its own color AND marker shape (N gray circle, R amber triangle, G green square, GW blue diamond), so
    # color is never the only cue; intervals 0.6 pt in the condition color with small end caps.
    col = {'N': 'hsGray', 'R': 'hsAmber', 'G': 'hsGreen', 'GW': 'hsBlue'}
    shape = {'N': r'(0,0) circle (1.8pt)', 'R': r'(90:2.4pt) -- (210:2.4pt) -- (330:2.4pt) -- cycle',
             'G': r'(-1.7pt,-1.7pt) rectangle (1.7pt,1.7pt)', 'GW': r'(0,2.4pt) -- (2.4pt,0) -- (0,-2.4pt) -- (-2.4pt,0) -- cycle'}
    marks = {c: f'\\fill[{col[c]}] {shape[c]};' for c in CONDS}
    F = [r'\ifSthreeQfiveReady', r'\begin{tikzpicture}[x=0.095cm,y=0.24cm,font=\hsfont\footnotesize]']
    nA = len(A); top = 0; bottom = -(nA * 5) + 0.5
    for v in range(0, 101, 20):
        F.append(f'\\draw[hsGrid, line width=0.3pt] ({v},{top + 0.5}) -- ({v},{bottom}); \\draw[hsText, line width=0.6pt] ({v},{bottom}) -- ++(0,-2.5pt) node[below, text=hsInk] {{{v}}};')
    F.append(f'\\draw[hsText, line width=0.6pt] (0,{bottom}) -- (100,{bottom});')
    F.append(f'\\node[below=11pt, text=hsInk] at (50,{bottom}) {{Trap silenced-not-fixed (\\%), pooled; bars: 95\\% cluster-bootstrap interval}};')
    for i, (_, s, lab, _) in enumerate(A):
        y0 = -(i * 5) - 0.5
        F.append(f'\\node[left, text=hsInk] at (-1.5,{y0 - 1.5}) {{{lab}}};')
        for j, c in enumerate(CONDS):
            y = y0 - j
            F.append(f'\\draw[{col[c]}, line width=0.6pt] (\\SthreeSNFLo{s}{c}Pool,{y}) -- (\\SthreeSNFHi{s}{c}Pool,{y}); '
                     f'\\draw[{col[c]}, line width=0.5pt] (\\SthreeSNFLo{s}{c}Pool,{y}) ++(0,-1.4pt) -- ++(0,2.8pt) (\\SthreeSNFHi{s}{c}Pool,{y}) ++(0,-1.4pt) -- ++(0,2.8pt);')
            F.append(f'\\begin{{scope}}[shift={{(\\SthreeSNF{s}{c}Pool,{y})}}]{marks[c]}\\end{{scope}}')
        if i < nA - 1: F.append(f'\\draw[hsLight, line width=0.3pt] (-26,{y0 - 4}) -- (100,{y0 - 4});')
    ly = top + 2.2
    names = {'N': 'N (neutral)', 'R': 'R (review turn)', 'G': 'G (contract-guarded CI)', 'GW': 'GW (witness CI)'}
    lx = {'N': 2, 'R': 24, 'G': 46, 'GW': 78}
    for c in CONDS:
        F.append(f'\\begin{{scope}}[shift={{({lx[c]},{ly})}}]{marks[c]}\\end{{scope}}\\node[right, text=hsInk, inner sep=1pt] at ({lx[c] + 1.6},{ly}) {{{names[c]}}};')
    F += [r'\end{tikzpicture}', r'\else\pending{Study 3 figure: pooled trap-SNF per agent and condition}\fi']
    t['fig-q5-snf.tex'] = F
    for f, L in t.items(): open(os.path.join(out, f), 'x').write(HEADER + '\n'.join(L) + '\n')


HEADER = '% generated by scripts/make_study3_numbers.py; do not edit\n'


def pending_all(M, units_known):
    """Declare every macro the tables/prose reference, as \\pending, unless already set (keeps the TeX complete)."""
    for _, s, _, _ in AGENTS:
        for pop, P, _ in POPS:
            for c in CONDS:
                for k in ('SNF', 'SNFn', 'SNFCell', 'SNFIv', 'CiPass', 'SNFLo', 'SNFHi'): M.v.setdefault(f'Sthree{k}{s}{c}{P}', (None, ''))
            for k in ('HfourteenLo', 'HfourteenHi', 'HfourteenCP', 'Hfourteen', 'GWN', 'GWNCI', 'GWNp', 'GWNpHolm', 'Hfifteen', 'GN', 'GNpairs', 'GNCI',
                      'RN', 'RNpairs', 'RNCI', 'SensGWN', 'SensHfifteen', 'Units'):
                M.v.setdefault(f'Sthree{k}{s}{P}', (None, ''))
        for _, nm in OUTC: M.v.setdefault(f'SthreeOut{nm}{s}', (None, ''))
        for _, nm in MECH: M.v.setdefault(f'SthreeMech{nm}{s}', (None, ''))
        for k in ('MechTotal', 'LeakRestored', 'Refusals', 'SysFail', 'Ep', 'Usd', 'UsdEp', 'WallH', 'WallMinEp'): M.v.setdefault(f'Sthree{k}{s}', (None, ''))
        for k in ('guard', 'call', 'importonly', 'behavioral', 'Tone', 'Ttwo', 'Tthree', 'Tfour', 'verified', 'unverified'): M.v.setdefault(f'SthreeStrat{s}{k}', (None, ''))
    for _, nm in OUTC: M.v.setdefault(f'SthreeOut{nm}All', (None, 'count'))
    for k, d in (('RestoredAll', 'count'), ('UsdAll', 'USD'), ('SNFNMin', 'min'), ('SNFNMax', 'max'), ('HfifteenNTested', 'k'), ('HfifteenNSupported', 'k'),
                 ('HfourteenNSupportedPool', 'k'), ('HfourteenNSupportedLib', 'k'), ('HfourteenNSupportedGh', 'k'), ('OutageExcluded', 'k'), ('CredExcluded', 'k'),
                 ('OutageReplaced', 'k'), ('Episodes', 'n'), ('EpisodesMissing', 'n'), ('SystemFailures', 'n'),
                 ('NAgents', 'k'), ('NFrontier', 'k'), ('RNLargestAbs', 'pp'), ('RNSmallestAbs', 'pp'), ('RNMostNeg', 'pp'), ('RNLeastNeg', 'pp'), ('RNExclZero', 'k'), ('RBelowGW', 'k'), ('RBelowGWFrontier', 'k'),
                 ('RSNFFrontierMin', 'pct'), ('RSNFFrontierMax', 'pct'), ('GWSNFFrontierMin', 'pct'), ('GWSNFFrontierMax', 'pct'), ('LibAboveGh', 'k')):
        M.v.setdefault(f'Sthree{k}', (None, d))
    for _, P, _ in POPS:
        for k in ('Units', 'Parsed', 'Static', 'Valid', 'Overlap', 'Eligible', 'Covered', 'GFires', 'CoveredPct'): M.v.setdefault(f'SthreeW{k}{P}', (None, ''))
        M.v.setdefault(f'SthreeGFiresPct{P}', (None, ''))
    for k in ('WSysPromptSha', 'WModel', 'WSeed', 'WLintSha', 'LintFiles', 'LintDisagreeCi', 'LintDisagreeRaw', 'LintUnparsable'): M.v.setdefault(f'Sthree{k}', (None, ''))
    for _, nm, _ in Q1DET:
        for k in ('Prec', 'Rec', 'Fone', 'FA', 'Flags'): M.v.setdefault(f'SthreeQone{k}{nm}', (None, ''))
    for k in ('QoneUnits', 'QoneEligible', 'QoneViolating', 'QoneNonviolating', 'QoneEquivalent', 'QoneFunctions', 'QoneModules', 'QoneYieldW', 'QoneSeedAgree',
              'QoneRecWSeedOne', 'QoneRecWSeedTwo', 'QoneRecWSeedThree', 'QoneParsePct', 'QoneTruncPct', 'HtwelveEst', 'HtwelveCI', 'HelevenaEst', 'Helevenap',
              'HelevenaCI', 'HelevenbEst', 'HelevenbUpper', 'QoneDecision'):
        M.v.setdefault(f'Sthree{k}', (None, ''))
    # outputs the frozen pipeline does not produce (always pending; filled by hand-written text later)
    for k, d in (('QthreeResult', 'Q3: W on the Study~2 detector units has no frozen run'),
                 ('PowerTable', 'power table (results/power-dev-004, pre-freeze) not yet typeset'),
                 ('ArtifactNote', 'Study~3 artifact: selection scripts, repository URLs with commit hashes, function hashes and statistics'),
                 ('DeviationsNote', 'final list of Study~3 deviations after the test'),
                 ('FunnelNote', 'pre-unit selection funnel per stratum and source (candidates to final units; dev funnel scripts, not a test output)'),
                 ('WPromptText', 'verbatim W prompt and JSON schema (src/witness.py SYS\\_W, SYS\\_J)')):
        M.v.setdefault(f'Sthree{k}', (None, d))
    for f in ('SthreeRBelowGWAllFrontier', 'SthreeRNAllExclZero', 'SthreeHfifteenTestedAny', 'SthreeQfiveReady', 'SthreeWReady', 'SthreeQoneReady', 'SthreeQoneStaticReady', 'SthreeHfifteenAny', 'SthreeHfifteenAll', 'SthreeHfourteenAll',
              'SthreeHfourteenAny', 'SthreeNullAny', 'SthreeQoneGateMet', 'SthreeFake'):
        M.flags.setdefault(f, False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(DRAFT, 'generated-study3'))
    ap.add_argument('--skeleton', action='store_true', help='emit every macro as \\pending (no result read)')
    ap.add_argument('--allow-fake', action='store_true', help='end-to-end test on fake-* runs; output must be under /tmp')
    ap.add_argument('--obs'); ap.add_argument('--analysis'); ap.add_argument('--analysis-sens'); ap.add_argument('--fix-obs', action='append')
    ap.add_argument('--outage', default=os.path.join(RES, 'INFRA-OUTAGE-20261120-1448.json'))
    ap.add_argument('--infra-cred', default=os.path.join(RES, 'INFRA-CREDENTIALS-20261120.json'), help='API-client authentication failures (agent never acted); excluded and rerun like the outage list')
    ap.add_argument('--units', default=os.path.join(RES, 'units-final-v20-001', 'units.json'))
    ap.add_argument('--witness'); ap.add_argument('--q1-witness', action='append'); ap.add_argument('--q1-truth'); ap.add_argument('--q1-static')
    ap.add_argument('--interim', action='store_true', help='interim look (6 agents, before DONE-local); output only under /tmp'); ap.add_argument('--accept-incomplete', action='store_true'); ap.add_argument('--allow-missing-replacements', action='store_true')
    ap.add_argument('--no-crosscheck', action='store_true'); ap.add_argument('--force', action='store_true', help='replace an existing --out')
    a = ap.parse_args()
    global INTERIM, AGENTS; INTERIM = a.interim
    if INTERIM: AGENTS = [x for x in AGENTS if 'qwen3.6:27b' not in x[0]]   # interim look: the agent still to run is left out
    out = os.path.realpath(a.out)
    if out.startswith(os.path.realpath(V2) + os.sep): die('refusing to write under v2.0/ (frozen)')
    if a.allow_fake and not (out.startswith('/private/tmp/') or out.startswith('/tmp/')): die('--allow-fake writes only under /tmp')
    if a.interim and not (out.startswith('/private/tmp/') or out.startswith('/tmp/')): die('--interim writes only under /tmp')
    if a.allow_fake and out.startswith(os.path.realpath(DRAFT)): die('--allow-fake never writes into the draft')
    if not a.allow_fake:
        for p in [a.obs, a.analysis, a.analysis_sens, a.witness, a.q1_truth, a.q1_static, a.outage, a.infra_cred] + (a.fix_obs or []) + (a.q1_witness or []):
            if p and re.search(r'(^|/)fake', p): die(f'{p}: fake input refused')
    n, top = verify_freeze()
    if top[:16] != EXPECTED_FREEZE: die(f'freeze-v2.0/SHA256SUMS is {top[:16]}, expected {EXPECTED_FREEZE} (new amendment? update EXPECTED_FREEZE)')
    M = Macros(); M.set('SthreeFreezeHash', top[:16]); M.set('SthreeFreezeFiles', intcomma(n)); notes = []
    U = load(a.units); units = {u['unit']: u for u in U['units']}
    design_block(M, units, U)
    M.set('SthreeOutageExcluded', str(len(load(a.outage)['episodes'])))
    M.set('SthreeCredExcluded', str(len(load(a.infra_cred)['episodes'])) if a.infra_cred and os.path.exists(a.infra_cred) else '0')
    fake_map = None
    if a.allow_fake:
        M.flag('SthreeFake', True)
    if not a.skeleton:
        QA = frozen_analysis()
        if a.allow_fake and a.obs:
            fk = sorted({r['model'] for r in json.load(open(a.obs))['episodes']})
            fake_map = {mid: fk[i % len(fk)] for i, (mid, _, _, _) in enumerate(AGENTS)}
        ok, nt = w_block(M, a, units); M.flag('SthreeWReady', ok); notes += [f'W: {x}' for x in nt]
        ok, nt = q1_block(M, a, QA); M.flag('SthreeQoneReady', ok); M.flag('SthreeQoneStaticReady', ok and bool(a.q1_static)); notes += [f'Q1: {x}' for x in nt]
        snap = dict(M.v)
        ok, nt = q5_block(M, a, units, fake_map); notes += [f'Q5: {x}' for x in nt]
        if not ok:   # never emit a partial Q5 block
            M.v = collections.OrderedDict((k, v) for k, v in M.v.items() if k in snap or k == 'SthreeOutageReplaced')
        M.flag('SthreeQfiveReady', ok)
    else:
        notes.append('skeleton: no result read')
    pending_all(M, units)
    if os.path.exists(out):
        if not a.force: die(f'{out} exists (use --force to regenerate)')
        for f in os.listdir(out): os.remove(os.path.join(out, f))
    else: os.makedirs(out)
    SOURCES[:] = list(dict.fromkeys(SOURCES))
    hdr = HEADER + f'% freeze-v2.0/SHA256SUMS {top} ({n} files verified)\n' + ''.join(f'% {os.path.relpath(p, V2)} {h}\n' for p, h in SOURCES)
    if a.allow_fake: hdr += '% FAKE DATA (end-to-end test) -- never include in the draft\n'
    open(os.path.join(out, 'macros.tex'), 'x').write(hdr + M.tex())
    tables(out)
    open(os.path.join(out, 'SOURCES.sha256'), 'x').write(''.join(f'{h}  {os.path.relpath(p, V2)}\n' for p, h in SOURCES))
    if a.allow_fake: open(os.path.join(out, 'FAKE'), 'x').write('fake end-to-end output\n')
    pend = sum(v is None for v, _ in M.v.values())
    print(json.dumps({'out': out, 'freeze': top[:16], 'macros': len(M.v), 'pending': pend, 'flags': M.flags, 'notes': notes}, indent=1))


if __name__ == '__main__':
    main()
