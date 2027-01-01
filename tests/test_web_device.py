import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class WebDeviceTests(unittest.TestCase):
    def test_devices_are_isolated_and_the_service_default_is_unchanged(self):
        settings = dict(start.cfg.sets, devtype="cpu")
        client = start.app.test_client()
        fields = dict(wav_name="a.wav", model="tiny", language="en", data_type="text")
        requests = [fields, dict(fields, device="cuda"), dict(fields, device="cpu")]
        requests.insert(2, dict(fields, device="cuda", wav_name="b.wav"))

        def load(name, options):
            model = Mock()
            segment = SimpleNamespace(start=0, end=1, text=options["devtype"])
            model.transcribe.return_value = [segment], SimpleNamespace(duration=1)
            return model

        with tempfile.TemporaryDirectory() as tmp, patch.multiple(
            start.cfg, TMP_DIR=tmp, MODEL_DICT={}, TASK_QUEUE=[], progressbar={}, progressresult={},
            devtype="cpu", cc=None,
        ), patch.object(start.cfg, "parse_ini", return_value=settings), \
                patch.object(start, "_load_model", side_effect=load) as loader, \
                patch.object(start, "time") as clock, patch.dict("sys.modules", {"torch": None}):
            for data in requests:
                (Path(tmp) / data["wav_name"]).touch()
                self.assertEqual(client.post("/process", data=data).get_json()["code"], 0)
            clock.sleep.side_effect = StopIteration
            with self.assertRaises(StopIteration):
                start.shibie()
            results = [client.post("/progressbar", data=data).get_json()["result"] for data in requests]
            self.assertEqual(results, ["cpu", "cuda", "cuda", "cpu"])
            self.assertEqual([call.args[1]["devtype"] for call in loader.call_args_list], ["cpu", "cuda", "cpu"])
            self.assertEqual(settings["devtype"], "cpu")
            self.assertEqual(start._api_process("tiny", "a.wav"), "cpu")

    def test_an_invalid_device_is_not_queued(self):
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(
            start.cfg, TMP_DIR=tmp, TASK_QUEUE=[], progressbar={}, progressresult={},
        ):
            (Path(tmp) / "a.wav").touch()
            fields = dict(wav_name="a.wav", model="tiny", language="en", data_type="text", device="invalid")
            response = start.app.test_client().post("/process", data=fields).get_json()
            self.assertEqual(response["code"], 1)
            self.assertEqual(start.cfg.TASK_QUEUE, [])
