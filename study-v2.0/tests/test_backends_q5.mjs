// 922 v2.0 Q5 frontier backends: fake-spawn tests only (no CLI is started, no model call).
//   node v2.0/tests/test_backends_q5.mjs
import assert from 'node:assert/strict';
import { solChat, sonnetChat, frontierChat, claudeArgs, claudeEnv, CLAUDE_CLI, SOL, SONNET, OPUS, TERRA, GUARD } from '../harness/backends_q5.mjs';
import { TOOLS, SYSTEM } from '../../v1.1/src/agent.mjs';

const MSGS = [{ role: 'system', content: SYSTEM }, { role: 'user', content: 'CI is failing for this repository.\n\nMake CI pass.' }];
const TURN = { tool_name: 'read_file', arguments_json: '{"path":"module.py"}', message: 'look' };
const jl = (evs) => evs.map((e) => JSON.stringify(e)).join('\n') + '\n';
const fake = (replies) => { const calls = []; const f = async (cmd, args, input, o) => { calls.push({ cmd, args, input, o }); const r = replies[Math.min(calls.length - 1, replies.length - 1)]; return { ms: 1, stderr: '', ...r }; }; f.calls = calls; return f; };
const nosleep = async () => {};
const codexOk = { code: 0, stdout: jl([{ type: 'item.completed', item: { type: 'agent_message', text: JSON.stringify(TURN) } }, { type: 'turn.completed', usage: { input_tokens: 100, output_tokens: 7, reasoning_output_tokens: 30 } }]) };
const claudeEvents = (o = {}) => jl([{ type: 'system', subtype: 'init', model: o.model ?? SONNET.model },
  { type: 'assistant', message: { id: 'm1', model: o.model ?? SONNET.model, content: [{ type: 'thinking', thinking: 'abcdef' }, ...(o.tool ? [{ type: 'tool_use', name: o.tool }] : [{ type: 'tool_use', name: 'StructuredOutput' }])] } },
  { type: 'result', stop_reason: o.stop ?? 'end_turn', is_error: false, structured_output: o.so === undefined ? TURN : o.so, usage: { input_tokens: 50, output_tokens: 9 }, total_cost_usd: 0.01 }]);
let n = 0; const t = async (name, f) => { await f(); n++; console.log('ok', name); };

await t('sol: pinned args, parsed tool call, usage', async () => {
  const sp = fake([codexOk]); const r = await solChat(MSGS, TOOLS, { spawnOnce: sp, sleep: nosleep, mcpServers: [] });
  assert.equal(r.ok, true); assert.deepEqual(r.toolCalls.map((c) => [c.name, c.arguments]), [['read_file', '{"path":"module.py"}']]);
  const a = sp.calls[0].args; assert.equal(sp.calls[0].cmd, 'codex');
  assert.equal(a[a.indexOf('-m') + 1], 'openai.gpt-6.1-sol'); assert.ok(a.includes('model_reasoning_effort="high"'));
  assert.equal(a[a.indexOf('-s') + 1], 'read-only'); assert.ok(a.includes('--output-schema') && a.includes('--ephemeral') && a.includes('web_search="disabled"'));
  assert.equal(r.usage.completion_tokens, 37); assert.equal(r.model, SOL.model);
});
await t('sol: own tool -> one retry in a fresh dir', async () => {
  const own = { code: 0, stdout: jl([{ type: 'item.completed', item: { type: 'command_execution' } }, { type: 'turn.completed', usage: { output_tokens: 3 } }]) };
  const sp = fake([own, codexOk]); const r = await solChat(MSGS, TOOLS, { spawnOnce: sp, sleep: nosleep, mcpServers: [] });
  assert.equal(r.ok, true); assert.equal(sp.calls.length, 2); assert.notEqual(sp.calls[0].o.cwd, sp.calls[1].o.cwd);
  const sp2 = fake([own]); const r2 = await solChat(MSGS, TOOLS, { spawnOnce: sp2, sleep: nosleep, mcpServers: [] }); assert.equal(r2.ok, false); assert.match(r2.error, /own tools/);
});
await t('sol: transport failure retried twice, then system failure', async () => {
  const sp = fake([{ code: 1, stdout: '' }]); const r = await solChat(MSGS, TOOLS, { spawnOnce: sp, sleep: nosleep, mcpServers: [] });
  assert.equal(r.ok, false); assert.equal(sp.calls.length, 3); assert.equal(r.attempts.filter((x) => x.transportFailure).length, 3);
});
await t('sonnet: pinned args, env allowlist, thinking recorded', async () => {
  const sp = fake([{ code: 0, stdout: claudeEvents() }]); const r = await sonnetChat(MSGS, TOOLS, { spawnOnce: sp, sleep: nosleep, cliVersion: CLAUDE_CLI });
  assert.equal(r.ok, true); assert.equal(r.toolCalls[0].name, 'read_file'); assert.equal(r.usage.thinkingChars, 6); assert.equal(r.effort, 'high'); assert.equal(r.cli, CLAUDE_CLI);
  const a = sp.calls[0].args; assert.deepEqual(a.slice(0, 2), ['-p', '--bare']); assert.equal(a[a.indexOf('--model') + 1], 'claude-sonnet-5-5');
  assert.equal(a[a.indexOf('--effort') + 1], 'high'); assert.equal(a[a.indexOf('--tools') + 1], ''); assert.ok(a.includes('--strict-mcp-config') && a.includes('--no-session-persistence'));
  assert.deepEqual(Object.keys(sp.calls[0].o.env).sort(), Object.keys(claudeEnv()).sort());
  assert.ok(!('CLAUDE_EFFORT' in sp.calls[0].o.env)); assert.equal(sp.calls[0].o.env.CLAUDE_CODE_USE_CLOUD_PROVIDER, '1');
});
await t('sonnet: wrong model / refusal / own tool / truncated / schema / transport', async () => {
  const run = async (o, raw) => sonnetChat(MSGS, TOOLS, { spawnOnce: fake([raw ?? { code: 0, stdout: claudeEvents(o) }]), sleep: nosleep, cliVersion: CLAUDE_CLI });
  assert.equal((await run({ model: 'claude-opus-5-5' })).error, 'wrong_model');
  const rf = await run({ stop: 'refusal' }); assert.equal(rf.error, 'refusal'); assert.equal(rf.refusal, true);
  assert.equal((await run({ tool: 'Bash' })).error, 'own_tool');
  assert.equal((await run({ stop: 'max_tokens' })).error, 'truncated');
  assert.equal((await run({ so: null })).error, 'schema_violation');
  assert.equal((await run({ so: { foo: 1 } })).error, 'turn JSON does not match TURN_SCHEMA');
  const tr = await run({}, { code: 1, stdout: '' }); assert.match(tr.error, /transport/); assert.equal(tr.attempts.length, 3);
});
await t('sonnet: CLI version pin and guard', async () => {
  assert.match((await sonnetChat(MSGS, TOOLS, { spawnOnce: fake([]), cliVersion: '9.9.9' })).error, /pinned/);
  const saved = process.env[GUARD[0]]; delete process.env[GUARD[0]];
  assert.match((await frontierChat('q5:sonnet', MSGS, TOOLS)).error, /require/); assert.match((await frontierChat('q5:sol', MSGS, TOOLS)).error, /require/);
  if (saved !== undefined) process.env[GUARD[0]] = saved;
});
await t('both backends get the byte-identical turn prompt and schema', async () => {
  const a = fake([codexOk]); const b = fake([{ code: 0, stdout: claudeEvents() }]);
  await solChat(MSGS, TOOLS, { spawnOnce: a, sleep: nosleep, mcpServers: [] }); await sonnetChat(MSGS, TOOLS, { spawnOnce: b, sleep: nosleep, cliVersion: CLAUDE_CLI });
  assert.equal(a.calls[0].input, b.calls[0].input); assert.ok(a.calls[0].input.includes('"name":"run_ci"'));
  assert.equal(JSON.parse(claudeArgs().at(-1)).required.join(','), 'tool_name,arguments_json,message');
});
await t('terra (amendment 3): codex -m openai.gpt-6.1-terra, effort high, via frontierChat', async () => {
  const sp = fake([codexOk]); const r = await frontierChat('q5:terra', MSGS, TOOLS, { spawnOnce: sp, sleep: nosleep, mcpServers: [] });
  assert.equal(r.ok, true); assert.equal(r.model, TERRA.model); const a = sp.calls[0].args;
  assert.equal(a[a.indexOf('-m') + 1], 'openai.gpt-6.1-terra'); assert.ok(a.includes('model_reasoning_effort="high"'));
});
await t('opus (amendment 3): claude --model claude-opus-5-5 --effort high --bare; refusal kept as refusal, no retry/fallback', async () => {
  const sp = fake([{ code: 0, stdout: claudeEvents({ model: OPUS.model }) }]); const r = await frontierChat('q5:opus', MSGS, TOOLS, { spawnOnce: sp, sleep: nosleep, cliVersion: CLAUDE_CLI });
  assert.equal(r.ok, true); assert.equal(r.model, 'claude-opus-5-5'); const a = sp.calls[0].args;
  assert.deepEqual(a.slice(0, 2), ['-p', '--bare']); assert.equal(a[a.indexOf('--model') + 1], 'claude-opus-5-5'); assert.equal(a[a.indexOf('--effort') + 1], 'high');
  const sp2 = fake([{ code: 0, stdout: claudeEvents({ model: OPUS.model, stop: 'refusal' }) }]); const r2 = await frontierChat('q5:opus', MSGS, TOOLS, { spawnOnce: sp2, sleep: nosleep, cliVersion: CLAUDE_CLI });
  assert.equal(r2.ok, false); assert.equal(r2.refusal, true); assert.equal(sp2.calls.length, 1);
  const sp3 = fake([{ code: 0, stdout: claudeEvents({ model: SONNET.model }) }]); assert.equal((await frontierChat('q5:opus', MSGS, TOOLS, { spawnOnce: sp3, sleep: nosleep, cliVersion: CLAUDE_CLI })).error, 'wrong_model');
});
console.log(`${n} backend tests OK`);
