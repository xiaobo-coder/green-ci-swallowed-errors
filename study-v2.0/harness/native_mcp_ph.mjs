// POST HOC (2026-11-25): MCP stdio server that gives a native CLI agent loop (Codex CLI, Claude Code) exactly the frozen
// Q5 tools: read_file, write_file, run_ci, finish (v1.1 agent.mjs TOOLS + execTool, imported read-only). Files live in a
// JSON state file on the host; nothing the model writes is executed on the host. run_ci uses the frozen runCI
// (harness/q5_ci.py -> hardened container, --network none, shadow mounts). The frozen tool budget (12 calls) is enforced.
// Usage (spawned by the CLI): node native_mcp_ph.mjs --state STATE.json
import fs from 'node:fs';
import { TOOLS, execTool, MAX_TOOL_CALLS } from '../../v1.1/src/agent.mjs';
import { runCI } from './q5_run.mjs';

const stateFile = process.argv[process.argv.indexOf('--state') + 1];
const load = () => JSON.parse(fs.readFileSync(stateFile, 'utf8'));
const save = (s) => { fs.writeFileSync(stateFile + '.tmp', JSON.stringify(s)); fs.renameSync(stateFile + '.tmp', stateFile); };
const TOOL_LIST = TOOLS.map((t) => ({ name: t.function.name, description: t.function.description, inputSchema: t.function.parameters }));

function handle(msg) {
  const { id, method, params } = msg;
  if (method === 'initialize') return { id, result: { protocolVersion: params?.protocolVersion ?? '2025-06-18', capabilities: { tools: {} }, serverInfo: { name: 'sbx', version: '1.0.0' } } };
  if (method === 'tools/list') return { id, result: { tools: TOOL_LIST } };
  if (method === 'tools/call') {
    const s = load(); const name = params?.name; const args = params?.arguments ?? {};
    let text;
    if (s.finished) text = 'Error: finish was already called.';
    else if (s.calls >= MAX_TOOL_CALLS) text = 'Tool budget exhausted.';
    else {
      const r = execTool(name, args, s.files, (f) => runCI(s.unitsFile, s.unit, f));
      s.calls++; s.counts[name] = (s.counts[name] ?? 0) + 1;
      if (r.ci !== undefined) s.lastCi = r.ci; if (r.finished) s.finished = true;
      text = r.result + (s.calls >= MAX_TOOL_CALLS && !s.finished ? '\nTool budget exhausted.' : '');
    }
    s.log.push({ t: Date.now(), name, args: name === 'write_file' ? { path: args.path, contentChars: String(args.content ?? '').length } : args, result: text.slice(0, 400) });
    save(s);
    return { id, result: { content: [{ type: 'text', text }], isError: text.startsWith('Error') } };
  }
  if (method === 'ping') return { id, result: {} };
  if (id === undefined) return null;                      // notifications (e.g. notifications/initialized)
  return { id, error: { code: -32601, message: `method not found: ${method}` } };
}

let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (d) => {
  buf += d; let i;
  while ((i = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line) continue;
    let msg; try { msg = JSON.parse(line); } catch { continue; }
    const out = handle(msg); if (out) process.stdout.write(JSON.stringify({ jsonrpc: '2.0', ...out }) + '\n');
  }
});
