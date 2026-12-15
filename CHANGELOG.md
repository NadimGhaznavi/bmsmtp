# Changelog

## [Unreleased]

### Summary

The project's pinned BMForge guidance now covers credential management alongside installation. The relay's runtime and credentials are unchanged.

### Changed

- Refreshed the four existing core skills and their manager from BMForge revision `3fe8cb01bbb8`, including the installation specification update from 0.1.3 to 0.2.0.

### Added

- Pinned the credentials core skill (0.1.0), including its specification and provisioning templates.

## [0.1.0] - 2026-12-13 @ 12:09

### Summary

BMSMTP relays authenticated mail through Wintermute or its backup, Neuromancer, and returns Gmail failures rather than queuing mail. The deployment guide now uses the GitHub release tag to identify the relay image in BMConHub.

### Changed

- Added a manual runbook for Sally: select the published Git tag, build and test that image, then push to BMConHub and record its digest. No archive imports or fallback registry.
- Set the local checkout at `/opt/dev/bmsmtp` as the default workspace.

### Added

- Installed the four core skills for project structure, constants, localization and installation, together with the local verification manager and release scaffold.
- Added a non-root relay image, per-node K3s workloads, FreeIPA client trust export, and local tests for authenticated delivery, rejection, maintenance failover and upstream outages.
