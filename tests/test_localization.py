"""Check the operator text contract without publishing another language."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from bmsmtp.constants.DText import DText
from bmsmtp.interface.Localizer import Localizer


ROOT = Path(__file__).resolve().parents[1]
ENGLISH = ROOT / "bmsmtp/locales/en.json"


class LocalizationTests(unittest.TestCase):
    def test_source_inventory_and_pinned_localizer(self):
        source = json.loads(ENGLISH.read_text())
        self.assertEqual(set(source), set(DText))
        pinned = ROOT / ".agents/skills/bmforge-localization/assets/Localizer.py"
        self.assertEqual(pinned.read_bytes(), (ROOT / "bmsmtp/interface/Localizer.py").read_bytes())
        self.assertTrue(all(source.values()))

    def test_operator_commands_resolve_each_invocation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copytree(ROOT / "bmsmtp", root / "bmsmtp")
            shutil.copytree(ROOT / "scripts", root / "scripts")
            shutil.copy(ROOT / "credentials.json", root)
            fixture = {DText.CREDENTIAL_RETAIN: "[retain]", DText.TARGET_PRINCIPAL: "[--principal]",
                       DText.TRUST_DESCRIPTION: "[trust]"}
            (root / "bmsmtp/locales/zz.json").write_text(json.dumps(fixture))
            env = {"PATH": "/usr/bin:/bin", "LC_MESSAGES": "zz_ZZ.UTF-8", "LANG": "en"}

            def run(*command, **overrides):
                return subprocess.run(command, cwd="/", env={**env, **overrides},
                                      text=True, capture_output=True)

            uninstall = root / "scripts/uninstall.sh"
            self.assertEqual(run(uninstall).stdout.strip(), "[retain]")
            english = json.loads(ENGLISH.read_text())[DText.CREDENTIAL_RETAIN]
            for flag in ("en", "xx"):
                self.assertEqual(run(uninstall, "--lang", flag).stdout.strip(), english)
            self.assertEqual(run(uninstall, LC_ALL="C").stdout.strip(), english)
            error = run(root / "scripts/install.sh")
            self.assertEqual(error.returncode, 1)
            self.assertEqual(error.stderr.strip(), "Credential operation failed: [--principal]")
            help_result = run(sys.executable, "-IB", root / "scripts/export-client-trust.py",
                              "--help", "--lang=zz")
            self.assertEqual(help_result.returncode, 0, help_result.stderr)
            self.assertIn("[trust]", help_result.stdout)
            self.assertIn("FreeIPA sub-CA name", help_result.stdout)

    def test_placeholders_fallback_and_isolation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copy(ENGLISH, root / "en.json")
            fixture = root / "zz-AA.json"
            fixture.write_text(json.dumps({DText.DELIVERY_MATCH: "[{name}]"}))
            loc = Localizer(root)
            first = loc.select(explicit="zz-AA", accept_language="en")
            second = loc.select(explicit="zz-BB")
            self.assertEqual(second, "en")
            self.assertEqual(loc.text(DText.DELIVERY_MATCH, locale=first, name="demo"), "[demo]")
            self.assertEqual(loc.text(DText.DELIVERY_MATCH, locale=second, name="demo"),
                             "demo: matches external vault")
            for invalid in ({DText.DELIVERY_MATCH: "[{other}]"}, {DText.DELIVERY_MATCH: "{name.foo}"},
                            {"not.a.key": "unused"}):
                with self.subTest(invalid=invalid):
                    fixture.write_text(json.dumps(invalid))
                    with self.assertRaises(ValueError):
                        Localizer(root)
