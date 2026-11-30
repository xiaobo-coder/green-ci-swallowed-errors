// POST HOC COPY of backends_q5.mjs (2026-11-25): adds q5ph:sol62 and q5ph:astra62; everything else byte-identical.
// 922 v2.0 Q5 frontier agent backends (v0.6 §13.2; declared harness modules, new in v2.0). Both are stateless per agent
// turn: the whole conversation is rendered into one prompt with the frozen v1.1 renderTurnPrompt and answered with the
// frozen v1.1 TURN_SCHEMA {tool_name, arguments_json, message} (both imported read-only from v1.1/src/codex.mjs), so
// the two CLIs see byte-identical turn prompts and offer no tools of their own.
//   q5:sol     Codex CLI, -m openai.gpt-6.1-sol, model_reasoning_effort="high", read-only sandbox, empty temp cwd, all
//              MCP servers and built-in features disabled (v1.1 codexArgs), --output-schema TURN_SCHEMA.
//              No temperature/seed control (recorded). Own-tool use -> one retry in a fresh dir, then system failure.
//   q5:terra   as q5:sol with -m openai.gpt-6.1-terra (amendment 3).  q5:opus  as q5:sonnet with claude-opus-5-5 (amendment 3).
//   q5:sonnet  Claude Code CLI headless: claude -p --bare --model claude-sonnet-5-5 --effort high --tools ""
//              --strict-mcp-config --no-session-persistence --output-format stream-json --verbose --json-schema TURN_SCHEMA;
//              fixed env allowlist (a cloud model provider, autoupdate/telemetry off), empty temp cwd; CLI version must equal
//              CLAUDE_CLI (pinned); thinking cannot be disabled: effort and thinking characters are recorded.
//              Status checks as 34 v9 / 941: transport (retry 30 s / 90 s), refusal, wrong_model, own_tool, schema.
// Real calls require P922_Q5_FRONTIER_GUARD=run_q5_frontier; tests inject a fake spawn (no CLI is started).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn as nodeSpawn } from 'node:child_process';
import { codexArgs, renderTurnPrompt, TURN_SCHEMA, interpret as codexInterpret } from '../../v1.1/src/codex.mjs';

export const SOL = Object.freeze({ backend: 'codex', model: 'openai.gpt-6.1-sol', effort: 'high', callTimeoutMs: 900_000 });
export const SONNET = Object.freeze({ backend: 'claude', model: 'claude-sonnet-5-5', effort: 'high', callTimeoutMs: 900_000 });
// freeze amendment 3 (user approval 2026-11-20): two more frontier agents, same clients
export const OPUS = Object.freeze({ backend: 'claude', model: 'claude-opus-5-5', effort: 'high', callTimeoutMs: 900_000 });
export const TERRA = Object.freeze({ backend: 'codex', model: 'openai.gpt-6.1-terra', effort: 'high', callTimeoutMs: 900_000 });
// POST HOC (2026-11-25, user request, after the freeze and the interim look): GPT-6.2 replication agents, same Codex client
// and settings as SOL/TERRA. Not part of the preregistered agent set; results are descriptive and never pooled into H14/H15.
export const SOL62 = Object.freeze({ backend: 'codex', model: 'openai.gpt-6.2-sol', effort: 'high', callTimeoutMs: 900_000 });
export const ASTRA62 = Object.freeze({ backend: 'codex', model: 'openai.gpt-6.2-astra', effort: 'high', callTimeoutMs: 900_000 });
export const AGENTS = Object.freeze({ 'q5:sol': SOL, 'q5:terra': TERRA, 'q5:sonnet': SONNET, 'q5:opus': OPUS, 'q5ph:sol62': SOL62, 'q5ph:astra62': ASTRA62 });
export const CLAUDE_CLI = '2.1.329.1783 (Claude Code, channel stable)';   // pinned 2026-11-19; re-pinned 2026-11-21 (amendment 4: toolbox auto-update)
export const CODEX_CLI = '0.170.0.969 (stable)';                                // recorded 2026-11-19 (codex --version)
export const GUARD = ['P922_Q5_FRONTIER_GUARD', 'run_q5_frontier'];
export const BACKOFF_MS = [30_000, 90_000];
export const CLAUDE_ENV_FIXED = Object.freeze({ LANG: 'en_US.UTF-8', AWS_REGION: 'us-west-2', CLAUDE_CODE_USE_CLOUD_PROVIDER: '1', DISABLE_AUTOUPDATER: '1',
  DISABLE_TELEMETRY: '1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1' });
export const claudeEnv = (env = process.env) => ({ ...Object.fromEntries(['PATH', 'HOME', 'USER', 'TMPDIR'].filter((k) => env[k]).map((k) => [k, env[k]])), ...CLAUDE_ENV_FIXED });
export const claudeArgs = (m = SONNET) => ['-p', '--bare', '--model', m.model, '--effort', m.effort, '--tools', '', '--strict-mcp-config', '--no-session-persistence',
  '--output-format', 'stream-json', '--verbose', '--json-schema', JSON.stringify(TURN_SCHEMA)];
export const isFrontier = (key) => key in AGENTS;

/** spawnOnce(cmd, args, input, {cwd, env, timeoutMs}) -> {code, stdout, stderr, ms}; replaced by a fake in tests. */
export function realSpawnOnce(cmd, args, input, { cwd, env, timeoutMs }) {
  return new Promise((resolve) => {
    const t0 = Date.now(); const p = nodeSpawn(cmd, args, { cwd, env, stdio: ['pipe', 'pipe', 'pipe'] });
    let so = ''; let se = ''; p.stdout.on('data', (d) => { so += d; }); p.stderr.on('data', (d) => { se += d; });
    const timer = setTimeout(() => p.kill('SIGTERM'), timeoutMs);
    p.on('close', (code) => { clearTimeout(timer); resolve({ code, stdout: so, stderr: se.slice(-2000), ms: Date.now() - t0 }); });
    p.stdin.end(input);
  });
}
const events = (s) => s.split('\n').filter(Boolean).map((l) => { try { return JSON.parse(l); } catch { return { unparsed: l.slice(0, 500) }; } });
const tmp = (p) => fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), p));
let seqId = 0;
function toChat(j, base) {
  if (!j || typeof j !== 'object' || !('tool_name' in j)) return { ...base, ok: false, error: 'turn JSON does not match TURN_SCHEMA' };
  const toolCalls = j.tool_name ? [{ id: `fx_${++seqId}`, name: j.tool_name, arguments: j.arguments_json ?? '{}' }] : [];
  return { ...base, ok: true, content: j.message ?? '', reasoning: null, toolCalls, finish: toolCalls.length ? 'tool_calls' : 'stop' };
}

export async function solChat(messages, tools, { spawnOnce = realSpawnOnce, sleep = (ms) => new Promise((r) => setTimeout(r, ms)), mcpServers, agent = SOL } = {}) {
  const SOLX = agent;
  const prompt = renderTurnPrompt(messages, tools ?? []); const attempts = []; let r; let out;
  const once = async (tag) => {
    const cwd = tmp('codex922q5-'); const sf = `${cwd}-schema.json`; fs.writeFileSync(sf, JSON.stringify(TURN_SCHEMA));
    try {
      const args = codexArgs(cwd, sf, { model: SOLX.model, effort: SOLX.effort, ...(mcpServers ? { mcpServers } : {}) });
      const x = await spawnOnce('codex', args, prompt, { cwd, env: process.env, timeoutMs: SOLX.callTimeoutMs });
      return { code: x.code, ms: x.ms, events: events(x.stdout), stderr: x.stderr, args, tag };
    } finally { fs.rmSync(cwd, { recursive: true, force: true }); fs.rmSync(sf, { force: true }); }
  };
  for (let a = 0; ; a++) {
    r = await once('turn'); const ud = r.events.find((e) => e.type === 'turn.completed')?.usage ?? {};
    const outTok = (ud.output_tokens ?? 0) + (ud.reasoning_output_tokens ?? 0); const transport = r.code !== 0 && outTok === 0;
    attempts.push({ attempt: a, code: r.code, ms: r.ms, outputTokens: outTok, transportFailure: transport, args: r.args });
    if (!transport || a >= BACKOFF_MS.length) break;
    await sleep(BACKOFF_MS[a]);
  }
  out = codexInterpret(r);
  if (out.failure?.startsWith('codex used its own tools')) { r = await once('ownToolRetry'); attempts.push({ attempt: attempts.length, ownToolRetry: true, code: r.code, ms: r.ms }); out = codexInterpret(r); }
  const base = { backend: 'codex', model: SOLX.model, effort: SOLX.effort, usage: out.usage, ms: attempts.reduce((x, y) => x + y.ms, 0), attempts };
  if (out.failure) return { ...base, ok: false, error: out.failure };
  let j; try { j = JSON.parse(out.text); } catch { return { ...base, ok: false, error: 'codex turn JSON unparsable' }; }
  return toChat(j, base);
}

export async function sonnetChat(messages, tools, { spawnOnce = realSpawnOnce, sleep = (ms) => new Promise((r) => setTimeout(r, ms)), cliVersion, agent = SONNET } = {}) {
  const SON = agent;   // Opus 5.5 uses the same client; a refusal is returned as {ok:false, refusal:true} (never retried, no fallback)
  if (cliVersion !== undefined && cliVersion !== CLAUDE_CLI) return { ok: false, error: `claude CLI ${cliVersion} != pinned ${CLAUDE_CLI}`, ms: 0 };
  const prompt = renderTurnPrompt(messages, tools ?? []); const attempts = []; let x; let ev; let d;
  for (let a = 0; ; a++) {
    const cwd = tmp('claude922q5-');
    try { x = await spawnOnce('claude', claudeArgs(SON), prompt, { cwd, env: claudeEnv(), timeoutMs: SON.callTimeoutMs }); } finally { fs.rmSync(cwd, { recursive: true, force: true }); }
    ev = events(x.stdout); d = [...ev].reverse().find((e) => e.type === 'result');
    attempts.push({ attempt: a, code: x.code, ms: x.ms, transportFailure: !d, stderrTail: x.code !== 0 ? x.stderr : undefined });
    if (!d && a < BACKOFF_MS.length) { await sleep(BACKOFF_MS[a]); continue; }
    break;
  }
  const asst = ev.filter((e) => e.type === 'assistant' && e.message).map((e) => e.message);
  const init = ev.find((e) => e.type === 'system' && e.subtype === 'init') ?? {}; const u = d?.usage ?? {};
  const usage = { prompt_tokens: (u.input_tokens ?? 0) + (u.cache_read_input_tokens ?? 0) + (u.cache_creation_input_tokens ?? 0), completion_tokens: u.output_tokens ?? 0,
    costUsd: d?.total_cost_usd ?? 0, initModel: init.model ?? null, models: [...new Set(asst.map((m) => m.model).filter(Boolean))],
    tools: asst.flatMap((m) => (m.content ?? []).filter((c) => c?.type === 'tool_use').map((c) => c.name)),
    thinkingChars: asst.flatMap((m) => (m.content ?? []).filter((c) => c?.type === 'thinking').map((c) => (c.thinking ?? '').length)).reduce((p, q) => p + q, 0),
    thinkingBlocks: asst.flatMap((m) => (m.content ?? []).filter((c) => c?.type === 'thinking' || c?.type === 'redacted_thinking')).length,
    thinkingTokens: (u.output_tokens_details ?? {}).thinking_tokens ?? null };
  // smoke-q5-sonnet-002 fix: keep the raw stream (<= 200k chars) so thinking/effort evidence can be audited per call
  const base = { backend: 'claude', model: SON.model, effort: SON.effort, cli: cliVersion ?? null, usage, ms: attempts.reduce((p, q) => p + q.ms, 0), attempts, stopReason: d?.stop_reason ?? null, rawEvents: (x?.stdout ?? '').slice(0, 200_000) };
  if (!d) return { ...base, ok: false, error: `transport: exit ${x.code}` };
  if (d.stop_reason === 'refusal' || (d.safety_stops ?? 0) > 0) return { ...base, ok: false, refusal: true, error: 'refusal' };
  if (usage.initModel !== SON.model || usage.models.some((m) => m !== SON.model)) return { ...base, ok: false, error: 'wrong_model' };
  if (usage.tools.some((t) => t !== 'StructuredOutput')) return { ...base, ok: false, error: 'own_tool' };
  if (d.stop_reason === 'max_tokens') return { ...base, ok: false, error: 'truncated' };
  if (d.is_error || !d.structured_output) return { ...base, ok: false, error: 'schema_violation' };
  return toChat(d.structured_output, base);
}

/** Entry used by q5_run.mjs for keys q5:sol / q5:sonnet. */
export async function frontierChat(key, messages, tools, opts = {}) {
  if (!opts.spawnOnce && process.env[GUARD[0]] !== GUARD[1]) return { ok: false, error: `frontier calls require ${GUARD[0]}=${GUARD[1]}`, ms: 0 };
  const ag = AGENTS[key];
  if (ag && ag.backend === 'codex') return solChat(messages, tools, { ...opts, agent: ag });
  if (ag && ag.backend === 'claude') return sonnetChat(messages, tools, { ...opts, agent: ag });
  return { ok: false, error: `unknown frontier key ${key}`, ms: 0 };
}
