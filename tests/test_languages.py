import unittest
from unittest.mock import patch

import start


class LanguageOptionsTests(unittest.TestCase):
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
