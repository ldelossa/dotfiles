# Plan tools for ordinary Pi chat

Discuss the change normally.
For substantial work the agent can save a Markdown handoff and checklist after you agree on the approach.
Use `/edit-last` to annotate a response in Neovim.
Saving or revising a plan is not execution approval.
Ask for approval in chat before implementing.

There is no mode, model change, automatic execution, tool filtering or separate approval menu.
The tools never start a pi-loop task or control IDE reviews.

| Tool | Use |
| --- | --- |
| `preview_prototype` | Save and open interactive HTML with title, intent and html. Works without a plan. |
| `submit_plan` | Save name, title, Markdown handoff and tasks with stable IDs, descriptions, optional details and depends_on. |
| `revise_plan` | Edit a plan by name. Supplying tasks replaces the list. Matching IDs retain progress and notes. |
| `plan_status` | Read a plan's task IDs, notes and progress. |
| `set_active_plan` | Pin the default target for this conversation branch. |
| `update_task` | Mark a task done, skipped or blocked with notes. |
| `update_tasks` | Mark several tasks done or skipped in one write. |
| `submit_initiative` | Save a Markdown overview for a group of plans. |
| `initiative_status` | Check member progress and which plans are ready or blocked by dependencies. |

Plans use the existing `.plans/<name>/HANDOFF.md`, `tasks.jsonl` and `.plans/plans.jsonl` format.
Use `revise_plan` with a task list to attach tracking to a Markdown-only handoff.
Submitting or revising a plan pins it.
An explicit `plan` takes precedence over the pin, then the sole open plan is the fallback.
For larger projects create an initiative first, then use `initiative` and `depends_on_plans` on its plans.
Only a completed dependency unblocks a plan.
Plans can refer to future plans, but task dependencies must exist in the same checklist.
Submitting or revising a dependency cycle reports the chain without saving it.

## Interrupted writes

Multi-file changes use a temporary `.plans/.plan-tools.pending` journal.
A failed write rolls back the batch.
If Pi exits mid-write, check the PID in `.plans/.plan-tools.lock` and confirm no writer is active before removing a stale lock.
Leave the journal in place and retry the original write.
The next writer restores the prior files before applying the request.
Recovery stops on conflicting edits rather than overwriting them.
For older progress mismatches, repeating the task update refreshes the plan and initiative status without changing the task notes.

## Previews

Reopen previews with `/prototypes [filter]`.
Repeated titles create numbered versions in `.plans/_prototypes/`.
The pages can run scripts in your browser.
Set `PI_PLAN_NO_OPEN=1` to save without opening them.

## Setup

Run `make link-pi-plan-tools` from the dotfiles root and restart Pi or run `/reload`.
Keep the old pi-plan-mode package disabled to avoid duplicate tool names.
No npm install is needed.

Run `node --test config/pi/tests/plan-tools.test.mjs` with Pi-Bolt and a Node version that supports TypeScript stripping.
The tests use disposable directories, local synthetic model replies and a simulated browser opener.

Tool contracts and file formats adapted from ldelossa/pi-plan-mode and @dreki-gg/taskman.
See LICENSE.
