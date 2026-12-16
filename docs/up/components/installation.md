# UC-INSTALLATION · Install and retire an application

[Project scenarios](../README.md) · [bmforge-installation](../../../.agents/skills/bmforge-installation/references/specification.md) `0.2.0` · [Pin](../../../.agents/bmforge/lock.json)

**Starter · unverified.** Confirm the project goal and record the decision before treating it as approved.

## Use case

An operator installs a release, upgrades it and eventually removes owned state. A failed upgrade must not record the attempted version as successful.

[Analysis](#analysis) · [Design](#design) · [Artifacts](#artifacts) · [Acceptance](#acceptance)

## Analysis

The operator selects a role. Installation checks prerequisites, applies owned resources and records success last. Credential retirement is a separate decision.

## Design

Use the project lifecycle scripts and installation manifest. Preserve credentials on ordinary removal and require confirmation for decommissioning.

## Acceptance

In a disposable installation, verify the recorded version, force an upgrade failure and verify the previous record. Check removal and credential retention separately.

**Evidence** — Not run. Link tests and record the revision and observed results.

## Artifacts

The [image-file lifecycle](../../../scripts/install.py) still manages the packaged footprint. With an explicit K3s context the same wrappers select the provisioner-side [credential lifecycle](credentials.md); deployment and removal of the relay workloads remain separate operator steps. See the [disposable image installation test](../../../tests/test_image_installation.py).
