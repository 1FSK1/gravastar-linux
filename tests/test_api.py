"""Tests for the v2.0 front-end API: --api, --version, --json, get api/state."""
import json
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery_v2", str(BACKEND)).load_module()

FULL_LINE = ("87 1 4012 01 f548 1600 2 1000 1 0 1 "
             "3 255 128 0 4 5 1 0 60 2 3 1 1 9")


def test_state_keys_match_line_format():
    assert len(backend.STATE_KEYS) == 25
    assert len(set(backend.STATE_KEYS)) == 25
    state = dict(zip(backend.STATE_KEYS, FULL_LINE.split()))
    assert backend.state_line(state) == FULL_LINE


def test_state_to_dict_types():
    named = backend.state_to_dict(FULL_LINE)
    assert named["pct"] == 87 and named["charging"] == 1
    assert named["voltage"] == 4012
    assert named["mid"] == 1                # "01" -> 1
    assert named["pid"] == "f548"           # hex text stays text
    assert named["dpi"] == 1600 and named["sleep_time"] == 9


def test_state_to_dict_pid_digits_only_stays_text():
    line = FULL_LINE.replace("f548", "1234")
    assert backend.state_to_dict(line)["pid"] == "1234"


def test_state_to_dict_unknowns_are_null():
    named = backend.state_to_dict(backend.state_line(backend.initial_state()))
    assert named["pct"] is None and named["mid"] is None and named["pid"] is None
    assert named["dpi"] is None and named["light_mode"] is None
    assert named["voltage"] == 0


def test_state_to_dict_short_line_does_not_crash():
    named = backend.state_to_dict("50 0 3900")
    assert named["pct"] == 50 and named["voltage"] == 3900
    assert named["dpi"] is None and set(named) == set(backend.STATE_KEYS)


def test_state_to_dict_accepts_dict():
    state = backend.initial_state()
    state.update(pct=40, dpi=800, mid="01", pid="f548")
    named = backend.state_to_dict(state)
    assert named["pct"] == 40 and named["dpi"] == 800 and named["mid"] == 1


def test_api_info_is_json_serialisable_and_versioned():
    info = backend.api_info()
    assert info["api"] == backend.API_VERSION == 2
    assert info["version"] == backend.VERSION
    assert info["state_keys"] == list(backend.STATE_KEYS)
    assert "get api" in info["requests"] and "set KEY VALUE" in info["requests"]
    json.dumps(info)


def test_cli_version_and_api(capsys):
    assert backend.main.__module__ == backend.__name__
    import sys
    old = sys.argv
    try:
        sys.argv = ["gravastar-battery", "--version"]
        assert backend.main() == 0
        assert capsys.readouterr().out.strip() == f"gravastar-battery {backend.VERSION} (api 2)"
        sys.argv = ["gravastar-battery", "--api"]
        assert backend.main() == 0
        assert json.loads(capsys.readouterr().out)["api"] == 2
    finally:
        sys.argv = old


def test_cli_json_from_cache(tmp_path, monkeypatch, capsys):
    state_file = tmp_path / "state.txt"
    monkeypatch.setattr(backend, "STATE_FILE", state_file)
    # no cache yet
    assert backend.read_cached_json() == 1
    out = json.loads(capsys.readouterr().out)
    assert out == {"api": 2, "connected": False, "state": None, "language": "en"}
    # fresh cache
    state_file.write_text(FULL_LINE + "\n", encoding="utf-8")
    assert backend.read_cached_json() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["connected"] is True and out["state"]["dpi"] == 1600
    # cache of a disconnected receiver
    state_file.write_text(backend.state_line(backend.initial_state()) + "\n", encoding="utf-8")
    assert backend.read_cached_json() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["connected"] is False and out["state"]["pct"] is None


def test_control_get_api_and_state():
    state = backend.initial_state()
    state.update(pct=77, dpi=1200, mid="01", pid="f548")
    reply = backend.handle_control_request(-1, state, 0x01, "get api")
    assert reply.startswith("OK ") and json.loads(reply[3:])["api"] == 2
    reply = backend.handle_control_request(-1, state, 0x01, "get state")
    payload = json.loads(reply[3:])
    assert payload["connected"] is True and payload["state"]["pct"] == 77
    assert backend.handle_control_request(-1, state, 0x01, "get nonsense").startswith("ERR")


def test_write_state_uses_state_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "STATE_DIR", tmp_path)
    monkeypatch.setattr(backend, "STATE_FILE", tmp_path / "state.txt")
    state = backend.initial_state()
    state.update(pct=10, charging=0, voltage=3500)
    backend.write_state(state)
    line = (tmp_path / "state.txt").read_text(encoding="utf-8").split()
    assert len(line) == len(backend.STATE_KEYS) and line[0] == "10"
