// File format and progress rules ported from pi-plan-mode and @dreki-gg/taskman.
// The files are the state. Each call reads them again, including after a session switch.
import { execFileSync } from 'node:child_process';
import { lstatSync } from 'node:fs';
import { checkReadable, text, transaction } from './transaction.ts';
import { join } from 'node:path';
import { directory, validName } from './artifacts.ts';

type Entry = {
  _type: 'plan' | 'initiative'; name: string; title: string;
  status: 'in-progress' | 'done' | 'abandoned' | 'superseded';
  created_at: string; completed_at: string | null; initiative?: string; depends_on?: string[];
};
type Meta = { _type: 'meta'; plan_name: string; title: string; created_at: string; base_commit?: string };
type TaskInput = { id: string; description: string; details?: string; depends_on?: string[] };
type Task = TaskInput & {
  _type: 'task'; status: 'pending' | 'done' | 'blocked' | 'skipped' | 'deferred';
  created_at: string; updated_at: string; notes?: string;
};
export type Changes = { title?: string; handoff?: string; tasks?: TaskInput[]; initiative?: string; depends_on_plans?: string[] };
export type Update = { task_id: string; status: 'done' | 'skipped' | 'blocked'; notes?: string };
export type Initiative = { name: string; title: string; overview: string };

function nameOf(hint: string) {
  const name = hint.trim().replace(/^\.plans\//, '').replace(/\/+$/, '');
  if (!validName(name)) throw Error('Expected a plan or initiative name, not a path.');
  return name;
}

// Only walk the affected graph. Missing plan dependencies are allowed because
// member plans can be submitted in any order, even across initiatives.
function checkCycles(kind: string, graph: Map<string, string[]>, roots: Iterable<string>) {
  const finished = new Set<string>();
  const visiting = new Set<string>();
  function visit(id: string) {
    if (finished.has(id)) return;
    if (visiting.has(id)) {
      const path = [...visiting];
      throw Error(`${kind} dependency cycle: ${[...path.slice(path.indexOf(id)), id].join(' -> ')}`);
    }
    visiting.add(id);
    for (const dependency of graph.get(id) ?? []) visit(dependency);
    visiting.delete(id);
    finished.add(id);
  }
  for (const root of roots) visit(root);
}

function rows<T>(path: string): T[] {
  return (text(path) ?? '').split('\n').filter(line => line.trim()).map(line => JSON.parse(line));
}

const jsonl = (values: object[]) => values.map(value => JSON.stringify(value)).join('\n') + '\n';
const resolved = (t: Task) => t.status === 'done' || t.status === 'skipped';
const progress = (tasks: Task[]) => `${tasks.filter(resolved).length}/${tasks.length}`;

function readTasks(dir: string, name: string) {
  const [meta, ...records] = rows<Meta | Task>(join(dir, 'tasks.jsonl'));
  const ids = new Set<string>();
  if (meta?._type !== 'meta' || meta.plan_name !== name) throw Error(`Missing or invalid task metadata for ${name}.`);
  const tasks = records.map(task => {
    if (task?._type !== 'task' || !task.id || ids.has(task.id) ||
        !['pending', 'done', 'skipped', 'blocked', 'deferred'].includes(task.status)) {
      throw Error(`Invalid or duplicate task in ${name}.`);
    }
    ids.add(task.id);
    return task;
  });
  return { meta, tasks };
}

function manifest(path: string, kind: Entry['_type']) {
  const entries = rows<Entry>(path);
  const names = new Set<string>();
  for (const e of entries) {
    if (e?._type !== kind || !validName(e.name) || names.has(e.name) ||
        !['in-progress', 'done', 'superseded', 'abandoned'].includes(e.status)) throw Error(`Invalid registry: ${path}`);
    names.add(e.name);
  }
  return entries;
}

function project(entry: Entry, complete: boolean) {
  if (entry.status === 'abandoned' || entry.status === 'superseded') return;
  entry.status = complete ? 'done' : 'in-progress';
  entry.completed_at = complete ? entry.completed_at ?? new Date().toISOString() : null;
}

function head(cwd: string) {
  try {
    return execFileSync('git', ['rev-parse', '--verify', 'HEAD'], { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], timeout: 2000 }).trim();
  } catch { return undefined; }
}

export function mutate<T>(cwd: string, change: (store: Store) => T): T {
  return transaction(cwd, () => {
    const store = new Store(cwd);
    return { result: change(store), writes: store.writes };
  });
}

export class Store {
  readonly cwd: string;
  readonly plans: Entry[];
  readonly initiatives: Entry[];
  readonly writes = new Map<string, string>();

  constructor(cwd: string) {
    this.cwd = cwd;
    const root = directory(cwd);
    if (root) checkReadable(root);
    this.plans = root ? manifest(join(root, 'plans.jsonl'), 'plan') : [];
    this.initiatives = root ? manifest(join(root, 'initiatives.jsonl'), 'initiative') : [];
  }

  private summarize(entry: Entry) {
    const dir = directory(this.cwd, entry.name);
    if (!dir || !lstatSync(join(dir, 'tasks.jsonl'), { throwIfNoEntry: false })) return 'no tasks';
    return progress(readTasks(dir, entry.name).tasks);
  }

  private select(entries: Entry[], hint?: string) {
    const open = entries.filter(e => e.status === 'in-progress');
    if (hint == null) return open.length === 1 ? open[0] : undefined;
    const name = nameOf(hint);
    const entry = entries.find(e => e.name === name);
    if (!entry) throw Error(`Not found: ${name}. In progress: ${open.map(e => e.name).join(', ') || 'none'}.`);
    return entry;
  }

  private plan(hint?: string) {
    const entry = this.select(this.plans, hint);
    if (!entry) return;
    const dir = directory(this.cwd, entry.name);
    if (!dir) throw Error(`Missing .plans/${entry.name}`);
    return { entry, dir, ...readTasks(dir, entry.name) };
  }

  status(hint?: string) {
    const plan = this.plan(hint);
    if (!plan) {
      const open = this.plans.filter(e => e.status === 'in-progress');
      const lines = open.map(e => `${this.summarize(e)} ${e.name}: ${e.title}`);
      return { text: lines.length ? `Multiple in-progress plans. Use set_active_plan or pass plan:\n${lines.join('\n')}` : 'No in-progress plan.' };
    }
    const { entry, tasks } = plan;
    const lines = tasks.map(t => `${t.id} [${t.status}] ${t.description}${t.depends_on?.length ? ` (after ${t.depends_on.join(', ')})` : ''}${t.notes ? `: ${t.notes}` : ''}`);
    return { name: entry.name, text: [`${entry.title} (${entry.name}) [${entry.status}] ${progress(tasks)} resolved`, ...lines].join('\n') };
  }

  private save(entry: Entry, dir: string, meta: Meta, tasks: Task[], prior?: string) {
    this.writes.set(join(dir, 'tasks.jsonl'), jsonl([meta, ...tasks]));
    return this.projectProgress(entry, tasks, prior);
  }

  private projectProgress(entry: Entry, tasks: Task[], prior?: string) {
    project(entry, tasks.every(resolved));
    this.writes.set(join(this.cwd, '.plans', 'plans.jsonl'), jsonl(this.plans));
    for (const group of this.initiatives) {
      if (group.name !== prior && group.name !== entry.initiative) continue;
      const members = this.plans.filter(e => e.initiative === group.name);
      const oldStatus = group.status;
      project(group, members.length > 0 && members.every(e => e.status !== 'in-progress'));
      if (oldStatus !== group.status) this.writes.set(join(this.cwd, '.plans', 'initiatives.jsonl'), jsonl(this.initiatives));
    }
    return { name: entry.name, text: `${entry.title} (.plans/${entry.name}) [${entry.status}] ${progress(tasks)} resolved.` };
  }

  submit(hint: string, input: Changes, revise: boolean) {
    const name = nameOf(hint);
    const now = new Date().toISOString();
    const dir = directory(this.cwd, name) ?? join(this.cwd, '.plans', name);
    const entry = this.plans.find(e => e.name === name);
    const handoff = join(dir, 'HANDOFF.md');
    const existing = text(handoff);
    const tracked = lstatSync(join(dir, 'tasks.jsonl'), { throwIfNoEntry: false }) !== undefined;
    if (!revise && (entry || tracked || existing !== undefined)) throw Error(`Plan ${name} exists. Use revise_plan.`);
    if (revise && !tracked && existing === undefined) throw Error(`Plan not found: ${name}`);
    if (!tracked && !input.tasks?.length) throw Error('Supply tasks when revising a Markdown-only handoff for the first time.');
    const previous = tracked ? readTasks(dir, name) : undefined;
    const title = input.title ?? previous?.meta.title ?? existing?.match(/^# (.+)$/m)?.[1] ?? name;
    const meta: Meta = previous?.meta ?? { _type: 'meta', plan_name: name, title, created_at: now, base_commit: head(this.cwd) };
    meta.title = title;
    const prev = new Map(previous?.tasks.map(t => [t.id, t]));
    const tasks = input.tasks?.map((t): Task => {
      const old = prev.get(t.id);
      return { _type: 'task', status: 'pending', created_at: now, ...old, id: t.id,
        description: t.description.slice(0, 60), details: t.details ?? old?.details ?? '', depends_on: t.depends_on, updated_at: now };
    }) ?? previous!.tasks;
    const ids = new Set(tasks.map(t => t.id));
    if (!tasks.length || ids.size !== tasks.length || tasks.some(t => !t.id.trim() || !t.description.trim() ||
      t.depends_on?.some(id => !ids.has(id)))) throw Error('Check task IDs, labels and dependencies.');
    if (input.tasks) checkCycles('Task', new Map(tasks.map(t => [t.id, t.depends_on ?? []])), ids);
    const record: Entry = entry ?? { _type: 'plan', name, title, status: 'in-progress', created_at: now, completed_at: null };
    if (!entry) this.plans.push(record);
    const prior = record.initiative;
    record.title = title;
    if (input.initiative !== undefined) record.initiative = nameOf(input.initiative);
    if (input.depends_on_plans) {
      record.depends_on = input.depends_on_plans.map(nameOf);
      checkCycles('Plan', new Map(this.plans.map(p => [p.name, p.depends_on ?? []])), [name]);
    }
    if (!revise) directory(this.cwd, name, true);
    if (input.handoff !== undefined) this.writes.set(handoff, input.handoff);
    const result = this.save(record, dir, meta, tasks, prior);
    if (record.initiative && !this.initiatives.some(e => e.name === record.initiative)) result.text += ` Unregistered initiative: ${record.initiative}.`;
    return result;
  }

  update(hint: string | undefined, updates: Update[]) {
    const plan = this.plan(hint);
    if (!plan) return this.status(hint);
    const { entry, dir, meta, tasks } = plan;
    const messages = [];
    let matched = false;
    let changed = false;
    for (const update of updates) {
      const task = tasks.find(t => t.id === update.task_id);
      if (!task) { messages.push(`Task not found: ${update.task_id}. Check plan_status.`); continue; }
      matched = true;
      if (task.status === update.status) { messages.push(`${task.id} already ${task.status}.`); continue; }
      task.status = update.status;
      task.updated_at = new Date().toISOString();
      if (update.notes !== undefined) task.notes = update.notes;
      changed = true;
      messages.push(`${task.id} ${task.status}.`);
    }
    if (changed) messages.push(this.save(entry, dir, meta, tasks).text);
    // An earlier writer may have published the task but missed its registries.
    else if (matched) this.projectProgress(entry, tasks);
    return { name: entry.name, text: messages.join('\n') };
  }

  initiative(input: Initiative) {
    const name = nameOf(input.name);
    const dir = directory(this.cwd, name, true)!;
    const path = join(dir, 'INITIATIVE.md');
    if (this.initiatives.some(e => e.name === name) || text(path) !== undefined) throw Error(`Initiative ${name} exists.`);
    this.initiatives.push({ _type: 'initiative', name, title: input.title, status: 'in-progress', created_at: new Date().toISOString(), completed_at: null });
    this.writes.set(path, input.overview);
    this.writes.set(join(this.cwd, '.plans', 'initiatives.jsonl'), jsonl(this.initiatives));
    return `Created .plans/${name}/INITIATIVE.md. Set initiative: "${name}" on each member plan.`;
  }

  initiativeStatus(hint?: string) {
    const group = this.select(this.initiatives, hint);
    if (!group) {
      const open = this.initiatives.filter(e => e.status === 'in-progress');
      return open.length ? `Choose an initiative: ${open.map(e => e.name).join(', ')}` : 'No in-progress initiative.';
    }
    const members = this.plans.filter(e => e.initiative === group.name);
    const lines = members.map(e => {
      const blocked = e.depends_on?.filter(dep => !this.plans.some(p => p.name === dep && p.status === 'done'));
      const state = e.status !== 'in-progress' ? e.status : blocked?.length ? `blocked by ${blocked.join(', ')}` : 'ready';
      return `${e.name}: ${e.title} [${state}] ${this.summarize(e)}`;
    });
    return [`${group.title} (${group.name}) [${group.status}] ${members.filter(e => e.status === 'done').length}/${members.length} plans done`, ...lines].join('\n');
  }
}
