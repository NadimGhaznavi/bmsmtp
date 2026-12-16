# UC-CREDENTIALS · Reuse a credential after reinstall

[Project scenarios](../README.md) · [bmforge-credentials](../../../.agents/skills/bmforge-credentials/references/specification.md) `__SPEC_VERSION__` · [Pin](../../../.agents/bmforge/lock.json)

**Starter · unverified.** Confirm the project goal and record the decision before treating it as approved.

## Use case

An operator provisions access for a role. Reinstallation reuses the owned credential. A wrong target must stop delivery.

[Analysis](#analysis) · [Design](#design) · [Artifacts](#artifacts) · [Acceptance](#acceptance)

## Analysis

The issuer owns authority, the provisioner verifies identity and destination, and the application consumes only its delivered credential.

## Design

Declare names and targets in the manifest. Provision through the project scripts. Keep values out of source, diagrams and evidence. An empty declaration needs no provisioning service.

## Acceptance

With disposable inputs, provision twice and compare identity without exposing values. Verify refusal for a different target and retention after uninstall.

**Evidence** — Not run. Link tests and record the revision and observed results.

## Artifacts

Link only the non-secret declaration, delivery logic and redaction tests.
