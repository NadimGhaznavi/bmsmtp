# BMSMTP

A stateless, outbound-only SMTP relay for home-lab pods and LAN applications.
**Wintermute** is the primary relay; **Neuromancer** is the backup. Each Debian
K3s agent exposes its own implicit-TLS SMTP endpoint on TCP **2465**. The Fedora infrastructure hosts
(kermit, paris and islands) do not run relay pods.

An application presents its FreeIPA client certificate to stunnel, which starts
one msmtpd session over stdin/stdout. There is no plaintext network listener.
msmtp submits the message to Gmail over verified STARTTLS. The Gmail account
sets the envelope sender and From header; apps can set Reply-To. SMTP success
means the upstream accepted the message, not that it reached the recipient's
inbox. There is no spool, persistent volume, NFS, or background retry.

## What a client needs

- The two **node DNS names**, resolvable from the client and matching the DNS SANs
  in the nodes' server certificates. Connect to the preferred node at port 2465
  with TLS from the start (not STARTTLS). Verify the server chain and hostname.
- The FreeIPA server CA trust chain, plus the application's own client-auth
  certificate and private key. The same client identity works on either node.
  Clients do not need an SMTP password or the Gmail credential.
- A short connection timeout. If the primary is unreachable, connect to the
  secondary. Do not bypass a certificate error. Surface an upstream SMTP
  rejection to the caller. If the connection is lost after the end of DATA but
  before the final reply, the outcome is unknown: do not automatically resend.

## Build, test and publish

On Sally, build from a clean checkout of the GitHub release tag. Use that exact
tag (including the `v`) for the [BMConHub](https://nadimghaznavi.github.io/bmconhub/) image:

```sh
tag=$(git describe --exact-match --match 'v[0-9]*' HEAD) &&
image="registry.lab.osoyalce.com/bmsmtp:$tag" &&
podman build -t "$image" . &&
CONTAINER_ENGINE=podman BMSMTP_IMAGE="$image" python3 -B -m unittest discover -s tests -v &&
podman push "$image"
```

The test host needs `kubectl` on its PATH to render the two overlays locally.
The suite checks their ports, the built image's exposed port, and stunnel's
binding against the [CMDB listener declaration](bmsmtp/constants/DBMSMTP.py).
It uses disposable certificates and a local SMTP server, not K3s, Gmail or FreeIPA.
If the registry is unavailable, stop; there is no alternate publishing path.

## Prepare runtime inputs

The following are operator steps for deployment, not part of the build.
Use the intended K3s context. Create namespace `bmsmtp` once. Work with credential
files outside the checkout. Keep private keys and passwords out of ConfigMaps,
images, command arguments and Git.

1. **Gmail:** stage your existing msmtp config in the issuer-managed standard
   shared FreeIPA vault `bmsmtp-prod-gmail-config`. The relay mounts it as `msmtprc`.
   It must define `account gmail` with the Gmail sender/user, app password,
   `host smtp.gmail.com`, `port 587`, `auth on`, `tls on`, `tls_starttls on`
   and `tls_trust_file /etc/ssl/certs/ca-certificates.crt`. Remove the
   home-directory logfile directive (the filesystem is read-only); delivery
   errors already go to the container log. No default-account alias is needed.
2. **Relay identities:** issue a separate server-auth certificate for each node's
   client-facing DNS name. Store its PEM chain (leaf first), followed by its
   matching unencrypted private key, as one private value in
   `bmsmtp-prod-neuromancer-identity` or `bmsmtp-prod-wintermute-identity`.
   Keep the bundle private (0600 while staging). Only that node mounts it.
3. **Application identities:** use a dedicated FreeIPA lightweight sub-CA
   (default name `bmsmtp-clients`) and a client-auth profile. Restrict the CA ACL
   to the service principals permitted to send mail. Issue a distinct key per
   app, and use a **fresh key on renewal**: stunnel's peer pins identify the
   subject and public key. The SMART notifier is just a future client; this
   repository does not install or modify it.

On an IPA-enrolled administration machine with a Kerberos ticket that can read
the CA and its certificates, obtain the dedicated **public issuer certificate**
from FreeIPA as `issuer.pem` (not the lab root). Run the [trust export](scripts/export-client-trust.py)
with the FreeIPA client’s system Python (3.11 or newer). It queries the CA's
valid certificates, checks they chain to the chosen issuer, and emits only
public trust material. No CA signing key goes into Kubernetes.

```sh
python3 scripts/export-client-trust.py /secure/issuer.pem > client-trust.new &&
  mv client-trust.new client-trust.pem
```

This snapshot avoids assuming a FreeIPA lightweight sub-CA publishes a separate
CRL, and avoids a live IPA dependency during SMTP. The relay requires **both**
a valid chain and a pinned client identity. An empty enrollment admits no apps.
Trust is a snapshot, not a live revocation feed: after issue, renewal, or
revocation, export it again, update the ConfigMap, and restart/verify each
relay in turn. Until a relay reloads, it uses its previous trust. If the
issuer itself is compromised, take the endpoints offline until trust is replaced.

### Operator message language

The trust exporter and credential commands accept `--lang` (for example,
`scripts/uninstall.sh --lang en --help`). Without it they use the first nonempty
value of `LC_ALL`, `LC_MESSAGES`, or `LANG`. English is the only published
catalogue and the fallback for unsupported languages. Language affects
project-authored messages, not credential names, confirmation tokens or PEM output.

### Deliver and verify credentials

Use the [manifest](credentials.json) on the IPA-enrolled Linux provisioner with
Python 3.11 or newer, OpenSSL, `ipa`, `klist` and `kubectl`. The provisioner needs read access
to the three source vaults and permissions to get, create, update and delete
the managed Secrets in the `bmsmtp` namespace. Retirement also reads the relay
DaemonSets and lists their pods. The pod needs neither a Kerberos ticket nor Kubernetes API access.
Set `CONTEXT` and `PRINCIPAL` to the **expected** kubeconfig context and full
Kerberos principal for the deployment, independently of the current selections.
Create the namespace once; then run:

```sh
scripts/install.sh --context "$CONTEXT" --principal "$PRINCIPAL" --check
scripts/install.sh --context "$CONTEXT" --principal "$PRINCIPAL"
scripts/upgrade.sh --context "$CONTEXT" --principal "$PRINCIPAL"
kubectl --context "$CONTEXT" -n bmsmtp create configmap bmsmtp-client-trust --from-file=client-issuer.pem=client-trust.pem
```

Install preflights all deliveries, then creates missing
Secrets or reconciles changed **owned** ones. Repeating it with unchanged
sources writes nothing. Upgrade compares each delivery byte-for-byte with its
source and fails on drift; it does not repair or rotate. The TLS checks validate
the leaf/key match and reject an expired leaf. Use the handshake below for CA
and hostname verification. Neither byte comparison nor a greeting authenticates to Gmail.

When a provider exits with an error, the command reports the failed operation,
its exit status and any safe error text on stderr. For example, if FreeIPA
reports `bmsmtp-prod-gmail-config: vault not found` during `ipa vault-show`,
check the shared vault name and the provisioner's access. Install expects the
issuer to have staged that vault already. It stops before writing any Secrets
if preflight fails.

After issuer renewal use `scripts/credentials.sh provision --key KEY
--context "$CONTEXT" --principal "$PRINCIPAL"` to reconcile just the selected delivery,
then restart and verify the affected relay(s). If an apply is interrupted, correct
the reported failure and rerun; already matching deliveries are left alone.

For subsequent trust exports, update the existing object:

```sh
kubectl -n bmsmtp create configmap bmsmtp-client-trust --from-file=client-issuer.pem=client-trust.pem --dry-run=client -o yaml | kubectl apply -f -
```

## Deploy and operate

Each node has its own DaemonSet in the `bmsmtp` namespace. Keep `k3s-agent`
enabled at boot on both hosts. When a node rejoins K3s, its DaemonSet
maintains one relay there. After a reboot, check `kubectl -n bmsmtp get ds,pods -o wide`
for one Ready pod on each target. The pod name can change.

1. Set the image in the [base manifest](k8s/base/relay.yaml) to the exact
   reference published from Sally. If the image pull fails, stop the rollout.
2. Verify `kubectl get nodes -L kubernetes.io/hostname` lists both intended node
   labels. Allow trusted pod and LAN traffic to TCP 2465 on those nodes, and
   outbound DNS and SMTP submission to Gmail from the pods. No public ingress
   is needed. No shared Service is required: the two addresses deliberately
   select different relays.
3. Apply the backup first: `kubectl -n bmsmtp apply -k k8s/neuromancer`.
   Wait for `kubectl -n bmsmtp rollout status ds/bmsmtp-neuromancer --timeout=2m`
   and verify the greeting below before repeating for Wintermute.
4. Before patching a node, test the other endpoint from a pod and a LAN client.
   A credentialed handshake and SMTP greeting can be checked **without sending
   mail** (use an actual DNS name for HOST):
   `openssl s_client -connect HOST:2465 -servername HOST -verify_hostname HOST -verify_return_error -CAfile server-ca.pem -cert app.pem -key app.key -crlf`.
   Expect an SMTP 220 greeting; enter QUIT. A missing or unauthorized app
   certificate must not get a greeting. When authorized to send a real test
   alert, also verify Gmail submission and receipt before patching the next node.

For a trust/key refresh, restart one DaemonSet, wait for its
rollout and verify it before doing the other. For example:
`kubectl -n bmsmtp rollout restart ds/bmsmtp-neuromancer` followed by
`kubectl -n bmsmtp rollout status ds/bmsmtp-neuromancer`. To roll back an image,
restore its previous release tag and reapply the affected overlay.

### Remove or decommission

Remove the workloads with `kubectl --context "$CONTEXT" delete -k k8s`.
The credential phase of ordinary uninstall, `scripts/uninstall.sh`,
retains all deliveries without contacting Vault or K3s. Reinstall can reuse them.
The namespace and public trust ConfigMap have a separate operator-managed lifecycle.

To retire the deliveries after both relays and their pods have stopped:

```sh
scripts/uninstall.sh --context "$CONTEXT" --decommission --check
scripts/uninstall.sh --context "$CONTEXT" --decommission
```

The second command asks for `bmsmtp` before deleting anything. Run it from the
source checkout; no installed image or Vault access is required. It removes only
the verified, BMSMTP-owned Secret versions. For one delivery use
`scripts/credentials.sh revoke --key KEY --context "$CONTEXT"` after stopping
its consumers. Actual Gmail password revocation and certificate retirement belong
to their issuers. Never delete a source vault to repair delivery drift.
