"""Manage the relay's K3s credential deliveries, never the issuer's credentials."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BMFORGE_COMPONENT = {"id": "bmforge.credentials", "spec_version": "0.1.0"}
ROOT = Path(__file__).resolve().parents[1]
PROJECT = "bmsmtp"
NODES = ("neuromancer", "wintermute")
REQUIRED_KEYS = {"gmail-config", *(f"{node}-identity" for node in NODES)}
OWNER = "bmforge/owner"
LIFECYCLE = {"install": "provision", "upgrade": "verify", "uninstall": "retain"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate credential manifest field")
    return result


def manifest():
    path = ROOT / "credentials.json"
    require(path.is_file() and not path.is_symlink(), "Missing regular credentials.json")
    cfg = json.loads(path.read_bytes(), object_pairs_hook=unique)
    entries = cfg["credentials"]
    require(cfg["project"] == PROJECT and set(entries) == REQUIRED_KEYS,
            "Manifest does not match the relay's required credential set")
    vaults = set()
    for item in entries.values():
        require(set(item) == {"type", "vault", "namespace"} and item["type"] == "external"
                and item["namespace"] == PROJECT and re.fullmatch(r"[a-z][a-z0-9_-]{0,123}", item["vault"])
                and item["vault"] not in vaults, "Invalid or duplicate relay credential declaration")
        vaults.add(item["vault"])
    return entries


def command(args, *, data=b"", fd=None):
    # Provider diagnostics can echo input; report the operation, not its output.
    result = subprocess.run(args, input=data, capture_output=True, timeout=60,
                            env=dict(os.environ, LC_ALL="C"), pass_fds=() if fd is None else (fd,))
    require(result.returncode == 0, f"{args[0]} failed; check target, access and service availability")
    return result.stdout


def check_target(context, principal, *, needs_vault):
    if needs_vault:
        require(principal and "@" in principal, "Supply the expected fully qualified --principal")
    require(context and command(["kubectl", "config", "current-context"]).decode().strip() == context,
            "Supply --context matching the intended current Kubernetes context")
    if needs_vault:
        ticket = command(["klist"]).decode().splitlines()
        require(f"Default principal: {principal}" in ticket, "Unexpected Kerberos principal")
        realm = principal.rsplit("@", 1)[1]
        settings = command(["ipa", "env", "realm"]).decode().splitlines()
        require(f"realm: {realm}" in [line.strip() for line in settings], "Unexpected FreeIPA realm")


def vault_value(vault):
    attributes = command(["ipa", "vault-show", vault, "--shared", "--raw"]).decode().splitlines()
    fields = [line.strip() for line in attributes]
    require(f"cn: {vault}" in fields and "ipavaulttype: standard" in fields,
            f"Unexpected source vault name or type for {vault}")
    with os.fdopen(os.memfd_create("credential"), "w+b") as stream:
        fd = stream.fileno()
        command(["ipa", "vault-retrieve", vault, "--shared", "--out", f"/proc/self/fd/{fd}"], fd=fd)
        stream.seek(0)
        value = stream.read()
    require(value, f"Empty external vault: {vault}")
    return value


def check_identity(key, bundle):
    require(bundle.startswith(b"-----BEGIN CERTIFICATE-----"), f"{key}: expected leaf certificate first")
    public = command(["openssl", "x509", "-noout", "-pubkey"], data=bundle)
    private_public = command(["openssl", "pkey", "-passin", "pass:", "-pubout"], data=bundle)
    require(public == private_public, f"{key}: certificate and private key do not match")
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
            f"Refusing unowned, shared or unmanaged Secret: {name}")
    return meta, base64.b64decode(obj["data"]["value"], validate=True)


def plan(cli, key, item, action):
    name = f"{PROJECT}-{key}"
    identity = json.dumps([PROJECT, key, item], sort_keys=True).encode()
    owner = "bmforge-" + hashlib.sha256(identity).hexdigest()[:32]
    meta, delivered = read_delivery(cli, name, owner)
    if action == "revoke":
        if meta is None:
            print(f"{name}: already absent")
            return None
        print(f"{name}: remove delivery only; keep external vault {item['vault']}")
        options = {"apiVersion": "v1", "kind": "DeleteOptions",
                   "preconditions": {"uid": meta["uid"], "resourceVersion": meta["resourceVersion"]}}
        path = f"/api/v1/namespaces/{PROJECT}/secrets/{name}"
        return [*cli, "delete", "--raw", path, "-f", "-"], options

    value = vault_value(item["vault"])
    if key.endswith("-identity"):
        check_identity(key, value)
    if value == delivered:
        print(f"{name}: matches external vault")
        return None
    state = "absent" if meta is None else "differs"
    print(f"{name}: {state}")
    if action == "status":
        return None
    require(action != "verify", f"{name}: upgrade refused; delivery {state}")
    verb = "replace" if meta else "create"
    print(f"{name}: {verb} from {item['vault']}")
    metadata = meta or {"name": name, "namespace": PROJECT, "annotations": {OWNER: owner}}
    obj = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": metadata,
           "data": {"value": base64.b64encode(value).decode()}}
    return [*cli, verb, "-f", "-"], obj


def check_consumers_stopped(cli, keys):
    nodes = [node for node in NODES if "gmail-config" in keys or f"{node}-identity" in keys]
    for node in nodes:
        workloads = command([*cli, "get", "daemonset", f"{PROJECT}-{node}", "--ignore-not-found", "-o", "name"])
        pods = command([*cli, "get", "pods", "-l", f"app={PROJECT},relay-node={node}", "-o", "name"])
        require(not workloads.strip() and not pods.strip(), f"Remove the {node} relay before retiring its delivery")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=[*LIFECYCLE, "provision", "verify", "status", "rotate", "revoke"])
    parser.add_argument("--context", help="Expected Kubernetes context (also used explicitly for each API call)")
    parser.add_argument("--principal", help="Expected FreeIPA provisioner principal including realm")
    parser.add_argument("--key", choices=sorted(REQUIRED_KEYS), help="Select one credential")
    parser.add_argument("--check", action="store_true", help="Preview only; do not change any delivery")
    parser.add_argument("--decommission", action="store_true", help="Uninstall only: retire owned deliveries")
    args = parser.parse_args(argv)
    if args.decommission and args.action != "uninstall":
        parser.error("--decommission requires uninstall")
    if args.key and args.action in LIFECYCLE:
        parser.error("Lifecycle operations must check the entire manifest")
    if args.action in ("rotate", "revoke") and not args.key:
        parser.error("Select one credential with --key")
    if args.action == "rotate":
        parser.error("External credentials must be renewed by the issuer, then provisioned")
    entries = manifest()
    if args.key:
        entries = {args.key: entries[args.key]}
    action = "revoke" if args.decommission else LIFECYCLE.get(args.action, args.action)
    if action == "retain":
        print("Keep all credential deliveries and external vaults. Workload removal is separate.")
        return
    check_target(args.context, args.principal, needs_vault=action != "revoke")
    cli = ["kubectl", "--context", args.context, "--namespace", PROJECT]
    if action == "revoke":
        check_consumers_stopped(cli, entries)
    steps = [plan(cli, key, item, action) for key, item in entries.items()]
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
        require(input(f"Type {PROJECT} to retire the listed deliveries: ") == PROJECT,
                "Confirmation required. No changes made")
    for command_args, body in pending:
        command(command_args, data=json.dumps(body).encode())
    for key, item in entries.items():
        if action == "revoke":
            require(plan(cli, key, item, action) is None, f"{key}: delivery still present after retirement")
        else:
            plan(cli, key, item, "verify")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except EOFError:
        sys.exit("Confirmation required. No changes made")
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Credential operation failed: {error}")
