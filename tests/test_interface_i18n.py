"""Every Russian text of the interface must have its English translation."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest

UI = Path(__file__).resolve().parents[1] / "ui"
CYRILLIC = re.compile("[А-Яа-яЁё]")
STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
PLACEHOLDER = re.compile(r"\{(\w+)\}")
ATTRIBUTES = {"title", "aria-label", "placeholder", "alt"}


def dictionary():
    source = (UI / "i18n.js").read_text(encoding="utf-8")
    start = source.index("const EN = /* dictionary */ {") + len("const EN = /* dictionary */ ")
    end = source.index("} /* end */;") + 1
    return json.loads(source[start:end])


def script_code(path):
    """The script without its comments: Russian comments need no translation."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith(("//", "/*", "*")))


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        self.found += [value.strip() for name, value in attrs if name in ATTRIBUTES and value and CYRILLIC.search(value)]

    def handle_data(self, data):
        if CYRILLIC.search(data):
            self.found.append(data.strip())


def interface_texts():
    texts = {}
    for path in sorted(UI.glob("*.js")):
        if path.name == "i18n.js":
            continue
        code = script_code(path)
        for match in STRING.finditer(code):
            value = json.loads(f'"{match.group(1)}"')
            if CYRILLIC.search(value):
                texts.setdefault(value, path.name)
        rest = STRING.sub('""', code)
        for line in rest.splitlines():
            if CYRILLIC.search(line):
                texts.setdefault(f"<raw Russian outside a string literal: {line.strip()}>", path.name)
    page = PageText()
    page.feed((UI / "index.html").read_text(encoding="utf-8"))
    for value in page.found:
        texts.setdefault(value, "index.html")
    return texts


class InterfaceTranslationTest(unittest.TestCase):
    def test_every_russian_text_has_an_english_translation(self):
        english = dictionary()
        missing = sorted(f"{source}: {text}" for text, source in interface_texts().items() if text not in english)
        self.assertEqual(missing, [], "Add these to EN in ui/i18n.js, or wrap them in t() with {placeholders}.")

    def test_translations_keep_their_placeholders(self):
        for russian, english in dictionary().items():
            self.assertEqual(set(PLACEHOLDER.findall(russian)), set(PLACEHOLDER.findall(english)), russian)
            self.assertNotRegex(english, CYRILLIC if russian != "Русский" else "^$", russian)

    def test_no_translation_is_left_unused(self):
        used = set(interface_texts())
        unused = sorted(set(dictionary()) - used)
        self.assertEqual(unused, [], "Remove translations that the interface no longer uses.")


if __name__ == "__main__":
    unittest.main()
