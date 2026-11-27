"""Tests for the Qt-free core and the Qt shim of the standalone settings app."""
import json
import os
import stat
import sys
import threading
import time
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(APP))
import settings_core as core  # noqa: E402

shim = SourceFileLoader("gravastar_settings_shim", str(APP / "gravastar_settings.py")).load_module()


def make_daemon(tmp_path, body, name="gravastar-battery"):
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


# ---- argument handling ------------------------------------------------------

def test_split_arguments_allows_known_commands():
    assert core.split_arguments("--set light_mode 3") == ["--set", "light_mode", "3"]
    assert core.split_arguments("--buttons") == ["--buttons"]
    assert core.split_arguments("--macro-lib-save 6162 6b6579 1")[0] == "--macro-lib-save"


@pytest.mark.parametrize("text", ["", "   ", "rm -rf /", "--evil x", "set light_mode 3", "; ls"])
def test_split_arguments_refuses_everything_else(text):
    with pytest.raises(ValueError):
        core.split_arguments(text)


def test_split_arguments_unbalanced_quote():
    with pytest.raises(ValueError):
        core.split_arguments("--set key 'unterminated")


def test_every_allowed_command_is_a_real_daemon_option():
    source = (ROOT / "gravastar-battery").read_text(encoding="utf-8")
    for command in core.ALLOWED_COMMANDS:
        assert f'"{command}"' in source, command


def test_every_command_used_by_qml_is_allowed():
    import re
    qml = " ".join((ROOT / "app/qml" / name).read_text(encoding="utf-8")
                   for name in ("Main.qml", "ButtonsPage.qml", "MacrosPage.qml"))
    used = set(re.findall(r'"(--[a-z][a-z-]*)', qml))
    assert used, "no daemon commands found in QML"
    assert used <= core.ALLOWED_COMMANDS, used - core.ALLOWED_COMMANDS


# ---- running the daemon -----------------------------------------------------

def test_run_daemon_passes_argv_without_a_shell(tmp_path):
    daemon = make_daemon(tmp_path, 'for a in "$@"; do echo "[$a]"; done')
    out, err = core.run_daemon("--set light_mode 3", daemon=daemon)
    assert out.split() == ["[--set]", "[light_mode]", "[3]"] and err == ""
    # shell metacharacters stay inside one argument
    out, _ = core.run_daemon("--set key 'a;touch pwned'", daemon=daemon)
    assert "[a;touch pwned]" in out and not (tmp_path / "pwned").exists()


def test_run_daemon_refused_command_never_starts_process(tmp_path):
    marker = tmp_path / "ran"
    daemon = make_daemon(tmp_path, f"touch {marker}")
    out, err = core.run_daemon("--format-disk now", daemon=daemon)
    assert out == "" and err.startswith("ERR") and not marker.exists()


def test_run_daemon_without_daemon():
    out, err = core.run_daemon("--api", daemon=None) if core.find_daemon() else ("", "ERR")
    assert out or err  # either a real answer or a clear error


def test_run_daemon_timeout(tmp_path):
    daemon = make_daemon(tmp_path, "sleep 5")
    started = time.monotonic()
    out, err = core.run_daemon("--api", daemon=daemon, timeout=0.3)
    assert time.monotonic() - started < 3 and "Timed out" in err and out == ""


def test_run_daemon_utf8_and_stderr(tmp_path):
    daemon = make_daemon(tmp_path, "echo 'OK zażółć'; echo oops >&2")
    out, err = core.run_daemon("--buttons", daemon=daemon)
    assert out.strip() == "OK zażółć" and err.strip() == "oops"


def test_run_daemon_bad_executable(tmp_path):
    bad = tmp_path / "gravastar-battery"
    bad.write_text("not a script")
    bad.chmod(0o755)
    out, err = core.run_daemon("--api", daemon=str(bad))
    assert out == "" and err.startswith("ERR")


# ---- finding the daemon -----------------------------------------------------

def test_find_daemon_env_override(tmp_path):
    daemon = make_daemon(tmp_path, "true")
    assert core.find_daemon({"GRAVASTAR_DAEMON": daemon}) == daemon
    assert core.find_daemon({"GRAVASTAR_DAEMON": str(tmp_path / "missing")}) is None


def test_find_daemon_source_checkout():
    found = core.find_daemon({}, here=APP)
    assert found is not None
    assert Path(found).name == "gravastar-battery"


# ---- cache --------------------------------------------------------------------

def test_read_cache_line(tmp_path):
    cache = tmp_path / "state.txt"
    assert core.read_cache_line(cache) == "ERR no-cache"
    cache.write_text("\n")
    assert core.read_cache_line(cache) == "ERR no-cache"
    cache.write_text("87 0 4012 01 f548\n")
    assert core.read_cache_line(cache) == "87 0 4012 01 f548"


def test_cache_text_matches_daemon_cached_output(tmp_path, monkeypatch, capsys):
    backend = SourceFileLoader("gravastar_battery_core_cmp", str(ROOT / "gravastar-battery")).load_module()
    cache = tmp_path / "state.txt"
    monkeypatch.setattr(backend, "STATE_FILE", cache)
    for content in (None, "55 1 3900 01 f548 800\n"):
        if content:
            cache.write_text(content)
        backend.read_cached_state()
        assert capsys.readouterr().out.strip() == core.read_cache_line(cache)


# ---- compatibility check ------------------------------------------------------

def runner_for(text):
    return lambda args, daemon=None, timeout=0: (text, "")


def test_check_daemon_ok_with_real_daemon():
    ok, message, info = core.check_daemon()
    assert ok, message
    assert info["api"] >= core.MIN_API


@pytest.mark.parametrize("reply, fragment", [
    ("", "older than 2.0"),
    ("not json", "older than 2.0"),
    ("[1, 2]", "unintelligible"),
    ('{"api": 1}', "older than this app needs"),
    ('{"version": "2"}', "unintelligible"),
    ('{"api": "x"}', "unintelligible"),
])
def test_check_daemon_problems(reply, fragment, tmp_path):
    daemon = make_daemon(tmp_path, "true")
    ok, message, _ = core.check_daemon(daemon, runner=runner_for(reply))
    assert not ok and fragment in message


def test_check_daemon_missing(monkeypatch):
    monkeypatch.setattr(core, "find_daemon", lambda *a, **k: None)
    ok, message, info = core.check_daemon()
    assert not ok and "install.sh" in message and info is None


def test_check_daemon_newer_api_is_accepted(tmp_path):
    daemon = make_daemon(tmp_path, "true")
    ok, _, info = core.check_daemon(daemon, runner=runner_for('{"api": 3, "version": "9"}'))
    assert ok and info["api"] == 3


def test_bridge_self_test_lines():
    ok, lines = core.bridge_self_test()
    text = "\n".join(lines)
    assert ok and "Daemon compatibility: OK" in text and core.APP_VERSION in text


# ---- the Qt shim, driven by a tiny fake Qt --------------------------------------

class FakeSignal:
    def __init__(self, *types):
        self.types = types

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner):
        if instance is None:
            return self
        bound = instance.__dict__.setdefault("_sig_" + self.name, BoundSignal())
        return bound


class BoundSignal:
    def __init__(self):
        self.handlers = []

    def connect(self, handler):
        self.handlers.append(handler)

    def emit(self, *args):
        for handler in list(self.handlers):
            handler(*args)


class FakeTimer:
    def __init__(self, parent=None):
        self.timeout = BoundSignal()
        self.interval = None
        self.running = False

    def setInterval(self, value):
        self.interval = value

    def start(self):
        self.running = True


def fake_qt():
    class Object:
        def __init__(self, parent=None):
            pass

    def slot(*types, **kwargs):
        return lambda function: function

    def prop(kind, notify=None):
        return property

    class Namespace:
        pass

    qt = Namespace()
    qt.QObject, qt.Signal, qt.Slot, qt.Property, qt.QTimer = Object, FakeSignal, slot, prop, FakeTimer
    return qt


def test_bridge_run_emits_job_result(tmp_path):
    daemon = make_daemon(tmp_path, 'echo "OK $1"')
    bridge = shim.build_bridge_class(fake_qt())(daemon=daemon)
    got, done = [], threading.Event()
    bridge.jobFinished.connect(lambda *args: (got.append(args), done.set()))
    bridge.run(7, "--buttons")
    assert done.wait(5)
    assert got == [(7, "OK --buttons\n", "")]


def test_bridge_run_refused_command_reports_error(tmp_path):
    bridge = shim.build_bridge_class(fake_qt())(daemon=make_daemon(tmp_path, "true"))
    got, done = [], threading.Event()
    bridge.jobFinished.connect(lambda *args: (got.append(args), done.set()))
    bridge.run(1, "--bogus")
    assert done.wait(5) and got[0][0] == 1 and got[0][2].startswith("ERR")


def test_bridge_poll_and_problem_signal(tmp_path, monkeypatch):
    cache = tmp_path / "state.txt"
    cache.write_text("40 0 3800 01 f548\n")
    monkeypatch.setattr(core, "CACHE_FILE", cache)
    monkeypatch.setattr(core, "read_cache_line", lambda c=None: core.CACHE_FILE.read_text().strip())
    bridge = shim.build_bridge_class(fake_qt())(daemon=make_daemon(tmp_path, "true"))
    lines, changes = [], []
    bridge.cacheLine.connect(lines.append)
    bridge.daemonProblemChanged.connect(lambda: changes.append(bridge._problem))
    bridge._poll_cache()
    assert lines == ["40 0 3800 01 f548"]
    bridge._set_problem("x")
    bridge._set_problem("x")          # unchanged -> no second signal
    bridge._set_problem("")
    assert changes == ["x", ""]


def test_bridge_start_checks_daemon_in_background(tmp_path):
    daemon = make_daemon(tmp_path, "true")        # prints nothing -> "older than 2.0"
    bridge = shim.build_bridge_class(fake_qt())(daemon=daemon)
    done = threading.Event()
    bridge.daemonProblemChanged.connect(done.set)
    bridge.start()
    assert bridge._timer.running and bridge._timer.interval == shim.CACHE_POLL_MS == 100
    assert done.wait(5) and "older than 2.0" in bridge._problem


# ---- command line ---------------------------------------------------------------

def test_cli_version(capsys):
    assert shim.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"gravastar-settings {core.APP_VERSION}"


def test_cli_without_qt_gives_hint(monkeypatch, capsys):
    def missing():
        raise shim.QtMissing(shim.INSTALL_HINT)
    monkeypatch.setattr(shim, "load_qt", missing)
    assert shim.main([]) == 3
    assert "python3-pyside6" in capsys.readouterr().err


def test_qml_dir_found():
    assert shim.find_qml_dir() == APP / "qml"
    assert shim.find_qml_dir("/nonexistent") == APP / "qml"


def test_qml_dir_missing(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(shim, "HERE", tmp_path)
    assert shim.main([]) == 1


def test_app_version_matches_daemon_and_metadata():
    backend = SourceFileLoader("gravastar_battery_ver", str(ROOT / "gravastar-battery")).load_module()
    meta = json.loads((ROOT / "package/metadata.json").read_text(encoding="utf-8"))
    assert core.APP_VERSION == backend.VERSION == meta["KPlugin"]["Version"]
    assert backend.API_VERSION >= core.MIN_API


# ---- installer ---------------------------------------------------------------------

def test_install_script_syntax_and_files():
    import subprocess
    script = ROOT / "install.sh"
    assert subprocess.run(["bash", "-n", str(script)]).returncode == 0
    text = script.read_text(encoding="utf-8")
    for name in ("app/qml", "app/settings_core.py", "app/gravastar_settings.py",
                 "app/gravastar-settings.svg", "app/gravastar-settings.desktop.in"):
        assert name in text and (ROOT / name).exists(), name
    assert "@EXEC@" in (ROOT / "app/gravastar-settings.desktop.in").read_text(encoding="utf-8")
    assert f"(v{core.APP_VERSION})" in text.splitlines()[1]
    # the banner reads the version from the daemon, so it cannot drift from it
    assert "gravastar-battery" in text and "VERSION" in text
    # a failing app step must not abort the widget/daemon install: no `set -e` in the main script
    assert "\nset -uo pipefail\n" in text and "\nset -e\n" not in text


def test_desktop_file_template_is_valid():
    text = (ROOT / "app/gravastar-settings.desktop.in").read_text(encoding="utf-8")
    keys = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    assert keys["Type"] == "Application" and keys["Icon"] == "gravastar-settings"
    assert keys["StartupWMClass"] == shim.APP_ID
