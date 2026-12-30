import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start


class CleanupTests(unittest.TestCase):
    def call(self, client, endpoint, mode, payload=b"new"):
        form = {"model": "tiny", "response_format": "text",
                "file": (io.BytesIO(payload), "shared.mp3")}
        if mode is not None:
            form["cleanup"] = mode
        return client.post(endpoint, data=form)

    def test_cleanup_is_local_to_one_request_even_when_it_fails(self):
        for endpoint in ("/api", "/v1/audio/transcriptions"):
            for fail in ("", "convert", "model", "exception"):
                with self.subTest(endpoint=endpoint, fail=fail), tempfile.TemporaryDirectory() as tmp:
                    previous = Path(tmp) / "shared.mp3"
                    previous.write_bytes(b"old")
                    calls = []

                    def convert(args):
                        src, dest = Path(args[1]), Path(args[-1])
                        calls.append((src, dest))
                        dest.write_bytes(b"wav")
                        if fail == "exception":
                            raise OSError("ffmpeg error")
                        return "error" if fail == "convert" else "ok"

                    with patch.object(start.cfg, "TMP_DIR", tmp), \
                            patch.object(start.shutil, "which", return_value="found"), \
                            patch.object(start.tool, "runffmpeg", side_effect=convert), \
                            patch.object(start, "_api_process", return_value="result",
                                         side_effect=RuntimeError("stop") if fail == "model" else None):
                        r = self.call(start.app.test_client(), endpoint, "true")
                    self.assertEqual(len(calls), 1)
                    src, dest = calls[0]
                    self.assertEqual(src.parent, dest.parent)
                    self.assertNotEqual(src.parent, Path(tmp))
                    self.assertFalse(src.parent.exists())
                    self.assertEqual(previous.read_bytes(), b"old")
                    if endpoint == "/api":
                        self.assertEqual(r.get_json()["code"], 2 if fail == "model" else int(bool(fail)))
                    else:
                        self.assertEqual(r.status_code, 500 if fail else 200)

    def test_default_and_opt_out_retain_both_files(self):
        for endpoint in ("/api", "/v1/audio/transcriptions"):
            for mode in (None, "false"):
                with self.subTest(endpoint=endpoint, mode=mode), tempfile.TemporaryDirectory() as tmp:
                    def convert(args):
                        Path(args[-1]).write_bytes(b"wav")
                        return "ok"

                    with patch.object(start.cfg, "TMP_DIR", tmp), \
                            patch.object(start.shutil, "which", return_value="found"), \
                            patch.object(start.tool, "runffmpeg", side_effect=convert), \
                            patch.object(start, "_api_process", return_value="ok"):
                        r = self.call(start.app.test_client(), endpoint, mode)
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(sorted(p.read_bytes() for p in Path(tmp).iterdir()), [b"new", b"wav"])

    def test_overlapping_uploads_of_the_same_name(self):
        paths = []
        def convert(args):
            source = Path(args[1])
            paths.append(source)
            if len(paths) == 1:
                self.call(start.app.test_client(), "/api", "1", b"second")
                self.assertFalse(paths[1].exists())
                self.assertEqual(source.read_bytes(), b"first")
            Path(args[-1]).write_bytes(b"wav")
            return "ok"

        with tempfile.TemporaryDirectory() as tmp, patch.object(start.cfg, "TMP_DIR", tmp), \
                patch.object(start.tool, "runffmpeg", side_effect=convert), \
                patch.object(start, "_api_process", return_value="ok"):
            r = self.call(start.app.test_client(), "/api", "1", b"first")
            self.assertEqual(r.get_json()["code"], 0)
            self.assertNotEqual(paths[0].parent, paths[1].parent)
            self.assertFalse(any(path.exists() for path in paths))
