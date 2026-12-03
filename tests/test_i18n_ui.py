"""Interface language of the QML UI (v2.1): I18n.js tables, completeness, switching."""
import ast
import json
import re
import shutil
import string
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
I18N = (UI / "I18n.js").read_text(encoding="utf-8")
LOGIC = (UI / "Logic.js").read_text(encoding="utf-8")
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
PAGES = {name: (UI / name).read_text(encoding="utf-8")
         for name in ("main.qml", "ButtonsPage.qml", "MacrosPage.qml")}
CORE = (ROOT / "app/settings_core.py").read_text(encoding="utf-8")
backend = SourceFileLoader("gravastar_battery_i18n_ui", str(ROOT / "gravastar-battery")).load_module()

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")


def run_js(expression, extra=""):
    """Evaluate an expression with I18n.js and Logic.js loaded (pragma lines removed)."""
    prelude = I18N.replace(".pragma library", "", 1)
    logic = LOGIC.replace(".pragma library", "", 1)
    script = ("var I18n = (function () {\n" + prelude + "\nreturn {LANGUAGES: LANGUAGES, PL: PL, TABLES: TABLES,"
              " isLanguage: isLanguage, translate: translate}\n})()\n"
              "var Logic = (function () {\n" + logic + "\nreturn {CATEGORIES: CATEGORIES, MEDIA_OPTIONS: MEDIA_OPTIONS,"
              " categoryNames: categoryNames, optionNames: optionNames, parseReply: parseReply}\n})()\n"
              + extra + "\nconsole.log(JSON.stringify(" + expression + "))")
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def js_string(literal):
    return json.loads('"' + literal + '"')


def tr_literals():
    found = {}
    for name, text in PAGES.items():
        for match in re.finditer(r'\btr\("((?:[^"\\\n]|\\.)*)"', text):
            found.setdefault(js_string(match.group(1)), []).append(name)
    return found


def placeholders(template):
    return {field for _lit, field, _spec, _conv in string.Formatter().parse(template) if field}


@needs_node
def test_translate_falls_back_to_english_and_fills_fields():
    assert run_js('I18n.translate("en", "Mouse settings")') == "Mouse settings"
    assert run_js('I18n.translate("pl", "Mouse settings")') == "Ustawienia myszy"
    assert run_js('I18n.translate("de", "Mouse settings")') == "Mouse settings"       # unknown language
    assert run_js('I18n.translate("pl", "Never translated")') == "Never translated"   # unknown text
    assert run_js('I18n.translate("pl", "Macro “{name}” ({events} events)", {name: "A", events: 3})') \
        == "Makro „A” (3 zdarzeń)"
    assert run_js('I18n.translate("en", "Colour {letter} • {hex}", {letter: "A", hex: "#fff"})') == "Colour A • #fff"
    assert run_js('I18n.translate("pl", "toString")') == "toString"                   # no prototype leaks
    assert run_js('I18n.translate("pl", "constructor")') == "constructor"


@needs_node
def test_languages_list_matches_the_daemon():
    languages = run_js("I18n.LANGUAGES")
    assert [(item["code"], item["name"]) for item in languages] == list(backend.LANGUAGES)
    assert run_js('[I18n.isLanguage("en"), I18n.isLanguage("pl"), I18n.isLanguage("xx"), I18n.isLanguage("")]') \
        == [True, True, False, False]
    assert set(run_js("Object.keys(I18n.TABLES)")) == {code for code, _ in backend.LANGUAGES} - {"en"}


@needs_node
def test_every_displayed_text_has_a_polish_entry():
    table = run_js("I18n.PL")
    missing = sorted(text for text in tr_literals() if text not in table)
    assert not missing, missing
    names = run_js("""Logic.categoryNames().concat(
        Logic.CATEGORIES.reduce(function (all, c, i) { return all.concat(Logic.optionNames(i)) }, []))""")
    macros_labels = re.search(r"plainLabels: (\[[^\]]*\])", PAGES["MacrosPage.qml"]).group(1)
    names += json.loads(macros_labels)
    assert not [n for n in names if n not in table], [n for n in names if n not in table]


@needs_node
def test_polish_table_has_no_stale_entries():
    table = run_js("I18n.PL")
    used = set(tr_literals())
    names = run_js("""Logic.categoryNames().concat(
        Logic.CATEGORIES.reduce(function (all, c, i) { return all.concat(Logic.optionNames(i)) }, []))""")
    used |= set(names) | set(json.loads(re.search(r"plainLabels: (\[[^\]]*\])", PAGES["MacrosPage.qml"]).group(1)))
    core_strings = {node_.value for node_ in ast.walk(ast.parse(CORE))
                    if isinstance(node_, ast.Constant) and isinstance(node_.value, str)}
    logic_literals = {js_string(m.group(1)) for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"', LOGIC)}
    for key in table:
        if key in used or key in core_strings or key in logic_literals:
            continue
        # "ERR " + a fallback text built in Logic.parseReply / settings_core.run_daemon
        if key.startswith("ERR ") and (key[4:] in logic_literals or key in core_strings
                                       or key[4:].rstrip(".") in "".join(core_strings)):
            continue
        # texts that settings_core.py glues together (two-part literals)
        if any(key == text.replace("\n", " ") for text in core_strings):
            continue
        pytest.fail(f"unused entry in the Polish table: {key!r}")


@needs_node
def test_placeholders_survive_translation():
    table = run_js("I18n.PL")
    for text in tr_literals():
        assert placeholders(text) == placeholders(table[text]), text
    for text in (t for t in table if "{" in t):
        assert placeholders(text) == placeholders(table[text]), text


def test_no_polish_text_is_left_in_the_ui_sources():
    for name in ("main.qml", "ButtonsPage.qml", "MacrosPage.qml", "LightToggle.qml",
                 "LightOptionSelector.qml", "Logic.js"):
        text = (UI / name).read_text(encoding="utf-8")
        literals = re.findall(r'"((?:[^"\\\n]|\\.)*)"', re.sub(r"//[^\n]*", "", text))
        bad = [lit for lit in literals if re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", lit)]
        assert not bad, (name, bad[:3])
    assert not re.search(r'"\d+ (sekund|minuta|minut)"', MAIN)


@needs_node
def test_daemon_and_ui_agree_on_shared_wording():
    ui = run_js("I18n.PL")
    daemon = backend.TRANSLATIONS["pl"]
    for key in set(ui) & set(daemon):
        assert ui[key] == daemon[key], (key, ui[key], daemon[key])
    # the lighting effect names are shown by the UI and used in the daemon's confirmations
    for name in ("Rainbow Moving", "Single Color Breathing", "Rainbow Fixed", "Neon",
                 "Rainbow Flicker", "Colorful Fixed", "Lights off when moving"):
        assert name in ui and name in daemon, name


@needs_node
def test_every_english_word_of_logic_is_a_daemon_label_too():
    """The category/option names the user picks match what the daemon later reports."""
    names = run_js("""Logic.CATEGORIES.reduce(function (all, c, i) { return all.concat(Logic.optionNames(i)) }, [])""")
    daemon = set(backend.TRANSLATIONS["pl"])
    for name in ("Play/Pause", "Next track", "Mute", "Volume +", "Browser: back", "Email", "File explorer"):
        assert name in names and name in daemon, name


# ---------------------------------------------------------------- window and popup

def test_settings_window_has_no_close_controls():
    assert "✕" not in MAIN and "Zamknij" not in MAIN
    assert "settingsWindow.hide()" not in MAIN
    assert not re.search(r'text:\s*(root\.tr\()?"(Close|Zamknij)"', MAIN)


def test_popup_shows_no_connected_battery_caption():
    assert "Połączono" not in MAIN and "praca na baterii" not in MAIN
    assert "Connected •" not in MAIN.replace('"Connected • updating DPI"', "")
    # the only caption left is a hint while no receiver is there
    assert re.search(r'visible: !root\.connected\n\s+text: root\.tr\("Waiting for the receiver"\)', MAIN)
    popup = MAIN[MAIN.index("// The two readings: battery and DPI."):MAIN.index("Zębatka: uruchamia")]
    assert "root.charging ?" not in popup.split("Item { Layout.fillHeight: true }")[1]


def test_language_selector_is_in_the_window_header():
    header = MAIN[MAIN.index("// Interface language."):MAIN.index("// Hairline with a short yellow section")]
    assert "model: I18n.LANGUAGES" in header and "root.setLanguage(modelData.code)" in header
    assert "highlighted: root.language === modelData.code" in header


def test_widget_follows_the_language_file_through_the_daemon():
    block = MAIN[MAIN.index("id: languageSource"):]
    # v2.7.1: asked on demand (start, popup opening, a slow timer), never by an interval of its own
    assert '"/usr/local/bin/gravastar-battery --language # "' in block
    assert "connectedSources" not in block and "interval: 0" in block
    assert "root.applyLanguage(" in block
    assert '"--set-language "' in MAIN


def test_app_may_run_the_language_commands():
    core = SourceFileLoader("settings_core_i18n", str(ROOT / "app/settings_core.py")).load_module()
    assert {"--language", "--set-language"} <= core.ALLOWED_COMMANDS


def test_dpi_sentinel_no_longer_depends_on_a_translated_text():
    assert 'dpiText: ""' in MAIN and "Nieodczytane" not in MAIN
    assert 'root.tr("Not read")' in MAIN


# ---------------------------------------------------------------- model behaviour (node)

def extract_function(text, name):
    start = text.index(f"function {name}(")
    brace = text.index("{", start)
    depth = 0
    for index in range(brace, len(text)):
        depth += text[index] == "{"
        depth -= text[index] == "}"
        if depth == 0:
            return text[start:index + 1]
    raise AssertionError(name)


MODEL_FUNCTIONS = ("tr", "parseReply", "applyLanguage", "setLanguage")


def model_script(scenario):
    functions = "\n".join(extract_function(MAIN, name) for name in MODEL_FUNCTIONS)
    return f"""
var log = []
var root = {{
  language: "en", languageBusy: false, buttonsLoaded: false,
  refreshButtons: function (force) {{ log.push("refresh:" + force) }},
  runDeviceCommand: function (args, callback) {{ log.push("cmd:" + args); root.pending = callback }},
  pending: null
}}
{functions.replace("function ", "root.", 1) if False else ""}
"""


@needs_node
def test_model_language_functions_behave():
    functions = "\n".join(
        "root." + name + " = " + extract_function(MAIN, name).replace(f"function {name}(", "function (", 1)
        for name in MODEL_FUNCTIONS)
    scenario = """
var log = []
var root = {
  language: "en", languageBusy: false, buttonsLoaded: false, pending: null,
  refreshButtons: function (force) { log.push("refresh:" + force) },
  runDeviceCommand: function (args, callback) { log.push("cmd:" + args); root.pending = callback }
}
""" + functions + """
var out = {}
out.en = root.tr("Mouse settings")
root.applyLanguage("pl")
out.pl = root.tr("Mouse settings")
out.plFields = root.tr("Macro “{name}” ({events} events)", { name: "X", events: 2 })
root.applyLanguage("xx"); out.afterInvalid = root.language
root.applyLanguage("")
out.parsed = root.parseReply("", "").text
root.applyLanguage("en"); out.parsedEn = root.parseReply("", "").text
out.daemonText = root.parseReply("ERR Zapis nie powiódł się.", "").text
root.buttonsLoaded = true
log = []
root.setLanguage("pl")
out.afterSet = { language: root.language, busy: root.languageBusy, log: log.slice() }
root.applyLanguage("en")                       // a poll arriving before the daemon stored it
out.ignoredWhileBusy = root.language
root.pending("OK pl", "")
out.afterDone = { busy: root.languageBusy, log: log.slice() }
root.setLanguage("pl"); out.sameLanguageNoop = log.length
"""
    result = run_js("out", scenario)
    assert result["en"] == "Mouse settings" and result["pl"] == "Ustawienia myszy"
    assert result["plFields"] == "Makro „X” (2 zdarzeń)"
    assert result["afterInvalid"] == "pl"
    assert result["parsed"] == "ERR Brak odpowiedzi procesu." and result["parsedEn"] == "ERR No response from the process."
    assert result["daemonText"] == "ERR Zapis nie powiódł się."          # daemon text passes through untouched
    assert result["afterSet"] == {"language": "pl", "busy": True, "log": ["cmd:--set-language pl"]}
    assert result["ignoredWhileBusy"] == "pl"
    assert result["afterDone"] == {"busy": False, "log": ["cmd:--set-language pl", "refresh:true"]}
    assert result["sameLanguageNoop"] == 2
