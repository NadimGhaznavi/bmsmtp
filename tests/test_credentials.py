"""Exercise the provisioner with disposable issuer data and an in-memory K3s API."""
import base64
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("credentials", ROOT / "scripts/credentials.py")
credentials = importlib.util.module_from_spec(spec)
spec.loader.exec_module(credentials)
REAL_COMMAND = credentials.command
TARGET = ["--context", "test-cluster", "--principal", "operator@TEST.INVALID"]


class Providers:
    def __init__(self, sources):
        self.sources = sources
        self.secrets = {}
        self.writes = []
        self.ipa_available = True
        self.blocked_node = None
        self.deny = None
        self.fail_once = None

    def command(self, args, *, fd=None, data=b""):
        if args[0] == "openssl":
            return REAL_COMMAND(args, data=data)
        if args == ["klist"]:
            return b"Default principal: operator@TEST.INVALID\n"
        if args[0] == "ipa":
            assert self.ipa_available, "Uninstall must not need Vault"
            if args[1:] == ["env", "realm"]:
                return b"  realm: TEST.INVALID\n"
            vault = args[2]
            if args[1] == "vault-show":
                return f"  cn: {vault}\n  ipavaulttype: standard\n".encode()
            assert args[1:] == ["vault-retrieve", vault, "--shared", "--out", f"/proc/self/fd/{fd}"]
            os.write(fd, self.sources[vault])
            return b""
        if args == ["kubectl", "config", "current-context"]:
            return b"test-cluster\n"
        assert args[:5] == ["kubectl", "--context", "test-cluster", "--namespace", "bmsmtp"]
        verb, *rest = args[5:]
        if verb == "get":
            resource = rest[0]
            if resource == "secret":
                obj = self.secrets.get(rest[1])
                return json.dumps(obj).encode() if obj else b""
            assert resource in ("daemonset", "pods")
            return b"running" if self.blocked_node and self.blocked_node in rest[1] else b""
        body = json.loads(data)
        if verb == "delete":
            assert rest[0] == "--raw" and rest[1].startswith("/api/v1/namespaces/bmsmtp/secrets/")
            name = rest[1].rsplit("/", 1)[1]
            meta = self.secrets[name]["metadata"]
            assert body["preconditions"] == {key: meta[key] for key in ("uid", "resourceVersion")}
            preview = body.get("dryRun") == ["All"]
        else:
            assert verb in ("create", "replace")
            meta = body["metadata"]
            name = meta["name"]
            assert (name in self.secrets) == (verb == "replace")
            if verb == "replace":
                assert meta["resourceVersion"] == self.secrets[name]["metadata"]["resourceVersion"]
            preview = "--dry-run=server" in rest
        if name == self.deny:
            raise ValueError("Write refused")
        if not preview:
            if name == self.fail_once:
                self.fail_once = None
                raise ValueError("Interrupted apply")
            self.writes.append((verb, name))
            if verb == "delete":
                del self.secrets[name]
            else:
                meta["uid"] = f"uid-{name}"
                meta["resourceVersion"] = str(len(self.writes))
                self.secrets[name] = body
        return b""


class CredentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for key, item in credentials.manifest().items():
                value = b"fixture-password-not-for-diagnostics"
                if key.endswith("-identity"):
                    subprocess.run(["openssl", "req", "-new", "-x509", "-newkey", "ec",
                                    "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "2",
                                    "-subj", f"/CN={key}", "-keyout", "key", "-out", "cert"],
                                   cwd=folder, capture_output=True, check=True)
                    value = (folder / "cert").read_bytes() + (folder / "key").read_bytes()
                cls.sources[item["vault"]] = value

    def setUp(self):
        self.api = Providers(dict(self.sources))
        self.enter_command = patch.object(credentials, "command", side_effect=self.api.command)
        self.enter_command.start()
        self.addCleanup(self.enter_command.stop)
        self.output = io.StringIO()
        redirect = contextlib.redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def run_action(self, *args):
        credentials.main([*args, *TARGET])

    def test_operator_lifecycle(self):
        legacy = {"bmsmtp-gmail": {"unmanaged": True}, "bmsmtp-wintermute-tls": {"unmanaged": True}}
        self.api.secrets.update(legacy)
        self.run_action("install", "--check")
        self.assertEqual(self.api.secrets, legacy)
        self.run_action("install")
        first = copy.deepcopy(self.api.secrets)
        self.assertEqual(len(self.api.writes), 3)
        self.run_action("install")
        self.run_action("upgrade")
        self.api.ipa_available = False
        credentials.main(["uninstall", "--check"])
        credentials.main(["uninstall"])
        self.api.ipa_available = True
        self.run_action("install")
        self.assertEqual(self.api.secrets, first)
        self.api.ipa_available = False
        self.run_action("uninstall", "--decommission", "--check")
        with patch("builtins.input", return_value="no"), self.assertRaisesRegex(ValueError, "Confirmation"):
            self.run_action("uninstall", "--decommission")
        self.assertEqual(len(self.api.writes), 3)
        with patch("builtins.input", return_value="bmsmtp"):
            self.run_action("uninstall", "--decommission")
        self.run_action("uninstall", "--decommission")
        self.assertEqual(self.api.secrets, legacy)
        self.assertEqual(self.api.sources, self.sources)
        for value in self.sources.values():
            self.assertNotIn(base64.b64encode(value).decode(), self.output.getvalue())
        self.assertNotIn("fixture-password", self.output.getvalue())

    def test_preflight_refuses_foreign_secret_and_bad_target(self):
        with self.assertRaisesRegex(ValueError, "context"):
            credentials.main(["install", "--context", "other", "--principal", "operator@TEST.INVALID"])
        with self.assertRaisesRegex(ValueError, "principal"):
            credentials.main(["install", "--context", "test-cluster", "--principal", "other@TEST.INVALID"])
        self.api.deny = "bmsmtp-wintermute-identity"
        with self.assertRaisesRegex(ValueError, "Write refused"):
            self.run_action("install")
        self.assertFalse(self.api.writes)
        self.api.deny = None
        self.run_action("install")
        self.api.secrets["bmsmtp-wintermute-identity"]["metadata"]["annotations"].clear()
        with self.assertRaisesRegex(ValueError, "unowned"):
            self.run_action("uninstall", "--decommission")
        self.assertEqual(len(self.api.writes), 3)

    def test_partial_retry_and_issuer_renewal(self):
        self.api.fail_once = "bmsmtp-neuromancer-identity"
        with self.assertRaisesRegex(ValueError, "Interrupted"):
            self.run_action("install")
        self.assertEqual(len(self.api.writes), 1)
        self.run_action("install")
        self.assertEqual(len(self.api.writes), 3)
        self.api.sources["bmsmtp-prod-gmail-config"] = b"renewed fixture"
        with self.assertRaisesRegex(ValueError, "upgrade refused"):
            self.run_action("upgrade")
        self.assertEqual(len(self.api.writes), 3)
        self.run_action("provision", "--key", "gmail-config")
        self.assertEqual(self.api.writes[-1], ("replace", "bmsmtp-gmail-config"))
        self.run_action("upgrade")
        self.api.blocked_node = "wintermute"
        with self.assertRaisesRegex(ValueError, "Remove the wintermute relay"):
            self.run_action("uninstall", "--decommission")

    def test_mismatched_tls_source_is_not_installed(self):
        vault = "bmsmtp-prod-wintermute-identity"
        marker = b"-----END CERTIFICATE-----\n"
        leaf = self.sources[vault].split(marker)[0] + marker
        other_key = self.sources["bmsmtp-prod-neuromancer-identity"].split(marker)[1]
        self.api.sources[vault] = leaf + other_key
        with self.assertRaisesRegex(ValueError, "do not match"):
            self.run_action("install")
        self.assertFalse(self.api.writes)

    def test_partial_decommission_can_be_retried(self):
        self.run_action("install")
        self.api.ipa_available = False
        self.api.fail_once = "bmsmtp-neuromancer-identity"
        with patch("builtins.input", return_value="bmsmtp"):
            with self.assertRaisesRegex(ValueError, "Interrupted"):
                self.run_action("uninstall", "--decommission")
            self.assertNotIn("bmsmtp-gmail-config", self.api.secrets)
            self.run_action("uninstall", "--decommission")
        self.assertFalse(self.api.secrets)
        self.assertEqual(self.sources, self.api.sources)

    def test_provider_failure_does_not_echo_diagnostics(self):
        value = b"private provider diagnostic"
        result = subprocess.CompletedProcess(["ipa"], 1, stdout=value, stderr=value)
        with patch.object(subprocess, "run", return_value=result):
            with self.assertRaisesRegex(ValueError, "^ipa failed;") as raised:
                REAL_COMMAND(["ipa", "vault-retrieve", "fixture"])
        self.assertNotIn(value.decode(), str(raised.exception))

    def test_wrapper_dispatch_from_outside_checkout(self):
        for action in ("install", "upgrade", "uninstall"):
            exe = ROOT / "scripts" / f"{action}.sh"
            result = subprocess.run([exe, "--context", "test-cluster", "--check"], cwd="/",
                                    env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
            if action == "uninstall":
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Keep all credential deliveries", result.stdout)
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("--principal", result.stderr)
