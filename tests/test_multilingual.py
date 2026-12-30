import io
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import start


class MultilingualTests(unittest.TestCase):
    def test_web_options_and_queue(self):
        client = start.app.test_client()
        settings = dict(start.cfg.sets, default_language="multi", initial_prompt_zh="中文提示")
        fields = dict(wav_name="mixed.wav", model="tiny", language="multi", data_type="text")
        key = "".join(fields.values())
        model = Mock()
        model.transcribe.return_value = iter(()), SimpleNamespace(duration=60)
        task = dict(fields, key=key, wav_file="mixed.wav")
        with patch.multiple(start.cfg, TASK_QUEUE=[task], MODEL_DICT={"tiny": model},
                            progressbar={}, progressresult={}), \
                patch.object(start.cfg, "parse_ini", return_value=settings), \
                patch.object(start, "time") as clock:
            for ui, label in (("zh", "多语言（分段检测）"), ("en", "Multilingual (per segment)")):
                with patch.multiple(start.cfg, LANG=ui, lang_code=start.cfg.language_code_list[ui]):
                    self.assertIn(f'<option value="multi" selected>{label}</option>',
                                  client.get("/").get_data(as_text=True))
            clock.sleep.side_effect = StopIteration
            with self.assertRaises(StopIteration):
                start.shibie()
            self.assertEqual(client.post("/progressbar", data=fields).get_json()["data"], 1)
        options = model.transcribe.call_args.kwargs
        self.assertIsNone(options["language"])
        self.assertTrue(options["multilingual"])
        self.assertFalse(options["vad_filter"])
        self.assertIsNone(options["initial_prompt"])

    def test_both_apis_use_per_segment_detection(self):
        client = start.app.test_client()
        model = Mock()
        model.transcribe.return_value = [], SimpleNamespace(duration=20)
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(start.cfg, TMP_DIR=tmp, MODEL_DIR=tmp), \
                patch.object(start.shutil, "which", return_value="available"), \
                patch.object(start.tool, "runffmpeg", return_value="ok"), \
                patch.object(start, "WhisperModel", return_value=model):
            folder = Path(tmp) / "tiny"
            folder.mkdir()
            for name in ("model.bin", "config.json", "tokenizer.json"):
                (folder / name).write_bytes(b"stub")
            for path, prompt in (("/api", None), ("/api", "English and Chinese"),
                                 ("/v1/audio/transcriptions", None), ("/v1/audio/transcriptions", "English and Chinese")):
                data = dict(model="tiny", language="multi", response_format="text",
                            file=(io.BytesIO(b"test"), "example.wav"))
                if prompt:
                    data["prompt"] = prompt
                response = client.post(path, data=data)
                self.assertEqual(response.status_code, 200)
                options = model.transcribe.call_args.kwargs
                self.assertTrue(options["multilingual"])
                self.assertFalse(options["vad_filter"])
                self.assertIsNone(options["language"])
                self.assertEqual(options["initial_prompt"], prompt)
        self.assertEqual(model.transcribe.call_count, 4)

    def test_auto_and_explicit_languages_keep_the_default_prompt(self):
        for language in ("auto", "", None, "en", "zh"):
            options = start.tool.language_options(None, language, None, {"initial_prompt_zh": "中文提示", "vad": True})
            self.assertEqual(options, {"language": language if language in ("en", "zh") else None,
                                       "initial_prompt": "中文提示", "vad_filter": True})

    def test_english_only_model_has_a_clear_error(self):
        model = SimpleNamespace(model=SimpleNamespace(is_multilingual=False))
        with self.assertRaisesRegex(ValueError, "multilingual model"):
            start.tool.language_options(model, "multi", None, {})
