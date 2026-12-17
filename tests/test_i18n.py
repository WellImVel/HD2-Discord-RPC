import unittest

import _path  # noqa: F401
from hd2rpc import i18n


class I18nTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("ru")

    def test_switch(self):
        i18n.set_language("en")
        self.assertEqual(i18n.T("Проверить обновления"), "Check for updates")
        i18n.set_language("ru")
        self.assertEqual(i18n.T("Проверить обновления"), "Проверить обновления")

    def test_unknown_text_passes_through(self):
        i18n.set_language("en")
        self.assertEqual(i18n.T("нет такого текста"), "нет такого текста")

    def test_english_has_no_cyrillic(self):
        import re
        bad = [k for k, v in i18n.EN_TEXT.items() if re.search("[А-Яа-яЁё]", v)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
