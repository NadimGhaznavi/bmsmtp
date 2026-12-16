---
name: bmforge-up-docs
description: Maintain project-owned Unified Process documentation for BMForge. Use for design iterations, application changes, component adoption, reverse engineering, UML review and tracing intent to code and tests.
---

# Unified Process Documentation

Start with `docs/up/README.md` and the relevant scenario. Read only the
linked design, pinned contract and actual files needed for the question.
Use `references/specification.md` for the full process and
`references/example.md` for a worked example. The architect owns intent.

## Set the scope

- During discussion, propose the scenario and diagram in the conversation.
  A documentation request authorizes documentation only. Apply the project's
  authorization rules before changing code, dependencies, pins or deployments.
- New projects already have editable starters in `docs/up/components/`.
  For an attached project, first obtain authorization to create documentation.
  Then run `python3 .agents/bmforge/manage.py docs --project .` from the
  repository root. It fills missing starters from current local pins.
  Preserve existing files and use the project's established IDs.
- For an application goal, copy `assets/scenario.md` to
  `docs/up/<stable-id>.md`, fill it and add a short linked entry to the index.
  Reuse the closest scenario for small changes. Link shared component pages
  where they contribute to the goal. Keep the pinned originals unchanged.

## Work one scenario at a time

1. **Forward.** State actor, trigger, intended outcome and important alternative.
   Record the source of intent. Describe responsibilities and collaboration
   before choosing interfaces, data ownership and failure behaviour. Draw a
   small editable UML sequence or class diagram for the disputed interaction.
   During an authorized implementation, follow through to files and checks.
2. **Backward.** For each changed or existing artifact in scope, find its
   relative path in `docs/up/` and follow the design and analysis back to a
   goal. When no trace exists, describe the observed behaviour and mark the
   proposed goal **inferred**. Never rewrite approved intent to match a bug.
   Record missing, extra or conflicting behaviour and the decision needed.
3. **Reconcile.** Update the smallest affected set in both directions. Link
   actual project files and relevant symbols, configuration and tests. Check
   links after moves. Mark missing implementation or test coverage explicitly.
   A copied script, installed pin or diagram cannot establish runtime success.
4. **Hand back.** Show the use case, diagram or design change, evidence and
   unresolved differences. Separate tests run from planned checks and live
   verification. Preserve the project's changelog discipline. Never record
   secret values, production dumps or private logs.
