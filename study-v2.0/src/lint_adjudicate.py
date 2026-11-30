#!/usr/bin/env python3
"""922 v2.0 (§14.3): adjudication of llm-run-lint R07 'unfilled placeholder' findings. A finding is a false positive iff
its matched token occurs verbatim in the source of a unit file shown to the model (module.py / original.py of any final
unit), i.e. an f-string or str.format brace in quoted library/repository code, not a template placeholder of ours.
Any other ERROR, or an R07 token not found in unit code, is NOT adjudicated (blocks the freeze).
  python3.12 -I src/lint_adjudicate.py <lint json> <units.json> <messages source: calls.jsonl ... | messages json> OUT.json"""
import glob, hashlib, json, os, re, sys
sys.path.insert(0, os.path.expanduser('~/Documents/run-scripts/tools/lint_run'))
import lint_run


def main():
    lj, units, *srcs, out = sys.argv[1:]
    if os.path.exists(out): sys.exit('exists (create-only)')
    L = json.load(open(lj)); udir = os.path.dirname(os.path.abspath(units))
    code = ''.join(open(p, encoding='utf-8').read() for p in glob.glob(os.path.join(udir, 'units', '*', '*.py')))
    prompts = {}
    for s in srcs:
        if s.endswith('.jsonl'):
            for n, line in enumerate(open(s), 1):
                r = json.loads(line); m = r.get('messages') or (r.get('request') or {}).get('messages')
                if m: prompts.setdefault(f'{os.path.basename(s)}:{n}', []).append(lint_run.msg_text(m))   # lint keys calls by basename:line, so keep all
        else:
            for i, m in enumerate(json.load(open(s))): prompts.setdefault(f'config.messages[{i}]', []).append(lint_run.msg_text(m if isinstance(m, list) else [m]))
    rows, blocking = [], []
    for f in L['findings']:
        if f['severity'] != 'ERROR': continue
        tok = re.search(r'"(.+)"', f['message']).group(1) if f['rule'] == 'R07-unfilled-placeholder' else None
        text = next((t for t in prompts.get(f['where'], []) if tok and tok in t), '')
        if tok and tok in code and tok in text:
            off = text.find(tok); line = text[text.rfind('\n', 0, off) + 1:text.find('\n', off)]
            rows.append({'rule': f['rule'], 'where': f['where'], 'match': tok, 'offset': off, 'promptSha256': hashlib.sha256(text.encode()).hexdigest(),
                         'lineSha256': hashlib.sha256(line.encode()).hexdigest(), 'line': line.strip()[:160], 'verdict': 'false positive: brace inside quoted unit code'})
        else: blocking.append(f)
    json.dump({'lint': lj, 'adjudicated': rows, 'notAdjudicated': blocking}, open(out, 'x'), indent=1)
    print('adjudicated', len(rows), 'blocking', len(blocking)); sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
