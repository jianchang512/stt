import unittest
from unittest.mock import patch

import start


class LanguageOptionsTests(unittest.TestCase):
    def test_distil_language_hint_keeps_the_model_value(self):
        distil = ["distil-whisper-large-v2", "distil-whisper-large-v3", "distil-large-v2", "distil-large-v3"]
        other = ["large-v3", "large-v3-turbo", "Owner/distil-large-v3"]
        for ui, hint in (("zh", "（原版仅支持英语）"), ("en", " (English-only release)")):
            with self.subTest(ui=ui), patch.object(start.cfg, "LANG", ui), \
                    patch.object(start.cfg, "parse_ini", return_value=dict(start.cfg.sets, model_list=distil + other)):
                response = start.app.test_client().get("/")
                self.assertEqual(response.status_code, 200)
                page = response.get_data(as_text=True)
                for name in distil:
                    self.assertIn(f'<option value="{name}">{name}{hint}</option>', page)
                for name in other:
                    self.assertIn(f'<option value="{name}">{name}</option>', page)

    def test_speech_languages_in_both_interfaces(self):
        for ui, names in (("zh", ("罗马尼亚语", "粤语")), ("en", ("Romanian", "Cantonese"))):
            for code, name in zip(("ro", "yue"), names):
                with self.subTest(ui=ui, code=code), patch.multiple(
                    start.cfg, LANG=ui, lang_code=start.cfg.language_code_list[ui]
                ), patch.object(start.cfg, "parse_ini", return_value=dict(start.cfg.sets, default_language=code)):
                    response = start.app.test_client().get("/")
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(
                        f'<option value="{code}" selected>{name}</option>',
                        response.get_data(as_text=True),
                    )
