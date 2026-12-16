# Project scenarios

Start with a user or operator goal. Follow its analysis and design to the
files and checks that realize it. To work backwards, search this directory
for a file path or symbol, then read the use case on the matching page.

## Application goals

- [UC-RELAY · Submit an authenticated alert](UC-RELAY.md) — an application
  receives the upstream submission outcome. Acceptance and rejection verified
  with disposable fixtures; [live lab acceptance](UC-RELAY.md#live-lab-acceptance) blocked before TLS.

- [UC-CREDENTIALS · Reuse and retire relay credentials](components/credentials.md) — an operator verifies deliveries and can retire only the copies the project owns. Tested with disposable provider fixtures, not a live cluster.

## Shared capabilities

[Project](components/project.md) · [Constants](components/constants.md) ·
[Localization](components/localization.md) · [Installation](components/installation.md) ·
[Credentials](components/credentials.md) · [UP documentation](components/up-docs.md).
Unadapted component starters describe expectations, not completed acceptance tests.
