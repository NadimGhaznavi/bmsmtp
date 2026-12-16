# UC-CONSTANTS · Keep identifiers stable

[Project scenarios](../README.md) · [bmforge-constants](../../../.agents/skills/bmforge-constants/references/specification.md) `0.1.0` · [Pin](../../../.agents/bmforge/lock.json)

**Starter · unverified.** Confirm the project goal and record the decision before treating it as approved.

## Use case

A maintainer changes a default in one place. Existing consumers continue to use the agreed field names even when display text changes.

[Analysis](#analysis) · [Design](#design) · [Artifacts](#artifacts) · [Acceptance](#acceptance)

## Analysis

The domain owns machine identifiers and defaults. Consumers share that vocabulary across their boundaries.

## Design

Group identifiers by responsibility in the application constants package. Keep the canonical project class and typed defaults separate from locale strings.

## Acceptance

Change a display label and compare serialized keys before and after. Check the release identifier and defaults against their consumers.

**Evidence** — Not run. Link tests and record the revision and observed results.

## Artifacts

[UC-RELAY](../UC-RELAY.md) uses the listener declared in
[DBMSMTP](../../../bmsmtp/constants/DBMSMTP.py). The
[stunnel listener](../../../relay/stunnel.conf) and [K3s ports](../../../k8s/base/relay.yaml)
also specify 2465. They agree now; there is no check tying them together.
