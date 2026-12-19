**BMSMTP v0.2.0 is running on both nodes as of 2026-12-19.** Check the [live results](docs/up/UC-RELAY.md#live-lab-acceptance) for TLS checks and the outstanding OCSP stapling issue.

For a routine status check, run `kubectl -n bmsmtp get ds,pods -o wide`. Each node starts K3s at boot and its DaemonSet keeps one pod running. The steps below document the initial rollout. For the first application, start at [application trust](#5-configure-application-trust).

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
| Registry digest | ✅ Verified on December 16 |
| Kubernetes manifests | ✅ Configured on current branch |
| FreeIPA credential delivery | All three Secrets verified |
| Neuromancer deployment | 1/1 Ready |
| Wintermute deployment | 1/1 Ready |
| Application access | No clients enrolled |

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

Use the Kubernetes manifests from `v0.2.1` or later for this image. The `v0.2.0` Git tag still contains the development image placeholder.

## 3. Prepare the Kubernetes environment

Sally is the lab's administration workstation. It does not need to join K3s, run an agent, or stay online after deployment. BMSMTP provisioning uses two independent kinds of access:

- A Kerberos ticket for an IPA principal allowed to retrieve the three source vaults. Sally already has the [local tools](README.md#deliver-and-verify-credentials), including the FreeIPA Python bindings for trust export.
- A [kubeconfig for remote access](https://docs.k3s.io/cluster-access) for the local user `dan`. The `sally-lab-admin` identity has a dedicated ClusterRoleBinding to `cluster-admin` for all namespaces. Keep it on Sally, not in application pods. Renew its client certificate before 2027-12-19. To withdraw its admin rights, remove that binding from another authorized session.

Use `kubectl` as `dan`, without sudo. The default context is `lab-islands`. The alternate contexts `lab-kermit` and `lab-paris` reach the same cluster through different servers on TCP 6443. Switching is manual, for example `kubectl config use-context lab-kermit`. Confirm the intended target before issuing cluster commands:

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

The lab namespace already exists. Confirm it before provisioning:

```bash
kubectl get namespace bmsmtp
```

## 4. Provision the credentials

BMSMTP expects three existing FreeIPA vaults.

| FreeIPA vault | Contents |
|---|---|
| `bmsmtp-prod-gmail-config` | Gmail msmtp configuration and app password |
| `bmsmtp-prod-wintermute-identity` | Wintermute certificate chain and private key |
| `bmsmtp-prod-neuromancer-identity` | Neuromancer certificate chain and private key |

On 2026-12-19 both server identities and the Gmail configuration were [verified in FreeIPA](docs/up/components/credentials.md#live-freeipa-verification--2026-12-19). The offline configuration check did not authenticate to Gmail. Do not put the app password in a shell argument or in Git.

Set the expected Kubernetes context and Kerberos principal. If using an alternate server, set `CONTEXT` to that context explicitly.

```bash
export CONTEXT='lab-islands'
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

The dedicated `bmsmtp-clients` ACL uses the `bmsmtpClientCert` profile. Only grant an approved application service access. After issuing its certificate, export the public issuer and refresh the trust bundle:

```bash
ipa ca-show bmsmtp-clients --certificate-out=/secure/issuer.pem &&
  python3 scripts/export-client-trust.py /secure/issuer.pem > /secure/client-trust.new &&
  mv /secure/client-trust.new /secure/client-trust.pem
```

The trust ConfigMap already exists. After a successful export, update it in place.

```bash
kubectl --context "$CONTEXT" -n bmsmtp \
  create configmap bmsmtp-client-trust \
  --from-file=client-issuer.pem=/secure/client-trust.pem --dry-run=client -o yaml |
  kubectl --context "$CONTEXT" -n bmsmtp apply -f -
```

For an existing deployment, [restart and verify](README.md#deploy-and-operate) each DaemonSet in turn, starting with Neuromancer. An enrolled identity is required to test authenticated submission.

## 6. Deploy Neuromancer first

I recommend bringing up the backup first and validating it before touching the primary.

The [Neuromancer overlay](k8s/neuromancer/kustomization.yaml) already selects the correct node and server identity.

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

The full project runbook is in [README.md](README.md).
