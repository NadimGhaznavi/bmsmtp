"""Manage the relay's K3s credential deliveries, never the issuer's credentials."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
# The shell entry point uses isolated Python and may run outside the checkout.
sys.path.insert(0, str(ROOT))
from bmsmtp.constants.DText import DText
from bmsmtp.interface.cli import command_parser

BMFORGE_COMPONENT = {"id": "bmforge.credentials", "spec_version": "0.1.0"}
PROJECT = "bmsmtp"
NODES = ("neuromancer", "wintermute")
REQUIRED_KEYS = {"gmail-config", *(f"{node}-identity" for node in NODES)}
OWNER = "bmforge/owner"
LIFECYCLE = {"install": "provision", "upgrade": "verify", "uninstall": "retain"}


class CredentialError(ValueError):
    """Carry a safe message key and substitutions to the operator interface."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key = key
        self.values = values


def require(condition, key, **values):
    if not condition:
        raise CredentialError(key, **values)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), DText.MANIFEST_DUPLICATE)
    return result


def manifest():
    path = ROOT / "credentials.json"
    require(path.is_file() and not path.is_symlink(), DText.MANIFEST_MISSING)
    cfg = json.loads(path.read_bytes(), object_pairs_hook=unique)
    entries = cfg["credentials"]
    require(cfg["project"] == PROJECT and set(entries) == REQUIRED_KEYS,
            DText.MANIFEST_MISMATCH)
    vaults = set()
    for item in entries.values():
        require(set(item) == {"type", "vault", "namespace"} and item["type"] == "external"
                and item["namespace"] == PROJECT and re.fullmatch(r"[a-z][a-z0-9_-]{0,123}", item["vault"])
                and item["vault"] not in vaults, DText.MANIFEST_INVALID)
        vaults.add(item["vault"])
    return entries


def provider_operation(args):
    """Identify the operation without printing options, selectors or file descriptors."""
    provider, *words = args
    if provider == "kubectl" and "--namespace" in words:
        words = words[words.index("--namespace") + 2:]
    label = [provider]
    for word in words:
        if word.startswith("-"):
            break
        label.append(word)
    return " ".join(label)


def provider_diagnostic(result, data):
    """Keep stderr separate from provider results and reject echoed credential data."""
    # kubectl may quote a Secret request in a validation error. OpenSSL reads
    # the PEM bundle directly. Neither input belongs in an operator message.
    private = [result.stdout.strip(), data]
    if data and result.args[0] == "kubectl":
        value = json.loads(data).get("data", {}).get("value")
        if value:
            private.extend((value.encode(), base64.b64decode(value)))
    lines = []
    for line in result.stderr.splitlines():
        line = line.strip()
        if b"-----BEGIN " in line:
            break
        if not line or any(line in value or value in line for value in private if value):
            continue
        if re.search(rb"""\b(password|token|authorization|client-key-data|client-secret)\b["']*\s*[:=]"""
                     rb"|^password\s+\S+", line, re.IGNORECASE):
            continue
        lines.append(line.decode(errors="replace"))
    return "\n".join(lines)


def command(args, *, data=b"", fd=None):
    result = subprocess.run(args, input=data, capture_output=True, timeout=60,
                            env=dict(os.environ, LC_ALL="C"), pass_fds=() if fd is None else (fd,))
    if result.returncode:
        detail = provider_diagnostic(result, data)
        raise CredentialError(DText.PROVIDER_FAILED, operation=provider_operation(args),
                              status=result.returncode, detail=f"\n{detail}" if detail else "")
    return result.stdout


def check_target(context, principal, *, needs_vault):
    if needs_vault:
        require(principal and "@" in principal, DText.TARGET_PRINCIPAL)
    require(context and command(["kubectl", "config", "current-context"]).decode().strip() == context,
            DText.TARGET_CONTEXT)
    if needs_vault:
        ticket = command(["klist"]).decode().splitlines()
        require(f"Default principal: {principal}" in ticket, DText.TARGET_WRONG_PRINCIPAL)
        realm = principal.rsplit("@", 1)[1]
        settings = command(["ipa", "env", "realm"]).decode().splitlines()
        require(f"realm: {realm}" in [line.strip() for line in settings], DText.TARGET_WRONG_REALM)


def vault_value(vault):
    attributes = command(["ipa", "vault-show", vault, "--shared", "--raw"]).decode().splitlines()
    fields = [line.strip() for line in attributes]
    require(f"cn: {vault}" in fields and "ipavaulttype: standard" in fields,
            DText.VAULT_UNEXPECTED, vault=vault)
    with os.fdopen(os.memfd_create("credential"), "w+b") as stream:
        fd = stream.fileno()
        command(["ipa", "vault-retrieve", vault, "--shared", "--out", f"/proc/self/fd/{fd}"], fd=fd)
        stream.seek(0)
        value = stream.read()
    require(value, DText.VAULT_EMPTY, vault=vault)
    return value


def check_identity(key, bundle):
    require(bundle.startswith(b"-----BEGIN CERTIFICATE-----"), DText.IDENTITY_LEAF, credential=key)
    public = command(["openssl", "x509", "-noout", "-pubkey"], data=bundle)
    private_public = command(["openssl", "pkey", "-passin", "pass:", "-pubout"], data=bundle)
    require(public == private_public, DText.IDENTITY_MISMATCH, credential=key)
    command(["openssl", "x509", "-noout", "-checkend", "0"], data=bundle)


def read_delivery(cli, name, owner):
    raw = command([*cli, "get", "secret", name, "--ignore-not-found", "-o", "json"])
    if not raw.strip():
        return None, None
    obj = json.loads(raw)
    meta = obj["metadata"]
    require(meta["name"] == name and meta["namespace"] == PROJECT
            and meta.get("annotations", {}).get(OWNER) == owner
            and obj["type"] == "Opaque" and set(obj.get("data", {})) == {"value"}
            and not obj.get("immutable") and not meta.get("ownerReferences")
            and not meta.get("deletionTimestamp") and not meta.get("finalizers")
            and meta.get("uid") and meta.get("resourceVersion"),
            DText.DELIVERY_UNOWNED, name=name)
    return meta, base64.b64decode(obj["data"]["value"], validate=True)


def plan(cli, key, item, action, text):
    name = f"{PROJECT}-{key}"
    identity = json.dumps([PROJECT, key, item], sort_keys=True).encode()
    owner = "bmforge-" + hashlib.sha256(identity).hexdigest()[:32]
    meta, delivered = read_delivery(cli, name, owner)
    if action == "revoke":
        if meta is None:
            print(text(DText.DELIVERY_ALREADY_ABSENT, name=name))
            return None
        print(text(DText.DELIVERY_REMOVE, name=name, vault=item["vault"]))
        options = {"apiVersion": "v1", "kind": "DeleteOptions",
                   "preconditions": {"uid": meta["uid"], "resourceVersion": meta["resourceVersion"]}}
        path = f"/api/v1/namespaces/{PROJECT}/secrets/{name}"
        return [*cli, "delete", "--raw", path, "-f", "-"], options

    value = vault_value(item["vault"])
    if key.endswith("-identity"):
        check_identity(key, value)
    if value == delivered:
        print(text(DText.DELIVERY_MATCH, name=name))
        return None
    print(text(DText.DELIVERY_ABSENT if meta is None else DText.DELIVERY_DIFFERS, name=name))
    if action == "status":
        return None
    require(action != "verify", DText.DELIVERY_VERIFY_ABSENT if meta is None else DText.DELIVERY_VERIFY_DIFFERS,
            name=name)
    verb = "replace" if meta else "create"
    print(text(DText.DELIVERY_REPLACE if meta else DText.DELIVERY_CREATE, name=name, vault=item["vault"]))
    metadata = meta or {"name": name, "namespace": PROJECT, "annotations": {OWNER: owner}}
    obj = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": metadata,
           "data": {"value": base64.b64encode(value).decode()}}
    return [*cli, verb, "-f", "-"], obj


def check_consumers_stopped(cli, keys):
    nodes = [node for node in NODES if "gmail-config" in keys or f"{node}-identity" in keys]
    for node in nodes:
        workloads = command([*cli, "get", "daemonset", f"{PROJECT}-{node}", "--ignore-not-found", "-o", "name"])
        pods = command([*cli, "get", "pods", "-l", f"app={PROJECT},relay-node={node}", "-o", "name"])
        require(not workloads.strip() and not pods.strip(), DText.RETIRE_STOP, node=node)


def main(argv=None):
    parser, text = command_parser(DText.CREDENTIAL_DESCRIPTION, argv)
    parser.add_argument("action", choices=[*LIFECYCLE, "provision", "verify", "status", "rotate", "revoke"])
    parser.add_argument("--context", help=text(DText.CREDENTIAL_CONTEXT))
    parser.add_argument("--principal", help=text(DText.CREDENTIAL_PRINCIPAL))
    parser.add_argument("--key", choices=sorted(REQUIRED_KEYS), help=text(DText.CREDENTIAL_KEY))
    parser.add_argument("--check", action="store_true", help=text(DText.CREDENTIAL_CHECK))
    parser.add_argument("--decommission", action="store_true", help=text(DText.CREDENTIAL_DECOMMISSION))
    args = parser.parse_args(argv)
    if args.decommission and args.action != "uninstall":
        parser.error(text(DText.CREDENTIAL_REQUIRE_UNINSTALL))
    if args.key and args.action in LIFECYCLE:
        parser.error(text(DText.CREDENTIAL_ENTIRE_MANIFEST))
    if args.action in ("rotate", "revoke") and not args.key:
        parser.error(text(DText.CREDENTIAL_REQUIRE_KEY))
    if args.action == "rotate":
        parser.error(text(DText.CREDENTIAL_ISSUER_RENEW))
    try:
        execute(args, text)
    except EOFError:
        raise ValueError(text(DText.CREDENTIAL_CONFIRM_REQUIRED)) from None
    except CredentialError as error:
        raise ValueError(text(DText.CREDENTIAL_FAILED, reason=text(error.key, **error.values))) from error
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
        raise ValueError(text(DText.CREDENTIAL_FAILED, reason=str(error))) from error


def execute(args, text):
    entries = manifest()
    if args.key:
        entries = {args.key: entries[args.key]}
    action = "revoke" if args.decommission else LIFECYCLE.get(args.action, args.action)
    if action == "retain":
        print(text(DText.CREDENTIAL_RETAIN))
        return
    check_target(args.context, args.principal, needs_vault=action != "revoke")
    cli = ["kubectl", "--context", args.context, "--namespace", PROJECT]
    if action == "revoke":
        check_consumers_stopped(cli, entries)
    steps = [plan(cli, key, item, action, text) for key, item in entries.items()]
    # Check admission and RBAC for every pending write before applying the first.
    # A concurrent change can still conflict; replace and delete are conditional.
    pending = [step for step in steps if step is not None]
    for command_args, body in pending:
        if action == "revoke":
            command(command_args, data=json.dumps({**body, "dryRun": ["All"]}).encode())
        else:
            command([*command_args, "--dry-run=server"], data=json.dumps(body).encode())
    if args.check or not pending:
        return
    if action == "revoke":
        require(input(text(DText.RETIRE_CONFIRM, project=PROJECT)) == PROJECT,
                DText.CREDENTIAL_CONFIRM_REQUIRED)
    for command_args, body in pending:
        command(command_args, data=json.dumps(body).encode())
    for key, item in entries.items():
        if action == "revoke":
            require(plan(cli, key, item, action, text) is None, DText.RETIRE_PRESENT, credential=key)
        else:
            plan(cli, key, item, "verify", text)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
