import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class WorkerRecoveryTests(unittest.TestCase):
    def test_a_failed_model_load_does_not_stop_the_queue(self):
        tasks = []
        for name in ("first.wav", "next.wav"):
            fields = dict(wav_name=name, model="tiny", language="en", data_type="text")
            tasks.append(dict(fields, wav_file=name, key="".join(fields.values())))
        first, second = tasks
        model = Mock()
        model.transcribe.return_value = (
            [SimpleNamespace(start=0, end=1, text="second transcript")],
            SimpleNamespace(duration=1),
        )
        with patch.multiple(start.cfg, TASK_QUEUE=tasks, MODEL_DICT={}, cc=None,
                            progressbar={}, progressresult={}), \
                patch.object(start, "WhisperModel", side_effect=[OSError("load failed"), model]), \
                patch.object(start, "time") as clock:
            # End the loop as soon as the worker goes back to waiting for tasks.
            clock.sleep.side_effect = StopIteration
            with self.assertRaises(StopIteration):
                start.shibie()

            client = start.app.test_client()
            failed = client.post("/progressbar", data=first).get_json()
            done = client.post("/progressbar", data=second).get_json()
            self.assertEqual(failed["code"], 1)
            self.assertIn("load failed", failed["msg"])
            self.assertEqual(done["code"], 0)
            self.assertEqual(done["data"], 1)
            self.assertEqual(done["result"], "second transcript")
