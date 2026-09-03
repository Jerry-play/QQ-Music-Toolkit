import unittest

from func.config import SUPPORTED_OUTPUT_FORMATS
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
