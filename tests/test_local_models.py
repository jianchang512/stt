import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start


class LocalModelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        setting = patch.object(start.cfg, "MODEL_DIR", tmp.name)
        setting.start()
        self.addCleanup(setting.stop)
        self.settings = {"devtype": "cpu", "local_models_only": True}

    def directory(self, name):
        folder = self.root / name
        folder.mkdir()
        for f in ("model.bin", "config.json", "tokenizer.json"):
            (folder / f).write_bytes(b"stub")
        return folder

    def test_local_folder_precedes_download_and_respects_distil_alias(self):
        with patch.object(start, "WhisperModel") as load:
            for name, directory in (("tiny.en", "tiny.en"), ("distil-whisper-large-v3", "distil-large-v3")):
                folder = self.directory(directory)
                start._load_model(name, self.settings)
                load.assert_called_with(str(folder), device="cpu", download_root=str(self.root))

    def test_missing_or_empty_files_do_not_start_inference(self):
        folder = self.directory("tiny")
        with patch.object(start, "WhisperModel") as load:
            for name in ("tokenizer.json", "model.bin", "config.json"):
                f = folder / name
                f.write_bytes(b"")
                with self.assertRaisesRegex(ValueError, name):
                    start._load_model("tiny", self.settings)
                f.unlink()
                with self.assertRaisesRegex(ValueError, name):
                    start._load_model("tiny", self.settings)
                f.write_bytes(b"stub")
            load.assert_not_called()

    def test_normal_cache_and_repository_names_still_work(self):
        with patch.dict("os.environ", {"HF_ENDPOINT": "https://example.invalid"}), \
                patch("huggingface_hub.constants.HF_HUB_OFFLINE", False), \
                patch.object(start, "WhisperModel") as load:
            for name, expected in (("distil-whisper-large-v3", "distil-large-v3"), ("Owner/Model", "Owner/Model")):
                start._load_model(name, {"devtype": "cpu"})
                load.assert_called_with(expected, device="cpu", download_root=str(self.root))

    def test_cache_only_fallback_and_missing_name(self):
        folder = self.directory("snapshot")
        with patch("faster_whisper.utils.download_model", return_value=str(folder)) as resolve, \
                patch.object(start, "WhisperModel") as load:
            start._load_model("tiny.en", self.settings)
            resolve.assert_called_once_with("tiny.en", cache_dir=str(self.root), local_files_only=True)
            load.assert_called_once_with(str(folder), device="cpu", download_root=str(self.root))
            resolve.side_effect = OSError("not downloaded")
            with self.assertRaisesRegex(ValueError, "local_models_only"):
                start._load_model("tiny.en", self.settings)
            with self.assertRaisesRegex(ValueError, "model field"):
                start._load_model(None, self.settings)

    def test_model_list_is_always_a_list(self):
        ini = self.root / "set.ini"
        for value, expected in (("Owner/Model", ["Owner/Model"]), ("tiny.en, Custom,", ["tiny.en", "Custom"])):
            ini.write_text("model_list=" + value, encoding="utf8")
            self.assertEqual(start.cfg.parse_ini(ini)["model_list"], expected)

    def test_both_apis_reject_missing_model_before_conversion(self):
        with patch.object(start.tool, "runffmpeg") as run, patch.object(start.cfg, "TMP_DIR", str(self.root)):
            for url in ("/api", "/v1/audio/transcriptions"):
                form = {"file": (io.BytesIO(b"test"), "a.mp3")}
                response = start.app.test_client().post(url, data=form)
                data = response.get_json()
                if url == "/api":
                    self.assertNotEqual(data["code"], 0)
                    self.assertIn("model", data["msg"])
                else:
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("model", data["error"])
            run.assert_not_called()
            self.assertFalse(list(self.root.iterdir()))

    def test_hub_probe_runs_only_on_cache_miss(self):
        snapshot = self.directory("cached")
        with patch.dict("os.environ", {"HF_ENDPOINT": ""}), \
                patch("huggingface_hub.constants.HF_HUB_OFFLINE", False), \
                patch("faster_whisper.utils.download_model", return_value=str(snapshot)) as cache, \
                patch("stslib.models.requests.head") as head, \
                patch("stslib.models.snapshot_download") as mirror:
            self.assertEqual(start.resolve_model("tiny", self.root), str(snapshot))
            head.assert_not_called()
            cache.side_effect = OSError("not cached")
            head.return_value.ok = True
            self.assertEqual(start.resolve_model("tiny", self.root), "tiny")
            head.assert_called_once_with("https://huggingface.co", timeout=3)
            mirror.assert_not_called()

    def test_unreachable_hub_uses_anonymous_mirror_for_public_alias(self):
        import os
        import requests

        snapshot = self.directory("mirrored")
        with patch.dict(os.environ, {"HF_ENDPOINT": ""}), \
                patch("huggingface_hub.constants.HF_HUB_OFFLINE", False), \
                patch("faster_whisper.utils.download_model", side_effect=OSError()), \
                patch("stslib.models.requests.head", side_effect=requests.Timeout()), \
                patch("stslib.models.snapshot_download", return_value=str(snapshot)) as mirror, \
                patch.object(start, "WhisperModel") as load:
            start._load_model("tiny.en", {"devtype": "cpu"})
            load.assert_called_once_with(str(snapshot), device="cpu", download_root=str(self.root))
            self.assertEqual(mirror.call_args.args, ("Systran/faster-whisper-tiny.en",))
            self.assertEqual(mirror.call_args.kwargs["endpoint"], "https://hf-mirror.com")
            self.assertIs(mirror.call_args.kwargs["token"], False)
            self.assertEqual(os.environ["HF_ENDPOINT"], "")

    def test_no_probe_on_explicit_endpoint_custom_repository_or_offline(self):
        with patch("stslib.models.requests.head") as head, \
                patch("faster_whisper.utils.download_model", side_effect=OSError()), \
                patch("stslib.models.snapshot_download") as mirror:
            with patch("huggingface_hub.constants.HF_HUB_OFFLINE", False):
                with patch.dict("os.environ", {"HF_ENDPOINT": "https://example.invalid"}):
                    self.assertEqual(start.resolve_model("tiny", self.root), "tiny")
                with patch.dict("os.environ", {"HF_ENDPOINT": ""}):
                    self.assertEqual(start.resolve_model("Owner/Model", self.root), "Owner/Model")
                    with self.assertRaisesRegex(ValueError, "local_models_only"):
                        start.resolve_model("tiny", self.root, local_only=True)
            with patch("huggingface_hub.constants.HF_HUB_OFFLINE", True):
                with self.assertRaisesRegex(ValueError, "HF_HUB_OFFLINE"):
                    start.resolve_model("tiny", self.root)
            head.assert_not_called()
            mirror.assert_not_called()

    def test_partial_cache_is_repaired_only_in_online_mode(self):
        snapshot = self.directory("incomplete")
        (snapshot / "tokenizer.json").unlink()
        restored = self.directory("complete")
        with patch.dict("os.environ", {"HF_ENDPOINT": ""}), \
                patch("huggingface_hub.constants.HF_HUB_OFFLINE", False), \
                patch("faster_whisper.utils.download_model", return_value=str(snapshot)), \
                patch("stslib.models.requests.head") as head, \
                patch("stslib.models.snapshot_download", return_value=str(restored)) as mirror:
            head.return_value.ok = False
            with self.assertRaisesRegex(ValueError, "tokenizer.json"):
                start.resolve_model("tiny", self.root, local_only=True)
            head.assert_not_called()
            self.assertEqual(start.resolve_model("tiny", self.root), str(restored))
            mirror.assert_called_once()
