# UC-INSTALLATION · Prepare and retire a relay

[Project scenarios](../README.md) · [Installation contract](../../../.agents/skills/bmforge-installation/references/specification.md) · [Credential lifecycle](credentials.md)

## Use case

A builder produces a versioned relay image without access to credentials. A provisioner prepares credential deliveries, verifies them before an upgrade, and retains them when the workloads are removed unless the operator explicitly decommissions them.

## Design and artifacts

The [Dockerfile](../../../Dockerfile) packages the relay files under the declared base directory, checks the CMDB metadata and executables, and records the application version. An unsuccessful build does not produce a new release image.

The [install](../../../scripts/install.sh), [upgrade](../../../scripts/upgrade.sh) and [uninstall](../../../scripts/uninstall.sh) commands call the same [credential helper](../../../scripts/credentials.py). They do not install files on the provisioner. The operator deploys the image backup first using the [rollout procedure](../../../README.md#deploy-and-operate).

## Acceptance

- [Relay image tests](../../../tests/test_relay.py) check the shipped payload and version and exercise SMTP against a disposable upstream.
- [Provisioner tests](../../../tests/test_credentials.py) exercise the operator commands and credential ownership with disposable fixtures. These checks do not establish live K3s rollout or Gmail delivery.
