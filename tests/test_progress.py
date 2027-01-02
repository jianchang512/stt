import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class ProgressTests(unittest.TestCase):
    def run_task(self, output, segments, duration=3600):
        self.fields = dict(wav_name="test.wav", model="tiny", language="en", data_type=output)
        key = "".join(self.fields.values())
        task = dict(self.fields, key=key, wav_file="test.wav")
        model = Mock()
        model.transcribe.return_value = segments, SimpleNamespace(duration=duration)
        with patch.multiple(start.cfg, TASK_QUEUE=[task], MODEL_DICT={"tiny": model},
                            progressbar={}, progressresult={key: None}, cc=None), \
                patch.object(start, "time") as clock:
            # Stop the worker when it goes back to waiting for another task.
            clock.sleep.side_effect = StopIteration
            with self.assertRaises(StopIteration):
                start.shibie()
            return self.poll()

    def poll(self):
        return start.app.test_client().post("/progressbar", data=self.fields).get_json()

    def test_rounded_progress_does_not_finish_the_task(self):
        for output in ("text", "srt", "json"):
            with self.subTest(output=output):
                pending = []

                def segments():
                    for begin, end, text in [(0, 3584, "first"), (3584, 3600, "last")]:
                        yield SimpleNamespace(start=begin, end=end, text=text)
                        pending.append(self.poll())

                result = self.run_task(output, segments())
                self.assertEqual(len(pending), 2)
                for response in pending:
                    self.assertLess(response["data"], 1)
                    self.assertNotIn("result", response)
                self.assertEqual(result["data"], 1)
                self.assertIn("last", str(result["result"]))

    def test_lost_task_returns_an_error_instead_of_zero_progress(self):
        client = start.app.test_client()
        fields = dict(wav_name="a.wav", model="tiny", language="en", data_type="text")
        key = start._task_key("a.wav", "tiny", "en", "text", "")
        for lang, hint in (("zh", "重启"), ("en", "restart")):
            with self.subTest(lang=lang), patch.multiple(
                start.cfg, LANG=lang, progressbar={key: 0}, progressresult={key: None}
            ):
                waiting = client.post("/progressbar", data=fields)
                self.assertEqual(waiting.get_json()["data"], 0)
                start.cfg.progressbar.clear()
                start.cfg.progressresult.clear()
                missing = client.post("/progressbar", data=fields)
                self.assertEqual(missing.status_code, 500)
                self.assertEqual(missing.get_json()["code"], 1)
                self.assertIn(hint, missing.get_json()["msg"])

    def test_zero_duration_does_not_prevent_a_result(self):
        segment = SimpleNamespace(start=0, end=0, text="short")
        result = self.run_task("text", iter([segment]), duration=0)
        self.assertEqual(result["code"], 0)
        self.assertEqual(result["result"], "short")

    def test_empty_transcripts_are_complete(self):
        for output, empty in [("text", ""), ("srt", ""), ("json", [])]:
            with self.subTest(output=output):
                result = self.run_task(output, iter(()))
                self.assertEqual(result["data"], 1)
                self.assertEqual(result["result"], empty)
