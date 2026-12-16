---
title: Unified Process Documentation
lang: en
locale: en-US
language_name: English
translation_key: bmforge-component-up-docs
component_id: "bmforge.up-docs"
spec_version: "0.1.0"
spec_status: "draft"
---

**Start with the outcome someone depends on.** A reviewer should be able to
follow one use case to the files and checks that realize it. Starting with a
changed file, a developer should be able to recover the same intended outcome
and see which decisions are still open.

`bmforge-up-docs` is a core skill for new applications. The project owns
its Markdown and editable diagrams. The skill supplies a convention, starter
pages and a worked example. All are available offline.

## One scenario per review

Choose a goal or risk for the iteration. Cover the relevant parts of the
following views together. The headings are navigation within a scenario.
They do not impose separate approval stages.

| View | What the reviewer needs | Where to go next |
| --- | --- | --- |
| Use case | A stable ID, actor, boundary, trigger, success outcome and important alternate or failure flow. Cite the decision or mark the goal proposed or inferred. | The responsibilities that realize this outcome. |
| Analysis | Domain concepts, rules, participants and their collaboration, independent of implementation technology. | The design decisions that assign those responsibilities. |
| Design | Activities, interfaces, entities, state ownership, interactions and failure semantics. Explain consequential choices with an editable UML sequence or class diagram. | The actual program, configuration or deployment files. |
| Artifacts | Relative links to the owning files, with stable symbols where useful. Mark missing work explicitly. | The checks for each outcome. |
| Acceptance | Inputs, expected observations, tests or procedures and the actual result against a named revision or working tree. | The use case and remaining discrepancies. |

Use a short section or shared page for common behaviour. Several use cases
can rely on one component. A small fix may need only a corrected link and
a test result. Avoid a page per class, line-number dependencies or a second
copy of the source. Keep each diagram scoped to the decision under review.
Retain a readable text account so reviewing a scenario needs no renderer.

## Where the documentation lives

| Path in a project | Ownership and purpose |
| --- | --- |
| `docs/up/README.md` | Project index of actor goals and a link to the component directory. |
| `docs/up/components/<slug>.md` | Editable scenario for a selected capability, including its pin and local references. |
| `docs/up/<stable-id>.md` | Project-specific use case and realization. Retain established IDs when present. |
| `.agents/skills/<skill>/assets/up.md` | Pinned starter owned by that skill. Links are relative to the destination under `docs/up/components/`. |
| `.agents/skills/bmforge-up-docs/` | Pinned specification, index, application scenario template and worked example. |

`init` copies only the selected scenarios, including the core set. It links
the release and credential files it creates. Installation stubs and selected
skills are **unverified**. On a bootstrapped project, `add` creates pages
for new selections and refuses collisions. A new skill needs its own
`assets/up.md` describing a real scenario, collaborators, decisions,
acceptance cases and the artifacts to locate. The manager substitutes
`__SPEC_VERSION__` from that skill's pin.

Existing applications may explicitly attach or add `bmforge-up-docs`.
In attached repositories, `attach` and `add` change only the selected pins
and management files. With authorization to create documentation, run
the following from the project root.

```sh
python3 .agents/bmforge/manage.py docs --project .
```

This reads the installed bundles and creates only missing pages. It needs
no upstream checkout. Review existing files before integrating changes.
Pin upgrades require separate approval. The offline checks cover the
templates, while project-owned copies remain editable. Keep documentation
in source control independently of release, site publication and deployment.

## How to run an iteration

1. **Start from intent.** Read the index and the affected scenario. Record the
   actor's goal and the source of the requirement. If intent is unresolved,
   label the proposal. Keep design discussion read-only until authorized.
2. **Realize the scenario.** Describe the collaboration, then the concrete
   design and its alternatives. During authorized implementation, link the
   actual code, configuration, schema, deployment inputs and tests that matter.
   Never link a reference snapshot as if it were the project's implementation.
3. **Walk back from evidence.** Search the documentation for the changed
   repository path or owning symbol. Follow the page back to the responsible
   design, analysis and use case. For existing code with no trace, reconstruct
   the observed path and label inferred intent. Link shared pages in both
   directions. Do not edit application code merely to add backlinks.
4. **Compare and review.** Keep the approved rule intact when implementation
   differs. Identify missing behaviour, unexpected features, stale links and
   untested paths. Present the smallest useful diagram, evidence and decisions
   to the architect. Change approved intent only following an explicit decision.

For example, if a dispatcher's edit must be rejected after departure,
a disabled button alone cannot demonstrate the rule. Trace the write path
and check what happens when the driver leaves after the editor opens.
The pinned `references/example.md` illustrates the resulting interaction
and the gap to report. Label planned tests, executed tests and verified
deployments separately. Never copy credentials or private production
evidence into a scenario.

## Approved runtime modules

None. This is a documentation standard. No runtime marker, Sphinx build,
database, renderer, site, validator or application package is required.
The lock records skill provenance. Runtime components retain their own
[specification markers]({{ site.baseurl }}{% link pages/specification-lifecycle.md %}).

## Acceptance checks

- Bootstrap with and without optional components. Confirm the index, selected
  pages, correct versions and resolvable links. Check new selections separately.
- Attach to an existing project. Verify that only explicit documentation
  adoption creates pages and repeating it preserves local decisions.
- Change an upstream starter. The manager should report the change without
  replacing a pin or project page. Editing the project copy must leave pin
  verification clean. Reject a modified pinned template.
- For a real iteration, follow one success and one exception to the evidence
  and trace a changed artifact back to intent. Report missing links or gaps.
  A passing installation test cannot validate an application's specification.

## Method

BMForge tailors the [Academy Unified Process field guide](https://github.com/NadimGhaznavi/academy/blob/dev/references/unified-process/field-guide.md)
and its [OpenUP references](https://github.com/NadimGhaznavi/academy/tree/dev/references/unified-process)
to the [BMForge classification]({{ site.baseurl }}{% link pages/classification.md %}).
The file layout and starter format are BMForge conventions.

---

[Use BMForge with Codex]({{ site.baseurl }}{% link pages/codex-skills.md %}) · [Component catalogue]({{ site.baseurl }}{% link pages/technical-reference.md %})
