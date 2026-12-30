import unittest
from queue import SimpleQueue
from threading import Event
from unittest.mock import patch

from voxora_pot.settings import _apply


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.events = SimpleQueue()
        self.cancel = Event()
        self.profile = {"id": "base", "installed": False}

    def apply(self):
        _apply(self.profile, "modelscope", self.events, self.cancel)
        result = []
        while not self.events.empty():
            result.append(self.events.get())
        return result

    @patch("voxora_pot.settings.models.select")
    @patch("voxora_pot.settings.models.install")
    def test_download_progress_then_save(self, install, select):
        def download(profile, host, progress):
            self.assertEqual((profile, host), ("base", "modelscope"))
            select.assert_not_called()
            progress("model.bin", 100, 200)

        install.side_effect = download
        self.assertEqual(
            self.apply(),
            [
                ("progress", ("model.bin", 100, 200)),
                ("verify", None),
                ("saved", None),
            ],
        )
        select.assert_called_once_with("pot", "base")

    @patch("voxora_pot.settings.models.select")
    @patch("voxora_pot.settings.models.install")
    def test_close_during_download_never_switches(self, install, select):
        def download(profile, host, progress):
            self.cancel.set()
            progress("model.bin", 50, 200)
            self.fail("transfer should have stopped")

        install.side_effect = download
        self.assertEqual(self.apply(), [("cancelled", None)])
        select.assert_not_called()

    @patch("voxora_pot.settings.models.select")
    @patch("voxora_pot.settings.models.install", side_effect=OSError("offline"))
    def test_download_error_keeps_old_selection(self, _install, select):
        self.assertEqual(self.apply(), [("error", "offline")])
        select.assert_not_called()

    @patch("voxora_pot.settings.models.select", side_effect=ValueError("SHA256"))
    @patch("voxora_pot.settings.models.install")
    def test_local_files_are_verified_offline(self, install, _select):
        self.profile["installed"] = True
        self.assertEqual(self.apply(), [("verify", None), ("error", "SHA256")])
        install.assert_not_called()
