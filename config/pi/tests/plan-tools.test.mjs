import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { mkdtemp, mkdir, readFile, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { listPrototypes, savePrototype } from '../extensions/plan-tools/artifacts.ts';
import { Store, mutate } from '../extensions/plan-tools/store.ts';

const extension = fileURLToPath(new URL('../extensions/plan-tools/index.ts', import.meta.url));
async function temporary(t) {
  const dir = await mkdtemp(join(tmpdir(), 'dot-plan-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

test('interactive prototypes keep HTML intact, wrap fragments, preserve revisions and reject symlink escapes', async t => {
  const cwd = await temporary(t);
  const page = '<!doctype html><html><body><button onclick="this.remove()">Go</button></body></html>';
  const first = savePrototype(cwd, 'My UI', page);
  const second = savePrototype(cwd, 'My UI', '<h1>Two</h1>');
  assert.equal(first.filePath, '.plans/_prototypes/my-ui.html');
  assert.equal(second.filePath, '.plans/_prototypes/my-ui-2.html');
  assert.equal(await readFile(first.path, 'utf8'), page);
  assert.match(await readFile(second.path, 'utf8'), /<!doctype html>.*<h1>Two<\/h1>/);
  assert.equal(listPrototypes(cwd).length, 2);
  const other = await temporary(t);
  await symlink(cwd, join(other, '.plans'));
  assert.throws(() => savePrototype(other, 'Escape', 'no'), /directory/);
});

// Pi-Bolt's real tool validation and session API, with synthetic loopback replies.
async function fixture(t, { extra = [], opener = false } = {}) {
  const cwd = await temporary(t);
  const home = join(cwd, 'agent');
  await mkdir(home);
  const requests = [], replies = [], events = [], choices = [];
  let failure, stderr = '';
  const server = createServer(async (req, res) => {
    try {
      const data = [];
      for await (const part of req) data.push(part);
      const body = JSON.parse(Buffer.concat(data).toString());
      requests.push(body);
      const n = requests.length;
      let reply = replies.shift();
      if (typeof reply === 'function') reply = reply(body);
      assert.ok(reply, `Unexpected model request ${n}`);
      const calls = typeof reply === 'string' ? null : Array.isArray(reply) ? reply : [reply];
      const delta = calls ? { tool_calls: calls.map(({ name, args }, index) => ({
        index, id: `call_${n}_${index}`, type: 'function', function: { name, arguments: JSON.stringify(args) },
      })) } : { content: reply };
      const chunk = (delta, finish_reason) => `data: ${JSON.stringify({ id: `chatcmpl-${n}`, model: body.model, object: 'chat.completion.chunk', choices: [{ index: 0, delta, finish_reason }] })}\n\n`;
      res.writeHead(200, { 'Content-Type': 'text/event-stream' });
      res.end(chunk({ role: 'assistant', ...delta }, null) + chunk({}, calls ? 'tool_calls' : 'stop') + 'data: [DONE]\n\n');
    } catch (err) { failure = err; res.writeHead(400); res.end('fixture failure'); }
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  await writeFile(join(home, 'models.json'), JSON.stringify({ providers: { fixture: {
    api: 'openai-completions', apiKey: 'offline-fixture', baseUrl: `http://127.0.0.1:${server.address().port}/v1`,
    models: [{ id: 'original', reasoning: true }],
  } } }));
  const probe = join(home, 'probe.ts');
  await writeFile(probe, `export default function(pi) {
    pi.registerCommand('connect-test', {handler: async () => {
      pi.registerTool({name:'late_tool',label:'Late',description:'Fixture',parameters:{type:'object',properties:{}},
        execute:async()=>({content:[{type:'text',text:'ran late_tool'}]})});
      pi.setActiveTools([...pi.getActiveTools(),'late_tool']);
    }});
  }`);
  if (opener) {
    const executable = join(home, process.platform === 'darwin' ? 'open' : 'xdg-open');
    await writeFile(executable, '#!/usr/bin/env node\nrequire("node:fs").appendFileSync("opened.log", process.argv[2]+"\\n")\n', {mode:0o700});
  }
  const child = spawn(process.env.PI_BIN ?? 'pi-bolt', [
    '--mode', 'rpc', '--no-extensions', '--no-session', '--no-approve', '--no-context-files', '--no-skills', '--no-prompt-templates', '--no-mcp', '--offline',
    '--agent-dir', home, '--provider', 'fixture', '--model', 'original', '--thinking', 'medium',
    '-e', extension, '-e', probe, ...extra,
  ], { cwd, env: { ...process.env, PI_CODING_AGENT_DIR: home, PI_PLAN_NO_OPEN: opener ? '0' : '1', PATH: home + ':' + process.env.PATH, PI_OFFLINE: '1' } });
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) {
      const ended = once(child, 'exit'); child.kill(); await ended;
    }
    server.closeAllConnections(); server.close();
    if (failure) throw failure;
  });
  const send = event => child.stdin.write(JSON.stringify(event) + '\n');
  child.stderr.on('data', chunk => { stderr += chunk; });
  const lines = createInterface({ input: child.stdout });
  lines.on('line', line => {
    let event;
    try { event = JSON.parse(line); } catch { stderr += line; return; }
    events.push(event);
    if (event.type === 'extension_error') failure = Error(event.error);
    if (event.type === 'extension_ui_request' && ['select','confirm','editor','input'].includes(event.method)) {
      const choice = choices.shift();
      const value = event.options ? event.options.find(option => option.startsWith(choice)) : choice;
      if (value === undefined) failure = Error(`Unexpected prompt: ${JSON.stringify(event)}`);
      send({ type: 'extension_ui_response', id: event.id, value, cancelled: !value });
    }
  });
  const wait = (test, start = 0) => new Promise((resolve, reject) => {
    const finish = (err, result) => { clearTimeout(timer); lines.off('line', check); child.off('exit', exit); err ? reject(err) : resolve(result); };
    const exit = () => finish(Error('Pi exited: '+stderr));
    const check = () => {
      const match = events.slice(start).find(test);
      if (failure || match) finish(failure, match);
    };
    const timer = setTimeout(() => finish(failure ?? Error(`Timeout: ${stderr.slice(-500)} ${JSON.stringify(events.slice(-15).map(e=>[e.type,e.method,e.message?.role??e.message?.slice?.(0,140),e.toolName,e.statusText,e.error]))}`)), 8500);
    lines.on('line', check); child.once('exit', exit); check();
  });
  let sequence = 0;
  async function rpc(type, args={}) {
    const id = String(++sequence);
    send({ id, type, ...args });
    const r = await wait(e=>e.type==='response' && e.id===id);
    assert.equal(r.success,true,r.error);
    return r.data;
  }
  async function prompt(message, count=1) {
    let start=events.length;
    await rpc('prompt',{message});
    for (let i=0;i<count;i++) start=events.indexOf(await wait(e=>e.type==='agent_settled',start))+1;
  }
  return { events, replies, requests, choices, cwd, rpc, prompt };
}

const call = (name, args={})=>({name,args});
const preview = call('preview_prototype',{title:'Search UI',intent:'Review the search box',html:'<input name="q">'});
const names = req=>req.tools.map(t=>t.function.name);
const task = { id: 't-001', description: 'First task' };
const draft = { title: 'First plan', handoff: '# Agreed scope', tasks: [task] };
const done = { task_id: task.id, status: 'done', notes: 'Verified' };
const tools = ['preview_prototype', 'submit_plan', 'revise_plan', 'plan_status', 'set_active_plan', 'update_task', 'update_tasks', 'submit_initiative', 'initiative_status'];

test('normal conversation uses all planning tools without a model switch, execution prompt or restricted tools', async t => {
  const e = await fixture(t);
  const commands = (await e.rpc('get_commands')).commands.map(c => c.name);
  assert.deepEqual(commands.sort(), ['connect-test', 'prototypes']);
  e.replies.push(call('submit_initiative', { name: 'ui', title: 'UI', overview: '# UI' }),
    call('submit_plan', { ...draft, name: 'first', initiative: 'ui' }),
    call('submit_plan', { ...draft, name: 'second', initiative: 'ui', depends_on_plans: ['first'] }),
    call('initiative_status'), 'Waiting for approval.');
  await e.prompt('Discuss and save the plans.');
  assert.ok(tools.every(n => names(e.requests[0]).includes(n)));
  for (const n of ['suggest_plan','update_plan','update_initiative','reconcile_plans','add_task']) assert.ok(!names(e.requests[0]).includes(n));
  assert.match(JSON.stringify(e.requests.at(-1).messages), /blocked by first/);
  assert.match(JSON.stringify(e.requests[0].messages), /proactively call preview_prototype/);
  await e.prompt('/connect-test', 0);
  e.replies.push(call('set_active_plan', { plan: '.plans/first' }), call('plan_status', { plan: 'second' }),
    call('update_task', done), call('revise_plan', { plan: 'first', handoff: '# Updated' }),
    call('update_tasks', { plan: 'second', updates: [done] }), call('late_tool'), 'Done.');
  await e.prompt('Proceed.');
  assert.ok(e.requests.every(req => req.model === 'original'));
  assert.ok(names(e.requests.at(-1)).includes('late_tool'));
  assert.match(JSON.stringify(e.requests.at(-1).messages), /ran late_tool/);
  assert.deepEqual(e.events.filter(ev => ev.type === 'tool_execution_end' && ev.isError), []);
  assert.equal(await readFile(join(e.cwd, '.plans/first/HANDOFF.md'), 'utf8'), '# Updated');
  assert.match(new Store(e.cwd).initiativeStatus('ui'), /2\/2 plans done/);
});

test('CLI restrictions survive ordinary chat', async t => {
  const e = await fixture(t, {extra:['--tools','read,plan_status']});
  e.replies.push(call('plan_status'), 'Ready');
  await e.prompt('Check status');
  for (const req of e.requests) assert.deepEqual(names(req).sort(), ['plan_status','read']);
  await assert.rejects(readFile(join(e.cwd,'.plans/plans.jsonl')), /ENOENT/);
});

test('no ambiguous writes, explicit names win and disk state survives corrections, batches and revisions', async t => {
  const cwd = await temporary(t);
  for (const name of ['a','b']) mutate(cwd, s => s.submit(name, draft, false));
  const read = () => new Store(cwd);
  assert.match(mutate(cwd, s => s.update(undefined, [done])).text, /Multiple/);
  assert.throws(() => mutate(cwd, s => s.update('missing', [done])), /Not found/);
  assert.throws(() => mutate(cwd, s => s.submit('a', draft, false)), /exists/);
  assert.match(read().status('a').text, /0\/1/);
  mutate(cwd, s => s.update('.plans/a/', [done]));
  assert.match(read().status('a').text, /1\/1/);
  assert.equal(read().status().name, 'b');
  mutate(cwd, s => s.submit('a', {tasks:[task,{id:'t-002',description:'Next',depends_on:[task.id]}]}, true));
  assert.match(read().status('a').text, /1\/2 resolved[\s\S]*Verified/);
  mutate(cwd, s => s.update('a', [{task_id:'t-002',status:'blocked',notes:'Waiting'}]));
  assert.match(read().status('a').text, /blocked/);
  const report = mutate(cwd, s => s.update('a', [done,{...done,task_id:'unknown'},{task_id:'t-002',status:'skipped'}]));
  assert.match(report.text, /already done[\s\S]*not found[\s\S]*2\/2/);
  assert.match(read().status('b').text, /0\/1/);
});

// Fail one real file replacement after the preceding files have been published.
function failRename(name, run) {
  const original = fs.renameSync;
  fs.renameSync = (from, to) => {
    if (to.endsWith('/' + name)) throw Error(`Injected failure writing ${name}`);
    return original(from, to);
  };
  syncBuiltinESMExports();
  try { assert.throws(run, /Injected failure/); }
  finally { fs.renameSync = original; syncBuiltinESMExports(); }
}

test('failed creation, revision and completion leave no partial changes and can be retried', async t => {
  const cwd = await temporary(t);
  const root = join(cwd, '.plans');
  const create = () => mutate(cwd, s => s.submit('a', {...draft, initiative:'ui'}, false));
  mutate(cwd, s => s.initiative({name:'ui', title:'UI', overview:'Overview'}));
  failRename('plans.jsonl', create);
  for (const file of ['a/HANDOFF.md', 'a/tasks.jsonl', 'plans.jsonl']) {
    await assert.rejects(readFile(join(root, file)), /ENOENT/);
  }
  create();
  const snapshot = () => Promise.all(['a/HANDOFF.md','a/tasks.jsonl','plans.jsonl','initiatives.jsonl']
    .map(file => readFile(join(root, file), 'utf8')));
  const original = await snapshot();
  failRename('plans.jsonl', () => mutate(cwd, s => s.submit('a', {title:'Revised', handoff:'New text'}, true)));
  assert.deepEqual(await snapshot(), original);
  failRename('initiatives.jsonl', () => mutate(cwd, s => s.update('a', [done])));
  assert.deepEqual(await snapshot(), original);
  mutate(cwd, s => s.update('a', [done]));
  assert.match(new Store(cwd).initiativeStatus('ui'), /done.*1\/1/);
});

test('a process exit between renames is recovered after the stale writer lock is cleared', async t => {
  const cwd = await temporary(t);
  const root = join(cwd, '.plans');
  const child = spawnSync(process.execPath, ['--input-type=module', '-e', `
    import fs from 'node:fs';
    import { syncBuiltinESMExports } from 'node:module';
    import { mutate } from '${new URL('../extensions/plan-tools/store.ts', import.meta.url).href}';
    const rename = fs.renameSync;
    fs.renameSync = (from, to) => {
      if (to.endsWith('/plans.jsonl')) process.exit(83);
      rename(from, to);
    };
    syncBuiltinESMExports();
    mutate(process.cwd(), s => s.submit('a', ${JSON.stringify(draft)}, false));
  `], {cwd, encoding:'utf8'});
  assert.equal(child.status, 83, child.stderr);
  assert.throws(() => new Store(cwd), /interrupted/i);
  await rm(join(root, '.plan-tools.lock'));
  const path = join(root, 'a/HANDOFF.md');
  await writeFile(path, 'Manual change');
  const retry = () => mutate(cwd, s => s.submit('a', draft, false));
  assert.throws(retry, /conflict/i);
  assert.equal(await readFile(path,'utf8'), 'Manual change');
  await writeFile(path, draft.handoff);
  retry();
  assert.match(new Store(cwd).status('a').text, /0\/1/);
});

test('recovery validates every destination before undoing any change', async t => {
  const cwd = await temporary(t);
  const root = join(cwd, '.plans');
  mutate(cwd, s => s.submit('a', draft, false));
  const outside = join(cwd, 'HANDOFF.md');
  await writeFile(outside, 'Keep');
  await symlink(cwd, join(root, 'alias'));
  const journal = join(root, '.plan-tools.pending');
  const original = {file:'a/HANDOFF.md', before:null, after:draft.handoff};
  for (const file of ['../HANDOFF.md', 'alias/HANDOFF.md', 'a/unknown']) {
    await writeFile(journal, JSON.stringify([original, {file, before:null, after:'Keep'}]));
    assert.throws(() => mutate(cwd, s => s.update('a', [done])), /recovery path|real directory/);
    assert.equal(await readFile(outside, 'utf8'), 'Keep');
    assert.equal(await readFile(join(root, 'a/HANDOFF.md'), 'utf8'), draft.handoff);
  }
});

test('an identical task retry repairs preexisting plan and initiative drift without rewriting task data', async t => {
  const cwd = await temporary(t);
  const root = join(cwd, '.plans');
  mutate(cwd, s => s.initiative({name:'ui', title:'UI', overview:'Overview'}));
  mutate(cwd, s => s.submit('a', {...draft, initiative:'ui'}, false));
  const registry = join(root,'plans.jsonl');
  const groups = join(root,'initiatives.jsonl');
  const before = await readFile(registry);
  const beforeGroup = await readFile(groups);
  mutate(cwd, s => s.update('a', [done]));
  const tasks = await readFile(join(root,'a/tasks.jsonl'));
  await writeFile(registry, before);
  await writeFile(groups, beforeGroup);
  mutate(cwd, s => s.update('a', [{...done,notes:'retry'}]));
  assert.match(new Store(cwd).status('a').text, /\[done\] 1\/1/);
  assert.match(new Store(cwd).initiativeStatus('ui'), /\[done\]/);
  assert.deepEqual(await readFile(join(root,'a/tasks.jsonl')), tasks);
});

test('task dependencies reject indirect cycles on submit and revision, but allow shared prerequisites', async t => {
  const cwd = await temporary(t);
  const row = (id, ...depends_on) => ({id, description:id, depends_on});
  const tasks = [row('a','b'), row('b','c'), row('c','a')];
  const submit = revise => mutate(cwd, s => s.submit('a', {...draft,tasks}, revise));
  assert.throws(() => submit(false), /cycle.*a.*b.*c.*a/i);
  mutate(cwd, s => s.submit('a', {...draft,tasks:[row('a','b','c'),row('b','d'),row('c','d'),row('d')]}, false));
  const before = new Store(cwd).status('a');
  assert.throws(() => submit(true), /cycle/i);
  assert.deepEqual(new Store(cwd).status('a'), before);
});

test('plan cycles are rejected across initiatives, including forward references and revisions', async t => {
  const cwd = await temporary(t);
  for (const name of ['ui','core']) mutate(cwd, s => s.initiative({name,title:name,overview:'Overview'}));
  const save = (name, deps, revise = false) => mutate(cwd, s => s.submit(name, {
    ...draft, initiative:name === 'b' ? 'core' : 'ui', depends_on_plans:deps,
  }, revise));
  save('a',['b']);
  save('b',['c']);
  assert.throws(() => save('c',['.plans/a']), /cycle.*c.*a.*b.*c/i);
  assert.equal(new Store(cwd).plans.length, 2);
  save('c',[]);
  assert.throws(() => save('c',['a'],true), /cycle/i);
  assert.match(new Store(cwd).initiativeStatus('ui'), /c: .*ready/);
});

test('fork data keeps base commit, custom fields, deferred tasks and terminal statuses', async t => {
  const cwd = await temporary(t);
  const dir = join(cwd, '.plans/legacy');
  await mkdir(dir, {recursive:true});
  const entry = {_type:'plan', name:'legacy', title:'Legacy', status:'abandoned', reason:'changed direction'};
  await writeFile(join(dir,'../plans.jsonl'), JSON.stringify(entry)+'\n');
  const meta = {_type:'meta',plan_name:'legacy',title:'Legacy',base_commit:'abcd'};
  await writeFile(join(dir,'tasks.jsonl'), [meta,{...task,_type:'task',status:'deferred',origin:'follow-up'}].map(v=>JSON.stringify(v)).join('\n'));
  await writeFile(join(dir,'HANDOFF.md'), 'Original');
  mutate(cwd, s=>s.update('legacy',[done]));
  assert.deepEqual(new Store(cwd).plans[0], entry);
  const [m,row] = (await readFile(join(dir,'tasks.jsonl'),'utf8')).trim().split('\n').map(s=>JSON.parse(s));
  assert.deepEqual(m,meta);
  assert.equal(row.origin,'follow-up');
  assert.equal(row.notes,done.notes);
  assert.equal(await readFile(join(dir,'HANDOFF.md'),'utf8'),'Original');
});

test('explicitly attach a checklist to a Markdown-only handoff without overwriting the text', async t => {
  const cwd = await temporary(t);
  const dir = join(cwd,'.plans/local');
  await mkdir(dir,{recursive:true});
  const md = '<!-- dotfiles-plan:1 -->\n# Test\nBody';
  await writeFile(join(dir,'HANDOFF.md'),md);
  assert.throws(()=>mutate(cwd,s=>s.submit('local',draft,false)),/exists/);
  mutate(cwd,s=>s.submit('local',{tasks:[task]},true));
  assert.match(new Store(cwd).status().text,/Test/);
  assert.equal(await readFile(join(dir,'HANDOFF.md'),'utf8'),md);
});

test('initiative readiness handles missing dependencies, revisions and moves', async t => {
  const cwd = await temporary(t);
  for (const name of ['ui','core']) mutate(cwd,s=>s.initiative({name,title:name,overview:'Overview'}));
  mutate(cwd,s=>s.submit('a',{...draft,initiative:'ui',depends_on_plans:['b']},false));
  assert.match(new Store(cwd).initiativeStatus('ui'),/blocked by b/);
  mutate(cwd,s=>s.submit('b',{...draft,initiative:'core'},false));
  mutate(cwd,s=>s.update('b',[done]));
  assert.match(new Store(cwd).initiativeStatus(),/ready/);
  mutate(cwd,s=>s.submit('a',{initiative:'core'},true));
  assert.match(new Store(cwd).initiativeStatus('core'),/in-progress.*1\/2/);
  mutate(cwd,s=>s.update('a',[done]));
  assert.match(new Store(cwd).initiativeStatus('core'),/done.*2\/2/);
  assert.match(new Store(cwd).initiativeStatus('ui'),/in-progress.*0\/0/);
});

test('bad paths, symlinks, lock contention and corrupt registries fail without clobbering data', async t => {
  const cwd = await temporary(t);
  const root = join(cwd,'.plans');
  mutate(cwd,s=>s.submit('safe',draft,false));
  assert.throws(()=>mutate(cwd,s=>s.submit('../escape',draft,false)),/name/);
  assert.throws(()=>mutate(cwd,s=>s.submit('safe',{tasks:[task,task]},true)),/IDs/);
  await symlink(cwd,join(root,'alias'));
  assert.throws(()=>mutate(cwd,s=>s.submit('alias',draft,false)),/directory/);
  await writeFile(join(root,'.plan-tools.lock'),'busy');
  assert.throws(()=>mutate(cwd,s=>s.update('safe',[done])),/EEXIST/);
  await rm(join(root,'.plan-tools.lock'));
  await symlink(join(root,'safe/tasks.jsonl'),join(root,'initiatives.jsonl'));
  assert.throws(()=>mutate(cwd,s=>s.update('safe',[done])),/regular file/);
  await rm(join(root,'initiatives.jsonl'));
  await writeFile(join(root,'plans.jsonl'),'{bad json');
  assert.throws(()=>mutate(cwd,s=>s.update('safe',[done])),SyntaxError);
  assert.match(await readFile(join(root,'safe/tasks.jsonl'),'utf8'),/pending/);
});

test('preview opens each new revision and can reopen the previous interactive file', async t=>{
  const e=await fixture(t,{opener:true});
  const code = '<button onclick="this.remove()">Go</button>';
  e.replies.push(call('preview_prototype',{...preview.args,html:code}),'Review this.',preview,'Review the second draft.');
  await e.prompt('Mock up the first version');
  await e.prompt('Change it');
  e.choices.push('search-ui.html');
  await e.prompt('/prototypes',0);
  const paths=(await readFile(join(e.cwd,'opened.log'),'utf8')).trim().split('\n');
  assert.deepEqual(paths.map(name=>name.split('/').at(-1)),['search-ui.html','search-ui-2.html','search-ui.html']);
  assert.ok((await readFile(paths[0],'utf8')).includes(code));
});
