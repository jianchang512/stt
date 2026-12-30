import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class HotwordTests(unittest.TestCase):
    def test_web_and_api_reread_the_file_without_replacing_prompts(self):
        task = dict(wav_name="a.wav", wav_file="a.wav", model="tiny", language="en",
                    data_type="text", key="task", prompt="web prompt")
        model = Mock()
        model.transcribe.return_value = [], SimpleNamespace(duration=0)
        with tempfile.TemporaryDirectory() as home, patch.multiple(
            start.cfg, ROOT_DIR=home, MODEL_DICT={"tiny": model}, TASK_QUEUE=[task],
            progressbar={}, progressresult={},
        ), patch.object(start, "WhisperModel", return_value=model), patch.object(start, "time") as clock:
            path = Path(home) / "hotwords.txt"
            path.write_text("  # 注释\n\n OpenCC \n深中通道\nNew York\nOpenCC\n", encoding="utf-8-sig")
            clock.sleep.side_effect = StopIteration
            with self.assertRaises(StopIteration):
                start.shibie()
            kwargs = model.transcribe.call_args.kwargs
            self.assertEqual(kwargs["initial_prompt"], "web prompt")
            self.assertEqual(kwargs["hotwords"], "OpenCC 深中通道 New York")
            path.write_text(" C# \nCPU\n", encoding="utf-8")
            start._api_process("tiny", "a.wav", prompt="API prompt")
            kwargs = model.transcribe.call_args.kwargs
            self.assertEqual(kwargs["initial_prompt"], "API prompt")
            self.assertEqual(kwargs["hotwords"], "C# CPU")
            path.unlink()
            start._api_process("tiny", "a.wav")
            self.assertNotIn("hotwords", model.transcribe.call_args.kwargs)

    def test_missing_empty_and_invalid_files_are_optional(self):
        with tempfile.TemporaryDirectory() as home, patch.object(start.cfg, "ROOT_DIR", home):
            path = Path(home) / "hotwords.txt"
            self.assertEqual(start.tool.hotword_options(), {})
            path.write_text("# no hints\n \n", encoding="utf-8")
            self.assertEqual(start.tool.hotword_options(), {})
            path.write_bytes(b"\xff")
            with self.assertLogs(level="WARNING"):
                self.assertEqual(start.tool.hotword_options(), {})
