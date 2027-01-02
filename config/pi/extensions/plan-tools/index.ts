// Conversational tool contracts adapted from ldelossa/pi-plan-mode (MIT).
import type { ExtensionAPI, ExtensionContext } from '@earendil-works/pi-coding-agent';
import { registerPrototypes } from './prototypes.ts';
import { mutate, Store, type Changes, type Initiative, type Update } from './store.ts';

const string = { type: 'string', minLength: 1 };
const strings = { type: 'array', items: string };
const object = (properties: Record<string, object>, ...required: string[]) =>
  ({ type: 'object' as const, properties, required, additionalProperties: false });
const name = { ...string, description: 'Short kebab-case name' };
const plan = { ...string, description: 'Plan name or .plans/<name>. Defaults to the pinned or sole open plan.' };
const changes = {
  title: string, handoff: { ...string, description: 'Self-contained Markdown for HANDOFF.md' },
  tasks: { type: 'array', minItems: 1, items: object({
    id: { ...string, description: 'Stable task ID such as t-001' },
    description: { ...string, description: 'Progress label, up to 60 characters' },
    details: string, depends_on: strings,
  }, 'id', 'description') },
  initiative: name, depends_on_plans: strings,
};
const update = { task_id: string, notes: string, status: { type: 'string', enum: ['done', 'skipped'] } };
const focus = 'dotfiles.plan-tools.focus';
const result = (text: string) => ({ content: [{ type: 'text' as const, text }], details: undefined });

function active(ctx: ExtensionContext) {
  const entry = ctx.sessionManager.getBranch().findLast(e => e.type === 'custom' && e.customType === focus);
  return entry?.type === 'custom' && typeof entry.data === 'string' ? entry.data : undefined;
}

export default function planTools(pi: ExtensionAPI) {
  registerPrototypes(pi);

  function pin(value: { name?: string; text: string }) {
    if (value.name) pi.appendEntry(focus, value.name);
    return result(value.text);
  }

  pi.registerTool({
    name: 'submit_plan', label: 'Submit plan', executionMode: 'sequential',
    description: 'Save an agreed plan, Markdown handoff and task checklist in .plans/. Does not start execution.',
    promptSnippet: 'Save a conversational plan with stable task IDs and a Markdown handoff',
    promptGuidelines: [
      'For substantial changes, discuss the approach in chat and use submit_plan after reaching shared understanding. Saving a plan is not approval to implement. Ask for execution approval separately.',
      'For UI work, show preview_prototype first and wait for feedback. Include the chosen path and observable acceptance checks in the handoff.',
      'Use a short task description and stable IDs like t-001. For delegated work include details, a verification command, expected results and stop conditions. Do not duplicate plan checklists in pi-loop.',
    ],
    parameters: object({ name, ...changes }, 'name', 'title', 'handoff', 'tasks'),
    async execute(_id, args, _signal, _update, ctx) {
      const input = args as Changes & { name: string };
      return pin(mutate(ctx.cwd, store => store.submit(input.name, input, false)));
    },
  });
  pi.registerTool({
    name: 'revise_plan', label: 'Revise plan', executionMode: 'sequential',
    description: 'Revise an existing plan by name. Omit unchanged fields. Supplying tasks replaces the entire list and keeps progress by ID.',
    promptSnippet: 'Revise an existing handoff or checklist without losing progress',
    promptGuidelines: ['Use revise_plan for follow-ups to a saved plan. Keep every task you still want when replacing the list.'],
    parameters: object({ plan, ...changes }, 'plan'),
    async execute(_id, args, _signal, _update, ctx) {
      const input = args as Changes & { plan: string };
      return pin(mutate(ctx.cwd, store => store.submit(input.plan, input, true)));
    },
  });
  pi.registerTool({
    name: 'plan_status', label: 'Plan status', executionMode: 'sequential',
    description: 'Read plan progress, task IDs and statuses. Lists candidates if no single plan is active.',
    promptSnippet: 'Inspect task IDs and progress before updating a plan',
    parameters: object({ plan }),
    async execute(_id, args, _signal, _update, ctx) {
      return result(new Store(ctx.cwd).status((args as { plan?: string }).plan ?? active(ctx)).text);
    },
  });
  pi.registerTool({
    name: 'set_active_plan', label: 'Set active plan', executionMode: 'sequential',
    description: 'Pin an existing plan on this conversation branch for subsequent status and task calls.',
    parameters: object({ plan }, 'plan'),
    async execute(_id, args, _signal, _update, ctx) {
      const status = new Store(ctx.cwd).status((args as { plan: string }).plan);
      return pin({ ...status, text: `Active plan: ${status.text}` });
    },
  });
  pi.registerTool({
    name: 'update_task', label: 'Update task', executionMode: 'sequential',
    description: 'Mark a plan task done, skipped or blocked, with notes. For blocked work stop and ask for help.',
    promptSnippet: 'Record completed, skipped or blocked plan work',
    promptGuidelines: ['Use update_task after each plan task with brief notes. Check plan_status rather than guessing IDs. If ambiguous, pass plan or call set_active_plan.'],
    parameters: object({ plan, ...update, status: { type: 'string', enum: ['done', 'skipped', 'blocked'] } }, 'task_id', 'status'),
    async execute(_id, args, _signal, _update, ctx) {
      const input = args as Update & { plan?: string };
      return result(mutate(ctx.cwd, store => store.update(input.plan ?? active(ctx), [input])).text);
    },
  });
  pi.registerTool({
    name: 'update_tasks', label: 'Update tasks', executionMode: 'sequential',
    description: 'Resolve several plan tasks in one write. For blocked tasks use update_task instead.',
    promptGuidelines: ['Use update_tasks for several tasks finished together, including notes for each.'],
    parameters: object({ plan, updates: { type: 'array', minItems: 1, items: object(update, 'task_id', 'status') } }, 'updates'),
    async execute(_id, args, _signal, _update, ctx) {
      const input = args as { plan?: string; updates: Update[] };
      return result(mutate(ctx.cwd, store => store.update(input.plan ?? active(ctx), input.updates)).text);
    },
  });
  pi.registerTool({
    name: 'submit_initiative', label: 'Submit initiative', executionMode: 'sequential',
    description: 'Create a group of related plans with a Markdown overview in INITIATIVE.md.',
    promptGuidelines: ['Only for multi-plan work, create an initiative first. Then submit member plans with initiative and depends_on_plans for ordering.'],
    parameters: object({ name, title: string, overview: string }, 'name', 'title', 'overview'),
    async execute(_id, args, _signal, _update, ctx) {
      return result(mutate(ctx.cwd, store => store.initiative(args as Initiative)));
    },
  });
  pi.registerTool({
    name: 'initiative_status', label: 'Initiative status', executionMode: 'sequential',
    description: 'Show member plans, progress and dependencies. Omit initiative for the sole open initiative.',
    promptGuidelines: ['Use initiative_status to check which member plans are ready before starting work.'],
    parameters: object({ initiative: name }),
    async execute(_id, args, _signal, _update, ctx) {
      return result(new Store(ctx.cwd).initiativeStatus((args as { initiative?: string }).initiative));
    },
  });
}
