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

The [relay tests](../../tests/test_relay.py) ran on 2026-12-16 against the cached v0.1.0 image, with disposable certificates, a mocked FreeIPA API and a loopback SMTP upstream.

| Case | Evidence | Observed |
| --- | --- | --- |
| Authenticated alert accepted | `test_delivery` | Client succeeded; fixture received the message with the configured sender. |
| Upstream rejected or offline | `test_upstream_rejection`, `test_upstream_offline` | Client received an SMTP DATA error in both cases. |
| Missing or unauthorized client identity | `test_unauthorized` | No usable SMTP session. |
| Primary unavailable | `test_node_maintenance` | Test client explicitly submitted to the surviving relay. Not automatic failover by the relay. |

The [rollout procedure](../../README.md#deploy-and-operate) is separate evidence: a TCP probe shows a listener, a credentialed greeting checks client access, and a real submission checks upstream access. No live K3s rollout, IPA issuance or Gmail delivery was exercised. Loss of the final reply is covered by the client contract, not by a test here.
