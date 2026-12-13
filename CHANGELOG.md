# Changelog

## [Unreleased]

### Summary

BMSMTP can relay mail from authenticated lab apps through either Debian K3s agent while the other is patched. Gmail failures are returned to the sender rather than queued.

### Added

- Installed the four core skills for project structure, constants, localization and installation, together with the local verification manager and release scaffold.
- Added a non-root relay image, per-node K3s workloads, FreeIPA client trust export, and local tests for authenticated delivery, rejection, maintenance failover and upstream outages.
