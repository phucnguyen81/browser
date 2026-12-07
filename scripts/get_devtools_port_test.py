import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import get_devtools_port as ports


class DevToolsPortTests(unittest.TestCase):
    def test_parse_port_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "DevToolsActivePort"
            path.write_text("65535\n/devtools/browser/test\n", encoding="utf-8")
            self.assertEqual(ports.read_active_port(path), {
                "port": 65535, "websocket": "/devtools/browser/test",
            })
            for contents in ("80", "bad\n/devtools/test", "0\n/devtools/test",
                             "65536\n/devtools/test", "80\n/wrong"):
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding="utf-8")
                    self.assertIsNone(ports.read_active_port(path))

    def test_retries_until_valid(self):
        path = Path("DevToolsActivePort")
        details = {"port": 80, "websocket": "/devtools/test"}
        with patch.object(ports, "read_active_port", side_effect=[
            FileNotFoundError(), UnicodeError(), None, details,
        ]) as read, patch.object(ports.time, "monotonic", side_effect=[0, 1, 2, 3]), patch.object(
            ports.time, "sleep"
        ) as sleep:
            self.assertEqual(ports.get_devtools_port(path), details)
        self.assertEqual(read.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
        sleep.assert_called_with(0.25)

    def test_stops_at_deadline(self):
        with patch.object(ports, "read_active_port", return_value=None), patch.object(
            ports.time, "monotonic", side_effect=[0, 10]
        ), patch.object(ports.time, "sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "Timed out"):
                ports.get_devtools_port(Path("DevToolsActivePort"))
        sleep.assert_not_called()
