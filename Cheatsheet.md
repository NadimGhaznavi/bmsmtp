**Good news — BMSMTP v0.2.0 is already published and ready for deployment.** I checked BMConHub directly from Sally and confirmed that the published image matches the digest recorded in the project.

The remaining work is preparing the Kubernetes environment and deploying the two relays.

## 1. Understand the deployment architecture

```text
                   Sally
              Build and test
                     │
                     ▼
                  BMConHub
       registry.lab.osoyalce.com
                     │
              ┌──────┴──────┐
              ▼             ▼
          Wintermute    Neuromancer
           Primary        Backup
           TCP 2465       TCP 2465
              │             │
              └──────┬──────┘
                     ▼
              smtp.gmail.com
                 TCP 587
```

Both nodes run the same container image. Each has its own TLS server identity and shares the Gmail configuration and application trust bundle.

| Component | Status |
|---|---|
| GitHub release `v0.2.0` | ✅ Released |
| Container image | ✅ Built and published |
| All 19 release tests | ✅ Passed on December 16 |
| Registry digest | ✅ Verified today |
| Kubernetes manifests | ✅ Configured on current branch |
| FreeIPA credential delivery | ⏳ Requires verification |
| Neuromancer deployment | ⏳ Unverified |
| Wintermute deployment | ⏳ Unverified |

## 2. Publishing the image

For future releases, the publishing process happens on **Sally**.

After creating a GitHub release, start from a clean checkout of its release tag and run:

```bash
cd /opt/dev/bmsmtp

tag=$(git describe --exact-match --match 'v[0-9]*' HEAD)
image="registry.lab.osoyalce.com/bmsmtp:$tag"

podman build -t "$image" . &&
CONTAINER_ENGINE=podman BMSMTP_IMAGE="$image" \
  python3 -B -m unittest discover -s tests -v &&
podman push "$image"
```

The build packages Debian, stunnel, msmtp and the BMSMTP configuration. Credentials remain outside the image.

Sally already has the BMConHub client certificate configured for registry authentication.

For this deployment, **skip the build and push**. The existing image is:

```text
registry.lab.osoyalce.com/bmsmtp:v0.2.0
```

Its verified manifest digest is:

```text
sha256:9021051c4a4bd8d92828b605dfa3c3b7f611dc7036c94be45626002e893ea07c
```

One important detail — use the Kubernetes manifests from the current `feat/maint-0.2.1` branch. The `v0.2.0` Git tag still contains the development image placeholder.

## 3. Prepare the Kubernetes environment

From an IPA-enrolled administration machine with access to your K3s cluster:

```bash
kubectl config get-contexts
kubectl config current-context
kubectl get nodes -L kubernetes.io/hostname
klist
```

Confirm that both agents are Ready and have these hostname labels:

- `wintermute`
- `neuromancer`

Also confirm that both K3s agents have BMConHub registry access, including the required TLS credentials.

Create the namespace if it doesn't already exist.

```bash
kubectl create namespace bmsmtp
```

**This is where we're currently blocked on Sally.** I found Podman and FreeIPA installed, but no `kubectl` on the current PATH, no readable default kubeconfig and no valid Kerberos ticket.

## 4. Provision the credentials

BMSMTP expects three existing FreeIPA vaults.

| FreeIPA vault | Contents |
|---|---|
| `bmsmtp-prod-gmail-config` | Gmail msmtp configuration and app password |
| `bmsmtp-prod-wintermute-identity` | Wintermute certificate chain and private key |
| `bmsmtp-prod-neuromancer-identity` | Neuromancer certificate chain and private key |

Each server certificate must match the DNS name clients will use.

Once those vaults are populated, set the expected Kubernetes context and Kerberos principal.

```bash
export CONTEXT='your-k3s-context'
export PRINCIPAL='your-user@YOUR.REALM'
```

Run the read-only preflight.

```bash
scripts/install.sh \
  --context "$CONTEXT" \
  --principal "$PRINCIPAL" \
  --check
```

If that passes, provision the Kubernetes Secrets.

```bash
scripts/install.sh \
  --context "$CONTEXT" \
  --principal "$PRINCIPAL"
```

Verify that the delivered credentials match their sources.

```bash
scripts/upgrade.sh \
  --context "$CONTEXT" \
  --principal "$PRINCIPAL"
```

These scripts manage credentials. The Kubernetes workloads are deployed separately.

## 5. Configure application trust

BMSMTP uses mutual TLS. Applications need an authorized client certificate before they can submit mail.

With the public certificate for the dedicated `bmsmtp-clients` FreeIPA sub-CA available, export the trust bundle.

```bash
python3 scripts/export-client-trust.py /secure/issuer.pem \
  > /secure/client-trust.pem
```

Create the Kubernetes ConfigMap after the export succeeds.

```bash
kubectl --context "$CONTEXT" -n bmsmtp \
  create configmap bmsmtp-client-trust \
  --from-file=client-issuer.pem=/secure/client-trust.pem
```

At least one application identity should be enrolled if we want to test authenticated submission.

## 6. Deploy Neuromancer first

I recommend bringing up the backup first and validating it before touching the primary.

The [Neuromancer overlay](/opt/dev/bmsmtp/k8s/neuromancer/kustomization.yaml) already selects the correct node and server identity.

```bash
kubectl --context "$CONTEXT" -n bmsmtp \
  apply -k k8s/neuromancer
```

Wait for readiness.

```bash
kubectl --context "$CONTEXT" -n bmsmtp \
  rollout status ds/bmsmtp-neuromancer --timeout=2m
```

Inspect the pod and logs.

```bash
kubectl -n bmsmtp get pods -o wide
kubectl -n bmsmtp logs ds/bmsmtp-neuromancer
```

Check the running image identity against the published digest.

```bash
kubectl -n bmsmtp get pods \
  -o custom-columns='NODE:.spec.nodeName,IMAGE:.status.containerStatuses[0].imageID'
```

If the image pull fails, stop here and resolve registry access.

### Test SMTP connectivity

Using an enrolled application's certificate and key, set `HOST` to Neuromancer's certificate-matching DNS name.

```bash
openssl s_client \
  -connect "$HOST:2465" \
  -servername "$HOST" \
  -verify_hostname "$HOST" \
  -verify_return_error \
  -CAfile server-ca.pem \
  -cert app.pem \
  -key app.key \
  -crlf
```

Expect successful certificate verification and an SMTP `220` greeting. Enter `QUIT` to disconnect without sending mail.

Also verify that a client without an authorized certificate cannot obtain an SMTP greeting.

## 7. Deploy Wintermute

Once Neuromancer passes those checks, deploy the primary.

```bash
kubectl --context "$CONTEXT" -n bmsmtp \
  apply -k k8s/wintermute

kubectl --context "$CONTEXT" -n bmsmtp \
  rollout status ds/bmsmtp-wintermute --timeout=2m
```

Repeat the image, log and TLS checks using Wintermute's DNS name.

Finally, verify both workloads.

```bash
kubectl -n bmsmtp get daemonsets
kubectl -n bmsmtp get pods -o wide
```

The expected end state is:

| DaemonSet | Desired | Ready | Node |
|---|---:|---:|---|
| `bmsmtp-neuromancer` | 1 | 1 | neuromancer |
| `bmsmtp-wintermute` | 1 | 1 | wintermute |

Test both endpoints from a LAN client and a Kubernetes pod. A separately authorized real test email will establish Gmail acceptance and receipt.

## Where I'd start

The image publishing work is complete. I'd tackle these three prerequisites next, in order:

1. Establish Kubernetes administrative access from Sally or your existing provisioner.
2. Verify that both K3s agents can pull from BMConHub.
3. Verify the three FreeIPA vaults and client certificate authority.

After that, the actual workload deployment is just two Kustomize applications with validation between them.

The full project runbook is in [README.md](/opt/dev/bmsmtp/README.md), and the [release acceptance record](/opt/dev/bmsmtp/docs/up/UC-RELAY.md) documents the completed image tests and outstanding live checks.

I've kept this walkthrough read-only. No files, credentials, workloads or registry images were changed.