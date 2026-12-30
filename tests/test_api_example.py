import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import requests


class ApiSampleTests(unittest.TestCase):
    def setUp(self):
        parent = tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        self.files = [Path(parent.name) / name for name in ("first file.wav", "第二段.mp3")]
        for path in self.files:
            path.write_bytes(path.name.encode())
        self.args = [str(path) for path in self.files]
        self.main = runpy.run_path(str(Path(__file__).resolve().parents[1] / "test.py"))["main"]

    def test_multiple_files_go_in_order_with_independent_timeouts(self):
        uploaded = []

        def handle(url, data, files, timeout):
            self.assertTrue(not uploaded or uploaded[-1].closed)
            audio = files["file"]
            self.assertEqual(audio.read(), self.files[len(uploaded)].read_bytes())
            uploaded.append(audio)
            self.assertEqual(timeout, (10, 3600))
            self.assertEqual(data, {"model": "tiny", "language": "en", "response_format": "json"})
            reply = Mock()
            reply.json.return_value = {"code": 0, "data": [str(len(uploaded))]}
            return reply

        output = io.StringIO()
        with patch.object(requests, "post", side_effect=handle), redirect_stdout(output):
            self.main(self.args + ["--model", "tiny", "--language", "en", "--read-timeout", "3600"])
        self.assertEqual(len(uploaded), 2)
        self.assertTrue(all(audio.closed for audio in uploaded))
        for path in self.files:
            self.assertIn(str(path), output.getvalue())

    def test_timeout_stops_without_resubmitting_or_sending_the_next_file(self):
        error = io.StringIO()
        with patch.object(requests, "post", side_effect=requests.ReadTimeout) as send, \
                redirect_stderr(error), self.assertRaises(SystemExit) as failure:
            self.main(self.args)
        self.assertEqual(failure.exception.code, 1)
        self.assertIn("--read-timeout", error.getvalue())
        send.assert_called_once()
        self.assertEqual(send.call_args.kwargs["timeout"], (10, 600))
        self.assertTrue(send.call_args.kwargs["files"]["file"].closed)

    def test_unexpected_json_stops_before_the_next_file(self):
        for result in (None, [], {"error": "unavailable"}, {"code": 0}):
            error = io.StringIO()
            with patch.object(requests, "post") as send, \
                    redirect_stderr(error), self.assertRaises(SystemExit) as failure:
                send.return_value.json.return_value = result
                self.main(self.args)
            self.assertEqual(failure.exception.code, 1)
            self.assertIn(str(self.files[0]), error.getvalue())
            self.assertIn("响应格式", error.getvalue())
            send.assert_called_once()
            self.assertTrue(send.call_args.kwargs["files"]["file"].closed)

    def test_recognition_error_keeps_the_server_message(self):
        error = io.StringIO()
        with patch.object(requests, "post") as send, redirect_stderr(error), \
                self.assertRaises(SystemExit) as failure:
            send.return_value.json.return_value = {"code": 2, "msg": "模型不可用"}
            self.main(self.args)
        self.assertEqual(failure.exception.code, 1)
        self.assertIn("模型不可用", error.getvalue())
        send.assert_called_once()

    def test_invalid_timeouts_fail_before_upload(self):
        for value in ("0", "-1", "nan", "inf"):
            with patch.object(requests, "post") as send, redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as failure:
                self.main(self.args + ["--read-timeout", value])
            self.assertEqual(failure.exception.code, 2)
            send.assert_not_called()
