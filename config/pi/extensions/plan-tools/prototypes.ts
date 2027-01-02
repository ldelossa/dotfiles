import { basename, relative } from 'node:path';
import type { ExtensionAPI, ExtensionContext } from '@earendil-works/pi-coding-agent';
import { Text } from '@earendil-works/pi-tui';
import { listPrototypes, savePrototype } from './artifacts.ts';

async function openPreview(pi: ExtensionAPI, ctx: ExtensionContext, path: string) {
  const file = relative(ctx.cwd, path);
  if (process.env.PI_PLAN_NO_OPEN === '1' || !ctx.hasUI) return `Saved ${file}.`;
  try {
    const result = await pi.exec(process.platform === 'darwin' ? 'open' : 'xdg-open', [path], { timeout: 5000 });
    if (result.code === 0) return `Opened ${file}.`;
  } catch { /* Headless hosts may have no URL handler. Keep the saved file. */ }
  return `Could not open a browser. Open ${file} manually.`;
}

export function registerPrototypes(pi: ExtensionAPI) {
  pi.registerTool({
    name: 'preview_prototype', label: 'Preview prototype', executionMode: 'sequential',
    description: 'Save and open a freeform interactive HTML prototype. Use in ordinary conversation, even without a plan. Repeated titles keep prior versions.',
    promptSnippet: 'Show a self-contained HTML prototype for feedback',
    promptGuidelines: [
      'For visual, UI, layout or interaction work, proactively call preview_prototype in chat. Ask what to change and wait for feedback before submit_plan or implementation. Never batch a preview and submission.',
      'Write a complete standalone HTML document with inline styles and scripts. No template or host is provided. Match the actual product, not a generic dashboard.',
    ],
    parameters: { type: 'object', additionalProperties: false, required: ['title', 'intent', 'html'], properties: {
      title: { type: 'string', minLength: 1, maxLength: 180 },
      intent: { type: 'string', minLength: 1, description: 'What the user should try or compare' },
      html: { type: 'string', minLength: 1, description: 'Self-contained HTML document or fragment' },
    } },
    renderCall(input, theme) {
      const title = (input as { title?: string }).title ?? '';
      return new Text(theme.bold('Preview prototype') + '  ' + title.replace(/[\x00-\x1f\x7f]/g, ' '), 0, 0);
    },
    async execute(_id, input, signal, _update, ctx) {
      const { title, intent, html } = input as { title: string; intent: string; html: string };
      signal?.throwIfAborted();
      const { path, filePath } = savePrototype(ctx.cwd, title, html);
      const result = await openPreview(pi, ctx, path);
      ctx.ui.notify(`${intent}\n${result}`, 'info');
      return { content: [{ type: 'text', text: `${result} Ask for feedback before finalizing the plan.` }], details: { title, intent, filePath } };
    },
  });

  pi.registerCommand('prototypes', {
    description: 'Reopen a project prototype, newest first. Optional filter: /prototypes <text>',
    async handler(args, ctx) {
      const files = listPrototypes(ctx.cwd).filter(path => basename(path).toLowerCase().includes(args.trim().toLowerCase()));
      if (!files.length) return ctx.ui.notify('No matching previews in .plans/_prototypes/.', 'info');
      const choice = await ctx.ui.select('Open a prototype', files.map(path => basename(path)));
      const file = files.find(path => basename(path) === choice);
      if (file) ctx.ui.notify(await openPreview(pi, ctx, file), 'info');
    },
  });
}
