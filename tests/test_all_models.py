"""v2.5.0: reads and writes are unlocked for all five profiles (MID 01-05) and the LOD scale follows the sensor.

Evidence from the vendor program (see PROTOCOL_NOTES.md): the read/write layer has no model branches;
Config.ini names sensor 3395 for MID 01/02 and 3950 for MID 03/04/05; only the 3950 models get the
"0.7mm" LOD entry (raw value 3).
"""
import json
import re
import shutil
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery_models", str(BACKEND)).load_module()
SOURCE = BACKEND.read_text(encoding="utf-8")
UI = ROOT / "package/contents/ui"
PACKAGE_MAIN = (UI / "main.qml").read_text(encoding="utf-8")
APP_MAIN = (ROOT / "app/qml/Main.qml").read_text(encoding="utf-8")

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

ALL_MIDS = (0x01, 0x02, 0x03, 0x04, 0x05)
SENSOR_3395 = (0x01, 0x02)
SENSOR_3950 = (0x03, 0x04, 0x05)


class PerfMouse:
    def __init__(self):
        self.mem = {}
        self.sent = 0

    def send(self, fd, report):
        self.sent += 1
        self.mem[(report[3] << 8) | report[4]] = report[6]

    def read(self, fd, address, length=1, fast=False, flush=True):
        return bytes([self.mem.get(address, 0)])


@pytest.fixture
def perf(monkeypatch):
    fake = PerfMouse()
    monkeypatch.setattr(backend, "send_feature_report", fake.send)
    monkeypatch.setattr(backend, "read_flash_data", fake.read)
    monkeypatch.setattr(backend.time, "sleep", lambda s: None)
    monkeypatch.setattr(backend, "write_state", lambda state: None)
    return fake


@pytest.fixture
def language(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "LANGUAGE_FILE", tmp_path / "ui.json")
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)

    def choose(code):
        backend.write_language(code)
    yield choose
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)


# ------------------------------------------------------------------ the model table

def test_every_supported_profile_has_a_sensor_and_the_documented_one():
    assert set(backend.MOUSE_SENSORS) == set(backend.SUPPORTED_MIDS) == set(ALL_MIDS)
    assert {mid: backend.MOUSE_SENSORS[mid] for mid in SENSOR_3395} == {0x01: "3395", 0x02: "3395"}
    assert {mid: backend.MOUSE_SENSORS[mid] for mid in SENSOR_3950} == {0x03: "3950", 0x04: "3950", 0x05: "3950"}


def test_lod_scale_follows_the_sensor():
    for mid in SENSOR_3395:
        assert backend.lod_values_for(mid) == (1, 2)
    for mid in SENSOR_3950:
        assert backend.lod_values_for(mid) == (1, 2, 3)
    assert backend.lod_values_for(0x7F) == (1, 2)          # an unknown profile gets the narrow list


def test_api_describes_the_models():
    models = backend.api_info()["models"]
    assert sorted(models) == ["01", "02", "03", "04", "05"]
    assert models["01"] == {"sensor": "3395", "lod": [1, 2]}
    assert models["05"] == {"sensor": "3950", "lod": [1, 2, 3]}
    json.dumps(models)


def test_no_remaining_mid_01_gates_in_the_daemon():
    assert "mid != 0x01" not in SOURCE
    assert "mid == 0x01" not in SOURCE
    assert "only for the M1" not in SOURCE


# ------------------------------------------------------------------ validation

@pytest.mark.parametrize("mid", SENSOR_3395)
def test_3395_models_accept_only_1_and_2(mid):
    for value in (1, 2):
        assert backend.parse_simple_setting("lod", value, mid)[0] == value
    for value in (0, 3, 4):
        with pytest.raises(ValueError, match="LOD must be one of: 1, 2"):
            backend.parse_simple_setting("lod", value, mid)


@pytest.mark.parametrize("mid", SENSOR_3950)
def test_3950_models_also_accept_the_07_mm_value(mid):
    for value in (1, 2, 3):
        assert backend.parse_simple_setting("lod", value, mid)[0] == value
    for value in (0, 4):
        with pytest.raises(ValueError, match="LOD must be one of: 1, 2, 3"):
            backend.parse_simple_setting("lod", value, mid)


def test_parse_simple_setting_still_defaults_to_the_first_model():
    assert backend.parse_simple_setting("lod", 1)[0] == 1
    with pytest.raises(ValueError):
        backend.parse_simple_setting("lod", 3)


# ------------------------------------------------------------------ writes

@pytest.mark.parametrize("mid", ALL_MIDS)
@pytest.mark.parametrize("key,value,selector,raw", [
    ("report_rate", "1000", 0x00, 1), ("lod", "2", 0x0A, 2), ("debounce", "4", 0xA9, 4),
    ("sensor_mode", "1", 0xB9, 1), ("sleep_switch", "1", 0xB5, 1), ("sleep_time", "60", 0xB7, 60),
    ("motion_sync", "1", 0xAB, 1),
])
def test_performance_settings_are_written_and_confirmed_on_every_model(perf, mid, key, value, selector, raw):
    state = {}
    result = backend.set_mouse_setting(3, state, mid, key, value)
    assert result.startswith("OK"), result
    assert perf.mem[selector] == raw and state[key] == str(raw)


@pytest.mark.parametrize("mid", SENSOR_3950)
def test_07_mm_is_written_on_a_3950_model(perf, mid):
    state = {}
    assert backend.set_mouse_setting(3, state, mid, "lod", "3").startswith("OK")
    assert perf.mem[0x0A] == 3 and state["lod"] == "3"


@pytest.mark.parametrize("mid", SENSOR_3395)
def test_07_mm_is_refused_on_a_3395_model_and_nothing_is_sent(perf, mid):
    result = backend.set_mouse_setting(3, {}, mid, "lod", "3")
    assert result == "ERR LOD must be one of: 1, 2."
    assert perf.sent == 0


@pytest.mark.parametrize("mid", ALL_MIDS)
def test_dpi_slot_is_written_and_the_cache_gets_the_dpi_value(perf, mid):
    state = {}
    assert backend.set_mouse_setting(3, state, mid, "dpi", "2").startswith("OK")
    assert state["dpi_index"] == "02" and state["dpi"] == "1600"


@pytest.mark.parametrize("mid", [0x00, 0x06, 0x7F])
def test_unknown_profiles_are_still_refused(perf, mid):
    result = backend.set_mouse_setting(3, {}, mid, "debounce", "3")
    assert result.startswith("ERR Saving is not available for this mouse profile (MID ")
    assert f"{mid:02X}" in result
    assert perf.sent == 0


# ------------------------------------------------------------------ buttons, lighting, reads

@pytest.mark.parametrize("mid", ALL_MIDS)
def test_buttons_are_readable_on_every_model(mid, monkeypatch):
    monkeypatch.setattr(backend, "read_buttons_info", lambda fd: {"buttons": []})
    assert backend.handle_control_request(3, {}, mid, "get buttons") == 'OK {"buttons":[]}'


def test_buttons_are_refused_for_an_unknown_profile(monkeypatch):
    monkeypatch.setattr(backend, "read_buttons_info", lambda fd: {"buttons": []})
    reply = backend.handle_control_request(3, {}, 0x09, "get buttons")
    assert reply.startswith("ERR Buttons are not available for this mouse profile (MID 09)")


@pytest.mark.parametrize("mid", ALL_MIDS)
def test_lighting_and_button_writes_are_dispatched_for_every_model(mid, monkeypatch):
    calls = []
    monkeypatch.setattr(backend, "set_light_setting", lambda fd, state, key, value: calls.append(("light", key)) or "OK")
    monkeypatch.setattr(backend, "set_button_function", lambda fd, state, key, value: calls.append(("button", key)) or "OK")
    monkeypatch.setattr(backend, "set_macro_for_button", lambda fd, state, key, value: calls.append(("macro", key)) or "OK")
    assert backend.set_mouse_setting(3, {}, mid, "light_mode", "1") == "OK"
    assert backend.set_mouse_setting(3, {}, mid, "button_2", "mouse:left") == "OK"
    assert backend.set_mouse_setting(3, {}, mid, "macro_2", "00") == "OK"
    assert [kind for kind, _ in calls] == ["light", "button", "macro"]


def test_the_watch_loop_reads_settings_and_retries_for_every_supported_mid():
    # initial read and the periodic retry both use the supported-profile test, not MID 01
    assert "if mid in SUPPORTED_MIDS:\n            get_setting_values(fd, state, fast=True)" in SOURCE
    assert "if (mid in SUPPORTED_MIDS and time.monotonic() >= next_settings_retry" in SOURCE


# ------------------------------------------------------------------ Polish texts

def test_new_messages_are_translated(language):
    language("pl")
    assert backend.set_mouse_setting(3, {}, 0x06, "dpi", "1") == \
        "ERR Zapisywanie nie jest dostępne dla tego profilu myszy (MID 06)."
    with pytest.raises(ValueError) as caught:
        backend.parse_simple_setting("lod", 3, 0x01)
    assert str(caught.value) == "LOD musi mieć jedną z wartości: 1, 2."
    assert backend.handle_control_request(3, {}, 0x09, "get buttons") == \
        "ERR Przyciski nie są dostępne dla tego profilu myszy (MID 09)."
    with pytest.raises(ValueError) as rate:
        backend.parse_simple_setting("report_rate", 333)
    assert str(rate.value) == "Obsługiwane częstotliwości raportowania: 125, 250, 500, 1000, 2000 i 4000 Hz."


# ------------------------------------------------------------------ the interface

def test_qml_no_longer_hard_codes_mid_01():
    for source in (PACKAGE_MAIN, APP_MAIN, (UI / "ButtonsPage.qml").read_text(encoding="utf-8")):
        assert 'currentMid === "01"' not in source
        assert 'currentMid !== "01"' not in source
        assert "MID 01" not in source
        assert "M1 profile" not in source
        assert "M1 mouse" not in source
        assert "MM1" not in source
    assert "readonly property bool lightControlsEnabled: connected && mouseSupported" in PACKAGE_MAIN
    assert "model: root.lodLabels" in PACKAGE_MAIN


def qml_models(mids):
    """Evaluate the property bindings of main.qml for each MID under node."""
    wanted = ("supportedMids", "mouseSupported", "lodHasShortOption", "lodRaws", "lodLabels")
    statements = []
    for name in wanted:
        match = re.search(r"readonly property \w+ %s: (.+)" % name, PACKAGE_MAIN)
        assert match, name
        statements.append("const %s = (%s);" % (name, match.group(1).strip()))
    script = ("function model(currentMid) {\n" + "\n".join(statements) +
              "\nreturn {supported: mouseSupported, raws: lodRaws, labels: lodLabels}; }\n"
              "console.log(JSON.stringify(%s.map(model)));" % json.dumps(mids))
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return dict(zip(mids, json.loads(result.stdout)))


@needs_node
def test_qml_lod_lists_follow_the_sensor():
    models = qml_models(["01", "02", "03", "04", "05"])
    for mid in ("01", "02"):
        assert models[mid]["raws"] == [1, 2] and models[mid]["labels"] == ["1 mm", "2 mm"]
    for mid in ("03", "04", "05"):
        assert models[mid]["raws"] == [3, 1, 2] and models[mid]["labels"] == ["0.7 mm", "1 mm", "2 mm"]
    assert all(models[mid]["supported"] for mid in models)


@needs_node
def test_qml_and_daemon_agree_on_the_lod_values_and_on_which_mice_are_supported():
    models = qml_models(["01", "02", "03", "04", "05", "00", "06", "--"])
    for mid in ALL_MIDS:
        key = f"{mid:02d}"
        assert sorted(models[key]["raws"]) == sorted(backend.lod_values_for(mid))
        assert len(models[key]["labels"]) == len(models[key]["raws"])
    for unknown in ("00", "06", "--"):
        assert not models[unknown]["supported"]


def test_a_raw_lod_outside_the_models_list_is_kept_so_the_selector_stays_usable():
    # e.g. an M1 that still has the old value 3: the list shows no selection but can be changed
    assert "root.lodValue = (Number.isInteger(lod) && lod >= 1 && lod <= 3) ? lod : -1" in PACKAGE_MAIN
    assert "root.lodValue = (Number.isInteger(lod) && lod >= 1 && lod <= 3) ? lod : -1" in APP_MAIN
    assert "currentIndex: root.lodRaws.indexOf(root.lodValue)" in PACKAGE_MAIN


def test_the_app_copy_matches_the_package():
    for needle in ("readonly property bool mouseSupported", "readonly property var lodLabels", "model: root.lodLabels"):
        assert needle in PACKAGE_MAIN and needle in APP_MAIN
