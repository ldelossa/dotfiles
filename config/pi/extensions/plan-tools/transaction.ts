import { randomUUID } from 'node:crypto';
import { lstatSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { directory, validName } from './artifacts.ts';

const journal = '.plan-tools.pending';
type Change = { file: string; before: string | null; after: string };

export function text(path: string) {
  const stat = lstatSync(path, { throwIfNoEntry: false });
  if (!stat) return undefined;
  if (!stat.isFile()) throw Error(`Not a regular file: ${path}`);
  return readFileSync(path, 'utf8');
}

export function checkReadable(root: string) {
  if (lstatSync(join(root, journal), { throwIfNoEntry: false })) {
    throw Error('Plan write in progress or interrupted. Retry the write before reading status.');
  }
}

function replace(path: string, content: string) {
  const temp = `${path}.${randomUUID()}.tmp`;
  try {
    writeFileSync(temp, content, { flag: 'wx', mode: 0o600 });
    renameSync(temp, path);
  } finally { rmSync(temp, { force: true }); }
}

// A journal can come from another checkout. Never treat its paths as arbitrary
// filesystem operations, and never overwrite newer user changes during recovery.
function destination(cwd: string, file: string) {
  if (file === 'plans.jsonl' || file === 'initiatives.jsonl') return join(cwd, '.plans', file);
  const [name, leaf, extra] = file.split('/');
  if (extra === undefined && validName(name) && ['HANDOFF.md', 'tasks.jsonl', 'INITIATIVE.md'].includes(leaf)) {
    const dir = directory(cwd, name);
    if (dir) return join(dir, leaf);
  }
  throw Error(`Invalid plan recovery path: ${file}`);
}

function recover(cwd: string, path: string) {
  const raw = text(path);
  if (raw === undefined) return;
  const pending = JSON.parse(raw) as Change[];
  if (!Array.isArray(pending) || !pending.length) throw Error('Invalid plan recovery journal.');
  const undo = new Map<string, string | null>();
  for (const { file, before, after } of pending) {
    if (typeof after !== 'string' || (before !== null && typeof before !== 'string')) throw Error('Invalid plan recovery data.');
    const target = destination(cwd, file);
    const current = text(target) ?? null;
    if (current === before) continue;
    if (current !== after) throw Error(`Plan recovery conflict: ${file} has newer changes. Preserve them before retrying.`);
    undo.set(target, before);
  }
  for (const [target, before] of undo) {
    if (before === null) rmSync(target);
    else replace(target, before);
  }
  rmSync(path);
}

// Only the lock owner may recover or publish a batch. The journal is installed
// before the first replacement and removed last. Recovery itself is retryable.
export function transaction<T>(cwd: string, prepare: () => { result: T; writes: Map<string, string> }): T {
  const root = directory(cwd, undefined, true)!;
  const lock = join(root, '.plan-tools.lock');
  const path = join(root, journal);
  writeFileSync(lock, String(process.pid), { flag: 'wx', mode: 0o600 });
  try {
    recover(cwd, path);
    const { result, writes } = prepare();
    const changes: Change[] = [];
    for (const [target, after] of writes) {
      const file = relative(root, target).split(sep).join('/');
      const before = text(destination(cwd, file)) ?? null;
      if (before !== after) changes.push({ file, before, after });
    }
    if (!changes.length) return result;
    const batch = changes.length > 1;
    if (batch) replace(path, JSON.stringify(changes));
    try {
      for (const { file, after } of changes) replace(destination(cwd, file), after);
      if (batch) rmSync(path);
    } catch (error) {
      if (batch) recover(cwd, path);
      throw error;
    }
    return result;
  } finally { rmSync(lock, { force: true }); }
}
