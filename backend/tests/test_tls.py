"""Secure connections refuse old TLS versions (the phone relay's WebSocket, remote.py)."""
import ssl
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import remote


class OnlyModernTls(unittest.TestCase):
    def test_the_relay_connection_needs_tls_1_2_or_newer(self):
        context = remote.tls()
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_certificates_and_host_names_are_still_checked(self):
        context = remote.tls()
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)

    def test_every_secure_connection_in_urpal_sets_a_minimum_tls_version(self):
        backend = Path(__file__).resolve().parents[1]
        for path in sorted(backend.glob("*.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for at, line in enumerate(lines):
                if "create_default_context(" in line:
                    nearby = "\n".join(lines[at:at + 4])
                    self.assertIn("minimum_version", nearby, f"{path.name}:{at + 1} allows old TLS versions")


if __name__ == "__main__":
    unittest.main()
