# UC-LOCALIZATION · Read a message in the chosen language

[Project scenarios](../README.md) · [bmforge-localization](../../../.agents/skills/bmforge-localization/references/specification.md) `__SPEC_VERSION__` · [Pin](../../../.agents/bmforge/lock.json)

**Starter · unverified.** Confirm the project goal and record the decision before treating it as approved.

## Use case

A user requests a supported language and sees the appropriate message. An unsupported choice falls back to the documented default.

[Analysis](#analysis) · [Design](#design) · [Artifacts](#artifacts) · [Acceptance](#acceptance)

## Analysis

The request supplies a preference. The catalogue resolves a message key and substitutions without changing the underlying data.

## Design

Use the local Localizer, DText keys and English catalogue. Keep selection local to the request and machine identifiers stable.

**Pinned references only** — [`Localizer.py`](../../../.agents/skills/bmforge-localization/assets/Localizer.py) · [`DText.py`](../../../.agents/skills/bmforge-localization/assets/DText.py) · [`en.json`](../../../.agents/skills/bmforge-localization/assets/en.json)

## Acceptance

Compare explicit language selection with the default. Check substitutions and isolation across two requests.

**Evidence** — Not run. Link tests and record the revision and observed results.

## Artifacts

Link the catalogue, message keys, selector and language tests.
