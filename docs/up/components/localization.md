# UC-LOCALIZATION · Read an operator message in the chosen language

[Project scenarios](../README.md) · [Pinned localization contract](../../../.agents/skills/bmforge-localization/references/specification.md) · [Credential lifecycle](credentials.md)

## Use case

An operator asks for help, checks a credential delivery or exports public client trust. The tool explains the operation or refusal in the selected language if available. English is the only published language. A language preference must never change which credential is selected, the confirmation token, or the bytes of a trust export.

## Design and artifacts

The [credential command](../../../scripts/credentials.py) and [trust exporter](../../../scripts/export-client-trust.py) pass [stable message keys](../../../bmsmtp/constants/DText.py) to a renderer bound to one invocation. The [CLI selector](../../../bmsmtp/interface/cli.py) resolves an explicit language before parsing help; otherwise it reads the operator's environment as described in the [runbook](../../../README.md#operator-message-language).

```mermaid
sequenceDiagram
    actor Operator
    Operator->>CLI: Invoke command with optional --lang
    CLI->>Localizer: Select explicit tag or environment preference
    CLI->>Localizer: Render message key with named values
    Localizer-->>CLI: Selected text or English fallback
    CLI-->>Operator: Help, result, prompt or error
```

The [localizer](../../../bmsmtp/interface/Localizer.py) is an unchanged copy of the pinned implementation. The [English catalogue](../../../bmsmtp/locales/en.json) owns project-authored prose. Standard argparse boilerplate and operating-system or library diagnostics are not application messages. The SMTP protocol, provider commands, and runtime image do not use this catalogue.

## Acceptance

The [localization tests](../../../tests/test_localization.py) verify key parity with English and byte equality with the pin. A disposable partial catalogue exercises explicit selection, environment precedence, regional fallback, translated errors/help and per-message English fallback through the operator entry points. Separate checks cover substitution integrity and rejection of unknown keys and sibling languages. The fixture is not a published translation.

**Evidence:** All 19 tests passed on the localization working tree, including the [credential lifecycle tests](../../../tests/test_credentials.py) and [relay tests](../../../tests/test_relay.py) using exported trust in a loopback TLS session. No live IPA, K3s or Gmail operation was needed.
