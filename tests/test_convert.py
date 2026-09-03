import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from func.config import SUPPORTED_OUTPUT_FORMATS
import func.convert as convert_module
from func.convert import calculate_quality_params


class ConversionFormatTests(unittest.TestCase):
    def test_all_common_output_formats_have_explicit_encoders(self):
        expected_codecs = {
            "mp3": "libmp3lame",
            "flac": "flac",
            "m4a": "aac",
            "wav": "pcm_s16le",
            "aac": "aac",
            "opus": "libopus",
            "ogg": "libvorbis",
            "wma": "wmav2",
        }

        self.assertEqual(set(SUPPORTED_OUTPUT_FORMATS), set(expected_codecs))
        for output_format, codec in expected_codecs.items():
            with self.subTest(output_format=output_format):
                params = calculate_quality_params(None, output_format)
                self.assertIn("-codec:a", params)
                self.assertEqual(params[params.index("-codec:a") + 1], codec)

    def test_selected_flac_can_be_converted_to_mp3(self):
        with tempfile.TemporaryDirectory(dir=os.getcwd()) as temp_dir:
            root = Path(temp_dir)
            source = root / "中文 歌曲.flac"
            output_dir = root / "输出 目录"
            source.write_bytes(b"flac-audio")
            output_dir.mkdir()

            def fake_convert(input_path, output_path, output_format):
                self.assertEqual(output_format, "mp3")
                shutil.copyfile(input_path, output_path)
                return True

            with mock.patch.object(
                convert_module, "check_ffmpeg", return_value=True
            ), mock.patch.object(
                convert_module, "convert_with_ffmpeg", side_effect=fake_convert
            ):
                result = convert_module.run_convert_files(
                    [str(source)], str(output_dir), "mp3"
                )

            self.assertEqual(result.success_count, 1)
            self.assertEqual((output_dir / "中文 歌曲.mp3").read_bytes(), b"flac-audio")
