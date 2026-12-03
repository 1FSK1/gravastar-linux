"""Tests for Logic.js (run with node) and structural checks of the v1.12 QML."""
import json
import re
import shutil
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
LOGIC = (UI / "Logic.js").read_text(encoding="utf-8")
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
BUTTONS = (UI / "ButtonsPage.qml").read_text(encoding="utf-8")
MACROS = (UI / "MacrosPage.qml").read_text(encoding="utf-8")
backend = SourceFileLoader("gravastar_battery_qml", str(ROOT / "gravastar-battery")).load_module()

node = shutil.which("node")


def run_js(expression):
    """Evaluate an expression against Logic.js (`.pragma library` line removed)."""
    source = LOGIC.replace(".pragma library", "", 1)
    script = source + "\nconsole.log(JSON.stringify(" + expression + "))"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


needs_node = pytest.mark.skipif(node is None, reason="node is not installed")


@needs_node
def test_utf8_hex_matches_python():
    for text in ["", "abc", "key CTRL+C\n# komentarz", "zażółć gęślą jaźń", "a'b\"c;$(x)", "✓ emoji 😀"]:
        assert run_js(f"utf8Hex({json.dumps(text)})") == text.encode("utf-8").hex()


@needs_node
def test_macro_payload_decodes_in_daemon():
    hexed = run_js('macroPayloadHex("Zażółć", "key A\\ndelay 5", 3.0)')
    payload = json.loads(bytes.fromhex(hexed).decode("utf-8"))
    assert payload == {"name": "Zażółć", "script": "key A\ndelay 5", "repeat": 3}


@needs_node
def test_safe_argument_filter():
    assert run_js('isSafeArgument("key:CTRL+SHIFT+T")') is True
    assert run_js('isSafeArgument("media:play_pause")') is True
    for bad in ["a b", "a;b", "$(x)", "`x`", "a'b", 'a"b', "a|b", "a&b", "", "a>b"]:
        assert run_js(f"isSafeArgument({json.dumps(bad)})") is False


@needs_node
def test_every_ui_spec_is_accepted_by_the_daemon():
    """Each category/option the UI can build must parse in parse_button_spec."""
    categories = run_js("CATEGORIES")
    for index, category in enumerate(categories):
        if category["id"] == "macro":
            assert run_js(f"buildSpec({index}, 0, '', 1, 50)") == ""
            continue
        if category["options"]:
            options = range(len(category["options"]))
        else:
            options = [0]
        for option in options:
            spec = run_js(f"buildSpec({index}, {option}, 'ctrl+shift+t', 2, 40)")
            assert spec, (category["id"], option)
            assert re.fullmatch(r"[A-Za-z0-9_+:.\-]+", spec)
            parsed = backend.parse_button_spec(spec)
            assert parsed[0] in range(12)


@needs_node
def test_media_options_match_daemon_table():
    ui = {value for _label, value in run_js("MEDIA_OPTIONS")}
    assert ui == set(backend.CONSUMER_BY_ID)


@needs_node
def test_build_spec_normalises_combo_and_rejects_empty():
    key = run_js("categoryIndexById('key')")
    assert run_js(f"buildSpec({key}, 0, ' ctrl + shift+t ', 1, 50)") == "key:CTRL+SHIFT+T"
    assert run_js(f"buildSpec({key}, 0, '   ', 1, 50)") == ""
    assert run_js(f"buildSpec({key}, 0, 'a;rm', 1, 50)") == "key:A;RM"     # rejected later by isSafeArgument
    assert run_js("isSafeArgument(buildSpec(%d, 0, 'a;rm', 1, 50))" % key) is False


@needs_node
def test_editor_roundtrips_with_daemon_decoding():
    """Specs the daemon produces for existing buttons re-open correctly in the editor."""
    for spec in ["mouse:forward", "dpi:down", "scroll:left", "light:strip", "media:mute",
                 "key:CTRL+ALT+DELETE", "fire:2:40", "rate", "profile", "off"]:
        state = run_js("editorFromButton(%s)" % json.dumps({"type": 1, "spec": spec}))
        category = run_js("CATEGORIES")[state["category"]]
        rebuilt = run_js("buildSpec(%d, %d, %s, %d, %d)" % (
            state["category"], state["option"], json.dumps(state["combo"]),
            state["fireTimes"], state["fireInterval"]))
        assert rebuilt == spec, (spec, category["id"], rebuilt)
    assert run_js("editorFromButton({type: 6, spec: null})")["category"] == \
        run_js("categoryIndexById('macro')")
    assert run_js("editorFromButton(null)")["category"] == 0


@needs_node
def test_parse_reply():
    ok = run_js('parseReply("OK {\\"buttons\\":[1,2]}", "")')
    assert ok["ok"] and ok["data"] == {"buttons": [1, 2]}
    assert run_js('parseReply("ERR zle", "")')["ok"] is False
    assert run_js('parseReply("", "boom")')["text"] == "ERR boom"
    assert run_js('parseReply("HID Feature TX [x]: 08\\nOK Zapisano", "")')["text"] == "OK Zapisano"
    assert run_js('parseReply("OK {broken", "")')["ok"] is False
    assert run_js('parseReply("", "")')["ok"] is False


# ---------------------------------------------------------- QML structure

def test_new_pages_are_wired_into_the_settings_window():
    assert "ButtonsPage {" in MAIN and "MacrosPage {" in MAIN
    assert MAIN.count("host: root") == 2
    assert 'import "Logic.js" as Logic' in MAIN
    assert 'root.tr("Version") + " 2.7.1"' in MAIN
    for forbidden in ("Przypisywanie funkcji wymaga rozpoznania komend zapisu",
                      "Obsługa protokołu makr w wersji linuksowej nie została jeszcze rozpracowana",
                      "enabled: false; Layout.fillWidth: true"):
        assert forbidden not in MAIN


def test_performance_controls_use_optimistic_queue():
    for key in ("report_rate", "motion_sync", "angle_snapping", "ripple", "lod",
                "debounce", "sensor_mode", "sleep_switch", "sleep_time"):
        # one `case` in lightValueString and one in setLightValue
        assert MAIN.count(f'case "{key}":') == 2, key
        assert f'"{key}"' in MAIN.split("readonly property var performanceKeys")[1].split("]")[0]
        assert f'"{key}"' in MAIN.split("readonly property var lightKeys")[1].split("]")[0]
    assert "root.performanceKeys.indexOf(key) >= 0" in MAIN
    assert "fields.length >= 25 && root.lightCacheAcceptable()" in MAIN
    assert "fields.length >= 11 && root.lightCacheAcceptable()" in MAIN
    assert "ComboBox" not in MAIN.split("// PAGE 1")[1].split("// PAGE 3")[0]
    assert "Switch {" not in MAIN.split("// PAGE 1")[1].split("// PAGE 3")[0]


def test_cache_field_positions_match_daemon_state_line():
    keys = backend.state_line(backend.initial_state()).split()
    assert len(keys) == 25
    # QML slices: sensor 7..10, light 11..19, performance 20..24
    state = {k: str(i) for i, k in enumerate(
        ["pct", "charging", "voltage", "mid", "pid", "dpi", "dpi_index", "report_rate",
         "motion_sync", "angle_snapping", "ripple", "light_mode", "light_red", "light_green",
         "light_blue", "light_speed", "light_brightness", "light_enabled",
         "light_move_off_led", "light_off_time", "lod", "debounce", "sensor_mode",
         "sleep_switch", "sleep_time"])}
    assert backend.state_line(state).split() == [str(i) for i in range(25)]


def test_command_source_disconnects_before_next_command():
    handler = MAIN.split("id: commandSource")[1].split("id: deviceSource")[0]
    assert handler.index("commandSource.disconnectSource(sourceName)") < handler.index(
        "root.finishLightCommandWithSuccess()")
    device = MAIN.split("id: deviceSource")[1]
    assert device.index("deviceSource.disconnectSource(sourceName)") < device.index(
        "root.finishDeviceCommand")


def test_device_commands_are_shell_safe():
    assert "Logic.isSafeArgument(spec)" in MAIN
    # free text only travels as hex
    assert "Logic.utf8Hex" in MACROS and "Logic.macroPayloadHex" in MACROS
    assert re.search(r'runDeviceCommand\("--set macro_" \+ page\.slot \+ " " \+ argument', MACROS)


def test_new_qml_files_have_balanced_brackets():
    for name in ("ButtonsPage.qml", "MacrosPage.qml", "main.qml", "LightToggle.qml"):
        text = (UI / name).read_text(encoding="utf-8")
        text = re.sub(r'"(\\.|[^"\\])*"', '""', text)
        text = re.sub(r"//[^\n]*", "", text)
        for open_char, close_char in ("{}", "()", "[]"):
            assert text.count(open_char) == text.count(close_char), (name, open_char)


def test_qml_property_references_exist_on_host():
    """Every host.* member used by the pages is defined in main.qml."""
    names = set(re.findall(r"\bhost\.(\w+)", BUTTONS + MACROS)) | set(
        re.findall(r"\bpage\.host\.(\w+)", BUTTONS + MACROS))
    for name in names:
        assert re.search(rf"(property \w+ {name}\b|function {name}\()", MAIN), name
