import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


def segment(*parts):
    words = [SimpleNamespace(word=text, start=a, end=b) for text, a, b in parts]
    return SimpleNamespace(text="".join(w.word for w in words), start=0, end=40, words=words)


class SubtitleTests(unittest.TestCase):
    def both(self, sample, settings, fmt="json"):
        task = dict(wav_name="a.wav", wav_file="a.wav", model="tiny", language="en",
                    data_type=fmt, key="test")
        model = Mock()
        model.transcribe.return_value = [sample], SimpleNamespace(duration=40)
        with patch.multiple(start.cfg, TASK_QUEUE=[task], MODEL_DICT={"tiny": model},
                            progressbar={}, progressresult={}, cc=None), \
                patch.object(start.cfg, "parse_ini", return_value=settings), \
                patch.object(start, "_load_model", return_value=model), \
                patch.object(start, "time") as clock:
            clock.sleep.side_effect = StopIteration
            with self.assertRaises(StopIteration):
                start.shibie()
            result = start._api_process("tiny", "a.wav", response_format=fmt)
            self.assertEqual(result, start.cfg.progressresult["test"])
            self.assertEqual(start.cfg.progressbar["test"], 1)
            return result, [call.kwargs.get("word_timestamps") for call in model.transcribe.call_args_list]

    def test_milliseconds_are_rounded_once_in_both_formats(self):
        sample = segment(("one", 2.01, 2.03), (" two", 2.03, 4.02))
        rows, _ = self.both(sample, {"max_subtitle_chars": 3})
        self.assertEqual(
            [(row["start_time"], row["end_time"]) for row in rows],
            [("00:00:02,010", "00:00:02,030"), ("00:00:02,030", "00:00:04,020")],
        )
        srt, _ = self.both(sample, {"max_subtitle_chars": 3}, "srt")
        self.assertIn("00:00:02,010 --> 00:00:02,030", srt)
        self.assertIn("00:00:02,030 --> 00:00:04,020", srt)

    def test_exact_duration_limit_does_not_split_early(self):
        # The float difference 2.14 - 1.14 is slightly larger than one.
        sample = segment(("one", 1.14, 1.6), (" two", 1.6, 2.14), (" three", 2.14, 2.141))
        rows, _ = self.both(sample, {"max_subtitle_seconds": 1})
        self.assertEqual([row["text"] for row in rows], ["one two", "three"])
        self.assertEqual(rows[0]["end_time"], "00:00:02,140")

        # The displayed times are 0.001 and 1.001, exactly one second apart.
        sample = segment(("one", 0.0006, 0.5), (" two", 0.5, 1.0014))
        rows, _ = self.both(sample, {"max_subtitle_seconds": 1})
        self.assertEqual([row["text"] for row in rows], ["one two"])
        self.assertEqual(rows[0]["start_time"], "00:00:00,001")
        self.assertEqual(rows[0]["end_time"], "00:00:01,001")

    def test_pause_uses_displayed_milliseconds(self):
        # The gap from 0.500 to 1.300 reaches the threshold after formatting.
        sample = segment(("one", 0, 0.5004), (" two", 1.2996, 2))
        rows, _ = self.both(sample, {"subtitle_gap_ms": 800})
        self.assertEqual([row["text"] for row in rows], ["one", "two"])
        self.assertEqual(rows[0]["end_time"], "00:00:00,500")
        self.assertEqual(rows[1]["start_time"], "00:00:01,300")

    def test_elapsed_hours_do_not_wrap_at_midnight(self):
        sample = SimpleNamespace(text="long", start=86399.999, end=86400.001)
        srt, _ = self.both(sample, {}, "srt")
        self.assertEqual(srt, "1\n23:59:59,999 --> 24:00:00,001\nlong\n")
        self.assertEqual(start.tool.ms_to_time_string(ms=360000001), "100:00:00,001")
        self.assertEqual(start.tool.ms_to_time_string(seconds=86400), "24:00:00,000")

    def test_limits_use_actual_word_boundaries(self):
        sample = segment(("今天", 1, 2), ("很好", 2, 3), ("。", 3, 3), ("再见", 8, 9))
        result, enabled = self.both(sample, {"max_subtitle_chars": 4})
        self.assertEqual(enabled, [True, True])
        self.assertEqual([row["line"] for row in result], [1, 2])
        self.assertEqual([row["text"] for row in result], ["今天很好。", "再见"])
        self.assertEqual(result[0]["start_time"], "00:00:01,000")
        self.assertEqual(result[0]["end_time"], "00:00:03,000")
        self.assertEqual(result[1]["start_time"], "00:00:08,000")

    def test_duration_and_pause_work_independently(self):
        sample = segment((" The", 0, 4), (" end", 4, 10), (" 2", 10.75, 11))
        for limits in ({"max_subtitle_seconds": 10}, {"subtitle_gap_ms": 750}):
            with self.subTest(limits=limits):
                result, _ = self.both(sample, limits, "srt")
                self.assertEqual(result, "1\n00:00:00,000 --> 00:00:10,000\nThe end\n\n"
                                         "2\n00:00:10,750 --> 00:00:11,000\n2\n")

    def test_never_guess_timing_for_missing_or_invalid_words(self):
        for words in (None, [], segment(("lost", 0, 1)).words,
                      segment(("a", 0, 2), ("b", 1, 3)).words,
                      segment(("ab", None, 1)).words,
                      segment(("ab", 0, float("nan"))).words):
            sample = SimpleNamespace(text="ab", start=0, end=40, words=words)
            result, _ = self.both(sample, {"max_subtitle_chars": 1})
            self.assertEqual(result, [dict(line=1, text="ab", start_time="00:00:00,000",
                                           end_time="00:00:40,000")])

    def test_one_long_word_is_kept(self):
        result, _ = self.both(segment((" longer", 9.25, 12)), {"max_subtitle_chars": 2})
        self.assertEqual(result[0]["text"], "longer")
        self.assertEqual(result[0]["start_time"], "00:00:09,250")

    def test_defaults_invalid_limits_and_plain_text(self):
        sample = segment((" first", 0, 1), (" last", 9, 10))
        for limits in ({}, {"max_subtitle_chars": True, "max_subtitle_seconds": -1,
                            "subtitle_gap_ms": "invalid"}):
            result, enabled = self.both(sample, limits)
            self.assertEqual(enabled, [None, None])
            self.assertEqual(result[0]["end_time"], "00:00:40,000")
        raw, enabled = self.both(sample, {"max_subtitle_chars": 3}, "text")
        self.assertEqual(enabled, [None, None])
        self.assertEqual(raw, "first last")
