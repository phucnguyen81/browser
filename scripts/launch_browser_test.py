from types import SimpleNamespace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launch_browser


class BrowserTests(unittest.TestCase):
    def test_launcher_returns_process_details(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            chrome_dir = root / "chrome"
            data_dir = root / "chrome_data"
            chrome_dir.mkdir()
            executable = chrome_dir / "chrome.exe"
            executable.touch()
            process = SimpleNamespace(pid=42)

            with patch.object(launch_browser, "CHROME_DIR", chrome_dir), patch.object(
                launch_browser, "DATA_DIR", data_dir
            ), patch.object(launch_browser, "ROOT", root), patch.object(launch_browser.platform, "system", return_value="Windows"), patch(
                "launch_browser.subprocess.Popen", return_value=process
            ) as popen:
                result = launch_browser.launch()
                popen.assert_called_once_with(
                    [str(executable), "--remote-debugging-port=0", "--start-maximized",
                     f"--user-data-dir={data_dir}"],
                    cwd=root, stdout=launch_browser.subprocess.DEVNULL,
                    stderr=launch_browser.subprocess.DEVNULL,
                )

        self.assertEqual(
            result,
            {"executable": str(executable), "profile": str(data_dir), "pid": 42},
        )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.data = root / "profile"
        self.data.mkdir()
        self.executable = root / "chrome.exe"
        self.executable.touch()
        self.port_file = self.data / "DevToolsActivePort"
        for name, value in (("ROOT", root), ("CHROME_DIR", root), ("DATA_DIR", self.data)):
            self.start_patch(patch.object(launch_browser, name, value))
        self.start_patch(patch.object(launch_browser.platform, "system", return_value="Windows"))
        self.process = self.start_patch(patch.object(launch_browser.subprocess, "Popen"))
        self.probe = self.start_patch(patch.object(launch_browser, "probe_devtools_port"))

    def start_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_missing_executable_blocks_launch(self):
        self.executable.unlink()
        with self.assertRaisesRegex(RuntimeError, "Chrome for Testing is missing"):
            launch_browser.launch()
        self.process.assert_not_called()

    def test_profile_lock_blocks_launch(self):
        (self.data / "SingletonLock").touch()
        with self.assertRaisesRegex(RuntimeError, "directory is locked"):
            launch_browser.launch()
        self.process.assert_not_called()

    def test_active_or_inconclusive_port_blocks_launch_and_keeps_file(self):
        contents = "12345\n/devtools/browser/test"
        self.port_file.write_text(contents, encoding="utf-8")
        for status, message in (("active", "already active"), ("inconclusive", "Cannot safely check")):
            with self.subTest(status=status):
                self.probe.return_value = (status, "probe message", None)
                with self.assertRaisesRegex(RuntimeError, message):
                    launch_browser.launch()
                self.assertEqual(self.port_file.read_text(encoding="utf-8"), contents)
        self.process.assert_not_called()

    def test_stale_or_invalid_file_is_removed_before_launch(self):
        def start(*args, **kwargs):
            self.assertFalse(self.port_file.exists())
            return SimpleNamespace(pid=42)

        self.process.side_effect = start
        self.probe.return_value = ("stale", "stale endpoint", None)
        for contents in ("12345\n/devtools/browser/test", "bad"):
            with self.subTest(contents=contents):
                self.port_file.write_text(contents, encoding="utf-8")
                self.assertEqual(launch_browser.launch()["pid"], 42)
        self.assertEqual(self.process.call_count, 2)
        self.probe.assert_called_once_with({"port": 12345, "websocket": "/devtools/browser/test"})

    def test_startup_error_is_reported(self):
        self.process.side_effect = OSError("startup failed")
        with self.assertRaisesRegex(RuntimeError, "Could not launch Chrome: startup failed"):
            launch_browser.launch()
