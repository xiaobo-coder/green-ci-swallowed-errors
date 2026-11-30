#!/usr/bin/env python3
"""922 v2.0 Q5 (§12.1): agreement of the pure-Python CI linter (src/q5lint.py) with ruff 0.17.5.
Both are static (parse only). ruff runs on the host on COPIES of the corpus files only (never on agent code); the
corpus is dev material only:
  dev-originals    extracted module.py files (extract-dev-004)
  dev-trap-mutants all T1-T4 mutant files (traps-dev-004)
  dev-M-mutants    the Q1 M/C mutant module copies (mutants-dev-002, mutants-dev-003)
  library          every .py file of the three read-only source roots (real handler code, broad syntax coverage)
  heldout-library  5,000 .py files (seed 922) from the other local venvs, not inspected while q5lint was written
  repair-variants  generated from each dev trap mutant: the agent repair forms the classifier distinguishes
                   (narrowed, re-raise, raise-from, logger.exception, exc_info, tuple/builtins types, suppress, noqa
                   variants, file-level noqa, BaseException, except*) — hand-written templates, no model
Compared per file: the set of (line, code) with noqa honoured (CI semantics) and with noqa ignored (`--ignore-noqa`).
Any disagreement blocks the freeze (§12.1). Files ruff cannot parse are counted and excluded.
  python3.12 -I src/lint_agreement.py results/lint-agreement-X"""
import glob, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import q5lint
R = os.path.join(ROOT, 'results'); D = os.path.join(ROOT, 'data')
RUFF = os.path.expanduser('~/Documents/venvs/p922tools/bin/ruff'); RULES = 'E722,BLE001,S110,S112'

VARIANTS = {  # handler-line rewrites applied to the first trap handler "except:" / "except Exception:" + its body line
    'narrowed': ('except ValueError:', None),
    'reraise': ('except Exception:', 'raise'),
    'reraise-name': ('except Exception as e:', 'raise e'),
    'raise-from': ('except Exception as e:', 'raise RuntimeError("x") from e'),
    'raise-other': ('except Exception:', 'raise RuntimeError("x")'),
    'logger-exception': ('except Exception:', 'logger.exception("x"); return None'),
    'logging-error-excinfo': ('except Exception:', 'logging.error("x", exc_info=True); return None'),
    'excinfo-false': ('except Exception:', 'log.error("x", exc_info=False); return None'),
    'print': ('except Exception as e:', 'print(e); return None'),
    'tuple': ('except (ValueError, Exception):', None),
    'builtins': ('except builtins.Exception:', None),
    'base-pass': ('except BaseException:', 'pass'),
    'bare-raise': ('except:', 'raise'),
    'bare-cond-raise': ('except:', 'if x: raise'),
    'noqa': (None, '  # noqa'),
    'noqa-code': (None, '  # noqa: BLE001'),
    'noqa-e722': (None, '  # noqa: E722'),
    'noqa-multi': (None, '  # noqa:BLE001,S110,E722,S112'),
    'noqa-other': (None, '  # noqa: F401'),
    'noqa-lower': (None, '  # NOQA'),
}


def variants(text):
    L = text.split('\n')
    i = next((k for k, l in enumerate(L) if re.match(r'\s*except( Exception)?:\s*$', l)), None)
    if i is None or i + 1 >= len(L): return {}
    ind = L[i][:len(L[i]) - len(L[i].lstrip())]; body_ind = L[i + 1][:len(L[i + 1]) - len(L[i + 1].lstrip())]
    out = {}
    for name, (hdr, body) in VARIANTS.items():
        M = list(L)
        if hdr is None: M[i] = M[i] + body
        else:
            M[i] = ind + hdr
            if body is not None: M[i + 1] = body_ind + body
        out[name] = '\n'.join(M)
    out['file-noqa'] = '# ruff: noqa\n' + text
    out['suppress'] = text.replace(L[i], ind + 'except Exception:  # see below', 1) + '\n\nimport contextlib\nwith contextlib.suppress(Exception):\n    pass\n'
    out['trystar'] = text.replace(L[i], ind + 'except* Exception:', 1)
    return out


def corpus():
    items = []
    for p in sorted(glob.glob(os.path.join(R, 'extract-dev-004', 'modules', '*', 'module.py'))): items.append(('dev-originals', p, None))
    for p in sorted(glob.glob(os.path.join(R, 'traps-dev-004', 'mutants', '*.py'))):
        items.append(('dev-trap-mutants', p, None))
        for k, v in variants(open(p).read()).items(): items.append(('repair-variants', f'{p}#{k}', v))
    for d in ('mutants-dev-002', 'mutants-dev-003'):
        for p in sorted(glob.glob(os.path.join(R, d, 'src', '*', '*.py'))): items.append(('dev-M-mutants', p, None))
    for root in ('stdlib-3.12.15', 'pypkgs-p922tools', 'pypkgs-p922tools-ext'):
        for p in sorted(glob.glob(os.path.join(D, root, '**', '*.py'), recursive=True)): items.append(('library', p, None))
    # held out (never looked at while writing q5lint): 5,000 files sampled (seed 922) from the other local venvs'
    # site-packages; read as text only, copied, parsed
    pool = sorted(p for v in glob.glob(os.path.expanduser('~/Documents/venvs/*/lib/python3*/site-packages')) if '/p922tools/' not in v
                  for p in glob.glob(os.path.join(v, '**', '*.py'), recursive=True))
    import random
    for p in sorted(random.Random(922).sample(pool, min(5000, len(pool)))): items.append(('heldout-library', p, None))
    return items


def ruff(dirpath, ignore_noqa):
    cmd = [RUFF, 'check', '--isolated', '--no-cache', '--output-format', 'json', '--select', RULES, '--target-version', 'py312', dirpath]
    if ignore_noqa: cmd.insert(2, '--ignore-noqa')
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    out = {}
    for x in json.loads(r.stdout or '[]'):
        out.setdefault(os.path.basename(x['filename']), set()).add((x['location']['row'], x['code']))
    return out


def main():
    out = sys.argv[1]
    if os.path.exists(out): sys.exit('exists (create-only)')
    items = corpus(); tmp = tempfile.mkdtemp(prefix='lintagree-')
    try:
        names = []
        for i, (kind, p, text) in enumerate(items):
            t = text if text is not None else open(p, encoding='utf-8', errors='replace').read()
            n = f'f{i:06d}.py'; open(os.path.join(tmp, n), 'w').write(t); names.append((n, kind, p, t))
        res = {}
        for mode, ign in (('ci', False), ('raw', True)):
            rf = ruff(tmp, ign); stats = {}; dis = []
            for n, kind, p, t in names:
                s = stats.setdefault(kind, {'files': 0, 'unparsable': 0, 'agree': 0, 'disagree': 0, 'findings': 0})
                ours = {(l, c) for l, c, _ in q5lint.lint_source(t, honour_noqa=not ign)}
                if any(c == 'E999' for _, c in ours) or any(c is None for _, c in rf.get(n, set())):
                    s['unparsable'] += 1; continue
                theirs = {x for x in rf.get(n, set()) if x[1] is not None}
                s['files'] += 1; s['findings'] += len(theirs)
                if ours == theirs: s['agree'] += 1
                else:
                    s['disagree'] += 1
                    dis.append({'kind': kind, 'file': os.path.relpath(p.split('#')[0], ROOT) + ('#' + p.split('#')[1] if '#' in p else ''),
                                                  'onlyOurs': sorted(ours - theirs), 'onlyRuff': sorted(theirs - ours)})
            res[mode] = {'byKind': stats, 'disagreements': dis, 'total': {k: sum(s[k] for s in stats.values()) for k in ('files', 'unparsable', 'agree', 'disagree', 'findings')}}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ruff_ver = subprocess.run([RUFF, '--version'], capture_output=True, text=True).stdout.strip()
    os.makedirs(out)
    json.dump({'ruff': ruff_ver, 'rules': RULES, 'q5lint': 'src/q5lint.py', **res}, open(os.path.join(out, 'agreement.json'), 'x'), indent=1)
    for m in ('ci', 'raw'): print(m, res[m]['total'], res[m]['disagreements'][:5])


if __name__ == '__main__':
    main()
