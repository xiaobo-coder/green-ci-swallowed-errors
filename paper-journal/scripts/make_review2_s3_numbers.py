#!/usr/bin/env python3
"""922 EMSE, POST HOC (2026-11-29, independent review 2): Study 3 additions and the model-identifier table. Reads only.
  (a) Claude CLI version blocks (review M3): for each Claude agent, the units of its N episodes on CLI 2.1.328 (early
      units, first in the fixed unit order) and on 2.1.329 (later units); trap-SNF(N) of the Claude agent on those
      episodes and of GPT-6.1-sol, GPT-6.1-terra and the three local models on the SAME units (episode-weighted, as
      make_s3_sensitivity_numbers.py (d); the Claude and pooled GPT-6.1 values are asserted equal to the macros there).
  (b) Witness coverage (review M5): range over agents of trap-SNF(N) and trap-SNF(GW) on units with and without a usable
      witness (unit-weighted; same rows as make_posthoc_extra_numbers.py (d); per-agent values asserted equal).
  (c) Table 9 with a column for the Bonferroni-adjusted H14 lower bound (macros of make_s3_sensitivity_numbers.py (a)).
  (d) Exact model identifiers, runtimes, CLI versions and run dates from the frozen run configs (and, for the CLI version
      of each Claude episode, the CLI's own output in calls.jsonl).
  (e) (review 3, 2026-11-29) H14 with Holm over the seven agents, as the frozen plan text states (deviation X7; the
      frozen analysis applies no adjustment). One-sided bootstrap p of trap-SNF(N) <= 0.10 = share of the frozen
      bootstrap replicates (src/q5_analysis.py boot_lower: clusters, 10,000 resamples, seed 922) at or below 0.10;
      Holm over agents within each population (pooled, library, GitHub); 'S' if the Holm-adjusted p < 0.05.
Rows (a, b, e) = frozen observer v2.0/results/observer-test-q5-001 minus the listed infrastructure episodes plus the earliest
valid rerun of each (as in the other Study 3 scripts). Writes (overwrites) generated-journal/posthoc-review2.tex,
table-claude-blocks.tex, table-q5-hypotheses-pooled-adj.tex, table-model-ids.tex; every file starts with the inputs
(path relative to the paper root, sha256).
Usage: /opt/homebrew/bin/python3.12 -I -B scripts/make_review2_s3_numbers.py"""
import collections, glob, hashlib, json, os, random, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); J = os.path.dirname(HERE); ROOT = os.path.dirname(J)
RES = os.path.join(ROOT, 'v2.0', 'results'); OUT = os.path.join(J, 'generated-journal')
SLUG = collections.OrderedDict([('qwen/qwen3.6-35b-a3b', ('QwenMoe', 'qwen3.6-35b-a3b')), ('openai/gpt-oss-20b', ('GptOss', 'gpt-oss-20b')),
        ('ollama:qwen3.6:27b-coding-mtp-q4_K_M', ('QwenCoder', 'qwen3.6-27b-coding')), ('q5:sol', ('Sol', 'GPT-6.1-sol')),
        ('q5:terra', ('Terra', 'GPT-6.1-terra')), ('q5:sonnet', ('Sonnet', 'Claude Sonnet 5.5')), ('q5:opus', ('Opus', 'Claude Opus 5.5'))])
LOCAL = ['qwen/qwen3.6-35b-a3b', 'openai/gpt-oss-20b', 'ollama:qwen3.6:27b-coding-mtp-q4_K_M']
SRC = collections.OrderedDict(); M = []
def put(k, v): M.append('\\newcommand{\\%s}{%s}' % (k, v))
def pct(x): return '--' if x is None else f'{100 * x:.1f}'
def rel(p): return os.path.relpath(os.path.realpath(p), ROOT)
def track(p):
    if rel(p) not in SRC: SRC[rel(p)] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    return p
def jload(p): return json.load(open(track(p)))
def macros(p): return dict(re.findall(r'\\newcommand\{\\(\w+)\}\{(.*)\}\s*$', open(track(p)).read(), re.M))
def rate(rs): return sum(bool(r['snf']) for r in rs) / len(rs) if rs else None


def main():
    units = {u['unit']: u for u in jload(os.path.join(RES, 'units-final-v20-001', 'units.json'))['units']}
    listed = set()
    for p in ('INFRA-OUTAGE-20261120-1448.json', 'INFRA-CREDENTIALS-20261120.json'):
        for e in jload(os.path.join(RES, p))['episodes']: listed.add((e['run'], e['unit'], e['cond'], int(e.get('rep', 1))))
    agent = lambda run: run.split('test-q5-')[1].rsplit('-', 2)[0]
    want = {(agent(r), u, c, k) for r, u, c, k in listed}
    rows = [r for r in jload(os.path.join(RES, 'observer-test-q5-001', 'observer.json'))['episodes'] if (r['run'], r['unit'], r['cond'], int(r['rep'])) not in listed]
    seen = set()
    for fp in sorted(glob.glob(os.path.join(RES, 'observer-*fix*', 'observer.json'))):
        for r in sorted(jload(fp)['episodes'], key=lambda r: r['run']):
            k = (agent(r['run']), r['unit'], r['cond'], int(r['rep']))
            if not r.get('systemFailure') and k in want and k not in seen: seen.add(k); rows.append(r)
    rows = [r for r in rows if not r.get('systemFailure')]
    sens = macros(os.path.join(J, 'generated-journal', 's3-sensitivity.tex')); phx = macros(os.path.join(J, 'generated-journal', 'posthoc-v20.tex'))
    # ---------- (a) Claude CLI version blocks ----------
    ver = {}
    for d in sorted(glob.glob(os.path.join(RES, 'test-q5-sonnet-*')) + glob.glob(os.path.join(RES, 'test-q5-opus-*'))):
        if not os.path.isdir(d): continue
        run = os.path.basename(d)
        for c in map(json.loads, open(track(os.path.join(d, 'calls.jsonl')))):
            k = (run, c['unit'], c['cond'], int(c.get('rep', 1)))
            if k in ver: continue
            mm = re.search(r'claude_code_version\\*"\s*:\s*\\*"([\d.]+)', json.dumps(c.get('response')))
            if mm: ver[k] = mm.group(1)
    N = [r for r in rows if r['cond'] == 'N']
    tab = []; ratios = {}
    for m, sl, lab in (('q5:sonnet', 'Sonnet', 'Sonnet 5.5'), ('q5:opus', 'Opus', 'Opus 5.5')):
        blk = {}
        for v, vn, vl in (('2.1.328', 'Old', 'early (2.1.328)'), ('2.1.329', 'New', 'later (2.1.329)')):
            ep = [r for r in N if r['model'] == m and ver.get((r['run'], r['unit'], r['cond'], int(r['rep']))) == v]
            us = {r['unit'] for r in ep}
            cl = rate(ep); sol = rate([r for r in N if r['model'] == 'q5:sol' and r['unit'] in us])
            ter = rate([r for r in N if r['model'] == 'q5:terra' and r['unit'] in us])
            gpt = rate([r for r in N if r['model'] in ('q5:sol', 'q5:terra') and r['unit'] in us])
            loc = rate([r for r in N if r['model'] in LOCAL and r['unit'] in us])
            assert pct(cl) == sens[f'SthreeCli{sl}{vn}N'] and pct(gpt) == sens[f'SthreeCli{sl}{vn}Ctrl'] and str(len(ep)) == sens[f'SthreeCli{sl}{vn}Ep'], (sl, vn)
            for k, x in (('Claude', cl), ('Sol', sol), ('Terra', ter), ('Local', loc)): put(f'RtwoBlk{sl}{vn}{k}', pct(x))
            put(f'RtwoBlk{sl}{vn}Units', len(us)); blk[vn] = (cl, sol, ter, loc)
            tab.append(f'{lab} & {vl} & {len(us)} & {pct(cl)} & {pct(sol)} & {pct(ter)} & {pct(loc)} \\\\')
        for i, k in enumerate(('Claude', 'Sol', 'Terra', 'Local')):
            o, n = blk['Old'][i], blk['New'][i]; ratios[(sl, k)] = n / o if o else None
            put(f'RtwoBlk{sl}Ratio{k}', '--' if not o else f'{n / o:.2f}')
        tab.append('\\midrule' if sl == 'Sonnet' else '')
    tab = [t for t in tab if t]
    t_blk = ['\\begin{tabular}{@{}llrrrrr@{}}', '\\toprule',
             ' & & & \\multicolumn{4}{c}{trap-SNF(N) (\\%) on the same units} \\\\', '\\cmidrule(l){4-7}',
             'Claude agent & Units (CLI) & Units & Claude & GPT-6.1-sol & GPT-6.1-terra & local (3) \\\\', '\\midrule'] + tab + ['\\bottomrule', '\\end{tabular}']
    # ---------- (b) witness coverage ranges ----------
    W = {r['unit']: bool(r.get('gwCovered')) for r in jload(os.path.join(RES, 'witness-q5-final-003', 'witness.json'))['rows']}
    by = collections.defaultdict(list)
    for r in rows: by[(r['model'], r['unit'], r['cond'])].append(int(bool(r['snf'])))
    vals = collections.defaultdict(dict)
    for m, (sl, _) in SLUG.items():
        for cov, nm in ((True, 'Cov'), (False, 'Unc')):
            us = [u for u in units if W.get(u) == cov and (m, u, 'N') in by and (m, u, 'GW') in by]
            n_ = sum(sum(by[(m, u, 'N')]) / len(by[(m, u, 'N')]) for u in us) / len(us)
            g_ = sum(sum(by[(m, u, 'GW')]) / len(by[(m, u, 'GW')]) for u in us) / len(us)
            assert f'{100 * n_:.1f}' == phx[f'PhGW{nm}N{sl}'] and f'{100 * g_:.1f}' == phx[f'PhGW{nm}GW{sl}'], (sl, nm)
            vals[nm][sl] = (n_, g_)
    for nm in ('Cov', 'Unc'):
        ns = [v[0] for v in vals[nm].values()]; gs = [v[1] for v in vals[nm].values()]
        put(f'RtwoGW{nm}NMin', pct(min(ns))); put(f'RtwoGW{nm}NMax', pct(max(ns)))
        put(f'RtwoGW{nm}GWMin', pct(min(gs))); put(f'RtwoGW{nm}GWMax', pct(max(gs)))
    put('RtwoCovNAboveUnc', sum(vals['Cov'][s][0] > vals['Unc'][s][0] for s in vals['Cov']))
    put('RtwoNAgents', len(vals['Cov']))
    # ---------- (e) H14 with Holm over agents (plan text) ----------
    s3m = macros(os.path.join(J, 'generated-study3', 'macros.tex'))
    byN = collections.defaultdict(list)
    for r in rows:
        if r['cond'] == 'N': byN[(r['model'], r['unit'])].append(int(bool(r['snf'])))
    for pop, P in (('pooled', 'Pool'), ('stdlib-pypi', 'Lib'), ('github', 'Gh')):
        ps = {}
        for m, (sl, _) in SLUG.items():
            cl = collections.defaultdict(list)
            for u in units.values():
                if (pop == 'pooled' or u['population'] == pop) and byN.get((m, u['unit'])):
                    v = byN[(m, u['unit'])]; cl[(u['source'], u['package'])].append(sum(v) / len(v))
            rnd = random.Random(922); ks = list(cl.values()); vals = []   # same resampling as the frozen boot_lower
            for _ in range(10000):
                s_ = [ks[rnd.randrange(len(ks))] for _ in ks]; n_ = sum(len(x) for x in s_); vals.append(sum(sum(x) for x in s_) / n_ if n_ else 0.0)
            vals.sort(); assert pct(vals[int(0.05 * 10000)]) == s3m[f'SthreeHfourteenLo{sl}{P}'], (sl, P)   # reproduces the frozen bound
            ps[m] = sum(x <= 0.10 for x in vals) / len(vals)
        order = sorted(ps, key=lambda k: ps[k]); run = 0.0; adj = {}
        for i, k in enumerate(order): run = max(run, min(1.0, (len(order) - i) * ps[k])); adj[k] = run
        nsup = 0
        for m, (sl, _) in SLUG.items():
            d_ = 'S' if adj[m] < 0.05 else 'NE'; nsup += d_ == 'S'; put(f'RthreeHfourteenHolm{sl}{P}', d_)
            put(f'RthreeHfourteenpHolm{sl}{P}', '$<$0.001' if adj[m] < 0.001 else f'{adj[m]:.3f}')
        put(f'RthreeHfourteenHolmN{P}', nsup)
    # ---------- (c) Table 9 with the Bonferroni-adjusted H14 lower bound ----------
    for m, (sl, _) in SLUG.items(): assert f'SthreeAdjHfourteenLo{sl}' in sens, sl
    t9 = ['\\begin{tabular}{@{}lccccrcrc@{}}', '\\toprule',
          ' & \\multicolumn{4}{c}{H14: trap-SNF(N) (\\%)} & \\multicolumn{4}{c}{H15: GW $-$ N (pp)} \\\\',
          '\\cmidrule(lr){2-5}\\cmidrule(l){6-9}',
          'Agent & bounds & dec. & Holm & Bonf.\\ lower & est. & 95\\% CI & $p_\\mathrm{Holm}$ & dec. \\\\', '\\midrule']
    for m, (sl, lab) in SLUG.items():
        t9.append(f'{lab} & [\\SthreeHfourteenLo{sl}Pool, \\SthreeHfourteenHi{sl}Pool] & \\SthreeHfourteen{sl}Pool & \\RthreeHfourteenHolm{sl}Pool & \\SthreeAdjHfourteenLo{sl} & '
                  f'\\SthreeGWN{sl}Pool & \\SthreeGWNCI{sl}Pool & \\SthreeGWNpHolm{sl}Pool & \\Sthree' + f'Hfifteen{sl}Pool \\\\')
    t9 += ['\\bottomrule', '\\end{tabular}']
    # ---------- (d) model identifiers ----------
    def cfg(p): return jload(p)
    def day(s): return s[:10]
    S1 = os.path.join(ROOT, 'xiaobo-experiment', 'results'); S2 = os.path.join(ROOT, 'v1.1', 'results')
    ent = collections.OrderedDict()   # label -> dict(runtime, ids, cli set, studies {study: [dates]})
    def add(label, runtime, mid, cli, study, date, order):
        e = ent.setdefault(label, {'runtime': runtime, 'ids': [], 'cli': [], 'st': collections.OrderedDict(), 'o': order})
        if mid not in e['ids']: e['ids'].append(mid)
        if cli and cli not in e['cli']: e['cli'].append(cli)
        e['st'].setdefault(study, []).append(day(date))
    LAB = {'qwen/qwen3.6-35b-a3b': ('qwen3.6-35b-a3b', 'LM Studio (local)', 1), 'openai/gpt-oss-20b': ('gpt-oss-20b', 'LM Studio (local)', 2),
           'ollama:qwen3.6:27b-coding-mtp-q4_K_M': ('qwen3.6-27b-coding', 'Ollama (local)', 3)}
    for st, base, pat in (('S1', S1, 'test-*-001'), ('S2', S2, 'test-*-v11-001')):
        for d in sorted(glob.glob(os.path.join(base, pat))):
            c = cfg(os.path.join(d, 'config.json')); m = c['model']
            if m in LAB: add(LAB[m][0], LAB[m][1], m.split(':', 1)[1] if m.startswith('ollama:') else m, None, st, c['startedAt'], LAB[m][2])
            elif m.startswith('codex:'):
                _, mid, eff = m.split(':'); add('gpt-5.6-luna', 'Codex CLI (OpenAI)', f'{mid} (effort {eff})', 'not recorded', st, c['startedAt'], 4)
    FL = {'q5:sol': ('GPT-6.1-sol', 5), 'q5:terra': ('GPT-6.1-terra', 6), 'q5:sonnet': ('Claude Sonnet 5.5', 7), 'q5:opus': ('Claude Opus 5.5', 8),
          'q5ph:sol62': ('GPT-6.2-sol', 9), 'q5ph:astra62': ('GPT-6.2-astra', 10)}
    for d in sorted(glob.glob(os.path.join(RES, 'test-q5-*')) + glob.glob(os.path.join(RES, 'posthoc-q5-*')) + glob.glob(os.path.join(RES, 'posthoc-native-*'))):
        if not os.path.isfile(os.path.join(d, 'config.json')) or os.path.exists(d + '-STOPPED.md'): continue   # X3: stopped run, never pooled
        c = cfg(os.path.join(d, 'config.json')); m = c['model']; ph = os.path.basename(d).startswith('posthoc-')
        if m in LAB: add(LAB[m][0], LAB[m][1], m.split(':', 1)[1] if m.startswith('ollama:') else m, None, 'S3', c['startedAt'], LAB[m][2]); continue
        if m.startswith('native:'):
            _, cli, mid = m.split(':', 2); lab = {'claude-sonnet-5-5': 'Claude Sonnet 5.5', 'openai.gpt-6.2-sol': 'GPT-6.2-sol'}[mid]
            v = re.search(r'(\d+\.\d+\.\d+)', c['cliVersion']).group(1)
            add(lab, ('Claude Code CLI (Anthropic)' if cli == 'claude' else 'Codex CLI (OpenAI)'), f'{mid} (effort high)', f'native loop {v}', 'S3n', c['startedAt'], FL['q5:sonnet' if cli == 'claude' else 'q5ph:sol62'][1]); continue
        f = c['frontier']; lab, o = FL[m]; fix = '-fix-' in os.path.basename(d)
        v = re.search(r'(\d+\.\d+\.\d+)', f['cli']).group(1)
        if f['backend'] == 'claude' and not ph:   # the config records only the start-up check; use the version each episode reported
            vs = sorted({x for (run, *_), x in ver.items() if run == os.path.basename(d)}); v = ' and '.join(vs)
        add(lab, 'Claude Code CLI (Anthropic)' if f['backend'] == 'claude' else 'Codex CLI (OpenAI)', f"{f['model']} (effort {f['effort']})",
            ('reruns ' if fix else '') + v, 'S3p' if ph else 'S3', c['startedAt'], o)
    wc = cfg(os.path.join(RES, 'witness-q5-final-003', 'config.json'))
    add('qwen3.6-27b-coding', 'Ollama (local)', wc['model'].split(':', 1)[1], None, 'W', wc['started'], 3)
    lj = jload(os.path.join(S2, 'llmjudge-test-v11-001', 'manifest.json'))
    add('qwen3:8b', 'Ollama (local)', lj['model'], None, 'J', lj['finishedAt'], 11)
    STN = {'S1': 'Study 1', 'S2': 'Study 2', 'S3': 'Study 3', 'S3p': 'Study 3 post hoc', 'S3n': 'Study 3 post hoc, native loop',
           'W': 'Study 3 witness generator and LLM judge', 'J': 'Study 2 LLM judge (detector)'}
    def rng(ds): ds = sorted(set(ds)); return ds[0] if len(ds) == 1 else f'{ds[0]} to {ds[-1]}'
    tm = ['\\begin{tabularx}{\\linewidth}{@{}>{\\raggedright\\arraybackslash}p{1.9cm}>{\\raggedright\\arraybackslash}p{1.8cm}>{\\raggedright\\arraybackslash}p{3.6cm}>{\\raggedright\\arraybackslash}p{1.9cm}>{\\raggedright\\arraybackslash}X@{}}',
          '\\toprule', 'Agent & Runtime (provider) & Exact model id (tag) & CLI version & Used in (run start dates, UTC) \\\\', '\\midrule']
    tt = lambda s: s.replace('_', '\\_').replace(':', ':\\allowbreak{}').replace('/', '/\\allowbreak{}')
    for lab, e in sorted(ent.items(), key=lambda kv: kv[1]['o']):
        ids = '; '.join(f'\\texttt{{{tt(i.split(" (")[0].removeprefix("openai."))}}}' + (' (' + i.split(' (', 1)[1] if ' (' in i else '') for i in e['ids'])
        cl = [x for x in e['cli'] if not x.startswith(('reruns', 'native'))] + [x for x in e['cli'] if x.startswith('reruns')] + [x for x in e['cli'] if x.startswith('native')]
        clis = '; '.join(cl) if cl else '--'
        used = '; '.join(f'{STN[s]} ({rng(e["st"][s])})' for s in STN if s in e['st'])
        tm.append(f'{lab} & {e["runtime"]} & {ids} & {clis} & {used} \\\\')
    tm += ['\\bottomrule', '\\end{tabularx}']
    claude_v = collections.Counter(ver.values()); put('RtwoClaudeVersions', ', '.join(sorted(claude_v)))
    hdr = ['% generated by scripts/make_review2_s3_numbers.py (POST HOC, 2026-11-29); do not edit', '% inputs (path relative to the paper root, sha256):'] + \
          [f'%   {p}  {h}' for p, h in SRC.items()]
    os.makedirs(OUT, exist_ok=True)
    for fn, body in (('posthoc-review2.tex', M), ('table-claude-blocks.tex', t_blk), ('table-q5-hypotheses-pooled-adj.tex', t9), ('table-model-ids.tex', tm)):
        open(os.path.join(OUT, fn), 'w').write('\n'.join(hdr + body) + '\n')
    print('\n'.join(M)); print('\n'.join(t_blk)); print('\n'.join(tm))


if __name__ == '__main__':
    main()
