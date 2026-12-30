import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CPUInstallTests(unittest.TestCase):
    def test_import_and_idle_worker_without_torch(self):
        code = """
import sys
from unittest.mock import patch
sys.modules['torch'] = None
import start
start.cfg.devtype = 'cpu'
start.cfg.MODEL_DICT = {'tiny': object()}
with patch.object(start, 'time') as clock:
    clock.sleep.side_effect = StopIteration
    try:
        start.shibie()
    except StopIteration:
        pass
assert start.cfg.MODEL_DICT['tiny'] is None
import onnxruntime
"""
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        with tempfile.TemporaryDirectory() as workdir:
            proc = subprocess.run([sys.executable, "-c", code], cwd=workdir, env=env,
                                  timeout=60, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
