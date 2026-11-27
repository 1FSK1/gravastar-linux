"""Interface language of the daemon (v2.1): catalog completeness, switching, CLI."""
import ast
import json
import re
import string
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery_i18n", str(BACKEND)).load_module()
TREE = ast.parse(BACKEND.read_text(encoding="utf-8"))
PL = backend.TRANSLATIONS["pl"]


def placeholders(template):
    return {field for _lit, field, _spec, _conv in string.Formatter().parse(template) if field}


def marked_strings():
    """Every literal passed as the first argument of tr() or N_(), with the call node."""
    found = []
    for node in ast.walk(TREE):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in ("tr", "N_") and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            found.append((node.args[0].value, node))
    return found


@pytest.fixture
def language(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "LANGUAGE_FILE", tmp_path / "ui.json")
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)

    def choose(code):
        backend.write_language(code)
    yield choose
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)


def test_every_marked_string_has_a_polish_entry():
    missing = sorted({text for text, _node in marked_strings() if text not in PL})
    assert not missing, missing


def test_catalog_has_no_stale_entries():
    used = {text for text, _node in marked_strings()}
    stale = sorted(set(PL) - used)
    assert not stale, stale


def test_placeholders_match_between_languages_and_calls():
    for text, node in marked_strings():
        assert placeholders(text) == placeholders(PL[text]), text
        if node.func.id == "tr":
            passed = {kw.arg for kw in node.keywords}
            assert placeholders(text) == passed, (text, passed)


def test_translations_are_not_empty_and_use_polish_text_only_in_the_catalog():
    assert all(value.strip() for value in PL.values())
    start = next(n for n in TREE.body if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", "") == "TRANSLATIONS" for t in n.targets))
    inside = {id(n) for n in ast.walk(start)}
    leftovers = []
    for node in ast.walk(TREE):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inside:
            if re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", node.value) and "zażółć" not in node.value.lower() \
                    and "Zażółć" not in node.value:
                leftovers.append((node.lineno, node.value[:60]))
    assert not leftovers, leftovers


def test_default_language_is_english(language):
    assert backend.read_language() == "en"
    assert backend.tr("ERR Invalid request.") == "ERR Invalid request."
    assert backend.tr("OK {len} events", len=3) == "OK 3 events"   # unknown text: falls back


def test_switching_language_takes_effect_without_restart(language):
    assert backend.handle_control_request(3, {}, 0x01, "bogus") == "ERR Invalid request."
    language("pl")
    assert backend.read_language() == "pl"
    assert backend.handle_control_request(3, {}, 0x01, "bogus") == "ERR Nieprawidłowe żądanie."
    language("en")
    assert backend.handle_control_request(3, {}, 0x01, "bogus") == "ERR Invalid request."


def test_unknown_or_broken_language_falls_back_to_english(language, tmp_path):
    with pytest.raises(ValueError):
        backend.write_language("de")
    (tmp_path / "ui.json").write_text("{not json", encoding="utf-8")
    assert backend.read_language() == "en"
    (tmp_path / "ui.json").write_text(json.dumps({"language": "xx"}), encoding="utf-8")
    assert backend.read_language() == "en"
    (tmp_path / "ui.json").write_text("[1, 2]", encoding="utf-8")
    assert backend.read_language() == "en"


def test_a_bad_translation_never_breaks_a_message(language, monkeypatch):
    language("pl")
    monkeypatch.setitem(PL, "ERR Invalid use of {x}.", "ERR Zle uzycie {y}.")
    assert backend.tr("ERR Invalid use of {x}.", x="q") == "ERR Invalid use of q."


def test_labels_and_descriptions_follow_the_language(language):
    assert backend.describe_key_function(backend.KT_DPI, 1, 0) == "DPI: next level (loop)"
    assert backend.describe_key_function(backend.KT_DISABLED, 0, 0) == "Disabled"
    language("pl")
    assert backend.describe_key_function(backend.KT_DPI, 1, 0) == "DPI: kolejny poziom (pętla)"
    assert backend.describe_key_function(backend.KT_DISABLED, 0, 0) == "Wyłączony"
    assert backend.describe_key_function(backend.KT_MOUSE, 1, 0) == "Lewy przycisk"
    assert backend.describe_key_function(backend.KT_SHORTCUT, 0, 0, "media:mute") == "Wycisz"
    assert backend.describe_key_function(backend.KT_SHORTCUT, 0, 0, "key:CTRL+C") == "Skrót: CTRL+C"
    assert backend.describe_key_function(backend.KT_SCROLL_V, 1, 0) == "Przewijanie w górę"


def test_cli_language_commands(language, capsys):
    old = sys.argv
    try:
        sys.argv = ["gravastar-battery", "--language"]
        assert backend.main() == 0
        assert capsys.readouterr().out.strip() == "en"
        sys.argv = ["gravastar-battery", "--set-language", "pl"]
        assert backend.main() == 0
        assert capsys.readouterr().out.strip() == "OK pl"
        sys.argv = ["gravastar-battery", "--language"]
        assert backend.main() == 0
        assert capsys.readouterr().out.strip() == "pl"
        sys.argv = ["gravastar-battery", "--set-language", "de"]
        assert backend.main() == 2
        assert capsys.readouterr().out.startswith("ERR ")
        sys.argv = ["gravastar-battery", "--set-language"]
        assert backend.main() == 2
        assert "ERR Użycie" in capsys.readouterr().out      # current language is Polish
        sys.argv = ["gravastar-battery", "--api"]
        assert backend.main() == 0
        info = json.loads(capsys.readouterr().out)
        assert info["language"] == "pl"
        assert info["languages"] == [{"code": "en", "name": "English"}, {"code": "pl", "name": "Polski"}]
    finally:
        sys.argv = old


def test_language_file_is_replaced_atomically_and_reads_back(language):
    language("pl")
    assert json.loads(backend.LANGUAGE_FILE.read_text(encoding="utf-8")) == {"language": "pl"}
    assert not [p for p in backend.LANGUAGE_FILE.parent.iterdir() if p.name.startswith("ui.") and p.name != "ui.json"]


def test_macro_default_name_stays_ascii_english(language):
    language("pl")
    assert backend.ascii_name("") == "Macro"          # stored in the mouse: never translated
