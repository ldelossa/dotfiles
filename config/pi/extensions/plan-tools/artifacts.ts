import { lstatSync, mkdirSync, readdirSync, writeFileSync } from 'node:fs';
import { join, relative } from 'node:path';

export const validName = (name: string) => typeof name === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}$/.test(name);

export function directory(cwd: string, name?: string, create = false) {
  if (name !== undefined && name !== '_prototypes' && !validName(name)) throw Error('Invalid plan name.');
  let dir = cwd;
  for (const part of name === undefined ? ['.plans'] : ['.plans', name]) {
    dir = join(dir, part);
    const stat = lstatSync(dir, { throwIfNoEntry: false });
    if (!stat) {
      if (!create) return undefined;
      mkdirSync(dir, { mode: 0o700 });
    } else if (!stat.isDirectory()) throw Error(`Expected a real directory, not a link: ${dir}`);
  }
  return dir;
}

export function listPrototypes(cwd: string) {
  const dir = directory(cwd, '_prototypes');
  if (!dir) return [];
  return readdirSync(dir, { withFileTypes: true })
    .filter(e => e.isFile() && /^[a-z0-9_-]+\.html$/i.test(e.name))
    .map(e => join(dir, e.name)).sort((a, b) => lstatSync(b).mtimeMs - lstatSync(a).mtimeMs);
}

export function savePrototype(cwd: string, title: string, html: string) {
  if (!html.trim()) throw Error('Expected HTML.');
  const dir = directory(cwd, '_prototypes', true)!;
  const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 80).replace(/^-|-$/g, '') || 'prototype';
  const escaped = title.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  const page = /<!doctype\s+html|<html[\s>]/i.test(html) ? html :
    `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${escaped}</title></head><body>${html}</body></html>`;
  // Repeated titles create versions, including when an old fork preview exists.
  for (let version = 1; ; version++) {
    const path = join(dir, `${slug}${version === 1 ? '' : '-' + version}.html`);
    try {
      writeFileSync(path, page, { flag: 'wx', mode: 0o600 });
      return { path, filePath: relative(cwd, path) };
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'EEXIST') throw error;
    }
  }
}
