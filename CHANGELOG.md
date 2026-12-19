# Changelog

## [Unreleased]

### Summary

BMSMTP now runs on Neuromancer and Wintermute under K3s. Both nodes start their agents at boot, and each DaemonSet maintains one relay on its assigned node.

### Changed

- Recorded the BMSMTP client CA, restricted enrollment profile and server identity checks separately from live rollout.
- Staged the Gmail account without host-specific logging or a default alias. Verified the configuration offline and compared the stored value with the prepared input.
- Documented Sally's cluster-wide administrator access, manual endpoint switching and certificate renewal date separately from workload deployment.
- Provisioned and verified the Gmail configuration and both server identities in the `bmsmtp` namespace. Installed the verified public client issuer with no enrolled applications.
- Deployed the published `v0.2.0` image backup first. Verified both DNS identities and rejection of missing and untrusted certificates from Sally and the opposite pods. [Live checks](docs/up/UC-RELAY.md#live-lab-acceptance) record the OCSP stapling issue and pending application test.

## [0.2.2] - 2026-12-18 @ 04:15

### Summary

Credential commands now show which provider operation failed and why. A missing FreeIPA vault is identified by name during preflight.

### Fixed

- Include the provider exit status and safe error details while keeping credential payloads and provider stdout out of failure messages.

## [0.2.1] - 2026-12-18 @ 04:03

### Summary

Both relay manifests now use the tested BMConHub image that reads the combined server identity. Live rollout is still pending.

### Changed

- Replaced the local image placeholder with `registry.lab.osoyalce.com/bmsmtp:v0.2.0` and recorded the verified manifest digest in the [relay acceptance evidence](docs/up/UC-RELAY.md#published-image).

## [0.2.0] - 2026-12-16 @ 05:26

### Summary

The image build packages the relay directly, and tests catch listener drift before publication. Operators can reuse and verify credentials with English catalogue messages; live acceptance remains blocked because neither relay accepted a connection and the published image does not match the current mounts.

### Changed

- Refreshed the four existing core skills and their manager from BMForge revision `3fe8cb01bbb8`, including the installation specification update from 0.1.3 to 0.2.0.
- Refreshed all five existing pins and the manager to `0be982c71a3c`; their component specification versions did not change.
- Removed the native file installer and its implicit command mode. The image build validates the packaged payload and writes its version marker without invoking a provisioner.

### Added

- Pinned the credentials core skill (0.1.0), including its specification and provisioning templates.
- Adopted the Unified Process documentation baseline (0.1.0) and traced authenticated submission and rejection to the relay configuration, disposable tests and remaining live checks.
- Added provisioner-side install, read-only upgrade verification, retention on uninstall and confirmed decommission of owned K3s deliveries. Issuer-owned vaults, passwords and certificates are never revoked by these commands.
- Added per-command language selection and stable keys for operator messages; machine identifiers and exported trust data are unchanged.
- Added a listener contract test for stunnel, image metadata and both rendered K3s overlays. The loopback SMTP fixture now derives its production binding from CMDB.
- Recorded the LAN and registry checks separately from local tests so a passing fixture run cannot be mistaken for a verified lab deployment.

## [0.1.0] - 2026-12-13 @ 12:09

### Summary

BMSMTP relays authenticated mail through Wintermute or its backup, Neuromancer, and returns Gmail failures rather than queuing mail. The deployment guide now uses the GitHub release tag to identify the relay image in BMConHub.

### Changed

- Added a manual runbook for Sally: select the published Git tag, build and test that image, then push to BMConHub and record its digest. No archive imports or fallback registry.
- Set the local checkout at `/opt/dev/bmsmtp` as the default workspace.

### Added

- Installed the four core skills for project structure, constants, localization and installation, together with the local verification manager and release scaffold.
- Added a non-root relay image, per-node K3s workloads, FreeIPA client trust export, and local tests for authenticated delivery, rejection, maintenance failover and upstream outages.
