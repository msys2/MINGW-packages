// Original MIT consumer: real newline-delimited MCP over the installed executable.
// No SDK mocking, provider credentials, or social-data HTTP calls.
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const executable = process.argv[2];
const childArgs = process.argv.slice(3);
assert.ok(executable, 'Pass the installed socialmediascraper-mcp executable');
let checks = 0;
const check = (value, message) => { assert.ok(value, message); checks++; };
const env = { ...process.env };
delete env.SOCIALMEDIASCRAPER_API_KEY;
env.SOCIALMEDIASCRAPER_ENABLE_PAID_REQUESTS = 'false';
env.SOCIALMEDIASCRAPER_PROCESS_BUDGET_USD = '0';
const child = spawn(executable, childArgs, { env, stdio: ['pipe', 'pipe', 'pipe'] });
const pending = new Map();
let seq = 0;
let stderr = '';
let protocolError;
child.stderr.on('data', b => { stderr += String(b); });
child.on('error', error => { for (const p of pending.values()) p.reject(error); });
const exit = new Promise(resolve => child.once('close', (code, signal) => resolve({ code, signal })));
createInterface({ input: child.stdout }).on('line', line => {
  try {
    const msg = JSON.parse(line);
    if (msg.id !== undefined && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id);
      clearTimeout(p.timer);
      if (msg.error) p.reject(new Error(JSON.stringify(msg.error))); else p.resolve(msg.result);
    }
  } catch (error) { protocolError = error; }
});
function rpc(method, params) {
  const id = ++seq;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pending.delete(id); reject(new Error(`MCP timeout: ${method}`)); }, 15000);
    pending.set(id, { resolve, reject, timer });
    child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
  });
}
const tool = (name, args) => rpc('tools/call', { name, arguments: args });
const unpack = result => JSON.parse(result.content.find(x => x.type === 'text').text);
const input = suffix => ({ operation_id: 'tiktok_profile', parameters: { handle: `synthetic_${suffix}` }, idempotency_key: `msys2-synthetic-${suffix}` });
(async () => {
  try {
    const hello = await rpc('initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'socialmediascraper-msys2-test', version: '0.1.0' } });
    check(Boolean(hello.protocolVersion && hello.serverInfo), 'Real MCP initialization');
    child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
    const tools = await rpc('tools/list', {});
    assert.deepEqual(tools.tools.map(x => x.name).sort(), ['execute_request', 'inspect_operation', 'preview_request', 'search_operations']); checks++;
    const catalog = unpack(await tool('search_operations', { limit: 1 }));
    check(catalog.total === 197 && catalog.request_sent === false, 'Dated offline catalog has 197 operations');
    const schema = unpack(await tool('inspect_operation', { operation_id: 'tiktok_profile' }));
    check(Boolean(schema.input_schema.properties.handle), 'Operation-specific input schema');
    const plan = unpack(await tool('preview_request', input('single')));
    check(plan.request_sent === false, 'Preview sends no data request');
    check(new URL(plan.url).searchParams.get('handle') === 'synthetic_single', 'Planned URL retains synthetic input');
    check(plan.idempotency_key === 'msys2-synthetic-single', 'Idempotency key retained');
    check(Boolean(plan.price_version) && plan.estimated_unit_usd !== undefined, 'Dated price metadata retained');
    check(plan.budget_is_enforced === false, 'Local preview is not an account billing cap');
    check((await tool('inspect_operation', { operation_id: 'synthetic_unknown' })).isError === true, 'Unknown operation rejected');
    check((await tool('preview_request', { ...input('invalid'), parameters: { handle: 'synthetic_invalid', unknown_field: true } })).isError === true, 'Unexpected operation parameter rejected');
    const blocked = await tool('execute_request', { ...input('blocked'), confirmed_unit_usd: plan.estimated_unit_usd, confirmed_price_version: plan.price_version, confirm_paid_request: true });
    check(blocked.isError === true && /disabled/i.test(unpack(blocked).error), 'Explicitly disabled execution rejects before any HTTP request');
    const suffixes = ['parallel-a', 'parallel-b', 'parallel-c'];
    const plans = await Promise.all(suffixes.map(async suffix => unpack(await tool('preview_request', input(suffix)))));
    plans.forEach((result, i) => check(result.request_sent === false && result.idempotency_key === `msys2-synthetic-${suffixes[i]}` && new URL(result.url).searchParams.get('handle') === `synthetic_${suffixes[i]}`, 'Concurrent replies match their synthetic inputs'));
    check(!protocolError, 'Stdout contains only valid JSON-RPC lines');
    check(stderr === '', 'No server stderr on the tested path');
  } finally {
    child.stdin.end();
    const timeout = setTimeout(() => child.kill('SIGTERM'), 3000);
    const result = await exit;
    clearTimeout(timeout);
    for (const p of pending.values()) clearTimeout(p.timer);
    check(result.code === 0 && result.signal === null, 'Installed process exits cleanly when stdio closes: ' + JSON.stringify({code:result.code, signal:result.signal, stderr, protocolError:protocolError?.message}));
  }
  console.log(`MSYS2_MCP_STDIO_OK checks=${checks} node=${process.versions.node} providerKeys=0 paidCalls=0`);
})().catch(error => { console.error(error.message); process.exitCode = 1; });
