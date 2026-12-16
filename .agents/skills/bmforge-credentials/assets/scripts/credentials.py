"""Provision project credentials with an existing Kerberos ticket. Never print values."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

BMFORGE_COMPONENT = {"id": "bmforge.credentials", "spec_version": "0.1.0"}
ROOT = Path(__file__).resolve().parents[1]
PROJECT = "__PROJECT_SLUG__"
FILE_ROOT = (Path("/etc") / PROJECT / "credentials" if os.geteuid() == 0
             else Path.home() / ".config/bmcredentials" / PROJECT)
ACTIONS = ("provision", "verify", "status", "rotate", "revoke")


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
    cfg = json.loads(path.read_text(), object_pairs_hook=unique)
    require(set(cfg) == {"project", "credentials"} and cfg["project"] == PROJECT
            and isinstance(cfg["credentials"], dict), "Credential project or manifest mismatch")
    entries = cfg["credentials"]
    vaults, accounts = set(), set()
    for key, item in entries.items():
        require(re.fullmatch("[a-z][a-z0-9-]{0,39}", key) and isinstance(item, dict),
                "Invalid credential key or declaration")
        kind = item.get("type")
        fields = {"type", "vault"}
        require(kind in ("secret", "mariadb", "external"), "Unsupported credential type")
        if kind == "mariadb":
            fields.update(("name", "host", "account_host"))
            require(re.fullmatch("[a-z][a-z0-9]{0,62}", item["name"])
                    and item["name"] not in ("root", "mysql", "sys", "test")
                    and re.fullmatch("[A-Za-z0-9][A-Za-z0-9.-]*", item["host"])
                    and re.fullmatch("[A-Za-z0-9][A-Za-z0-9./%-]*", item["account_host"]),
                    "Invalid dedicated MariaDB login")
            account = (item["name"], item["host"].lower(), item["account_host"].lower())
            require(account not in accounts, "Duplicate database account")
            accounts.add(account)
        if "namespace" in item:
            fields.add("namespace")
            require(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", item["namespace"])
                    and re.fullmatch("[a-z][a-z0-9-]*", PROJECT), "Invalid K3s name")
        require(set(item) == fields and re.fullmatch("[a-z][a-z0-9_-]{0,123}", item["vault"])
                and item["vault"] not in vaults, "Invalid fields or duplicate vault")
        vaults.add(item["vault"])
    return entries


def command(args, *, data=b"", fd=None, find=False):
    # Provider diagnostics can contain input values. Report only the failed operation.
    result = subprocess.run(args, input=data, capture_output=True, timeout=60,
                            env=dict(os.environ, LC_ALL="C"), pass_fds=() if fd is None else (fd,))
    if find and result.returncode == 1 and b"0 vaults matched" in result.stdout.splitlines():
        return None
    require(result.returncode == 0, f"{args[0]} operation failed. Check identity, access and service availability")
    return result.stdout


def vault_data(vault, value=None):
    # IPA's CLI takes filenames. Use an anonymous Linux file for both directions.
    with os.fdopen(os.memfd_create("credential"), "w+b") as stream:
        fd = stream.fileno()
        path = f"/proc/self/fd/{fd}"
        if value is None:
            command(["ipa", "vault-retrieve", vault, "--shared", "--out", path], fd=fd)
            stream.seek(0)
            value = stream.read()
            require(value, "Empty vault. Inspect before retrying")
            return value
        stream.write(value)
        stream.flush()
        command(["ipa", "vault-archive", vault, "--shared", "--in", path], fd=fd)
    require(vault_data(vault) == value, "Vault write verification failed")


def lookup(item, owner):
    name = item["vault"]
    raw = command(["ipa", "vault-find", "--shared", "--name", name, "--raw", "--all"], find=True)
    if raw is None:
        return None
    attrs = [line.strip() for line in raw.decode().splitlines()]
    require([line for line in attrs if line.startswith("cn:")] == [f"cn: {name}"]
            and "ipavaulttype: standard" in attrs, "Unexpected FreeIPA vault name or type")
    if item["type"] != "external":
        require(f"description: {owner}" in attrs, "Refusing a vault without matching ownership")
    return vault_data(name)


def database(item, dba_file, value, action):
    require(dba_file and dba_file.is_absolute() and dba_file.resolve() == dba_file
            and dba_file.is_file() and dba_file.stat().st_uid == os.geteuid()
            and dba_file.stat().st_mode & 0o777 == 0o600, "Supply a private operator-owned --dba-file")
    client = ["mariadb", f"--defaults-file={dba_file}", "--protocol=tcp", "--ssl-verify-server-cert",
              f"--host={item['host']}", "--batch", "--skip-column-names"]
    name, host = item["name"], item["account_host"]
    account = f"'{name}'@'{host}'"

    def sql(statement):
        return command(client, data=(statement + ";\n").encode()).strip()

    def verifier(password):
        # MariaDB mysql_native_password wire format. Send only the verifier over TLS.
        return "*" + hashlib.sha1(hashlib.sha1(password).digest()).hexdigest().upper()

    current = sql("SELECT plugin,authentication_string FROM mysql.user "
                  f"WHERE User='{name}' AND Host='{host}'")
    # A rotation can stop between Vault and ALTER USER. Reconcile only
    # against the verifier actually installed, never guess or reset it.
    candidates = value.split(b"\n") if value else []
    if len(candidates) > 1:
        require(action == "provision" and current, "Incomplete rotation. Inspect and provision this key")
    if current:
        matches = [candidate for candidate in candidates
                   if current == ("mysql_native_password\t" + verifier(candidate)).encode()]
        require(len(matches) == 1, "Refusing an unverified MariaDB account")
        value = matches[0]
    elif action == "rotate":
        raise ValueError("Missing database login. Provision before rotation")
    print(f"{action} MariaDB {account} on {item['host']} ({'present' if current else 'absent'})")

    def apply(secret):
        if action == "revoke":
            if current:
                sql(f"DROP USER {account}")
        elif not current or action == "rotate":
            verb = "ALTER" if current else "CREATE"
            sql(f"{verb} USER {account} IDENTIFIED VIA mysql_native_password USING '{verifier(secret)}'")
    return apply, value


def file_target(key, owner):
    folder = FILE_ROOT / key
    path, marker = folder / "value", folder / ".owner"
    require(folder.resolve() == folder and not any(p.is_symlink() for p in (folder, path, marker)),
            "Refusing a redirected credential path")
    if folder.exists():
        require(folder.is_dir() and folder.stat().st_uid == os.geteuid()
                and folder.stat().st_mode & 0o077 == 0 and marker.is_file()
                and marker.read_text() == owner and set(folder.iterdir()) <= {marker, path},
                "Refusing an unowned credential directory")
    if path.exists():
        require(path.is_file() and path.stat().st_uid == os.geteuid() and path.stat().st_nlink == 1
                and path.stat().st_mode & 0o777 == 0o600, "Unsafe credential file")
    current = path.read_bytes() if path.exists() else None

    def write(value):
        if value is None:
            if folder.exists():
                path.unlink(missing_ok=True)
                marker.unlink()
                folder.rmdir()
        elif current != value:
            if not folder.exists():
                folder.mkdir(mode=0o700, parents=True)
                marker.write_text(owner)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    stream.write(value)
                    stream.flush()
                    temporary.replace(path)
                finally:
                    temporary.unlink(missing_ok=True)
    return str(path), current, write


def cluster_target(key, namespace, owner):
    name = f"{PROJECT}-{key}"
    cli = ["kubectl", "--namespace", namespace]
    raw = command([*cli, "get", "secret", name, "--ignore-not-found", "-o", "json"])
    metadata = {"name": name, "namespace": namespace, "annotations": {"bmforge/owner": owner}}
    current = None
    if raw:
        obj = json.loads(raw)
        meta = obj["metadata"]
        require(meta.get("annotations", {}).get("bmforge/owner") == owner
                and obj["type"] == "Opaque" and set(obj["data"]) == {"value"}
                and not obj.get("immutable") and not meta.get("ownerReferences"),
                "Refusing an unowned, shared or immutable Secret")
        metadata = meta
        current = base64.b64decode(obj["data"]["value"], validate=True)

    def write(value):
        if value is None:
            if current is not None:
                command([*cli, "delete", "secret", name, "--wait=true", "--timeout=45s"])
        elif current != value:
            obj = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque", "metadata": metadata,
                   "data": {"value": base64.b64encode(value).decode()}}
            command([*cli, "replace" if raw else "create", "-f", "-"], data=json.dumps(obj).encode())
    return f"Secret {namespace}/{name}", current, write


def plan(key, item, action, dba_file):
    vault, external = item["vault"], item["type"] == "external"
    if action == "retain":
        print(f"Keep {key}, {vault} and delivered credentials")
        return
    identity = json.dumps([PROJECT, key, item], sort_keys=True).encode()
    owner = "bmforge-" + hashlib.sha256(identity).hexdigest()[:32]
    target, delivered, write = (cluster_target(key, item["namespace"], owner)
                                if "namespace" in item else file_target(key, owner))
    current = None if external and action == "revoke" else lookup(item, owner)
    print(f"{action} {key}: {vault} ({'external' if external else 'owned'}) -> {target}")
    if external and action == "revoke":
        print(f"Keep issuer-owned vault {vault}. Remove delivery only")
    if action == "status":
        print("missing" if current is None else "ready" if current == delivered else "delivery differs")
        return
    if action == "verify":
        require(current and current == delivered, "Missing or inconsistent delivery")
        return
    if action == "rotate":
        require(current and not external, "Only an existing owned secret can be rotated")
    if action == "provision" and current is None:
        require(not external and delivered is None, "Missing source vault. Inspect before provisioning")
    db, selected = None, current
    if item["type"] == "mariadb":
        if current:
            require(re.fullmatch(rb"[a-f0-9]{64}(?:\n[a-f0-9]{64})?", current),
                    "Unexpected MariaDB vault contents")
        db, selected = database(item, dba_file, current, action)

    def apply():
        if action == "revoke":
            if db:
                db(None)
            write(None)
            if current and not external:
                command(["ipa", "vault-del", vault, "--shared"])
            return
        value = selected
        if current is None:
            command(["ipa", "vault-add", vault, "--shared", "--type", "standard", "--desc", owner])
        if current is None or action == "rotate":
            value = secrets.token_hex(32).encode()
            if db and action == "rotate":
                vault_data(vault, current + b"\n" + value)
            else:
                vault_data(vault, value)
        if db:
            db(value)
            if action == "rotate" or current != selected:
                vault_data(vault, value)
        write(value)
    return apply


def prepare(action, dba_file=None, key=None, *, expected_database=None):
    entries = manifest()
    if expected_database:
        require(any(item["type"] == "mariadb" and all(item[k] == v for k, v in expected_database.items())
                    for item in entries.values()), "Declare the exact container database login in credentials.json")
    if key is not None:
        require(key in entries, "Unknown credential")
        entries = {key: entries[key]}
    return [plan(name, item, action, dba_file) for name, item in entries.items()]


def confirm(action):
    try:
        answer = input(f"Type {PROJECT} to confirm {action}: ")
    except EOFError:
        answer = ""
    require(answer == PROJECT, "Confirmation required. No changes made")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dba-file", type=Path)
    parser.add_argument("--key", help="One manifest key. Required to rotate or revoke")
    args = parser.parse_args()
    destructive = args.action in ("rotate", "revoke")
    if destructive and not args.key:
        parser.error("select one --key")
    steps = prepare(args.action, args.dba_file, args.key)
    if args.check or args.action in ("verify", "status"):
        return
    if destructive:
        confirm(args.action)
    for apply in steps:
        apply()


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Credential operation failed: {error}")
