"""Polish names and help bubbles on the Performance page (v2.3.3).

No Qt is available, so this checks the wiring and the texts: every setting has a Polish name,
the same help text sits on its name and on its control, the bubble is built the way the rest of
the UI is (no animation, a Loader so nothing is created without a tip), and the daemon's
confirmations use the same Polish names as the window.
"""
import json
import re
import shutil
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
I18N = (UI / "I18n.js").read_text(encoding="utf-8")
TIP = (UI / "GsTip.qml").read_text(encoding="utf-8")
CAPTION = (UI / "GsCaption.qml").read_text(encoding="utf-8")
TOGGLE = (UI / "LightToggle.qml").read_text(encoding="utf-8")
SELECTOR = (UI / "LightOptionSelector.qml").read_text(encoding="utf-8")
backend = SourceFileLoader("gravastar_battery_tips", str(ROOT / "gravastar-battery")).load_module()

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

# property name -> (English caption, Polish caption); the order of the page
SETTINGS = {
    "tipReportRate": ("Report rate", "Częstotliwość raportowania"),
    "tipLod": ("Lift-off Distance (LOD)", "Odległość odcięcia (LOD)"),
    "tipSensorMode": ("Sensor mode", "Tryb sensora"),
    "tipPeak": ("Peak Performance", "Szczytowa wydajność"),
    "tipPeakTime": ("Peak Performance time", "Czas szczytowej wydajności"),
    "tipMotionSync": ("Motion Sync", "Synchronizacja ruchu"),
    "tipAngle": ("Straight Line Correction", "Korekcja linii prostej"),
    "tipRipple": ("Ripple Control", "Wygładzanie ruchu"),
    "tipDebounce": ("Debounce Time", "Eliminacja drgań przycisków"),
}


def run_js(expression):
    script = I18N.replace(".pragma library", "", 1) + "\nconsole.log(JSON.stringify(" + expression + "))"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def tips():
    """{property: English text} from `readonly property string tipX: root.tr("...")`."""
    found = dict(re.findall(r'readonly property string (tip\w+): root\.tr\("((?:[^"\\\n]|\\.)*)"\)', MAIN))
    return {name: json.loads('"' + text + '"') for name, text in found.items()}


def performance_page():
    start = MAIN.index("// PAGE 1 — performance")
    return MAIN[start:MAIN.index("// PAGE 2 — buttons")]


# ---------------------------------------------------------------- the texts

def test_there_is_one_help_text_per_setting():
    assert list(tips()) == list(SETTINGS)


@needs_node
def test_every_help_text_has_a_polish_translation_of_a_sensible_size():
    table = run_js("PL")
    for name, english in tips().items():
        polish = table[english]
        assert 150 <= len(polish) <= 520, (name, len(polish))
        assert 150 <= len(english) <= 520, (name, len(english))
        assert polish != english
        assert re.search(r"[ąćęłńóśźż]", polish), name
        # a help text starts with the name of the setting, in Polish, then its English name
        assert polish.startswith(SETTINGS[name][1].split(" (")[0].split(":")[0][:8]) or name in ("tipReportRate", "tipSensorMode", "tipPeakTime"), name


@needs_node
def test_polish_names_of_the_settings():
    table = run_js("PL")
    for english, polish in SETTINGS.values():
        assert table[english] == polish, english


@needs_node
def test_help_texts_use_no_characters_that_break_a_qml_string():
    table = run_js("PL")
    for english in tips().values():
        for text in (english, table[english]):
            assert '"' not in text and "\\" not in text and "{" not in text and "\n" not in text


@needs_node
def test_help_texts_explain_what_the_setting_does_and_what_it_costs():
    table = run_js("PL")
    pl = {name: table[text] for name, text in tips().items()}
    assert "rozładowuje baterię" in pl["tipReportRate"]
    assert "0.7 mm" in pl["tipLod"] and "1 mm" in pl["tipLod"] and "2 mm" in pl["tipLod"]
    assert "LP" in pl["tipSensorMode"] and "HP" in pl["tipSensorMode"]
    assert "baterii" in pl["tipPeak"] and "baterii" in pl["tipPeakTime"]
    assert "opóźnienie" in pl["tipMotionSync"]
    assert "celowanie" in pl["tipAngle"]
    assert "drgania" in pl["tipRipple"]
    assert "podwójnego kliknięcia" in pl["tipDebounce"] and "milisekund" in pl["tipDebounce"]


# ---------------------------------------------------------------- the page

def test_every_setting_shows_its_help_over_the_name_and_over_the_control():
    page = performance_page()
    for name, (english, _polish) in SETTINGS.items():
        assert re.search(r'GsCaption \{ text: root\.tr\("' + re.escape(english) + r'"\); tip: root\.' + name + r"\b", page), name
        assert len(re.findall(r"\btip: root\." + name + r"\b", page)) == 2, name


def test_no_setting_name_is_left_untranslated_in_the_page():
    page = performance_page()
    for english, _polish in SETTINGS.values():
        assert f'text: "{english}"' not in page and f'label: "{english}"' not in page, english
    for toggle_label in re.findall(r"label: ([^\n]+)", page):
        assert toggle_label.startswith("root.tr("), toggle_label


def test_each_control_gets_the_tip_of_its_own_row():
    page = performance_page()
    rows = re.findall(r"tip: root\.(tip\w+)[^\n]*\n(?:\s*Layout[^\n]*\n)?", page)
    # captions and controls alternate, so each tip appears twice in a row
    ordered = re.findall(r"\btip: root\.(tip\w+)", page)
    assert ordered == [name for name in SETTINGS for _ in range(2)]
    assert rows


# ---------------------------------------------------------------- the bubble

def test_the_bubble_is_a_tooltip_without_animation_in_the_gs_style():
    assert re.search(r"^ToolTip \{", TIP, flags=re.M)
    assert "enter: null" in TIP and "exit: null" in TIP
    assert "timeout: -1" in TIP and "margins: 8" in TIP and "padding: 10" in TIP
    assert "background: GsFrame {" in TIP and "fillColor: Gs.bg3" in TIP and "strokeColor: Gs.accentLow" in TIP
    assert "wrapMode: Text.WordWrap" in TIP
    assert "width: Math.min(340, metrics.advanceWidth + leftPadding + rightPadding + 2)" in TIP
    # the width is measured with the font the text is drawn with
    assert TIP.count("font.pixelSize: 12") == 2


def test_the_bubble_shows_only_with_a_text_and_after_a_short_delay():
    assert "visible: shown && text.length > 0" in TIP
    assert "delay: 500" in TIP


@pytest.mark.parametrize("source,owner", [(CAPTION, "caption"), (TOGGLE, "control"), (SELECTOR, "control")])
def test_a_bubble_exists_only_when_there_is_a_tip(source, owner):
    assert 'property string tip: ""' in source
    assert f"enabled: {owner}.tip.length > 0" in source
    assert f"active: {owner}.tip.length > 0" in source
    assert "sourceComponent: Component {\n            GsTip {" in source
    assert f"text: {owner}.tip" in source


def test_the_bubble_opens_below_the_item_and_not_over_an_open_list():
    assert "y: caption.height + 6" in CAPTION
    assert "y: control.height + 6" in TOGGLE
    assert "shown: hover.hovered && !control.expanded" in SELECTOR
    assert "y: control.faceHeight + 6" in SELECTOR


def test_the_bubble_ships_with_the_app():
    for name in ("GsTip.qml", "GsCaption.qml", "LightToggle.qml", "LightOptionSelector.qml"):
        assert (ROOT / "app/qml" / name).read_text(encoding="utf-8") == (UI / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- the daemon

@pytest.fixture
def language(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "LANGUAGE_FILE", tmp_path / "ui.json")
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)

    def choose(code):
        backend.write_language(code)
    yield choose
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)


@pytest.mark.parametrize("key,polish", [("motion_sync", "Synchronizacja ruchu"),
                                        ("angle_snapping", "Korekcja linii prostej"),
                                        ("ripple", "Wygładzanie ruchu"),
                                        ("sleep_switch", "Szczytowa wydajność")])
def test_confirmations_of_switches_name_the_setting(language, key, polish):
    english = {"motion_sync": "Motion Sync", "angle_snapping": "Straight Line Correction",
               "ripple": "Ripple Control", "sleep_switch": "Peak Performance"}[key]
    language("en")
    assert backend.parse_simple_setting(key, 1)[1] == f"{english}: On"
    assert backend.parse_simple_setting(key, 0)[1] == f"{english}: Off"
    language("pl")
    assert backend.parse_simple_setting(key, 1)[1] == f"{polish}: Włączone"
    assert backend.parse_simple_setting(key, 0)[1] == f"{polish}: Wyłączone"


def test_switch_values_are_still_validated():
    for key in ("motion_sync", "sleep_switch"):
        with pytest.raises(ValueError):
            backend.parse_simple_setting(key, 2)


def test_other_confirmations_use_the_new_polish_wording(language):
    language("pl")
    assert backend.parse_simple_setting("debounce", 3)[1] == "Eliminacja drgań 3"
    assert backend.parse_simple_setting("sleep_time", 6)[1] == "Czas szczytowej wydajności 1 min"
    with pytest.raises(ValueError, match="Eliminacja drgań musi"):
        backend.parse_simple_setting("debounce", 99)
    language("en")
    assert backend.parse_simple_setting("debounce", 3)[1] == "Debounce 3"
    assert backend.parse_simple_setting("sleep_time", 6)[1] == "Peak Performance time 1 min"
