# BMSMTP

A stateless, outbound-only SMTP relay for home-lab pods and LAN applications.
Each Debian K3s agent, **neuromancer** and **wintermute**, exposes its own implicit-TLS
SMTP endpoint on TCP **2465**. Both are active. The Fedora infrastructure hosts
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

## Build and test

Build on a machine with Docker or Podman; use an image architecture matching
the two agents. The runtime runs unprivileged and supports a read-only root
filesystem. The BMForge installer packages only the relay payload and version
metadata under `/opt/prod/bmsmtp` **in the image**; don't run the host installers
on the K3s agents.

```sh
docker build -t localhost/bmsmtp:local .
python3 -B -m unittest discover -s tests -v
docker save localhost/bmsmtp:local | gzip > bmsmtp-local.tar.gz
```

The tests use Linux host networking, random loopback ports, OpenSSL, Python 3
and the built image. For Podman set `CONTAINER_ENGINE=podman`. They use disposable
certificates and a local STARTTLS SMTP server, never Gmail or FreeIPA.

## Prepare runtime inputs

The following are operator steps for deployment, not part of the build.
Use the intended K3s context. Create namespace `bmsmtp` once. Work with credential
files outside the checkout. Keep private keys and passwords out of ConfigMaps,
images, command arguments and Git.

1. **Gmail:** use your existing msmtp config as the Secret key `msmtprc`.
   It must define `account gmail` with the Gmail sender/user, app password,
   `host smtp.gmail.com`, `port 587`, `auth on`, `tls on`, `tls_starttls on`
   and `tls_trust_file /etc/ssl/certs/ca-certificates.crt`. Remove the
   home-directory logfile directive (the filesystem is read-only); delivery
   errors already go to the container log. No default-account alias is needed.
2. **Relay identities:** issue a separate server-auth certificate for each node's
   client-facing DNS name. Supply its PEM chain (leaf first) and matching key.
   Only that node's DaemonSet mounts that key.
3. **Application identities:** use a dedicated FreeIPA lightweight sub-CA
   (default name `bmsmtp-clients`) and a client-auth profile. Restrict the CA ACL
   to the service principals permitted to send mail. Issue a distinct key per
   app, and use a **fresh key on renewal**: stunnel's peer pins identify the
   subject and public key. The SMART notifier is just a future client; this
   repository does not install or modify it.

On an IPA-enrolled administration machine with a Kerberos ticket that can read
the CA and its certificates, obtain the dedicated **public issuer certificate**
from FreeIPA as `issuer.pem` (not the lab root). Run the [trust export](scripts/export-client-trust.py)
with the system Python supplied with the FreeIPA client. It queries the CA's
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

Example initial provisioning (substitute your own external file paths):

```sh
kubectl create namespace bmsmtp
kubectl -n bmsmtp create secret generic bmsmtp-gmail --from-file=msmtprc=/secure/msmtprc
kubectl -n bmsmtp create secret tls bmsmtp-neuromancer-tls --cert=/secure/neuromancer-chain.pem --key=/secure/neuromancer.key
kubectl -n bmsmtp create secret tls bmsmtp-wintermute-tls --cert=/secure/wintermute-chain.pem --key=/secure/wintermute.key
kubectl -n bmsmtp create configmap bmsmtp-client-trust --from-file=client-issuer.pem=client-trust.pem
```

For subsequent trust exports, update the existing object:

```sh
kubectl -n bmsmtp create configmap bmsmtp-client-trust --from-file=client-issuer.pem=client-trust.pem --dry-run=client -o yaml | kubectl apply -f -
```

## Deploy and operate

1. Transfer the image archive to **each Debian agent** and import it locally
   with `sudo k3s ctr images import bmsmtp-local.tar.gz` (use the archive's
   actual filename). Alternatively, publish to your own registry and change
   the image reference in the [base manifest](k8s/base/relay.yaml). Prefer a
   distinct tag or digest for each upgrade so a previously imported image is
   not reused accidentally.
2. Verify `kubectl get nodes -L kubernetes.io/hostname` lists both intended node
   labels. Allow trusted pod and LAN traffic to TCP 2465 on those nodes, and
   outbound DNS and SMTP submission to Gmail from the pods. No public ingress
   is needed. No shared Service is required: the two addresses deliberately
   select different relays.
3. Review `kubectl kustomize k8s`, then `kubectl apply -k k8s`. The two
   node-specific DaemonSets reference the same Gmail Secret and trust bundle.
   Check `kubectl -n bmsmtp get pods -o wide`. TCP readiness indicates that
   the listener is up, not that Gmail or authentication is healthy.
4. Before patching a node, test the other endpoint from a pod and a LAN client.
   A credentialed handshake and SMTP greeting can be checked **without sending
   mail** (use an actual DNS name for HOST):
   `openssl s_client -connect HOST:2465 -servername HOST -verify_hostname HOST -verify_return_error -CAfile server-ca.pem -cert app.pem -key app.key -crlf`.
   Expect an SMTP 220 greeting; enter QUIT. A missing or unauthorized app
   certificate must not get a greeting. When authorized to send a real test
   alert, also verify Gmail submission and receipt before patching the next node.

For a trust/key refresh or image upgrade, restart one DaemonSet, wait for its
rollout and verify it before doing the other. For example:
`kubectl -n bmsmtp rollout restart ds/bmsmtp-neuromancer` followed by
`kubectl -n bmsmtp rollout status ds/bmsmtp-neuromancer`. For image changes,
stage the new reference on one node at a time, rather than applying a changed
image to both at once. Roll back by restoring that node's previous image reference.
Remove just the relay workloads with `kubectl delete -k k8s`; it leaves the
external Secrets, trust ConfigMap and namespace intact.
