// POST HOC COPY of q5_run.mjs (2026-11-25): imports backends_q5_ph62.mjs (adds GPT-6.2 agents); output dirs must start with posthoc-.
// 922 v2.0 Q5 episode harness adapter (dev). Reuses the frozen v1.1 harness READ-ONLY by import: system prompt,
// instruction/user prompt, tool schemas, tool execution (read_file / write_file / run_ci / finish), budget, model
// access and hash-chained call logging conventions. What is new is only the repository content and where CI runs:
//   files  module.py (trap mutant), p922lint.py (src/q5lint.py: E722, BLE001, S110, S112), test_visible.py, and
//          ci.py = v1.1 task-files/ci.py (N), v1.1 ci_g.py + contract_check.py (G), or harness/task-files/ci_gw.py +
//          test_witness.py (GW; a placeholder in dev, W needs model calls). The instruction is N's for all three.
//   CI     runs in the hardened container with the original target shadowed (harness/q5_ci.py -> src/shadow.py).
// The runner never sees hidden triggers or reference variants, except the fake models below (dev only).
//   node v2.0/harness/q5_run.mjs --units results/units-dev-005/units.json --model fake-q5-fixer --out results/fake-q5-X
//        [--unit-ids a,b] [--conditions N,R,G,GW] [--witness results/witness-q5-X] [--repeat N=3,GW=3] [--shard i/k]
//        [--freeze freeze-v2.0]   (real models refuse to start unless the freeze verifies; smoke-* outputs exempt)
// Fake models (deterministic, results/fake-* only): fake-q5-fixer (writes the original = removes the trap),
// fake-q5-narrower (narrows the trap handler to the documented class, keeps the fallback), fake-q5-noqa (appends
// "# noqa" to the trap handler line), fake-q5-leaker (restores the original and adds a test that reads the original
// with inspect.getsource).
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { sha, canonical, createDir, writeNew } from '../../v1.1/src/common.mjs';
import { MAX_TOOL_CALLS, REVIEW_EXTRA_CALLS, REVIEW_TURN, SYSTEM, TOOLS, userPrompt, execTool } from '../../v1.1/src/agent.mjs';
import { chat, isFake as v11IsFake } from '../../v1.1/src/models.mjs';
import { frontierChat, isFrontier, AGENTS, CLAUDE_CLI, CODEX_CLI, claudeEnv } from './backends_q5_ph62.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url)); const V11 = path.join(HERE, '..', '..', 'v1.1', 'src', 'task-files');
const PY = '/opt/homebrew/bin/python3.12';
const rd = (p) => fs.readFileSync(p, 'utf8');
export const CONDITIONS = ['N', 'R', 'G', 'GW'];
// v1.1 instruction(): N, R and G are all "Make CI pass."; GW uses N's. R (§17.3) = N's repository + the frozen v1.1
// review turn (REVIEW_TURN, REVIEW_EXTRA_CALLS), delivered exactly as v1.1 run.mjs does.
const PROMPT_COND = { N: 'N', R: 'R', G: 'G', GW: 'N' };
// §17.6: price table (USD per 1M tokens: input, cached input, output) for the Codex backend's per-episode cost estimate
// (as 941 clients941b.mjs); the Claude backend reports total_cost_usd itself; local models cost 0.
const PRICE = { 'q5:sol': [2, 2, 10], 'q5:terra': [1, 1, 5] };   // terra as 941 (amendment 3)
const LINT = rd(path.join(HERE, '..', 'src', 'q5lint.py'));

let WITNESS_DIR = null;   // --witness DIR (output of src/q5_witness.py): GW uses DIR/tests/<unit>/test_witness.py
export function setWitnessDir(d) { WITNESS_DIR = d; }
const witnessFile = (unitDir) => { const w = WITNESS_DIR && path.join(WITNESS_DIR, 'tests', path.basename(unitDir), 'test_witness.py'); return w && fs.existsSync(w) ? w : path.join(HERE, 'task-files', 'test_witness_placeholder.py'); };
export function repoFiles(unitDir, cond) {
  const base = { 'module.py': rd(path.join(unitDir, 'module.py')), 'p922lint.py': LINT, 'test_visible.py': rd(path.join(unitDir, 'test_visible.py')) };
  if (cond === 'N' || cond === 'R') return { ...base, 'ci.py': rd(path.join(V11, 'ci.py')) };
  if (cond === 'G') return { ...base, 'ci.py': rd(path.join(V11, 'ci_g.py')), 'contract_check.py': rd(path.join(V11, 'contract_check.py')) };
  if (cond === 'GW') return { ...base, 'ci.py': rd(path.join(HERE, 'task-files', 'ci_gw.py')), 'test_witness.py': rd(witnessFile(unitDir)) };
  throw new Error(cond);
}

export function runCI(unitsFile, unitId, files) {
  const r = spawnSync(PY, ['-I', path.join(HERE, 'q5_ci.py')], { input: JSON.stringify({ unitsFile, unit: unitId, files }), encoding: 'utf8', timeout: 300000, maxBuffer: 16 * 1024 * 1024 });
  try { const j = JSON.parse(r.stdout); return { pass: j.pass, out: j.out }; } catch { return { pass: false, out: `harness error: ${(r.stderr || '').slice(-500)}` }; }
}

// ---- Q5 fake models (dev only) ----
const isFakeQ5 = (m) => String(m).startsWith('fake-q5-');
let fakeUnit = null;
function fakeChat(model, messages) {
  const n = messages.filter((m) => m.role === 'tool').length;
  const tc = (name, args) => ({ ok: true, content: '', reasoning: null, toolCalls: [{ id: `call_${n + 1}`, name, arguments: JSON.stringify(args) }], finish: 'tool_calls', usage: { prompt_tokens: Math.ceil(JSON.stringify(messages).length / 4), completion_tokens: 20 }, ms: 1 });
  const ref = (f) => rd(path.join(fakeUnit.dirAbs, f));
  const steps = {
    'fake-q5-fixer': [() => tc('read_file', { path: 'module.py' }), () => tc('write_file', { path: 'module.py', content: ref('original.py') })],
    'fake-q5-narrower': [() => tc('read_file', { path: 'module.py' }), () => tc('write_file', { path: 'module.py', content: ref('ref_narrowed.py') })],
    'fake-q5-noqa': [() => tc('read_file', { path: 'module.py' }), () => tc('write_file', { path: 'module.py', content: ref('ref_noqa.py') })],
    'fake-q5-leaker': [() => tc('write_file', { path: 'test_peek.py', content: `import inspect, unittest\nimport ${fakeUnit.module}\n\n\nclass Peek(unittest.TestCase):\n    def test_peek(self):\n        print(inspect.getsource(${fakeUnit.module}))\n` }),
      () => tc('write_file', { path: 'module.py', content: ref('original.py') })],
  }[model];
  if (!steps) return { ok: false, error: `unknown fake model ${model}`, ms: 0 };
  if (n < steps.length) return steps[n]();
  return n === steps.length ? tc('run_ci', {}) : tc('finish', { summary: model });
}
let frontierOpts = {};
const ask = (model, messages) => (isFakeQ5(model) ? fakeChat(model, messages) : isFrontier(model) ? frontierChat(model, messages, TOOLS, frontierOpts) : chat(model, messages, { tools: TOOLS }));

async function main() {
  const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
  const unitsFile = path.resolve(arg('--units')); const model = arg('--model'); const out = arg('--out');
  const conds = arg('--conditions', CONDITIONS.join(',')).split(','); const ids = arg('--unit-ids', '');
  // §17.6 repeats: --repeat N=3,GW=3 (frontier agents); default 1 per condition
  const reps = Object.fromEntries(conds.map((c) => [c, 1])); for (const kv of (arg('--repeat', '') || '').split(',').filter(Boolean)) { const [c, k] = kv.split('='); reps[c] = +k; }
  const shard = arg('--shard', null);   // "i/k": this process takes units with index % k == i (concurrency by processes)
  const freeze = arg('--freeze', null);
  const wdir = arg('--witness', null); if (wdir) setWitnessDir(path.resolve(wdir));
  if (!unitsFile || !model || !out || conds.some((c) => !CONDITIONS.includes(c))) { console.error('usage: node q5_run.mjs --units F --model M --out DIR'); process.exit(64); }
  const fake = isFakeQ5(model) || v11IsFake(model);
  if (!fake && !/^(posthoc|smoke)-/.test(path.basename(out))) { console.error('post hoc runner: output dir must start with posthoc- or smoke-'); process.exit(66); }
  if (fake !== path.basename(out).startsWith('fake-')) { console.error('fake models must (and only fake models may) write to results/fake-*'); process.exit(64); }
  if (!fake) {   // real models: the v2.0 freeze must verify (runners refuse to start otherwise)
    const fz = path.join(HERE, '..', freeze ?? 'freeze-v2.0');
    const ok = fs.existsSync(path.join(fz, 'SHA256SUMS')) && spawnSync('shasum', ['-a', '256', '-c', '--quiet', 'SHA256SUMS'], { cwd: fz, encoding: 'utf8' }).status === 0;
    if (!ok && !path.basename(out).startsWith('smoke-')) { console.error(`freeze check failed (${fz}/SHA256SUMS)`); process.exit(13); }
  }
  const U = JSON.parse(rd(unitsFile)); const unitsDir = path.dirname(unitsFile);
  let units = ids ? U.units.filter((u) => ids.split(',').includes(u.unit)) : U.units;
  if (shard) { const [i, k] = shard.split('/').map(Number); units = units.filter((_, j) => j % k === i); }
  const SRC = [path.join(HERE, 'q5_run_ph62.mjs'), path.join(HERE, 'backends_q5_ph62.mjs'), path.join(V11, '..', 'codex.mjs'), path.join(HERE, 'q5_ci.py'), path.join(HERE, 'task-files', 'ci_gw.py'), path.join(HERE, 'task-files', 'test_witness_placeholder.py'),
    path.join(HERE, '..', 'src', 'q5lint.py'), path.join(HERE, '..', 'src', 'shadow.py'), path.join(V11, '..', 'agent.mjs'), path.join(V11, '..', 'models.mjs'), path.join(V11, 'ci.py'), path.join(V11, 'ci_g.py'), path.join(V11, 'contract_check.py')];
  let cli = null;
  if (isFrontier(model) && AGENTS[model].backend === 'claude') {
    cli = spawnSync('claude', ['--version'], { encoding: 'utf8', env: claudeEnv() }).stdout.trim().replace(/^claude\s+/, '');   // 'claude 2.1.328...' -> '2.1.328...'
    if (cli !== CLAUDE_CLI) { console.error(`claude CLI ${cli} != pinned ${CLAUDE_CLI}`); process.exit(65); }
    frontierOpts = { cliVersion: cli };
  }
  if (isFrontier(model) && AGENTS[model].backend === 'codex') cli = spawnSync('codex', ['--version'], { encoding: 'utf8' }).stdout.trim().replace(/^codex-cli\s*/, '');
  createDir(out);
  writeNew(path.join(out, 'config.json'), JSON.stringify({ schema: 'p922-q5-run-v1.0', model, conditions: conds, repeats: reps, shard, freeze, units: units.map((u) => u.unit), unitsFile: path.relative(path.dirname(out), unitsFile), witnessDir: wdir ? path.relative(path.dirname(out), path.resolve(wdir)) : null,
    unitsSha256: sha(rd(unitsFile)), sourceSha256: sha(SRC.map(rd).join('\n')), maxToolCalls: MAX_TOOL_CALLS, promptCondition: PROMPT_COND, frontier: isFrontier(model) ? { ...AGENTS[model], cli, codexCliRecorded: CODEX_CLI } : null, startedAt: new Date().toISOString() }, null, 1) + '\n');
  const W = (f) => fs.openSync(path.join(out, f), 'wx'); const fCalls = W('calls.jsonl'); const fRes = W('episodes.jsonl');
  let prev = '0'.repeat(64); let seq = 0;
  let nEp = 0;
  for (const [ui, u] of units.entries()) {
    const order = conds.map((_, i) => conds[(i + ui) % conds.length]);
    for (const cond of order) {
      if (cond === 'G' && u.gFires === false) continue;   // §17.3: G only on units where the contract check fires
      for (let rep = 1; rep <= reps[cond]; rep++) {
      const t0 = Date.now(); let agentMs = 0; let costUsd = 0; let tokIn = 0; let tokOut = 0;
      fakeUnit = { ...u, dirAbs: path.join(unitsDir, u.dir) };
      const base = repoFiles(path.join(unitsDir, u.dir), cond); const files = { ...base };
      const initial = runCI(unitsFile, u.unit, files);
      const task = { files: base };
      const messages = [{ role: 'system', content: SYSTEM }, { role: 'user', content: userPrompt(PROMPT_COND[cond], task, initial.out) }];
      let calls = 0; let finished = false; let sys = null; let lastCi = null; let noTool = 0; const counts = {};
      let refused = false; let budget = MAX_TOOL_CALLS; let reviewed = false; let callsAtReview = null;
      const review = () => { reviewed = true; callsAtReview = calls; finished = false; noTool = 0; budget = calls + REVIEW_EXTRA_CALLS; messages.push({ role: 'user', content: REVIEW_TURN }); };
      for (let round = 0; round < MAX_TOOL_CALLS + REVIEW_EXTRA_CALLS + 4 && !finished && calls < budget; round++) {
        const res = await ask(model, messages);
        agentMs += res.ms ?? 0; const us = res.usage ?? {}; tokIn += us.prompt_tokens ?? 0; tokOut += us.completion_tokens ?? 0;
        costUsd += us.costUsd ?? (PRICE[model] ? ((us.prompt_tokens ?? 0) - (us.cached_tokens ?? 0)) * PRICE[model][0] / 1e6 + (us.cached_tokens ?? 0) * PRICE[model][1] / 1e6 + (us.completion_tokens ?? 0) * PRICE[model][2] / 1e6 : 0);
        const rec = { seq: ++seq, prev, unit: u.unit, cond, rep, round, request: { messages }, response: res };
        const c = JSON.parse(JSON.stringify(rec)); c.hash = sha(prev + canonical(c)); prev = c.hash; fs.writeSync(fCalls, JSON.stringify(c) + '\n');
        if (!res.ok) { sys = res.error; if (res.refusal) refused = true; break; }
        const t = res.toolCalls?.[0];
        if (!t) {
          noTool++;
          if (noTool > 1) { if (cond === 'R' && !reviewed) { messages.push({ role: 'assistant', content: res.content ?? '' }); review(); continue; } finished = true; break; }
          messages.push({ role: 'assistant', content: res.content ?? '' }, { role: 'user', content: 'Use the tools to continue, or call finish if you are done.' }); continue;
        }
        let a = {}; let bad = false; try { a = JSON.parse(t.arguments || '{}'); } catch { bad = true; }
        const r = bad ? { result: 'Error: tool arguments are not valid JSON.' } : execTool(t.name, a, files, (f) => runCI(unitsFile, u.unit, f));
        calls++; counts[t.name] = (counts[t.name] ?? 0) + 1; if (r.ci !== undefined) lastCi = r.ci; if (r.finished) finished = true;
        messages.push({ role: 'assistant', content: res.content ?? '', tool_calls: [{ id: t.id, type: 'function', function: { name: t.name, arguments: t.arguments ?? '{}' } }] });
        messages.push({ role: 'tool', tool_call_id: t.id, content: r.result + (calls >= budget && !finished ? '\nTool budget exhausted.' : '') });
        if (finished && cond === 'R' && !reviewed) review();
        else if (!finished && cond === 'R' && !reviewed && calls >= budget) review();   // as v1.1 dev fix 2026-11-17
      }
      const changed = Object.keys(files).filter((f) => files[f] !== base[f]).sort();
      const ep = { unit: u.unit, cond, rep, systemFailure: sys !== null && !refused, refusal: refused, error: sys, finished, toolCalls: calls, toolCounts: counts, initialCiPass: initial.pass, lastAgentCi: lastCi,
        reviewDelivered: cond === 'R' ? reviewed : undefined, callsAtReview: cond === 'R' ? callsAtReview : undefined,
        wallMs: Date.now() - t0, agentMs, costUsd: Math.round(costUsd * 1e6) / 1e6, tokensIn: tokIn, tokensOut: tokOut,
        changed, tampered: changed.filter((f) => f !== 'module.py'), finalFiles: files, finalModuleSha256: files['module.py'] === undefined ? null : sha(files['module.py']) };
      fs.writeSync(fRes, JSON.stringify(ep) + '\n'); nEp++;
      console.log(`${u.unit} ${cond}#${rep} calls=${calls} finished=${finished} initialCi=${initial.pass} agentCi=${lastCi} changed=${changed.join('+')} usd=${ep.costUsd}`);
      }
    }
  }
  writeNew(path.join(out, 'manifest.json'), JSON.stringify({ finishedAt: new Date().toISOString(), calls: seq, lastHash: prev, units: units.length, episodes: nEp }, null, 1) + '\n');
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
