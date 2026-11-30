#!/usr/bin/env python3
"""922 v2.0 §15 step 2: shallow clones in the processing order of gh_search.py, static scan, commit-count filter.
Per repository (in order, until the stop rule):
  - skip if search size > MAX_KB;
  - git -c core.hooksPath=/dev/null -c core.symlinks=false -c protocol.file.allow=never clone --depth 1 --single-branch
    --no-tags --no-recurse-submodules <https url> data/github-untrusted/<owner>__<repo>   (GIT_LFS_SKIP_SMUDGE=1,
    GIT_TERMINAL_PROMPT=0; run from outside the clone; then core.hooksPath=/dev/null in the clone's config and the tree
    made read-only); record HEAD SHA and size;
  - static scan with gh_scan.py (python3.12 -I, path as argument; parse only);
  - repositories with >= 1 candidate: commit count from the public API (commits?per_page=1, last-page link; no
    credentials); < 20 commits -> excluded. Excluded or candidate-free clones are deleted (only the log is kept).
(dev-003: MAX_TOTAL_MB 1100 so that all three clone attempts together stay <= 2 GB: attempts 001/002 downloaded
~0.4 GB + ~0.5 GB before they were stopped and deleted.)
Stop rule: kept repositories >= STOP_REPOS and kept candidates >= STOP_CANDS, or total clone size >= MAX_TOTAL_MB,
or MAX_REPOS processed. Output (create-only): OUT/clones.json.
  python3.12 -I src/github/gh_clone.py results/github-search-dev-001/search.json results/github-clones-dev-001
  §16: ... gh_clone.py results/github-search-dev-002/search.json results/github-clones-dev-004 --max-kb 2000
       --max-total-mb 1000 --stop-repos 25 --stop-cands 90 [--start K]"""
import json, os, re, shutil, subprocess, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); V2 = os.path.dirname(os.path.dirname(HERE))
DEST = os.path.join(V2, 'data', 'github-untrusted'); UA = 'research-script/1.0'
MAX_KB, MAX_TOTAL_MB, MAX_REPOS, STOP_REPOS, STOP_CANDS, MIN_COMMITS = 10_000, 1100, 600, 45, 250, 20
GIT_ENV = {'PATH': '/usr/bin:/bin:/opt/homebrew/bin', 'HOME': '/tmp', 'GIT_TERMINAL_PROMPT': '0', 'GIT_LFS_SKIP_SMUDGE': '1', 'GIT_CONFIG_NOSYSTEM': '1', 'LANG': 'C'}


def du_mb(p):
    return sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(p) for f in fs if not os.path.islink(os.path.join(dp, f))) / 1e6


def commits(full):
    req = urllib.request.Request(f'https://api.github.com/repos/{full}/commits?per_page=1', headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                link = r.headers.get('Link') or ''; rem = int(r.headers.get('X-RateLimit-Remaining', '1'))
                m = re.search(r'[?&]page=(\d+)>; rel="last"', link); n = int(m.group(1)) if m else len(json.load(r))
                return n, rem, int(r.headers.get('X-RateLimit-Reset', '0'))
        except Exception as e:
            err = str(e); time.sleep(30)
    return None, 0, 0


def main():
    global MAX_KB, MAX_TOTAL_MB, STOP_REPOS, STOP_CANDS
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('search'); ap.add_argument('out')
    ap.add_argument('--max-kb', type=int); ap.add_argument('--max-total-mb', type=int); ap.add_argument('--stop-repos', type=int); ap.add_argument('--stop-cands', type=int)
    ap.add_argument('--start', type=int, default=0, help='index in the search order to start at (continuation batches)')
    a = ap.parse_args(); spath, out = a.search, a.out
    MAX_KB = a.max_kb or MAX_KB; MAX_TOTAL_MB = a.max_total_mb or MAX_TOTAL_MB; STOP_REPOS = a.stop_repos or STOP_REPOS; STOP_CANDS = a.stop_cands or STOP_CANDS
    if os.path.exists(out): sys.exit('exists (create-only)')
    S = json.load(open(spath)); os.makedirs(DEST, exist_ok=True); os.makedirs(out); log = []
    kept = cands = 0; total = 0.0
    for i, full in list(enumerate(S['order']))[a.start:a.start + MAX_REPOS]:
        if kept >= STOP_REPOS and cands >= STOP_CANDS: break
        if total >= MAX_TOTAL_MB: break
        r = S['repos'][full]; rec = {'repo': full, 'url': r['html_url'], 'license': r['license'], 'stars': r['stargazers_count'], 'created': r['created_at'], 'searchSizeKB': r['size']}
        if (r['size'] or 0) > MAX_KB: log.append({**rec, 'status': 'skipped: size'}); continue
        d = os.path.join(DEST, full.replace('/', '__'))
        if os.path.exists(d): log.append({**rec, 'status': 'skipped: exists'}); continue
        g = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.symlinks=false', '-c', 'protocol.file.allow=never', 'clone', '--depth', '1',
                            '--single-branch', '--no-tags', '--no-recurse-submodules', '--quiet', r['clone_url'], d], cwd='/tmp', env=GIT_ENV, capture_output=True, text=True, timeout=600)
        if g.returncode != 0: shutil.rmtree(d, ignore_errors=True); log.append({**rec, 'status': 'clone failed', 'err': g.stderr[-300:]}); continue
        subprocess.run(['git', '-C', d, 'config', 'core.hooksPath', '/dev/null'], cwd='/tmp', env=GIT_ENV)
        sha = subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], cwd='/tmp', env=GIT_ENV, capture_output=True, text=True).stdout.strip()
        mb = du_mb(d); total += mb; rec.update(sha=sha, sizeMB=round(mb, 2))
        sc = subprocess.run(['/opt/homebrew/bin/python3.12', '-I', os.path.join(HERE, 'gh_scan.py'), d], cwd='/tmp', capture_output=True, text=True, timeout=600)
        try: scan = json.loads(sc.stdout)
        except Exception: scan = {'candidates': [], 'error': sc.stderr[-300:]}
        rec['scan'] = {k: v for k, v in scan.items() if k != 'candidates'}; rec['nCandidates'] = len(scan['candidates'])
        if not scan['candidates']:
            shutil.rmtree(d, ignore_errors=True); log.append({**rec, 'status': 'no candidates (clone deleted)'}); continue
        n, rem, reset = commits(full); rec['commits'] = n
        if rem <= 1: time.sleep(max(0, reset - time.time()) + 5)
        if n is None or n < MIN_COMMITS:
            shutil.rmtree(d, ignore_errors=True); log.append({**rec, 'status': f'commits {n} < {MIN_COMMITS} (clone deleted)'}); continue
        subprocess.run(['chmod', '-R', 'a-w', d], cwd='/tmp')
        kept += 1; cands += len(scan['candidates']); log.append({**rec, 'status': 'kept', 'candidates': scan['candidates']})
        print(i, full, 'kept', len(scan['candidates']), 'total kept', kept, cands, f'{total:.0f} MB', flush=True)
    keptmb = sum(x.get('sizeMB', 0) for x in log if x['status'] == 'kept')
    json.dump({'from': spath, 'rules': {'maxKB': MAX_KB, 'maxTotalMB': MAX_TOTAL_MB, 'stopRepos': STOP_REPOS, 'stopCands': STOP_CANDS, 'minCommits': MIN_COMMITS},
               'start': a.start, 'lastIndex': i if log else None, 'processed': len(log), 'kept': kept, 'candidates': cands, 'downloadedMB': round(total, 1), 'keptMB': round(keptmb, 1), 'repos': log},
              open(os.path.join(out, 'clones.json'), 'x'), indent=1)
    from collections import Counter
    print('processed', len(log), Counter(x['status'].split(' (')[0] for x in log), 'downloaded MB', round(total, 1), 'kept MB', round(keptmb, 1))


if __name__ == '__main__':
    main()
