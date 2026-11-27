"""`--text` and `--waybar` (v2.6.0): status-bar output from the cache file, on any desktop."""
import json
import re
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
backend = SourceFileLoader("gravastar_battery_status", str(ROOT / "gravastar-battery")).load_module()
MAIN = (ROOT / "package/contents/ui/main.qml").read_text(encoding="utf-8")

LINE = "{pct} {charging} 4012 0{mid} F548 {dpi} 2 1 1 0 1 3 255 128 0 4 5 1 0 60 2 3 1 1 30"


def cache(pct=87, charging=0, mid=1, dpi=1600):
    return LINE.format(pct=pct, charging=charging, mid=mid, dpi=dpi)


@pytest.fixture
def cache_file(tmp_path, monkeypatch):
    path = tmp_path / "state.txt"
    monkeypatch.setattr(backend, "STATE_FILE", path)
    monkeypatch.setattr(backend, "LANGUAGE_FILE", tmp_path / "ui.json")
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)

    def put(text):
        path.write_text(text + "\n", encoding="utf-8")
    yield put
    backend._language_cache.update(stamp=None, value=backend.DEFAULT_LANGUAGE)


def test_model_names_match_the_widget_profiles():
    qml = dict(re.findall(r'"(0\d)": \["(GravaStar [^"]+)", "mouse\d\.png"', MAIN))
    assert {int(mid): name for mid, name in qml.items()} == backend.MODEL_NAMES


@pytest.mark.parametrize("pct, charging, expected", [
    (100, 0, "ok"), (21, 0, "ok"), (20, 0, "low"), (11, 0, "low"), (10, 0, "critical"), (1, 0, "critical"),
    (5, 1, "charging"), (90, 1, "charging"),
])
def test_battery_class(pct, charging, expected):
    assert backend.status_summary(cache(pct, charging))["class"] == expected


def test_summary_of_a_connected_mouse():
    summary = backend.status_summary(cache(87, 0, mid=3, dpi=3200))
    assert summary == {"connected": True, "model": "GravaStar X PRO", "percentage": 87, "charging": False,
                       "dpi": 3200, "class": "ok"}


@pytest.mark.parametrize("text", ["", "ERR no-cache", "NA NA 0 - - - - - - - - - - - - - - - - - - - - - -"])
def test_summary_without_a_mouse(text):
    summary = backend.status_summary(text)
    assert summary["connected"] is False and summary["class"] == "disconnected"
    assert summary["percentage"] is None and summary["dpi"] is None and summary["charging"] is False


def test_unknown_model_gets_a_generic_name():
    assert backend.status_summary(cache(50, mid=9))["model"] == "GravaStar Mouse (MID 09)"


def test_waybar_output(cache_file, capsys):
    cache_file(cache(15, 1, mid=2, dpi=800))
    assert backend.read_cached_waybar() == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 1                              # one line: waybar reads line by line
    data = json.loads(out)
    assert data["text"] == "15% ⚡" and data["percentage"] == 15
    assert data["class"] == ["charging"] and data["alt"] == "charging"
    assert data["tooltip"].splitlines() == ["GravaStar M2", "Battery: 15% (charging)", "DPI: 800"]


def test_waybar_without_cache_is_valid_and_quiet(cache_file, capsys):
    assert backend.read_cached_waybar() == 0
    data = json.loads(capsys.readouterr().out)
    assert data["text"] == "--" and data["class"] == ["disconnected"] and data["percentage"] == 0
    assert "Not connected" in data["tooltip"]


def test_text_line(cache_file, capsys):
    cache_file(cache(87, 0, mid=1, dpi=1600))
    assert backend.read_cached_text_line() == 0
    assert capsys.readouterr().out == "GravaStar M1  87%  DPI 1600\n"
    assert backend.read_cached_text_line() == 0
    cache_file("ERR no-cache")
    backend.read_cached_text_line()
    assert capsys.readouterr().out.splitlines()[-1] == "Not connected"


def test_output_follows_the_interface_language(cache_file, capsys):
    cache_file(cache(40, 1))
    backend.write_language("pl")
    backend.read_cached_waybar()
    tooltip = json.loads(capsys.readouterr().out)["tooltip"].splitlines()
    assert tooltip[1] == "Bateria: 40% (ładowanie)" and tooltip[2] == "DPI: 1600"
    cache_file("")
    backend.read_cached_text_line()
    assert capsys.readouterr().out.strip() == "Brak połączenia"


def test_flags_are_wired_into_main(cache_file, capsys, monkeypatch):
    cache_file(cache())
    for flag, needle in (("--waybar", '"percentage":87'), ("--text", "GravaStar M1")):
        monkeypatch.setattr(backend.sys, "argv", ["gravastar-battery", flag])
        assert backend.main() == 0
        assert needle in capsys.readouterr().out


def test_status_output_never_opens_the_receiver(cache_file, monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise AssertionError("status output must only read the cache file")
    for name in ("find_receivers", "send_control_line", "send_control_request", "run_once"):
        if hasattr(backend, name):
            monkeypatch.setattr(backend, name, boom)
    cache_file(cache())
    backend.read_cached_waybar()
    backend.read_cached_text_line()
