import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import gevent
from gevent.threadpool import ThreadPool

import start


class ApiWorkerTests(unittest.TestCase):
    def test_both_apis_share_a_limit_and_isolate_same_name_uploads(self):
        main_thread = threading.get_ident()
        pool = ThreadPool(2)
        self.addCleanup(pool.kill)
        release = threading.Event()
        lock = threading.Lock()
        active = peak = 0
        threads = set()

        def convert(args):
            with lock:
                threads.add(threading.get_ident())
            Path(args[-1]).write_bytes(Path(args[1]).read_bytes())
            return "ok"

        def transcribe(wav_file, **kwargs):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
                threads.add(threading.get_ident())
            try:
                if threading.get_ident() != main_thread:
                    release.wait(timeout=10)
                return Path(wav_file).read_text(encoding="utf-8")
            finally:
                with lock:
                    active -= 1

        def submit(i):
            endpoint = "/api" if i % 2 == 0 else "/v1/audio/transcriptions"
            data = {"model": "tiny", "response_format": "text", "file": (io.BytesIO(str(i).encode()), "same.wav")}
            reply = start.app.test_client().post(endpoint, data=data).get_json()
            return reply["data"] if endpoint == "/api" else reply["text"]

        with tempfile.TemporaryDirectory() as tmp, patch.object(start.cfg, "TMP_DIR", tmp), \
                patch.object(start, "api_pool", pool, create=True), patch.object(start, "_api_process", transcribe), \
                patch.object(start.tool, "runffmpeg", convert), patch.object(start.shutil, "which", return_value="ok"):
            jobs = [gevent.spawn(submit, i) for i in range(4)]
            try:
                with gevent.Timeout(5):
                    while peak < 2 and not all(job.ready() for job in jobs):
                        gevent.sleep(0.01)
            finally:
                release.set()
                gevent.joinall(jobs, timeout=10, raise_error=True)

            self.assertEqual([job.get(timeout=1) for job in jobs], ["0", "1", "2", "3"])
            self.assertEqual(peak, 2)
            self.assertNotIn(main_thread, threads)
            self.assertEqual(len(threads), 2)
            self.assertEqual(sorted(p.read_bytes() for p in Path(tmp).iterdir()),
                             [b"0", b"0", b"1", b"1", b"2", b"2", b"3", b"3"])
