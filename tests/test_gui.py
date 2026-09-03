import queue
import unittest
from unittest import mock

import gui_main


class _FakeVariable:
    def __init__(self):
        self.value = None

    def set(self, value):
        self.value = value


class GuiCancellationTests(unittest.TestCase):
    def test_gui_offers_common_audio_formats(self):
        self.assertEqual(
            set(gui_main.OUTPUT_FORMAT_OPTIONS.values()),
            {None, "mp3", "flac", "m4a", "wav", "aac", "opus", "ogg", "wma"},
        )

    def test_cancel_file_dialog_keeps_previous_selection(self):
        app = object.__new__(gui_main.DecryptApp)
        app.root = object()
        app.files = [r"D:\Music\already-selected.mflac"]
        app.status_var = _FakeVariable()

        with mock.patch.object(gui_main.filedialog, "askopenfilenames", return_value=()):
            app._choose_files()

        self.assertEqual(app.files, [r"D:\Music\already-selected.mflac"])
        self.assertIn("取消", app.status_var.value)

    def test_cancel_folder_dialog_keeps_previous_directory(self):
        app = object.__new__(gui_main.DecryptApp)
        app.root = object()
        app.output_dir = r"D:\Music\output"
        app.status_var = _FakeVariable()

        with mock.patch.object(gui_main.filedialog, "askdirectory", return_value=""):
            app._choose_output_dir()

        self.assertEqual(app.output_dir, r"D:\Music\output")
        self.assertIn("取消", app.status_var.value)

    def test_worker_passes_mp3_format_to_decrypt_core(self):
        app = object.__new__(gui_main.DecryptApp)
        app.event_queue = queue.Queue()
        expected = gui_main.OperationResult(success_count=1)

        with mock.patch.object(
            gui_main, "run_decrypt_files", return_value=expected
        ) as run_decrypt:
            app._decrypt_worker((r"D:\Music\song.mflac",), r"D:\Output", "mp3")

        run_decrypt.assert_called_once_with(
            (r"D:\Music\song.mflac",),
            output_dir=r"D:\Output",
            output_format="mp3",
        )
        self.assertEqual(app.event_queue.get_nowait(), ("done", expected))


if __name__ == "__main__":
    unittest.main()
