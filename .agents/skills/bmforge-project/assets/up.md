# UC-PROJECT · Review an application change

[Project scenarios](../README.md) · [bmforge-project](../../../.agents/skills/bmforge-project/SKILL.md) `__SPEC_VERSION__` · [Pin](../../../.agents/bmforge/lock.json)

**Starter · unverified.** Confirm the project goal and record the decision before treating it as approved.

## Use case

A maintainer requests a change and reviews its scope and outcome before deciding whether to release it. An unapproved dependency stays an open decision.

[Analysis](#analysis) · [Design](#design) · [Artifacts](#artifacts) · [Acceptance](#acceptance)

## Analysis

The architect defines the outcome. The developer identifies the activity, interfaces and entities affected and checks the contract with the maintainer.

## Design

Separate orchestration from data access. Record the change in the project changelog. Keep releases under operator control.

## Acceptance

Review an authorized change against its requirement and inspect the changelog. Confirm that a design discussion alone leaves the worktree unchanged.

**Evidence** — Not run. Link tests and record the revision and observed results.

## Artifacts

Link the decision, owning activity and relevant tests.
