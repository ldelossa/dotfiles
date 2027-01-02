---
name: visual-prototype
description: Use for UI, layout, visual design or interaction work. Show an interactive HTML prototype, gather feedback and iterate before implementation. Use directly in ordinary chat, even without a written plan.
---

# Prototype before committing to a design

Use `preview_prototype` for visual changes, not an ASCII sketch alone.
Do this during exploration, before `submit_plan` or implementation.
If the user only wants a prototype, stay in chat and deliver it there.

1. Inspect the product and constraints first. Preserve the real content hierarchy and interaction model.
2. Call `preview_prototype` with a short `title`, an `intent` explaining what to try, and freeform `html`. Prefer a complete document with a viewport meta tag, inline CSS and inline JavaScript. There is no host app, imposed theme or template.
3. Make the important interactions work. Use plausible example data, show meaningful states, and label simulated effects. Avoid external dependencies, network requests, private data and real side effects.
4. Give the file path and a quick way to try it. Ask for feedback and wait. A prototype is not approval to implement.
5. Iterate with the same title. Earlier HTML files remain in `.plans/_prototypes/`. The user can run `/prototypes` to reopen one or compare revisions.

Do not batch a prototype with `submit_plan`.
If saving a plan, include the selected HTML path and concrete acceptance checks in the Markdown handoff.
Describe expected outcomes for each interaction and combined state.
After implementation, use available browser tools to compare both versions and report any unverified behavior.
