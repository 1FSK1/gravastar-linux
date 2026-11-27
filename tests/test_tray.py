"""The tray icon (v2.6.0): its Qt-free logic, and its Qt layer against a mock Qt."""
import ast
import re
import shutil
import subprocess
import json
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(APP))
import settings_core as core  # noqa: E402
import tray_core  # noqa: E402

daemon = SourceFileLoader("gravastar_battery_tray", str(ROOT / "gravastar-battery")).load_module()
tray = SourceFileLoader("gravastar_tray_module", str(APP / "gravastar_tray.py")).load_module()
TRAY_SOURCE = (APP / "gravastar_tray.py").read_text(encoding="utf-8")
node = shutil.which("node")


# ---------------------------------------------------------------- tray_core

def test_tray_core_agrees_with_the_daemon():
    assert tray_core.MODEL_NAMES == daemon.MODEL_NAMES
    assert tray_core.LOW_BATTERY_PERCENT == daemon.LOW_BATTERY_PERCENT
    assert tray_core.CRITICAL_BATTERY_PERCENT == daemon.CRITICAL_BATTERY_PERCENT
    for line in ("87 0 4012 01 F548 1600 2", "20 0 3700 02 f548 800 1", "10 0 3300 05 f548 3200 1",
                 "50 1 3800 03 f548 400 1", "NA NA 0 - - - -", "ERR no-cache"):
        summary = daemon.status_summary(line)
        status = tray_core.parse_status(line)
        assert status.level == summary["class"], line
        assert status.model == summary["model"], line
        assert status.dpi == summary["dpi"] and status.percentage == summary["percentage"], line


@pytest.mark.parametrize("line, level, text", [
    ("87 0 4012 01 F548 1600 2", "ok", "87"), ("20 0 3700 01 F548 1600 2", "low", "20"),
    ("10 0 3700 01 F548 1600 2", "critical", "10"), ("100 1 4200 01 F548 1600 2", "charging", "100"),
    ("ERR no-cache", "disconnected", "--"), ("", "disconnected", "--"),
    ("NA NA 0 - - -", "disconnected", "--"), ("150 0 4000 01 F548 1600 2", "disconnected", "--"),
    ("garbage", "disconnected", "--"),
])
def test_levels_and_icon_text(line, level, text):
    status = tray_core.parse_status(line)
    assert status.level == level and status.icon_text == text


def test_every_level_has_a_palette_colour():
    assert set(tray_core.LEVEL_COLORS) == {"ok", "charging", "low", "critical", "disconnected"}
    assert set(tray_core.LEVEL_COLORS.values()) <= set(core.GS_COLORS)


def test_tooltip_in_both_languages():
    status = tray_core.parse_status("15 1 3700 02 F548 800 1")
    assert status.tooltip("en") == "GravaStar M2\nBattery: 15% (charging)\nDPI: 800"
    assert status.tooltip("pl") == "GravaStar M2\nBateria: 15% (ładowanie)\nDPI: 800"
    gone = tray_core.parse_status("ERR no-cache")
    assert gone.lines("en") == ["GravaStar Mouse", "Not connected"]
    assert gone.lines("pl") == ["GravaStar Mouse", "Brak połączenia"]
    assert tray_core.tr("de", "Quit") == "Quit"            # unknown language: English
    assert tray_core.tr("pl", "Never translated") == "Never translated"


def test_status_is_comparable_so_the_icon_is_redrawn_only_on_change():
    assert tray_core.parse_status("87 0 4012 01 F548 1600 2") == tray_core.parse_status("87 0 4013 01 F548 1600 9")
    assert tray_core.parse_status("87 0 4012 01 F548 1600 2") != tray_core.parse_status("86 0 4012 01 F548 1600 2")


def test_unknown_mid_is_named_generically():
    assert tray_core.parse_status("50 0 3900 09 F548 800 1").model == "GravaStar Mouse (MID 09)"


def test_polish_texts_match_the_widget_and_the_daemon():
    shared_daemon = set(tray_core.TEXTS_PL) & set(daemon.TRANSLATIONS["pl"])
    assert {"Battery: {pct}%", "DPI: {dpi}", "charging", "Not connected"} <= shared_daemon
    for key in shared_daemon:
        assert tray_core.TEXTS_PL[key] == daemon.TRANSLATIONS["pl"][key], key
    if node:
        i18n = (ROOT / "package/contents/ui/I18n.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
        script = "(function(){\n" + i18n + "\nconsole.log(JSON.stringify(PL))})()"
        ui = json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout)
        for key in set(tray_core.TEXTS_PL) & set(ui):
            assert tray_core.TEXTS_PL[key] == ui[key], key
    for key, value in tray_core.TEXTS_PL.items():
        assert set(re.findall(r"\{(\w+)\}", key)) == set(re.findall(r"\{(\w+)\}", value)), key


def test_settings_command(tmp_path):
    (tmp_path / "gravastar_settings.py").write_text("", encoding="utf-8")
    assert tray_core.settings_command(tmp_path, python="/venv/bin/python") == [
        "/venv/bin/python", str(tmp_path / "gravastar_settings.py")]
    empty = tmp_path / "empty"
    empty.mkdir()
    assert tray_core.settings_command(empty, which=lambda name: "/usr/bin/" + name) == ["/usr/bin/gravastar-settings"]
    assert tray_core.settings_command(empty, which=lambda name: None) is None


# ---------------------------------------------------------------- the Qt layer, against a mock

def fake_qt():
    qt = mock.MagicMock(name="qt")
    qt.QSystemTrayIcon.isSystemTrayAvailable.return_value = True
    qt.QSystemTrayIcon.ActivationReason.Trigger = "Trigger"
    qt.QSystemTrayIcon.ActivationReason.Context = "Context"
    qt.QIcon.return_value.isNull.return_value = False
    qt.QIcon.return_value.pixmap.return_value.isNull.return_value = False
    return qt


def test_every_qt_name_the_tray_uses_is_provided_by_load_qt():
    """`qt.X` in the module must be a name load_qt() puts into its namespace (typos would only show at runtime)."""
    tree = ast.parse(TRAY_SOURCE)
    provided = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_Namespace":
            provided = {kw.arg for kw in node.keywords}
    used = set(re.findall(r"\bqt\.([A-Za-z_]\w*)", TRAY_SOURCE))
    assert provided, "load_qt must build the namespace with keyword arguments"
    assert used <= provided, sorted(used - provided)
    # the bindings' names, taken from the same Qt modules in both
    for name in ("QApplication", "QSystemTrayIcon", "QMenu", "QAction", "QPainter", "QTextOption"):
        assert name in provided


def test_qt_enums_are_fully_qualified_for_pyqt6():
    for match in re.findall(r"qt\.(?:Qt|QPainter|QSystemTrayIcon)\.([A-Z]\w*)(?:\.(\w+))?", TRAY_SOURCE):
        assert match[1], f"enum {match[0]} must be qualified (PyQt6 has no short names)"


def test_draw_icon_paints_the_percentage_in_the_level_colour():
    qt = fake_qt()
    painter = qt.QPainter.return_value
    pens = []
    qt.QPen.side_effect = lambda color: (pens.append(color), mock.MagicMock())[1]
    qt.QColor.side_effect = lambda name: name
    tray.draw_icon(qt, tray_core.parse_status("87 0 4012 01 F548 1600 2"))
    assert painter.drawText.call_args.args[1] == "87"
    assert core.GS_COLORS["positive"] in pens and painter.drawPolygon.call_count == 0
    painter.end.assert_called_once()
    painter.reset_mock()
    tray.draw_icon(qt, tray_core.parse_status("15 1 3700 02 F548 800 1"))
    assert painter.drawPolygon.call_count == 1                       # the bolt while charging
    painter.reset_mock()
    tray.draw_icon(qt, tray_core.parse_status("ERR no-cache"))
    assert painter.drawText.call_args.args[1] == "--"
    painter.end.assert_called_once()


def test_painter_is_ended_even_when_drawing_fails():
    qt = fake_qt()
    qt.QPainter.return_value.drawRoundedRect.side_effect = RuntimeError("boom")
    with pytest.raises(RuntimeError):
        tray.draw_icon(qt, tray_core.parse_status("87 0 4012 01 F548 1600 2"))
    qt.QPainter.return_value.end.assert_called_once()


@pytest.fixture
def controller(monkeypatch):
    lines = {"cache": "87 0 4012 01 F548 1600 2", "language": "en"}
    monkeypatch.setattr(tray.core, "read_cache_line", lambda: lines["cache"])
    monkeypatch.setattr(tray.core, "read_language", lambda: lines["language"])
    qt = fake_qt()
    qt.QAction.side_effect = lambda *a, **k: mock.MagicMock(name="action")
    qt.QTimer.side_effect = lambda *a, **k: mock.MagicMock(name="timer")
    qt.QSystemTrayIcon.return_value.isVisible.return_value = False
    started = []
    monkeypatch.setattr(tray, "start_settings", lambda: started.append(1) or True)
    app = mock.MagicMock()
    ctl = tray.TrayController(qt, app)
    ctl.lines, ctl.started, ctl.app_mock = lines, started, app
    return ctl


def test_controller_shows_the_icon_and_starts_the_timers(controller):
    tray_icon = controller.tray
    tray_icon.show.assert_called_once()                              # a notification area exists
    tray_icon.setToolTip.assert_called_with("GravaStar M1\nBattery: 87%\nDPI: 1600")
    controller.timer.start.assert_called_once_with(tray.REFRESH_MS)
    controller.retry.start.assert_called_once_with(tray.TRAY_RETRY_MS)
    assert [a.setText.call_args.args[0] for a in controller.header] == [
        "GravaStar M1", "Battery: 87%", "DPI: 1600"]
    controller.open_action.setText.assert_called_with("Open settings")
    controller.quit_action.setText.assert_called_with("Quit")


def test_icon_is_only_redrawn_when_something_changed(controller):
    controller.tray.setIcon.reset_mock()
    controller.refresh()
    controller.refresh()
    controller.tray.setIcon.assert_not_called()
    controller.lines["cache"] = "86 0 4012 01 F548 1600 2"
    controller.refresh()
    assert controller.tray.setIcon.call_count == 1
    controller.tray.setToolTip.assert_called_with("GravaStar M1\nBattery: 86%\nDPI: 1600")


def test_language_switch_retexts_the_menu(controller):
    controller.lines["language"] = "pl"
    controller.refresh()
    controller.open_action.setText.assert_called_with("Otwórz ustawienia")
    controller.quit_action.setText.assert_called_with("Zakończ")
    controller.tray.setToolTip.assert_called_with("GravaStar M1\nBateria: 87%\nDPI: 1600")


def test_menu_loses_the_dpi_line_without_a_mouse(controller):
    controller.lines["cache"] = "ERR no-cache"
    controller.refresh()
    controller.header[2].setVisible.assert_called_with(False)
    controller.header[1].setText.assert_called_with("Not connected")


def test_left_click_opens_settings_and_other_clicks_do_not(controller):
    controller.on_activated("Context")
    assert controller.started == []
    controller.on_activated("Trigger")
    assert controller.started == [1]


def test_icon_waits_for_a_notification_area(controller):
    qt = controller.qt
    controller.tray.show.reset_mock()
    qt.QSystemTrayIcon.isSystemTrayAvailable.return_value = False
    controller.ensure_visible()
    controller.tray.show.assert_not_called()
    qt.QSystemTrayIcon.isSystemTrayAvailable.return_value = True
    controller.ensure_visible()
    controller.tray.show.assert_called_once()
    controller.tray.isVisible.return_value = True
    controller.tray.show.reset_mock()
    controller.ensure_visible()
    controller.tray.show.assert_not_called()


def test_menu_actions_are_wired(controller):
    controller.quit_action.triggered.connect.assert_called_once()
    controller.quit_action.triggered.connect.call_args.args[0]()
    controller.app_mock.quit.assert_called_once()
    controller.open_action.triggered.connect.call_args.args[0]()
    assert controller.started == [1]


def test_start_settings_launches_a_detached_process(monkeypatch):
    popen = mock.MagicMock()
    monkeypatch.setattr(tray.subprocess, "Popen", popen)
    monkeypatch.setattr(tray.tray_core, "settings_command", lambda: ["/py", "/app/gravastar_settings.py"])
    assert tray.start_settings() is True
    assert popen.call_args.args[0] == ["/py", "/app/gravastar_settings.py"]
    assert popen.call_args.kwargs["start_new_session"] is True
    popen.side_effect = OSError("nope")
    assert tray.start_settings() is False
    monkeypatch.setattr(tray.tray_core, "settings_command", lambda: None)
    assert tray.start_settings() is False


def test_self_test_reports_problems(monkeypatch, capsys):
    qt = fake_qt()
    assert tray.self_test(qt) == 0
    assert "OK: icons drawn" in capsys.readouterr().out
    qt.QIcon.return_value.isNull.return_value = True
    assert tray.self_test(qt) == 1


def test_main_without_qt_explains_what_to_install(monkeypatch, capsys):
    monkeypatch.setattr(tray.core, "acquire_instance", lambda lock=None: (3, None))
    monkeypatch.setattr(tray, "load_qt", lambda: (_ for _ in ()).throw(tray.QtMissing("install it")))
    assert tray.main([]) == 3
    assert "install it" in capsys.readouterr().err


def test_second_instance_exits_quietly(monkeypatch, capsys):
    monkeypatch.setattr(tray.core, "acquire_instance", lambda lock=None: (None, 1234))
    assert tray.main([]) == 0
    assert "already running" in capsys.readouterr().out


def test_version_flag(capsys):
    assert tray.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"gravastar-tray {core.APP_VERSION}"


def test_install_hint_is_not_fedora_only():
    for distro in ("Fedora", "Debian/Ubuntu", "Arch", "openSUSE"):
        assert distro in tray.INSTALL_HINT


def test_desktop_entry_has_the_placeholders_the_installer_fills():
    text = (APP / "gravastar-tray.desktop.in").read_text(encoding="utf-8")
    assert "Exec=@EXEC@" in text and "Icon=gravastar-settings" in text and "Terminal=false" in text
    assert "Name[pl]=" in text and "Comment[pl]=" in text
