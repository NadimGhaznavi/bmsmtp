import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("installer", ROOT / "scripts/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class ImageInstallationTests(unittest.TestCase):
    def test_lifecycle(self):
        with TemporaryDirectory() as root, patch.object(installer, "RELAY_BINARIES", ("/bin/sh",)):
            destination = Path(root) / "image"
            install = installer.Installation(ROOT, destination=destination)
            install.apply("install", check=True)
            self.assertFalse(destination.exists())
            install.apply("install")
            marker = destination / installer.VERSION_MARKER
            self.assertEqual(marker.read_text().strip(), install.metadata["VERSION"])
            with patch.object(installer, "RELAY_BINARIES", ("/missing/relay",)):
                for check in (True, False):
                    with self.assertRaisesRegex(ValueError, "Missing relay"):
                        install.apply("upgrade", check=check)
                self.assertEqual(marker.read_text().strip(), install.metadata["VERSION"])
            retained = destination / "operator-file"
            retained.write_text("preserve")
            install.apply("upgrade")
            self.assertEqual((destination / "relay/session").read_bytes(), (ROOT / "relay/session").read_bytes())
            install.apply("uninstall")
            install.apply("uninstall")
            self.assertFalse(marker.exists())
            self.assertFalse((destination / "relay/session").exists())
            self.assertEqual(retained.read_text(), "preserve")
