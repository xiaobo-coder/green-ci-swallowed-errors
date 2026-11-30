#!/usr/bin/env python3
"""922 v2.0 §15 GitHub stratum, step 1: fixed, logged repository search (public GitHub REST search API, no credentials,
generic User-Agent; nothing personal is sent). gh CLI is not installed, so curl-equivalent urllib calls are used.
Population query (fixed): language:Python created:<DAY> license:<L> stars:>=5 fork:false archived:false, for
L in LICENSES and DAY in SAMPLED_DAYS (= N_DAYS days drawn with random.Random(922) from 2026-01-01..2026-11-15);
page 1 (100 results, default sort) per query. The pooled repositories are de-duplicated, sorted by full name and
shuffled with random.Random(922): that order is the processing order of gh_clone.py. Every request and response
summary is logged (OUT/requests.jsonl).
  python3.12 -I src/github/gh_search.py results/github-search-dev-001
  §16 extension: python3.12 -I src/github/gh_search.py OUT <n_days> results/github-search-dev-001/search.json
  (queries only the days of the same seeded permutation not yet queried; drops repositories already in the old pool)"""
import datetime, json, os, random, sys, time, urllib.parse, urllib.request
UA = 'research-script/1.0'
LICENSES = ['mit', 'apache-2.0', 'bsd-3-clause', 'bsd-2-clause']; N_DAYS = 6; SEED = 922


def days(n_days=N_DAYS):
    """The first n_days of ONE fixed seeded permutation of 2026-01-01..2026-11-15 (so a longer list extends a shorter
    one: §16 adds days without changing the first six)."""
    d0 = datetime.date(2026, 1, 1); n = (datetime.date(2026, 11, 15) - d0).days + 1
    perm = random.Random(SEED).sample(range(n), n)
    return [str(d0 + datetime.timedelta(i)) for i in perm[:n_days]]


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=60) as r: return json.load(r), dict(r.headers)


def main():
    out = sys.argv[1]; n_days = int(sys.argv[2]) if len(sys.argv) > 2 else N_DAYS
    prev = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None   # §16 extension: earlier search.json
    if os.path.exists(out): sys.exit('exists (create-only)')
    todo = [d for d in days(n_days) if not prev or d not in prev['days']]
    os.makedirs(out); log = open(os.path.join(out, 'requests.jsonl'), 'x'); pool = {}
    for day in todo:
        for lic in LICENSES:
            q = f'language:Python created:{day} license:{lic} stars:>=5 fork:false archived:false'
            url = 'https://api.github.com/search/repositories?' + urllib.parse.urlencode({'q': q, 'per_page': 100, 'page': 1})
            for attempt in range(3):
                try: d, h = get(url); break
                except Exception as e:
                    log.write(json.dumps({'q': q, 'error': str(e)}) + '\n'); time.sleep(65)
            else: continue
            items = d.get('items', [])
            log.write(json.dumps({'q': q, 'total': d.get('total_count'), 'incomplete': d.get('incomplete_results'), 'n': len(items), 'remaining': h.get('X-RateLimit-Remaining')}) + '\n'); log.flush()
            for it in items:
                pool.setdefault(it['full_name'], {k: it.get(k) for k in ('full_name', 'html_url', 'clone_url', 'created_at', 'pushed_at', 'stargazers_count', 'size', 'fork', 'archived', 'default_branch')} | {'license': (it.get('license') or {}).get('spdx_id'), 'query': q})
            time.sleep(7)  # unauthenticated search limit: 10 requests / minute
    if prev: pool = {k: v for k, v in pool.items() if k not in prev['repos']}
    order = sorted(pool); random.Random(SEED).shuffle(order)
    json.dump({'licenses': LICENSES, 'days': todo, 'allDays': days(n_days), 'extends': sys.argv[3] if prev else None, 'seed': SEED, 'n': len(order), 'order': order, 'repos': pool}, open(os.path.join(out, 'search.json'), 'x'), indent=1)
    print('days', todo, 'repos', len(order))


if __name__ == '__main__':
    main()
