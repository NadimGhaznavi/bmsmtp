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

### Live FreeIPA verification — 2026-12-19

From Sally at revision `ee1660f`, the operator created the three standard shared vaults in the [manifest](../../../credentials.json). The provisioner's `vault_value` and `check_identity` functions read and verified both server bundles in memory. The two keys are distinct. OpenSSL verified the IPA chain, TLS server purpose and DNS name for each host: `neuromancer.lab.osoyalce.com` and `wintermute.lab.osoyalce.com`. Both certificates expire on 2028-12-19.

The `bmsmtp-clients` sub-CA chains to the lab CA. Its dedicated ACL pairs it with the client-authentication-only `bmsmtpClientCert` profile. No application service has been granted access. The [trust exporter](../../../scripts/export-client-trust.py) succeeded with the issuer and no enrolled clients. This does not establish an authenticated SMTP session.

The Gmail vault was empty before staging. The operator copied only the Gmail account settings from Wintermute, omitting the host logfile and default alias. The source was unchanged. The configuration passed `msmtp --pretend` offline and the provisioner's `vault_value` readback matched the prepared input byte-for-byte.

### Live K3s delivery — 2026-12-19

On Sally at revision `ee1660f`, the [install preflight and install](../../../README.md#deliver-and-verify-credentials) succeeded against `lab-islands`. The [upgrade check](../../../scripts/upgrade.sh) independently confirmed all three Secrets in namespace `bmsmtp` matched their external vaults. K3s reported encryption enabled and matching server encryption hashes. The public trust ConfigMap matched the export with no enrolled applications.

See [live relay checks](../UC-RELAY.md#live-lab-acceptance) for workload status. Gmail authentication and mail submission remain untested in the lab.
