import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class SegmentTextTests(unittest.TestCase):
    def test_valid_responses_survive_both_output_paths(self):
        segments = [SimpleNamespace(start=i, end=i + 1, text=text)
                    for i, text in enumerate([" 好 ", "7", "2025", "…", " ", "Q", "don&#39;t"])]
        model = Mock()
        model.transcribe.return_value = segments, SimpleNamespace(duration=len(segments))
        expected = ["好", "7", "2025", "Q", "don't"]
        for fmt in ("text", "json", "srt"):
            task = dict(wav_name="a.wav", wav_file="a.wav", model="tiny", language="en",
                        data_type=fmt, key="task")
            with self.subTest(fmt=fmt), patch.multiple(
                start.cfg, TASK_QUEUE=[task], MODEL_DICT={"tiny": model},
                progressbar={}, progressresult={}, cc=None,
            ), patch.object(start, "WhisperModel", return_value=model), \
                    patch.object(start, "time") as clock:
                clock.sleep.side_effect = StopIteration
                with self.assertRaises(StopIteration):
                    start.shibie()
                result = start._api_process("tiny", "a.wav", response_format=fmt)
                self.assertEqual(result, start.cfg.progressresult["task"])
                if fmt == "json":
                    self.assertEqual([row["text"] for row in result], expected)
                    self.assertEqual([row["line"] for row in result], [1, 2, 3, 4, 5])
                elif fmt == "srt":
                    self.assertIn("4\n00:00:05,000 --> 00:00:06,000\nQ", result)
                    self.assertEqual(result.count("-->"), 5)
                else:
                    self.assertEqual(result.splitlines(), expected)

    def test_api_uses_configured_converter(self):
        segment = SimpleNamespace(start=0, end=1, text="語音")
        model = Mock()
        model.transcribe.return_value = [segment], SimpleNamespace(duration=1)
        converter = Mock()
        converter.convert.return_value = "语音"
        with patch.object(start.cfg, "cc", converter), \
                patch.object(start, "WhisperModel", return_value=model):
            self.assertEqual(start._api_process("tiny", "a.wav"), "语音")
            converter.convert.assert_called_once_with("語音")
