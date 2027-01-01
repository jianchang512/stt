import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class IgnoredSegmentTests(unittest.TestCase):
    def test_only_exact_matches_are_skipped_in_the_web_queue_and_apis(self):
        texts = ["  [掌声]  ", "好", "还有[掌声]", "Beep", "beep", "7"]
        segments = [SimpleNamespace(start=i, end=i+1, text=text) for i, text in enumerate(texts)]
        model = Mock()
        model.transcribe.return_value = segments, SimpleNamespace(duration=len(segments))
        with tempfile.TemporaryDirectory() as home, patch.multiple(
            start.cfg, ROOT_DIR=home, cc=None, progressbar={}, progressresult={},
        ), patch.object(start, "_load_model", return_value=model), patch.object(start, "time") as clock:
            Path(home, "ignored_segments.txt").write_text(" # 备注\n[掌声]\n Beep \nBeep\n", encoding="utf-8-sig")
            clock.sleep.side_effect = StopIteration
            for fmt in ("text", "srt", "json"):
                task = dict(wav_file="a.wav", wav_name="a.wav", key="test", language="zh",
                            model="tiny", data_type=fmt)
                with self.subTest(fmt=fmt), patch.multiple(start.cfg, TASK_QUEUE=[task], MODEL_DICT={}):
                    with self.assertRaises(StopIteration):
                        start.shibie()
                    api = start._api_process("tiny", "a.wav", response_format=fmt)
                    self.assertEqual(start.cfg.progressresult["test"], api)
                    self.assertEqual(start.cfg.progressbar["test"], 1)
                    expected = ["好", "还有[掌声]", "beep", "7"]
                    if fmt == "text":
                        self.assertEqual(api.splitlines(), expected)
                    elif fmt == "json":
                        self.assertEqual([row["text"] for row in api], expected)
                        self.assertEqual([row["line"] for row in api], [1, 2, 3, 4])
                        self.assertEqual(api[0]["start_time"], "00:00:01,000")
                    else:
                        self.assertEqual(api.count("-->"), 4)
                        self.assertIn("4\n00:00:05,000 --> 00:00:06,000\n7", api)

    def test_reread_filter_after_conversion_and_tolerate_invalid_files(self):
        model = Mock()
        model.transcribe.return_value = [SimpleNamespace(start=0, end=1, text="聲音")], None
        converter = Mock()
        converter.convert.return_value = "声音"
        with tempfile.TemporaryDirectory() as home, patch.multiple(start.cfg, ROOT_DIR=home, cc=converter), \
                patch.object(start, "_load_model", return_value=model):
            path = Path(home, "ignored_segments.txt")
            self.assertEqual(start._api_process("tiny", "a.wav"), "声音")
            path.write_text("声音\n", encoding="utf-8")
            self.assertEqual(start._api_process("tiny", "a.wav"), "")
            path.write_bytes(b"\xff")
            with self.assertLogs(level="WARNING"):
                self.assertEqual(start._api_process("tiny", "a.wav"), "声音")

    def test_filter_before_optional_punctuation_and_after_word_splitting(self):
        model = Mock()
        words = [SimpleNamespace(start=i, end=i + 1, word=text)
                 for i, text in enumerate(["[clap]", " Answer"])]
        sample = SimpleNamespace(start=0, end=2, text="[clap] Answer", words=words)
        model.transcribe.return_value = [sample], None
        settings = {"max_subtitle_chars": 6, "text_line_punctuation": "."}
        with tempfile.TemporaryDirectory() as home, patch.multiple(start.cfg, ROOT_DIR=home, cc=None), \
                patch.object(start.cfg, "parse_ini", return_value=settings), \
                patch.object(start, "_load_model", return_value=model):
            path = Path(home, "ignored_segments.txt")
            path.write_text("[clap]\n", encoding="utf-8")
            rows = start._api_process("tiny", "a.wav", response_format="json")
            self.assertEqual(rows, [dict(line=1, start_time="00:00:01,000",
                                         end_time="00:00:02,000", text="Answer")])
            self.assertEqual(start._api_process("tiny", "a.wav"), "[clap] Answer.")
            path.write_text("[clap] Answer\n", encoding="utf-8")
            self.assertEqual(start._api_process("tiny", "a.wav"), "")

    def test_all_filtered_outputs_still_finish_in_the_queue_and_apis(self):
        model = Mock()
        model.transcribe.return_value = (
            [SimpleNamespace(start=0, end=1, text="[clap]")], SimpleNamespace(duration=1)
        )
        with tempfile.TemporaryDirectory() as home, patch.multiple(
            start.cfg, ROOT_DIR=home, cc=None, progressbar={}, progressresult={},
        ), patch.object(start, "_load_model", return_value=model), patch.object(start, "time") as clock:
            Path(home, "ignored_segments.txt").write_text("[clap]", encoding="utf-8")
            clock.sleep.side_effect = StopIteration
            for fmt, empty in (("text", ""), ("srt", ""), ("json", [])):
                fields = dict(wav_name="a.wav", model="tiny", language="en", data_type=fmt)
                task = dict(fields, wav_file="a.wav", key="".join(fields.values()))
                with self.subTest(fmt=fmt), patch.multiple(start.cfg, TASK_QUEUE=[task], MODEL_DICT={}):
                    with self.assertRaises(StopIteration):
                        start.shibie()
                    done = start.app.test_client().post("/progressbar", data=fields).get_json()
                    self.assertEqual((done["code"], done["data"], done["result"]), (0, 1, empty))
                    self.assertEqual(start._api_process("tiny", "a.wav", response_format=fmt), empty)

    def test_one_filter_snapshot_per_transcription(self):
        model = Mock()
        with tempfile.TemporaryDirectory() as home, patch.multiple(start.cfg, ROOT_DIR=home, cc=None), \
                patch.object(start, "_load_model", return_value=model):
            path = Path(home, "ignored_segments.txt")
            path.write_text("A\n", encoding="utf-8")

            def segments():
                yield SimpleNamespace(start=0, end=1, text="A")
                path.write_text("B\n", encoding="utf-8")
                yield SimpleNamespace(start=1, end=2, text="B")

            model.transcribe.side_effect = lambda *args, **kwargs: (segments(), None)
            self.assertEqual(start._api_process("tiny", "a.wav"), "B")
            self.assertEqual(start._api_process("tiny", "a.wav"), "A")
