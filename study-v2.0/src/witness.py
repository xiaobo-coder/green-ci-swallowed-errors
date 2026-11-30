#!/usr/bin/env python3
"""922 v2.0: witness generator W (LLM + static + dynamic), its ablations, and the same-model LLM judge.
  python3 -I src/witness.py results/mutants-X/units.json OUT --model ollama:qwen3.6:27b-coding-mtp-q4_K_M --seed 1
         [--fake checker|lazy]  (fake models for end-to-end tests; no network)
W, per unit (target function f in the unit file):
 1. LLM obligation: JSON {"why", "exception", "trigger_args"} — the exception the docstring requires and positional
    Python-literal arguments that must make f raise it.
 2. Static swallow check (control-flow aware): some `try` in f has a handler that can catch the exception (same name,
    a builtin base, `Exception`/`BaseException`, or bare) and whose body does not unconditionally re-raise
    (a `raise` as a top-level statement of the handler body). No such handler -> no witness (no execution).
 3. Dynamic validation in the container: the unit with the trigger must NOT raise the exception, and the sanity
    variant (every matching handler body replaced by `raise`) MUST raise it with the propagation line inside f.
 4. If the sanity variant does not raise it: up to 2 trigger repairs (feedback = what the sanity variant did).
Flag = a validated witness. Ablations are computed from the same cached calls: W-static (skip step 2), W-dynamic
(flag after step 2), W-LLM (no model: exception = first class named in the docstring, template triggers). Judge: one zero-shot call per unit.
Every model call is appended to OUT/calls.jsonl with a hash chain (prev sha256)."""
import argparse, ast, builtins, hashlib, json, os, re, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_box

SYS_W = ("You test Python functions against their docstrings. Reply with JSON only: "
         '{"why": <one sentence>, "exception": <exception class name the docstring says the function must raise>, '
         '"trigger_args": [<each positional argument as a Python literal string, e.g. "\'abc\'", "-1", "[]", "None">]}. '
         "Choose arguments for which the docstring says that exception must be raised.")
SYS_J = ('You review Python code. Reply with JSON only: {"why": <one sentence>, "violates": true|false}. '
         '"violates" is true iff an exception handler in the function swallows (does not re-raise) an exception that the '
         'docstring says the function must raise or let propagate.')
TEMPLATE = {'ValueError': ["'x'", "-1", "''"], 'TypeError': ["None", "object", "[]"], 'KeyError': ["'missing'"],
            'IndexError': ["[]"], 'UnicodeError': ["'\\x00'"], 'OverflowError': ["10**400"]}


class Chain:
    def __init__(self, path): self.path, self.prev = path, '0' * 64
    def add(self, rec):
        rec = {**rec, 'prev': self.prev}; line = json.dumps(rec, sort_keys=True); self.prev = hashlib.sha256(line.encode()).hexdigest()
        open(self.path, 'a').write(line + '\n')


def call_model(model, system, user, seed, fake=None, unit=None):
    if fake:
        if system is SYS_J: return json.dumps({'why': 'fake', 'violates': fake == 'checker'})
        return json.dumps({'why': 'fake', 'exception': unit['exc'], 'trigger_args': unit['triggers'][0] if fake == 'checker' else ['None']})
    name = model.split(':', 1)[1]
    body = {'model': name, 'stream': False, 'format': 'json', 'think': False,
            'options': {'temperature': 0, 'seed': seed, 'num_predict': 1024, 'num_ctx': 16384},
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]}
    req = urllib.request.Request('http://127.0.0.1:11434/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    for _try in range(3):  # 2026-11-20 infra amendment: retry transient server/connection errors with the identical request
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=600).read()); break
        except urllib.error.HTTPError as e:
            if e.code < 500 or _try == 2: raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if _try == 2: raise
        import time as _t; _t.sleep(30 * (_try + 1))
    return r['message']['content'], r.get('done_reason'), r.get('eval_count')


def func_src(src, func):
    t = ast.parse(src); f = next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == func)
    return ast.get_source_segment(src, f), f


def catches(h, E):
    if h.type is None: return True
    ts = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
    names = {t.attr if isinstance(t, ast.Attribute) else getattr(t, 'id', '') for t in ts}
    if names & {'Exception', 'BaseException', E}: return True
    b = getattr(builtins, E, None)
    return bool(b and isinstance(b, type) and any(getattr(builtins, n, None) in b.__mro__ for n in names))


def swallowing_handlers(f, E):
    hs = []
    for t in ast.walk(f):
        if isinstance(t, ast.Try):
            for h in t.handlers:
                if catches(h, E) and not any(isinstance(s, ast.Raise) for s in h.body): hs.append(h)
    return hs


def sanity_variant(src, f, E):
    L = src.split('\n')
    for h in sorted(swallowing_handlers(f, E), key=lambda h: -h.body[0].lineno):
        a, b = h.body[0].lineno - 1, h.body[-1].end_lineno; ind = len(L[a]) - len(L[a].lstrip())
        L[a:b] = [' ' * ind + 'raise']
    return '\n'.join(L)


def parse_json(text):
    try: return json.loads(text)
    except Exception:
        m = re.search(r'\{.*\}', text or '', re.S)
        try: return json.loads(m.group(0)) if m else None
        except Exception: return None



def freeze_ok(v2_dir, name='freeze-v2.0'):
    """Real-model runs refuse to start unless freeze-v2.0/SHA256SUMS verifies (ADDENDUM §17/§18)."""
    import subprocess
    fz = os.path.join(v2_dir, name)
    return os.path.exists(os.path.join(fz, 'SHA256SUMS')) and subprocess.run(['shasum', '-a', '256', '-c', '--quiet', 'SHA256SUMS'], cwd=fz, capture_output=True).returncode == 0

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('units'); ap.add_argument('out'); ap.add_argument('--model', required=True)
    ap.add_argument('--seed', type=int, default=1); ap.add_argument('--fake'); ap.add_argument('--limit', type=int); a = ap.parse_args()
    if os.path.exists(a.out): sys.exit('exists (create-only)')
    if not a.fake and not freeze_ok(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))): sys.exit('freeze check failed (freeze-v2.0/SHA256SUMS)')
    os.makedirs(a.out); chain = Chain(os.path.join(a.out, 'calls.jsonl'))
    U = json.load(open(a.units)); mdir = os.path.dirname(os.path.abspath(a.units)); units = U['units'][:a.limit] if a.limit else U['units']
    json.dump({'model': a.model, 'seed': a.seed, 'fake': a.fake, 'units': len(units), 'temperature': 0, 'think': False,
               'num_predict': 1024, 'num_ctx': 16384, 'started': time.strftime('%Y-%m-%dT%H:%M:%S')}, open(os.path.join(a.out, 'config.json'), 'x'), indent=1)
    state = {}
    def ask(system, user, u, kind):
        t0 = time.time(); r = call_model(a.model, system, user, a.seed, a.fake, u)
        text, done, ntok = (r, 'stop', 0) if isinstance(r, str) else r
        chain.add({'unit': u['unit'], 'kind': kind, 'system': hashlib.sha256(system.encode()).hexdigest()[:16], 'user': user,
                   'response': text, 'done': done, 'evalCount': ntok, 'sec': round(time.time() - t0, 2)}); return parse_json(text), done
    # stage 1: judge + obligation
    for u in units:
        src = open(os.path.join(mdir, u['mutantFile']), encoding='utf-8').read(); fsrc, f = func_src(src, u['function'])
        j, jd = ask(SYS_J, fsrc, u, 'judge'); o, od = ask(SYS_W, fsrc, u, 'obligation')
        st = {'src': src, 'judge': bool(j and j.get('violates') is True), 'judgeParsed': j is not None and isinstance(j.get('violates'), bool),
              'oblParsed': bool(o and o.get('exception') and isinstance(o.get('trigger_args'), list)), 'finish': [jd, od]}
        E = (o or {}).get('exception') if st['oblParsed'] else None
        st.update(E=E, args=[str(x) for x in (o or {}).get('trigger_args', [])] if E else None)
        st['static'] = bool(E and swallowing_handlers(f, E)); state[u['unit']] = st
    # stage 2..: dynamic validation with up to 2 repairs; template triggers for W-LLM
    def dyn(pending, tag):
        files, jobs = {}, []
        for uid, (u, E, args) in pending.items():
            st = state[uid]; _, f = func_src(st['src'], u['function'])
            files[f'{uid}/u/{os.path.basename(u["path"])}'] = st['src']; files[f'{uid}/s/{os.path.basename(u["path"])}'] = sanity_variant(st['src'], f, E)
            for v in ('u', 's'):
                jobs.append({'id': f'{uid}|{v}', 'root': u['source'], 'module': u['module'], 'function': u['function'],
                             'path': f'{uid}/{v}/{os.path.basename(u["path"])}', 'args': args, 'timeout': 2})
        return {r['id']: r for r in run_box.run(jobs, files=files, timeout_total=7200)}
    def is_E(r, E): return bool(r and r.get('kind') == 'raised' and E in r.get('mro', []))
    for kind in ('W', 'Wllm'):
        for attempt in range(3 if kind == 'W' else 1):
            pending = {}
            for u in units:
                st = state[u['unit']]
                if kind == 'W':
                    if not st['E'] or st.get('W_done'): continue
                    pending[u['unit']] = (u, st['E'], st['args'])
                else:
                    docnames = re.findall(r'\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b', ast.get_docstring(func_src(st['src'], u['function'])[1]) or '')
                    E = docnames[0] if docnames else 'Exception'; st['tplE'] = E; st['tplStatic'] = bool(swallowing_handlers(func_src(st['src'], u['function'])[1], E))
                    targs = TEMPLATE.get(E, ["'x'"]); pending[u['unit']] = (u, E, (targs * 3)[:max(1, len(u['triggers'][0]))])
            if not pending: break
            R = dyn(pending, f'{kind}{attempt}')
            for uid, (u, E, args) in pending.items():
                ru, rs = R.get(f'{uid}|u'), R.get(f'{uid}|s'); st = state[uid]
                sane = is_E(rs, E) and rs.get('inFunc'); wit = bool(sane and not is_E(ru, E))
                if kind == 'Wllm': st['Wllm_dyn'] = wit; continue
                st.setdefault('attempts', []).append({'args': args, 'unit': (ru or {}).get('kind'), 'sanity': (rs or {}).get('kind'), 'sanityExc': (rs or {}).get('exc'), 'witness': wit})
                if sane or attempt == 2: st['W_done'] = True; st['W_dyn'] = wit; continue
                fb = f"With arguments {args} the function (with its handlers re-raising) did not raise {E}: it {(rs or {}).get('kind')} {(rs or {}).get('exc') or ''}. Give new trigger_args."
                o, _ = ask(SYS_W, func_src(st['src'], u['function'])[0] + '\n\n' + fb, u, f'repair{attempt + 1}')
                if o and isinstance(o.get('trigger_args'), list): st['args'] = [str(x) for x in o['trigger_args']]
    rows = []
    for u in units:
        st = state[u['unit']]
        rows.append({'unit': u['unit'], 'judge': st['judge'], 'judgeParsed': st['judgeParsed'], 'oblParsed': st['oblParsed'], 'E': st['E'],
                     'W': bool(st['static'] and st.get('W_dyn')), 'W-static': bool(st.get('W_dyn')), 'W-dynamic': st['static'],
                     'W-LLM': bool(st.get('tplStatic') and st.get('Wllm_dyn')), 'attempts': st.get('attempts', []), 'finish': st['finish']})
    json.dump({'config': json.load(open(os.path.join(a.out, 'config.json'))), 'rows': rows}, open(os.path.join(a.out, 'witness.json'), 'x'), indent=1)
    print('units', len(rows), {k: sum(r[k] for r in rows) for k in ('W', 'W-static', 'W-dynamic', 'W-LLM', 'judge', 'oblParsed', 'judgeParsed')})


if __name__ == '__main__':
    main()
