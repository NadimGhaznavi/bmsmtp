# UC-RELAY · Submit an authenticated alert

[Project scenarios](README.md)

**Intent:** The [client contract](../../README.md#what-a-client-needs) defines success as upstream acceptance, not inbox delivery. This is a review of the shipped design, not a proposal for a mail queue.

## Use case

A LAN or pod application presents its enrolled client certificate and submits an alert. If the upstream accepts the message, the application gets SMTP success. If the upstream rejects it, the application gets a failure; the relay does not queue a retry.

## Analysis

The application chooses the relay and owns retry decisions. The relay authenticates the application and submits under the configured sender. The upstream decides whether to accept the message. If the connection is lost after DATA but before the final reply, the application cannot infer whether submission succeeded.

## Design and artifacts

```mermaid
sequenceDiagram
    participant App
    participant TLS as stunnel
    participant Relay as msmtpd / msmtp
    participant Upstream
    App->>TLS: Connect using client certificate
    TLS->>Relay: Open session after authentication
    App->>Relay: Submit message over TLS session
    Relay->>Upstream: Submit using configured sender over STARTTLS
    alt Upstream accepts
        Relay-->>App: SMTP success
    else Upstream rejects
        Relay-->>App: SMTP failure
    end
```

The [stunnel configuration](../../relay/stunnel.conf) checks the chain and peer pin before starting the [session command](../../relay/session). The [trust exporter](../../scripts/export-client-trust.py) builds the public trust snapshot. The [DaemonSet](../../k8s/base/relay.yaml) mounts that trust, the server identity and the Gmail configuration; the [primary](../../k8s/wintermute/kustomization.yaml) and [backup](../../k8s/neuromancer/kustomization.yaml) select different node identities.

See [credentials](components/credentials.md) for the distinction between consuming mounted files and provisioning them, and [constants](components/constants.md) for the declared listener.

## Acceptance

### Local fixtures

On 2026-12-16 all 19 tests passed on Sally against the release image built from `v0.2.0` (revision `03a679b`). The [relay tests](../../tests/test_relay.py) used disposable certificates, a mocked FreeIPA API and a loopback SMTP upstream.

| Case | Evidence | Observed |
| --- | --- | --- |
| Authenticated alert accepted | `test_delivery` | Client succeeded; fixture received the message with the configured sender. |
| Upstream rejected or offline | `test_upstream_rejection`, `test_upstream_offline` | Client received an SMTP DATA error in both cases. |
| Missing or unauthorized client identity | `test_unauthorized` | No usable SMTP session. |
| Primary unavailable | `test_node_maintenance` | Test client explicitly submitted to the surviving relay. Not automatic failover by the relay. |

Loss of the final reply is covered by the client contract, not by a test here.

### Published image

Sally pushed `registry.lab.osoyalce.com/bmsmtp:v0.2.0` to BMConHub. Reading the manifest back confirmed that its configuration digest matched the tested image ID and its SHA-256 matched the push digest:

```text
sha256:9021051c4a4bd8d92828b605dfa3c3b7f611dc7036c94be45626002e893ea07c
```

Both node overlays select this tag through the [base workload](../../k8s/base/relay.yaml). The image and mounts agree on a single `identity.pem` file.

### Live lab acceptance

**2026-12-19:** All [three source vaults and the application issuer](components/credentials.md#live-freeipa-verification--2026-12-19) were verified in FreeIPA. Authenticated greeting checks require an enrolled client; downstream application integration is separate.

Sally's [three administrator contexts](../../Cheatsheet.md#3-prepare-the-kubernetes-environment) authenticated to the same K3s cluster. Each API server reported ready and allowed cluster-wide administration. All five nodes were Ready. A server-side namespace creation dry run succeeded without persisting a namespace. This checks administration access, not relay readiness.

After [credential delivery](components/credentials.md#live-k3s-delivery--2026-12-19), Sally applied the overlays from `ee1660f` to `lab-islands` in namespace `bmsmtp`. Neuromancer passed readiness, image, server identity and negative TLS checks before Wintermute was deployed. Enrollment was deferred, so the authorized greeting check remains open.

| Check on 2026-12-19 | Neuromancer | Wintermute |
| --- | --- | --- |
| DaemonSet desired / ready / available | 1 / 1 / 1 | 1 / 1 / 1 |
| Running pod image ID | Published digest above | Published digest above |
| K3s agent and pod restart policy | Enabled at boot, active, `Always` | Enabled at boot, active, `Always` |
| TCP 2465 from Sally and the opposite relay pod | Chain and hostname verified | Chain and hostname verified |
| Missing / self-signed client certificate from both locations | Certificate required / unknown CA | Certificate required / unknown CA |

Each DaemonSet maintains a relay on its assigned node when K3s returns after a reboot. Neither host was rebooted for this check.

Both stunnel instances logged an OCSP signer verification error at startup and supplied no stapled response. Direct checks from Sally against the FreeIPA responder verified both signed responses and returned `good` for both server certificates. Stapling remains unresolved.

After enrolling the first application, refresh trust and check for an authenticated SMTP 220 greeting on both endpoints using the [runbook](../../README.md#deploy-and-operate). No mail was sent. Gmail acceptance and receipt require a separately authorized test message.
