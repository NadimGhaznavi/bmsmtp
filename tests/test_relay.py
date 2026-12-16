"""End-to-end SMTP tests with a disposable PKI and upstream; Linux host networking."""
from pathlib import Path
import base64
import configparser
import json
import re
import runpy
import os
import shutil
import smtplib
import socket
import socketserver
import ssl
from unittest.mock import Mock, patch
from types import SimpleNamespace
import sys
import io
import subprocess
import tempfile
import threading
import time
import unittest
import uuid

from bmsmtp.constants.DBMSMTP import DBMSMTP

IMAGE = os.environ.get("BMSMTP_IMAGE", "localhost/bmsmtp:local")
ENGINE = os.environ.get("CONTAINER_ENGINE", "docker")
REPO = Path(__file__).resolve().parents[1]
(LISTENER,) = DBMSMTP.CMDB_NETWORK
SERVICE, ADDRESS, PORT = LISTENER
PRODUCTION_BINDING = f"{ADDRESS}:{PORT}"


class ListenerContractTest(unittest.TestCase):
    def test_stunnel_listener(self):
        config = configparser.ConfigParser(interpolation=None)
        # stunnel has unsectioned global settings followed by named services.
        config.read_string("[global]\n" + (REPO / "relay/stunnel.conf").read_text())
        self.assertEqual(config.sections(), ["global", SERVICE], "stunnel service sections")
        self.assertEqual(config[SERVICE].get("accept"), PRODUCTION_BINDING, f"stunnel [{SERVICE}] accept")

    def test_image_exposed_ports(self):
        ports = subprocess.check_output([
            ENGINE, "image", "inspect", "--format", "{{json .Config.ExposedPorts}}", IMAGE,
        ], timeout=30)
        self.assertEqual(sorted(json.loads(ports) or {}), [f"{PORT}/tcp"], f"{IMAGE}: exposed ports")

    def test_rendered_overlay_listeners(self):
        for node in ("neuromancer", "wintermute"):
            with self.subTest(overlay=node):
                rendered = subprocess.check_output(["kubectl", "kustomize", REPO / "k8s" / node], timeout=30)
                # A local no-op patch converts kubectl's rendered YAML to JSON
                # without cluster discovery or a separate YAML dependency.
                manifest = json.loads(subprocess.check_output([
                    "kubectl", "patch", "--local", "--kubeconfig=/dev/null", "--type=merge",
                    "--patch", "{}", "-f", "-", "-o", "json",
                ], input=rendered, timeout=30))
                self.assertEqual(manifest["kind"], "DaemonSet")
                self.assertEqual(manifest["metadata"]["name"], f"bmsmtp-{node}")
                containers = manifest["spec"]["template"]["spec"]["containers"]
                relay = next((item for item in containers if item["name"] == "relay"), None)
                self.assertIsNotNone(relay, "rendered DaemonSet has no relay container")
                ports = relay.get("ports", [])
                self.assertEqual([p["name"] for p in ports], [SERVICE], "relay port names")
                listener = ports[0]
                self.assertEqual(listener.get("containerPort"), PORT, "relay containerPort")
                self.assertEqual(listener.get("hostPort"), PORT, "relay hostPort")
                self.assertEqual(listener.get("protocol", "TCP"), "TCP", "relay protocol")
                self.assertEqual(relay["readinessProbe"]["tcpSocket"]["port"], SERVICE, "readiness port")


class RelayImageTest(unittest.TestCase):
    def test_packaged_files(self):
        files = ("bmsmtp/constants/DBMSMTP.py", "relay/session", "relay/stunnel.conf")
        expected = [(REPO / path).read_bytes() for path in files]
        expected.append(f"{DBMSMTP.VERSION}\n".encode())
        payload = subprocess.check_output([
            ENGINE, "run", "--rm", "--network", "none", "--read-only", "--entrypoint", "/bin/cat",
            IMAGE, *(f"{DBMSMTP.BASE_DIR}/{path}" for path in (*files, ".deployment-version")),
        ], timeout=30)
        self.assertEqual(payload, b"".join(expected))


def create_pki(directory):
    """Model a lab root, the relay client sub-CA, and unrelated/revoked clients."""
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=directory, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    def request(name):
        openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                "-noenc", "-subj", f"/CN={name}", "-keyout", f"{name}.key",
                "-out", f"{name}.csr")

    def sign(name, ca, extensions):
        request(name)
        (directory / "extensions").write_text(extensions + "\n")
        openssl("x509", "-req", "-in", f"{name}.csr", "-CA", f"{ca}.pem",
                "-CAkey", f"{ca}.key", "-days", "2", "-extfile", "extensions",
                "-out", f"{name}.pem")

    request("root")
    (directory / "root.extensions").write_text("basicConstraints=critical,CA:TRUE\nkeyUsage=keyCertSign,cRLSign\n")
    openssl("x509", "-req", "-in", "root.csr", "-signkey", "root.key", "-days", "2",
            "-extfile", "root.extensions", "-out", "root.pem")
    sign("issuer", "root", "basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=keyCertSign,cRLSign")
    sign("server", "root", "subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth")
    sign("unrelated", "root", "extendedKeyUsage=clientAuth")
    sign("client", "issuer", "extendedKeyUsage=clientAuth")
    sign("revoked", "issuer", "extendedKeyUsage=clientAuth")
    exporter = runpy.run_path(str(REPO / "scripts/export-client-trust.py"))
    # Mock only the FreeIPA API boundary, not the exporter or TLS verifier.
    # Record the query so a regression dropping the status/issuer filter fails.
    def valid_clients(**query):
        if query != dict(cacn="bmsmtp-clients", status="VALID", sizelimit=0, all=True):
            raise ValueError(f"Unexpected FreeIPA query: {query}")
        pem = (directory / "client.pem").read_text()
        encoded = base64.b64encode(ssl.PEM_cert_to_DER_cert(pem)).decode()
        return {"truncated": False, "result": [
            {"cacn": "bmsmtp-clients", "revoked": False, "certificate": encoded}
        ]}

    api = Mock()
    api.Command.cert_find.side_effect = valid_clients
    data = io.BytesIO()
    with patch.dict(sys.modules, {"ipalib": SimpleNamespace(api=api)}), \
            patch.object(sys, "argv", ["export", str(directory / "issuer.pem")]), \
            patch.object(sys, "stdout", SimpleNamespace(buffer=data)):
        exporter["main"]()
    (directory / "trust/client-issuer.pem").write_bytes(data.getvalue())
    (directory / "server/identity.pem").write_bytes(
        (directory / "server.pem").read_bytes() + (directory / "server.key").read_bytes())


class Upstream(socketserver.StreamRequestHandler):
    """Minimal STARTTLS upstream: require TLS and a test credential before DATA."""
    def finish(self):
        try:
            super().finish()
        finally:
            self.connection.close()

    def reply(self, line):
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        authenticated = False
        self.reply("220 test upstream")
        while line := self.rfile.readline():
            cmd = line.decode().rstrip().split(" ", 1)[0].upper()
            if cmd == "EHLO":
                self.reply("250-upstream")
                self.reply("250 AUTH PLAIN" if isinstance(self.connection, ssl.SSLSocket)
                           else "250 STARTTLS")
            elif cmd == "STARTTLS":
                self.reply("220 Ready")
                self.rfile.close()
                self.wfile.close()
                self.connection = self.server.tls.wrap_socket(self.connection, server_side=True)
                self.rfile = self.connection.makefile("rb")
                self.wfile = self.connection.makefile("wb", buffering=0)
            elif cmd == "AUTH":
                expected = base64.b64encode(b"\0sender\0dummy")
                authenticated = isinstance(self.connection, ssl.SSLSocket) and line.split()[-1] == expected
                self.reply("235 authenticated" if authenticated else "535 rejected")
            elif not authenticated:
                self.reply("530 authenticate first")
            elif cmd in ("MAIL", "RCPT"):
                self.server.envelope.append(line.strip())
                self.reply("250 ok")
            elif cmd == "DATA":
                self.reply("354 go")
                data = bytearray()
                while chunk := self.rfile.readline():
                    if chunk == b".\r\n":
                        break
                    data.extend(chunk)
                self.server.messages.append(bytes(data))
                self.reply(self.server.result)
            elif cmd == "QUIT":
                self.reply("221 bye")
                return
            else:
                self.reply("502 unsupported")


class RelayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.path = Path(temp.name)
        for folder in ("server", "trust", "gmail"):
            (cls.path / folder).mkdir()
        create_pki(cls.path)

        upstream = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Upstream)
        cls.upstream = upstream
        upstream.daemon_threads = True
        upstream.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        upstream.tls.load_cert_chain(cls.path / "server.pem", cls.path / "server.key")
        upstream.messages, upstream.envelope = [], []
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        cls.addClassCleanup(upstream.server_close)
        cls.addClassCleanup(upstream.shutdown)
        cls.config = ("account gmail\nhost localhost\nport %d\ntls on\ntls_starttls on\n"
                      "tls_trust_file /run/bmsmtp/gmail/mock-ca.pem\nauth plain\nuser sender\n"
                      "password dummy\nfrom sender@example.test\n") % upstream.server_address[1]
        (cls.path / "gmail/msmtprc").write_text(cls.config)
        shutil.copyfile(cls.path / "root.pem", cls.path / "gmail/mock-ca.pem")

        cls.primary = cls.start_relay()

    @classmethod
    def start_relay(cls):
        # The only config difference from the image is an isolated loopback test endpoint.
        with socket.socket() as available:
            available.bind(("127.0.0.1", 0))
            port = available.getsockname()[1]
        conf = cls.path / f"stunnel-{port}.conf"
        template = (REPO / "relay/stunnel.conf").read_text()
        test_config, replacements = re.subn(
            rf"(?im)^[ \t]*accept[ \t]*=[ \t]*{re.escape(PRODUCTION_BINDING)}[ \t]*$",
            f"accept = 127.0.0.1:{port}", template)
        if replacements != 1:
            raise AssertionError(f"Expected one stunnel accept binding for {PRODUCTION_BINDING}; got {replacements}")
        conf.write_text(test_config)
        name = "bmsmtp-test-" + uuid.uuid4().hex[:12]
        args = [ENGINE, "run", "--rm", "--name", name, "--network", "host", "--read-only"]
        for folder in ("server", "trust", "gmail"):
            args.extend(["-v", f"{cls.path / folder}:/run/bmsmtp/{folder}:ro"])
        args.extend(["-v", f"{conf}:/opt/prod/bmsmtp/relay/stunnel.conf:ro"])
        process = subprocess.Popen([*args, IMAGE])
        cls.addClassCleanup(process.wait, 10)
        def stop_if_running():
            if process.poll() is None:
                subprocess.run([ENGINE, "stop", name], check=True)

        cls.addClassCleanup(stop_if_running)
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Test relay exited before listening")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.1):
                    return name, port
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("Test relay did not start")

    def connect(self, identity=None, port=None):
        tls = ssl.create_default_context(cafile=str(self.path / "root.pem"))
        if identity:
            tls.load_cert_chain(self.path / f"{identity}.pem", self.path / f"{identity}.key")
        return smtplib.SMTP_SSL("localhost", port or self.primary[1], timeout=6, context=tls)

    def submit(self, port=None):
        with self.connect("client", port) as client:
            client.sendmail("app@example.test", ["recipient@example.test"],
                            "From: app@example.test\r\nSubject: relay test\r\n\r\nhello")

    def test_delivery(self):
        self.upstream.result = "250 accepted"
        self.submit()
        self.assertIn(b"From: sender@example.test", self.upstream.messages[-1])
        self.assertIn(b"hello", self.upstream.messages[-1])
        self.assertIn(b"MAIL FROM:<sender@example.test>", self.upstream.envelope)
        self.assertIn(b"RCPT TO:<recipient@example.test>", self.upstream.envelope)

    def test_node_maintenance(self):
        name, preferred_port = self.start_relay()
        self.upstream.result = "250 accepted"
        self.submit(preferred_port)
        subprocess.run([ENGINE, "stop", name], check=True)
        before = len(self.upstream.messages)
        with self.assertRaises(ConnectionRefusedError):
            self.submit(preferred_port)
        self.submit(self.primary[1])
        self.assertEqual(len(self.upstream.messages), before + 1)

    def test_upstream_rejection(self):
        self.upstream.result = "451 upstream unavailable"
        with self.assertRaises(smtplib.SMTPDataError):
            self.submit()

    def test_upstream_offline(self):
        config = self.path / "gmail/msmtprc"
        with socket.socket() as offline:
            offline.bind(("127.0.0.1", 0))  # reserved, never listening
            port = offline.getsockname()[1]
            config.write_text(self.config.replace(f"port {self.upstream.server_address[1]}", f"port {port}"))
            try:
                with self.assertRaises(smtplib.SMTPDataError):
                    self.submit()
            finally:
                config.write_text(self.config)

    def test_unauthorized(self):
        for identity in (None, "unrelated", "revoked"):
            with self.subTest(identity=identity):
                with self.assertRaises((ssl.SSLError, smtplib.SMTPServerDisconnected, ConnectionResetError)):
                    with self.connect(identity) as smtp:
                        smtp.noop()


if __name__ == "__main__":
    unittest.main()
