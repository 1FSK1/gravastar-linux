"""The widget's gear starts the settings app; the app keeps to one window."""
import os
import re
import signal
import stat
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(APP))
import settings_core as core  # noqa: E402

shim = SourceFileLoader("gravastar_settings_shim2", str(APP / "gravastar_settings.py")).load_module()
MAIN = (ROOT / "package/contents/ui/main.qml").read_text(encoding="utf-8")


# ---- the gear in the widget -----------------------------------------------------------

def test_gear_starts_the_app_not_the_builtin_window():
    gear = MAIN[MAIN.index("// The gear:"):MAIN.index("// Thin rule, the first 40 px in yellow")]
    assert 'text: "⚙"' in gear
    assert "onClicked: root.openSettings()" in gear
    assert "settingsWindow.show()" not in gear


def test_builtin_window_is_only_the_fallback():
    assert MAIN.count("settingsWindow.show()") == 1
    start = MAIN.index("function showBuiltInSettings(note)")
    assert MAIN.index("settingsWindow.show()") > start
    assert "root.showBuiltInSettings(" in MAIN
    assert MAIN.count("root.showBuiltInSettings(") == 2          # missing / failed
    assert 'answer === "started"' in MAIN and 'answer === "missing"' in MAIN


def test_repeated_clicks_do_not_start_two_launches():
    assert "if (root.settingsLaunching)\n            return" in MAIN
    # the source is disconnected before the flag is cleared and before any other action
    handler = MAIN[MAIN.index("id: launchSource"):]
    assert handler.index("launchSource.disconnectSource(sourceName)") < handler.index(
        "root.settingsLaunching = false")


def test_footer_shows_the_reason():
    assert "root.launchNote.length > 0" in MAIN
    assert "gravastar-settings --check" in MAIN


def launch_command():
    block = MAIN[MAIN.index("readonly property string launchSettingsCommand:"):]
    block = block[:block.index("\n\n")]
    return "".join(re.findall(r"'((?:[^'\\]|\\.)*)'", block))


def run_launch(tmp_path, app_body=None, delay="0.3"):
    home = tmp_path / "home"
    (home / ".local/bin").mkdir(parents=True)
    if app_body is not None:
        app = home / ".local/bin/gravastar-settings"
        app.write_text("#!/bin/sh\n" + app_body + "\n")
        app.chmod(app.stat().st_mode | stat.S_IXUSR)
    command = launch_command().replace("sleep 2;", f"sleep {delay};")
    assert f"sleep {delay};" in command
    done = subprocess.run(["sh", "-c", command], env={"HOME": str(home), "PATH": os.environ["PATH"]},
                          capture_output=True, text=True, timeout=20)
    return done.stdout.strip()


def test_launch_command_missing_app(tmp_path):
    assert run_launch(tmp_path, None) == "missing"


def test_launch_command_app_stays_running(tmp_path):
    marker = tmp_path / "pid"
    out = run_launch(tmp_path, f'echo $$ > {marker}; sleep 5')
    assert out == "started"
    pid = int(marker.read_text())
    try:
        os.kill(pid, 0)                 # the app survived the launcher shell
    finally:
        os.kill(pid, signal.SIGTERM)


def test_launch_command_existing_instance_exits_zero(tmp_path):
    assert run_launch(tmp_path, "exit 0") == "started"


def test_launch_command_app_fails_immediately(tmp_path):
    assert run_launch(tmp_path, "echo no qt >&2; exit 3") == "failed"


def test_launch_command_has_no_quote_problems():
    command = launch_command()
    assert command.count('"') % 2 == 0 and "'" not in command
    assert subprocess.run(["sh", "-n", "-c", command]).returncode == 0


# ---- single instance ---------------------------------------------------------------------

def test_second_instance_sees_first(tmp_path):
    lock = tmp_path / "settings.lock"
    first, found = core.acquire_instance(lock)
    assert first is not None and found is None
    assert lock.read_text().strip() == str(os.getpid())
    second, pid = core.acquire_instance(lock)
    assert second is None and pid == os.getpid()
    os.close(first)
    third, found = core.acquire_instance(lock)
    assert third is not None and found is None
    os.close(third)


def test_unwritable_lock_location_does_not_block_start(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert core.acquire_instance(blocker / "sub" / "settings.lock") == (None, None)


def test_lock_is_not_inherited_by_daemon_subprocesses(tmp_path):
    lock = tmp_path / "settings.lock"
    first, _ = core.acquire_instance(lock)
    try:
        # a child started by the app must not keep the lock alive after the app exits
        out = subprocess.run(["sh", "-c", f"ls /proc/$$/fd | wc -l"], capture_output=True, text=True)
        assert os.get_inheritable(first) is False and out.returncode == 0
    finally:
        os.close(first)


def spawn_fake_settings(tmp_path):
    """A process whose command line contains 'gravastar_settings' and handles SIGUSR1."""
    ready = tmp_path / "ready"
    got = tmp_path / "got"
    code = (
        "import signal, time, pathlib\n"
        "# gravastar_settings fake\n"
        f"signal.signal(signal.SIGUSR1, lambda *a: pathlib.Path({str(got)!r}).write_text('raise'))\n"
        f"pathlib.Path({str(ready)!r}).write_text('1')\n"
        "time.sleep(30)\n")
    script = tmp_path / "gravastar_settings_fake.py"
    script.write_text(code)
    proc = subprocess.Popen([sys.executable, str(script)])
    for _ in range(100):
        if ready.exists():
            break
        time.sleep(0.05)
    return proc, got


def test_raise_request_reaches_a_settings_process(tmp_path):
    proc, got = spawn_fake_settings(tmp_path)
    try:
        assert core.is_settings_process(proc.pid)
        assert core.ask_running_instance_to_raise(proc.pid) is True
        for _ in range(100):
            if got.exists():
                break
            time.sleep(0.05)
        assert got.read_text() == "raise"
    finally:
        proc.kill()
        proc.wait()


def test_raise_request_never_signals_foreign_processes():
    # this very test process is not the settings app: it must be left alone
    assert core.is_settings_process(os.getpid()) is False
    assert core.ask_running_instance_to_raise(os.getpid()) is False
    assert core.ask_running_instance_to_raise(None) is False
    assert core.ask_running_instance_to_raise(2 ** 22 + 12345) is False


def test_raise_flag_roundtrip():
    core.consume_raise_request()
    assert core.consume_raise_request() is False
    core.request_raise()
    assert core.consume_raise_request() is True
    assert core.consume_raise_request() is False


def test_bridge_poll_emits_raise_signal(tmp_path, monkeypatch):
    from test_app_core import fake_qt, make_daemon
    monkeypatch.setattr(core, "read_cache_line", lambda c=None: "ERR no-cache")
    bridge = shim.build_bridge_class(fake_qt())(daemon=make_daemon(tmp_path, "true"))
    raised = []
    bridge.raiseRequested.connect(lambda: raised.append(1))
    core.consume_raise_request()
    bridge._poll_cache()
    assert raised == []
    core.request_raise()
    bridge._poll_cache()
    bridge._poll_cache()
    assert raised == [1]


def test_main_second_instance_raises_and_exits(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(core, "acquire_instance", lambda *a: (None, 4242))
    monkeypatch.setattr(core, "ask_running_instance_to_raise", lambda pid: calls.append(pid) or True)
    monkeypatch.setattr(shim, "load_qt", lambda: pytest.fail("Qt must not be loaded"))
    assert shim.main([]) == 0
    assert calls == [4242] and "already running" in capsys.readouterr().out


def test_main_stale_lock_falls_through_to_normal_start(monkeypatch, capsys):
    monkeypatch.setattr(core, "acquire_instance", lambda *a: (None, 4242))
    monkeypatch.setattr(core, "ask_running_instance_to_raise", lambda pid: False)

    def missing():
        raise shim.QtMissing("brak Qt")
    monkeypatch.setattr(shim, "load_qt", missing)
    assert shim.main([]) == 3


def test_check_mode_ignores_the_lock(monkeypatch):
    monkeypatch.setattr(core, "acquire_instance", lambda *a: pytest.fail("--check must not lock"))

    def missing():
        raise shim.QtMissing("brak Qt")
    monkeypatch.setattr(shim, "load_qt", missing)
    assert shim.main(["--check"]) == 3


def test_app_qml_handles_raise_request():
    qml = (APP / "qml/Main.qml").read_text(encoding="utf-8")
    assert "function onRaiseRequested()" in qml and "settingsWindow.requestActivate()" in qml
    assert "raiseRequested = qt.Signal()" in (APP / "gravastar_settings.py").read_text(encoding="utf-8")
    assert "signal.SIGUSR1" in (APP / "gravastar_settings.py").read_text(encoding="utf-8")
