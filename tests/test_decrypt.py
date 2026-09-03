import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import func.decrypt as decrypt_module
from func.config import DecryptConfig


class _FakeSession:
    def __init__(self):
        self.detached = False

    def detach(self):
        self.detached = True


class _FakeExports:
    @staticmethod
    def decrypt(source, target):
        shutil.copyfile(source, target)


class _FakeScript:
    exports_sync = _FakeExports()


class _WorkingFrida:
    class ProcessNotFoundError(Exception):
        pass

    def __init__(self):
        self.session = _FakeSession()

    def attach(self, _process):
        return self.session


class DecryptFilesTests(unittest.TestCase):
    def setUp(self):
        # Keep test artifacts inside the repository selected by the user.
        self.temp_dir = tempfile.TemporaryDirectory(dir=os.getcwd())
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run_with_fake_frida(self, files, output_dir, output_format=None):
        fake_frida = _WorkingFrida()
        real_mkdtemp = tempfile.mkdtemp

        def make_project_temp(prefix):
            return real_mkdtemp(prefix=prefix, dir=self.root)

        with mock.patch.object(decrypt_module, "frida", fake_frida), mock.patch.object(
            decrypt_module, "_load_frida_script", return_value=(_FakeScript(), True)
        ), mock.patch.object(decrypt_module.tempfile, "mkdtemp", side_effect=make_project_temp):
            result = decrypt_module.run_decrypt_files(
                files,
                output_dir=str(output_dir),
                output_format=output_format,
            )
        self.assertTrue(fake_frida.session.detached)
        return result

    def test_multiple_files_support_unicode_and_spaces(self):
        source_dir = self.root / "中文 源文件"
        output_dir = self.root / "中文 输出目录"
        source_dir.mkdir()
        output_dir.mkdir()
        mflac = source_dir / "歌曲 一.mflac"
        mgg = source_dir / "歌曲 二.mgg"
        mflac.write_bytes(b"flac-data")
        mgg.write_bytes(b"ogg-data")

        result = self._run_with_fake_frida([str(mflac), str(mgg)], output_dir)

        self.assertEqual(result.success_count, 2)
        self.assertEqual(result.fail_count, 0)
        self.assertEqual((output_dir / "歌曲 一.flac").read_bytes(), b"flac-data")
        self.assertEqual((output_dir / "歌曲 二.ogg").read_bytes(), b"ogg-data")

    def test_existing_target_is_skipped_without_overwrite(self):
        source = self.root / "song.mflac"
        output_dir = self.root / "output"
        output_dir.mkdir()
        source.write_bytes(b"encrypted")
        target = output_dir / "song.flac"
        target.write_bytes(b"keep-me")

        result = self._run_with_fake_frida([str(source)], output_dir)

        self.assertEqual(result.success_count, 0)
        self.assertEqual(result.skip_count, 1)
        self.assertEqual(target.read_bytes(), b"keep-me")
        self.assertIn("未覆盖", result.details[0])

    def test_same_target_name_from_two_sources_is_safe(self):
        first_dir = self.root / "first"
        second_dir = self.root / "second"
        output_dir = self.root / "output"
        first_dir.mkdir()
        second_dir.mkdir()
        output_dir.mkdir()
        first = first_dir / "same.mflac"
        second = second_dir / "same.mflac"
        first.write_bytes(b"first")
        second.write_bytes(b"second")

        result = self._run_with_fake_frida([str(first), str(second)], output_dir)

        self.assertEqual(result.success_count, 1)
        self.assertEqual(result.skip_count, 1)
        self.assertEqual((output_dir / "same.flac").read_bytes(), b"first")

    def test_decrypt_can_convert_output_to_mp3(self):
        source = self.root / "song.mflac"
        output_dir = self.root / "output"
        source.write_bytes(b"decrypted-audio")
        output_dir.mkdir()

        def fake_convert(input_path, output_path, output_format):
            self.assertEqual(output_format, "mp3")
            shutil.copyfile(input_path, output_path)
            return True

        with mock.patch.object(decrypt_module, "check_ffmpeg", return_value=True), mock.patch.object(
            decrypt_module, "convert_with_ffmpeg", side_effect=fake_convert
        ):
            result = self._run_with_fake_frida(
                [str(source)], output_dir, output_format="mp3"
            )

        self.assertEqual(result.success_count, 1)
        self.assertEqual((output_dir / "song.mp3").read_bytes(), b"decrypted-audio")

    def test_qq_music_not_running_returns_clear_error(self):
        class MissingProcessFrida:
            class ProcessNotFoundError(Exception):
                pass

            @staticmethod
            def attach(_process):
                raise MissingProcessFrida.ProcessNotFoundError()

        source = self.root / "song.mgg"
        output_dir = self.root / "output"
        source.write_bytes(b"encrypted")
        output_dir.mkdir()

        with mock.patch.object(decrypt_module, "frida", MissingProcessFrida()):
            result = decrypt_module.run_decrypt_files([str(source)], str(output_dir))

        self.assertEqual(result.fail_count, 1)
        self.assertIn("QQMusic.exe", result.details[-1])
        self.assertIn("请先启动", result.details[-1])

    def test_directory_entry_keeps_cli_decrypt_flow(self):
        source_dir = self.root / "CLI 中文目录"
        source_dir.mkdir()
        encrypted = source_dir / "song.mflac"
        ignored = source_dir / "notes.txt"
        encrypted.write_bytes(b"encrypted")
        ignored.write_text("ignored", encoding="utf-8")
        expected = decrypt_module.OperationResult(success_count=1)

        with mock.patch.object(
            decrypt_module, "run_decrypt_files", return_value=expected
        ) as run_files:
            result = decrypt_module.run_decrypt(
                DecryptConfig(input_dir=str(source_dir), output_dir=str(self.root / "out"))
            )

        self.assertIs(result, expected)
        selected_files = run_files.call_args.args[0]
        self.assertEqual(selected_files, [str(encrypted)])
        self.assertEqual(run_files.call_args.kwargs["output_dir"], str(self.root / "out"))


if __name__ == "__main__":
    unittest.main()
