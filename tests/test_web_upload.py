import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start


class WebUploadTests(unittest.TestCase):
    def post(self, data, name):
        response = start.app.test_client().post("/upload", data={
            "audio": (io.BytesIO(data), name)
        })
        return response.get_json()

    def test_wav_inputs_and_repeated_names_are_independent(self):
        sources = []

        def convert(args):
            source, dest = Path(args[1]), Path(args[-1])
            self.assertNotEqual(source, dest)
            sources.append(source)
            dest.write_bytes(source.read_bytes())
            return "ok"

        with tempfile.TemporaryDirectory() as tmp, patch.object(start.cfg, "TMP_DIR", tmp), \
                patch.object(start.tool, "runffmpeg", side_effect=convert):
            a = self.post(b"first", "wav-访谈.1.wav")
            b = self.post(b"next", "wav-访谈.1.wav")
            for result, data in [(a, b"first"), (b, b"next")]:
                self.assertEqual(result["code"], 0)
                self.assertEqual(result["display_name"], "wav-访谈.1.wav")
                self.assertEqual((Path(tmp) / result["data"]).read_bytes(), data)
            self.assertNotEqual(a["data"], b["data"])
            self.assertEqual(len(sources), 2)
            self.assertFalse(any(p.exists() for p in sources))

    def test_failed_conversion_does_not_leave_a_partial_wav(self):
        def convert(args):
            Path(args[-1]).write_bytes(b"incomplete")
            return "conversion failed"

        with tempfile.TemporaryDirectory() as tmp, patch.object(start.cfg, "TMP_DIR", tmp), \
                patch.object(start.tool, "runffmpeg", side_effect=convert):
            self.assertEqual(self.post(b"bad", "a.mp4")["code"], 1)
            self.assertFalse(list(Path(tmp).iterdir()))
