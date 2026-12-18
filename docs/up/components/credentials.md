# UC-CREDENTIALS · Reuse and retire relay credentials

[Project scenarios](../README.md) · [Pinned credential contract](../../../.agents/skills/bmforge-credentials/references/specification.md) 0.1.0 · [Installation](installation.md) · [Authenticated submission](../UC-RELAY.md)

**Intent:** The approved lifecycle scope covers the Gmail configuration and one server identity per relay. It changes delivery and verification, not SMTP behavior or credential issuance.

## Use case and analysis

An operator prepares the relays, verifies their deliveries before upgrade and removes or reinstalls the workload without losing access. An issuer changes the source values; BMSMTP owns only the copies it explicitly created. The operator may retire those copies after stopping consumers, even after a previous uninstall. A foreign Secret, incorrect target, or inconsistent delivery must not be treated as success.

## Design and artifacts

The [manifest](../../../credentials.json) identifies three external vaults, not secret values. The [provisioner](../../../scripts/credentials.py) checks the Kubernetes context and, when reading Vault, the Kerberos principal and realm. It preflights the entire requested operation before its first write. Each node receives a single private PEM bundle so the cert and key change together. Ownership checks refuse foreign Secrets; API preconditions refuse concurrent changes. A partial operation can be retried.

```mermaid
sequenceDiagram
    actor Operator
    participant Helper as Credential helper
    participant IPA as Issuer-managed Vault
    participant K3s
    Operator->>Helper: Install or verify for expected target
    Helper->>K3s: Inspect named deliveries and ownership
    Helper->>IPA: Read external sources
    break Provider exits with an error during preflight
        Helper-->>Operator: Report operation, exit status and safe diagnostic
    end
    alt Install and owned delivery differs or is absent
        Helper->>K3s: Preview all writes, then reconcile differences
    else Upgrade
        Helper-->>Operator: Match or fail without mutation
    end
    Operator->>Helper: Decommission after workload removal
    Helper->>K3s: Check consumers, ownership and deletion preconditions
    Operator->>Helper: Confirm project
    Helper->>K3s: Delete only inspected deliveries; no issuer operation
```

The [install command](../../../scripts/install.sh) calls the provisioner. The [K3s volumes](../../../k8s/base/relay.yaml) and [stunnel configuration](../../../relay/stunnel.conf) consume the delivered files, not vault credentials. The [runbook](../../../README.md#deliver-and-verify-credentials) covers provisioning, renewal and retirement.

When a provider fails, the operator needs to distinguish a missing vault from
a problem with access or connectivity. The provisioner's `command` function
reports the operation and exit status through the [English catalogue](../../../bmsmtp/locales/en.json).
It filters stderr for credential material and keeps provider stdout private.
The operation and status remain available if there is no safe error text.

## Acceptance

- `test_install_check_reports_missing_shared_vault` runs the install wrapper against disposable providers and checks the FreeIPA error on stderr. The [provider failure tests](../../../tests/test_credentials.py) also cover echoed output, encoded Secret data and PEM material.
- [Credential tests](../../../tests/test_credentials.py): simulated provider boundaries and disposable OpenSSL material for preview, idempotent provision, drift, renewal, target and ownership refusal, interrupted apply, retention, reinstall and delayed decommission. External sources survive.
- [Relay tests](../../../tests/test_relay.py): real local stunnel/msmtp image and temporary upstream exercise the combined PEM and SMTP success/failure path. The image payload and its version marker are checked separately from cluster state.
- No live FreeIPA, K3s or Gmail check. Byte equality and a valid key pair do not prove that Gmail accepts the account, that the server certificate matches the intended DNS name, or that the operator has rolled out the new image.
