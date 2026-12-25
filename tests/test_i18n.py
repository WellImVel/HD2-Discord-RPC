import ast
import glob
import os
import re
import unittest

import _path  # noqa: F401
from hd2rpc import i18n

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hd2rpc")
PLACEHOLDERS = re.compile(r"%[sd]|\{game\}|\{n\}")
CYRILLIC = re.compile("[А-Яа-яЁёІіЇїЄєҐґ]")


def used_strings():
    """Все русские строки, которые в коде идут прямо в T("...")."""
    found = {}
    for path in glob.glob(os.path.join(ROOT, "*.py")):
        if path.endswith(("i18n.py", "i18n_uk.py")):
            continue
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "T" and node.args:
                try:
                    text = ast.literal_eval(node.args[0])
                except Exception:
                    continue
                if isinstance(text, str) and CYRILLIC.search(text):
                    found[text] = os.path.basename(path)
    return found


class I18nTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("ru")
        os.environ.pop("HD2_RPC_LANG", None)

    def test_switch(self):
        i18n.set_language("en")
        self.assertEqual(i18n.T("Проверить обновления"), "Check for updates")
        i18n.set_language("uk")
        self.assertEqual(i18n.T("Проверить обновления"), "Перевірити оновлення")
        i18n.set_language("ru")
        self.assertEqual(i18n.T("Проверить обновления"), "Проверить обновления")

    def test_unknown_text_passes_through(self):
        for lang in ("en", "uk"):
            i18n.set_language(lang)
            self.assertEqual(i18n.T("нет такого текста"), "нет такого текста")

    def test_english_has_no_cyrillic(self):
        bad = [k for k, v in i18n.EN_TEXT.items() if CYRILLIC.search(v)]
        self.assertEqual(bad, [])

    def test_every_string_in_code_is_translated(self):
        missing_en = sorted(k for k in used_strings() if k not in i18n.EN_TEXT)
        missing_uk = sorted(k for k in used_strings() if k not in i18n.UK_TEXT)
        self.assertEqual(missing_en, [], "нет английского перевода")
        self.assertEqual(missing_uk, [], "нет украинского перевода")

    def test_uk_and_en_have_same_keys(self):
        self.assertEqual(set(i18n.EN_TEXT), set(i18n.UK_TEXT))

    def test_placeholders_survive_translation(self):
        for key in i18n.EN_TEXT:
            want = sorted(PLACEHOLDERS.findall(key))
            self.assertEqual(sorted(PLACEHOLDERS.findall(i18n.EN_TEXT[key])), want, key)
            self.assertEqual(sorted(PLACEHOLDERS.findall(i18n.UK_TEXT[key])), want, key)
            self.assertEqual(i18n.UK_TEXT[key].count("\n"), key.count("\n"), key)

    def test_ukrainian_has_no_russian_only_letters(self):
        bad = [v for v in i18n.UK_TEXT.values() if re.search("[ыэъёЫЭЪЁ]", v)]
        self.assertEqual(bad, [])

    def test_untranslated_ukrainian_is_not_identical_to_russian(self):
        same = [k for k, v in i18n.UK_TEXT.items() if k == v and len(k) > 30]    # короткие слова бывают одинаковыми
        self.assertEqual(same, [])

    def test_system_language_override_and_choice(self):
        os.environ["HD2_RPC_LANG"] = "uk"
        self.assertEqual(i18n.set_language("auto"), "uk")
        os.environ["HD2_RPC_LANG"] = "en"
        self.assertEqual(i18n.set_language("auto"), "en")
        self.assertEqual(i18n.set_language("uk"), "uk")
        self.assertEqual(i18n.set_language("klingon") in i18n.LANGUAGES, True)

    def test_system_language_from_windows_ui(self):
        import types
        fake = types.SimpleNamespace(kernel32=types.SimpleNamespace(GetUserDefaultUILanguage=lambda: 0x0422))
        old = getattr(i18n.ctypes, "windll", None)
        try:
            i18n.ctypes.windll = fake
            os.environ.pop("HD2_RPC_LANG", None)
            self.assertEqual(i18n.system_language(), "uk")
            fake.kernel32.GetUserDefaultUILanguage = lambda: 0x0419
            self.assertEqual(i18n.system_language(), "ru")
            fake.kernel32.GetUserDefaultUILanguage = lambda: 0x0409
            self.assertEqual(i18n.system_language(), "en")
        finally:
            if old is None:
                del i18n.ctypes.windll
            else:
                i18n.ctypes.windll = old


if __name__ == "__main__":
    unittest.main()
