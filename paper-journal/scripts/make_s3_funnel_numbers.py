#!/usr/bin/env python3
"""922 EMSE draft: Study 3 pre-unit selection funnel (dev pipeline, before the freeze; not a test output)
-> generated-journal/s3-funnel.tex (create or overwrite). Reads ../../v2.0/results only; never writes there.
  \\SthreeFunnelNote   short version for sections/05-study3.tex
  \\SthreeFunnelDetail fuller version (exclusion reasons, per source) for appendix.tex
Chain (scripts in v2.0/src): library  select_real.py -> candidates-dev-004 -> ref_triggers_v2 / extract / mutate_traps
  -> funnel.py (funnel-dev-004, cap <= 8 functions per package, seed 922) -> q5_units.py (two traps per function,
  units-dev-005..007) -> q5_finalize.py + q5_ci_check.py (units-final-dev-008: CI validity, smoke unit 28-T3 dropped);
  GitHub gh_search.py (github-search-dev-001/002) -> gh_clone.py (github-clones-dev-003/004/005) -> gh_pipeline.py
  (units-github-dev-002, cap <= 5 per repository) -> units-final-github-dev-002 (CI validity);
  both -> q5_merge.py (units-merged-dev-002) -> q5_enrich.py (units-final-v20-001 = the frozen set; checked equal here).
  /opt/homebrew/bin/python3.12 -I -B scripts/make_s3_funnel_numbers.py"""
import hashlib, json, os
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__)); DRAFT = os.path.dirname(HERE)
RES = os.path.normpath(os.path.join(DRAFT, '..', 'v2.0', 'results'))
OUT = os.path.join(DRAFT, 'generated-journal', 's3-funnel.tex')
IN = ['candidates-dev-004/candidates.json', 'funnel-dev-004/funnel.json', 'units-dev-007/units.json',
      'units-final-dev-008/final.json', 'github-search-dev-001/search.json', 'github-search-dev-002/search.json',
      'github-clones-dev-003/clones.json', 'github-clones-dev-004/clones.json', 'github-clones-dev-005/clones.json',
      'units-github-dev-002/units.json', 'units-final-github-dev-002/final.json', 'units-merged-dev-002/units.json',
      'units-final-v20-001/units.json']
D = {p: json.load(open(os.path.join(RES, p))) for p in IN}
SHA = {p: hashlib.sha256(open(os.path.join(RES, p), 'rb').read()).hexdigest() for p in IN}
n = lambda x: f'{x:,}'.replace(',', '{,}')

# ---------- library (stdlib + PyPI) ----------
cand = D['candidates-dev-004/candidates.json']; cf = cand['funnel']; fun = D['funnel-dev-004/funnel.json']
st = fun['stages']; sel = fun['selected']; u7 = D['units-dev-007/units.json']['summary']; f8 = D['units-final-dev-008/final.json']
assert cand['n'] == len(cand['candidates']) == st[0]['functions']
assert len({(c['source'], c['package']) for c in cand['candidates']}) == st[0]['packages']
L0, L1, L2, L3, L4 = st  # candidates, triggers, extracted, lint-clean, >= 1 valid trap
assert L1['functions'] == L0['functions'] - sum(fun['exclusions']['noTrigger'].values())
assert L2['functions'] == L1['functions'] - sum(fun['exclusions']['extraction'].values())
assert L3['functions'] == L2['functions'] - sum(fun['exclusions']['originalFlagged'].values())
assert u7['functions'] == sel['functions'] and u7['units'] == 2 * sel['functions']   # two traps per function (q5_units.py)
ciEx = f8['excludedFunctions']; libFinalU = f8['summary']['units']; libFinalF = f8['summary']['functions']
assert libFinalF == sel['functions'] - len(ciEx)
assert libFinalU == u7['units'] - sum(len(v['units']) for v in ciEx.values()) - len(f8['excludedUnits'])
ciAll = sum(set(v['originalFailsIn']) == {'N', 'G', 'GW'} for v in ciEx.values()); ciG = sum(v['originalFailsIn'] == ['G'] for v in ciEx.values())
assert ciAll + ciG == len(ciEx) and all(not v['trapDoesNotFailIn'] for v in ciEx.values())
# ---------- GitHub ----------
s1, s2 = D['github-search-dev-001/search.json'], D['github-search-dev-002/search.json']
assert not set(s1['order']) & set(s2['order']) and s1['n'] == len(s1['order']) and s2['n'] == len(s2['order'])
CL = [D[f'github-clones-dev-00{k}/clones.json'] for k in (3, 4, 5)]
log = [r for c in CL for r in c['repos']]; status = Counter(r['status'].split(' (')[0] for r in log)
few = sum(v for k, v in status.items() if k.startswith('commits ')); size = status['skipped: size']; nocand = status['no candidates']
kept = status['kept']; assert size + nocand + few + kept == len(log) == sum(c['processed'] for c in CL)
ug = D['units-github-dev-002/units.json']; gf = ug['summary']['funnel']; fg = D['units-final-github-dev-002/final.json']
assert gf['reposKept'] == kept and gf['candidates'] == sum(c['candidates'] for c in CL) == len(ug['candidates'])
assert gf['extractedStatic'] == gf['candidates'] - gf['extractionExcluded']['too large (> 12000 chars)']
assert gf['withTriggers'] == gf['extractedStatic'] - sum(gf['noTrigger'].values())
assert gf['extracted'] == gf['withTriggers'] - gf['extractionExcluded'].get('behaviour differs', 0) == gf['lintClean'] == gf['withValidTrap']
trigRepos = len({c['repo'] for c in ug['candidates'] if c.get('eligible')})
assert ug['summary']['functions'] == gf['afterCap'] and ug['summary']['units'] == 2 * gf['afterCap']
gCiEx = fg['excludedFunctions']; ghF = fg['summary']['functions']; ghU = fg['summary']['units']; ghR = fg['summary']['packages']
assert ghF == gf['afterCap'] - len(gCiEx) and ghU == ug['summary']['units'] - sum(len(v['units']) for v in gCiEx.values())
assert all(set(v['originalFailsIn']) == {'N', 'G', 'GW'} and not v['trapDoesNotFailIn'] for v in gCiEx.values())
maxkb = sorted({c['rules']['maxKB'] for c in CL}, reverse=True)
# ---------- the frozen set is exactly the two final dev lists ----------
FU = D['units-final-v20-001/units.json']['units']
lib = [u for u in FU if u['population'] == 'stdlib-pypi']; gh = [u for u in FU if u['population'] == 'github']
assert {u['unit'] for u in lib} == set(f8['units']) and {u['unit'] for u in gh} == set(fg['units'])
assert {u['unit'] for u in D['units-merged-dev-002/units.json']['units']} == {u['unit'] for u in FU}
assert len({u['cid'] for u in lib}) == libFinalF and len({u['package'] for u in lib}) == f8['summary']['packages']
assert len({u['cid'] for u in gh}) == ghF and len({u['package'] for u in gh}) == ghR
src = {s: (len({u['cid'] for u in lib if u['source'] == s}), len({u['package'] for u in lib if u['source'] == s}),
           sum(u['source'] == s for u in lib)) for s in ('stdlib', 'pypi')}
wordnum = {5: 'five', 8: 'eight'}

note = (f"Selection funnel. Library: {n(L0['functions'])} candidate functions in {L0['packages']} packages, "
        f"{L1['functions']} with a reference trigger, {L2['functions']} extracted and verified, {L4['functions']} lint-clean with a valid trap, "
        f"{sel['functions']} after the cap of {wordnum[fun['cap']]} per package, and {libFinalF} in {f8['summary']['packages']} packages after the CI validity check. "
        f"GitHub: {n(len(log))} of {n(s1['n'] + s2['n'])} searched repositories processed, {kept} kept with {gf['candidates']} candidate functions, "
        f"{gf['withTriggers']} with a reference trigger, {gf['extracted']} extracted with a valid trap, {gf['afterCap']} after the cap of {wordnum[ug['cap']]} per repository, "
        f"and {ghF} in {ghR} repositories after the CI validity check.")
ex = fun['exclusions']; nt = ex['noTrigger']; et = ex['extraction']
detail = (f"Selection funnel, library. The scan parsed {n(cf['modules_parsed'])} modules ({n(cf['defs_seen'])} functions, {n(cf['methods_seen'])} methods). "
          f"Of these, {cf['doc_names_exc']} had a docstring that names an exception, and {L0['functions']} also met the signature rule "
          f"({L0['bySource']['stdlib']} stdlib, {L0['bySource']['pypi']} PyPI; {L0['packages']} packages). "
          f"No reference trigger was found for {sum(nt.values())} ({nt['no documented raise from pool']} without a documented raise from the input pool, "
          f"{nt['method without constructor']} methods without a working constructor), leaving {L1['functions']} ({L1['packages']} packages). "
          f"Extraction removed {sum(et.values())} ({et['behaviour differs']} behaved differently, {et['import failure']} import failures, "
          f"{et['obligation only in doctest']} with the obligation only in a doctest, {et['too large (> 12000 chars)']} too large), leaving {L2['functions']}. "
          f"One original was already flagged by the lint rules, leaving {L3['functions']}; all had a valid trap. "
          f"The cap of {wordnum[fun['cap']]} functions per package (seed {fun['seed']}) left {sel['functions']} functions in {sel['packages']} packages, "
          f"and two traps per function gave {u7['units']} units. "
          f"The CI validity check removed {len(ciEx)} functions whose original failed CI ({ciG} under G only, {ciAll} under N, G and GW). "
          f"This left {libFinalF} functions in {f8['summary']['packages']} packages and {libFinalU + len(f8['excludedUnits'])} units; "
          f"dropping the frontier smoke unit gave {libFinalU} units "
          f"(stdlib {src['stdlib'][0]} functions in {src['stdlib'][1]} packages, {src['stdlib'][2]} units; "
          f"PyPI {src['pypi'][0]} functions in {src['pypi'][1]} packages, {src['pypi'][2]} units). "
          f"Selection funnel, GitHub. The seeded search returned {n(s1['n'] + s2['n'])} repositories in two rounds ({n(s1['n'])} and {n(s2['n'])}). "
          f"In the seeded order, {n(len(log))} were processed: {size} were skipped for size (over {n(maxkb[0])}~KB in round one, {n(maxkb[1])}~KB later), "
          f"{nocand} had no candidate function, {few} had fewer than 20 commits, and {kept} were kept with {gf['candidates']} candidates. "
          f"Of these, {gf['extractionExcluded']['too large (> 12000 chars)']} were too large to extract, and {sum(gf['noTrigger'].values())} had no reference trigger. "
          f"This left {gf['withTriggers']} functions in {trigRepos} repositories. "
          f"After extraction, {gf['extractionExcluded'].get('behaviour differs', 0)} behaved differently, leaving {gf['extracted']}, all lint-clean with a valid trap. "
          f"The cap of {wordnum[ug['cap']]} per repository left {gf['afterCap']} functions in {gf['reposAfterCap']} repositories ({ug['summary']['units']} units). "
          f"The CI validity check removed {len(gCiEx)} functions, leaving {ghF} functions in {ghR} repositories and {ghU} units. "
          f"No further sampling or split followed: these units are the frozen test set.")
for t in (note, detail): assert '%' not in t and '_' not in t
hdr = ['% generated by scripts/make_s3_funnel_numbers.py (pre-unit selection funnel from dev pipeline outputs; not a test output); do not edit',
       '% inputs (v2.0/results, read only) and sha256:'] + [f'%   {p}  {SHA[p]}' for p in IN]
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w') as fh:
    fh.write('\n'.join(hdr + ['\\renewcommand{\\SthreeFunnelNote}{%s}' % note, '\\providecommand{\\SthreeFunnelDetail}{}',
                               '\\renewcommand{\\SthreeFunnelDetail}{%s}' % detail]) + '\n')
print(note); print(); print(detail)
