#!/usr/bin/python3
"""GravaStar mouse settings — standalone Qt/QML application.

A thin Qt layer: the window itself is QML (`qml/Main.qml`), everything it needs from
the system goes through the `backend` object defined here, which forwards to the
Qt-free `settings_core`. It talks to the same `gravastar-battery` daemon as the Plasma
widget, so settings, buttons and macros behave identically.

Works with PySide6 or PyQt6 (whichever is installed). `--check` runs a self-test
that loads the QML offscreen and exercises the cache → QML and QML → daemon paths.
"""
import argparse
import os
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import settings_core as core  # noqa: E402

LOG_FILE = Path.home() / ".cache" / "gravastar-battery" / "settings.log"
APP_ID = "gravastar-settings"
# The cache file is read in-process, so ten reads a second cost nothing and a DPI change shows up
# within about a tenth of a second (v2.5.2).
CACHE_POLL_MS = 100
SAMPLE_CACHE_LINE = "87 0 4012 01 F548 1600 2 1 1 0 1 3 255 128 0 4 5 1 0 60 2 3 1 1 30"
INSTALL_HINT = ("Neither PySide6 nor PyQt6 is installed. Install one of them with your package manager, e.g.\n"
                "  Fedora: python3-pyside6   Debian/Ubuntu: python3-pyside6.qtquickcontrols2 (and .qtwidgets)\n"
                "  Arch: pyside6   openSUSE: python313-pyside6 (the number follows your Python)\n"
                "or run ./install.sh again, it does that for you.")


class QtMissing(RuntimeError):
    pass


def load_qt():
    """Return a namespace with the Qt names we use, from PySide6 or PyQt6."""
    errors = []
    try:
        from PySide6 import QtCore, QtGui, QtQml, QtQuickControls2
        return _Namespace(
            name="PySide6", QObject=QtCore.QObject, Signal=QtCore.Signal, Slot=QtCore.Slot,
            Property=QtCore.Property, QTimer=QtCore.QTimer, QUrl=QtCore.QUrl,
            qInstallMessageHandler=QtCore.qInstallMessageHandler,
            QGuiApplication=QtGui.QGuiApplication, QIcon=QtGui.QIcon,
            QPalette=QtGui.QPalette, QColor=QtGui.QColor,
            QQmlApplicationEngine=QtQml.QQmlApplicationEngine,
            QQuickStyle=QtQuickControls2.QQuickStyle)
    except ImportError as exc:
        errors.append(f"PySide6: {exc}")
    try:
        from PyQt6 import QtCore, QtGui, QtQml, QtQuickControls2
        return _Namespace(
            name="PyQt6", QObject=QtCore.QObject, Signal=QtCore.pyqtSignal, Slot=QtCore.pyqtSlot,
            Property=QtCore.pyqtProperty, QTimer=QtCore.QTimer, QUrl=QtCore.QUrl,
            qInstallMessageHandler=QtCore.qInstallMessageHandler,
            QGuiApplication=QtGui.QGuiApplication, QIcon=QtGui.QIcon,
            QPalette=QtGui.QPalette, QColor=QtGui.QColor,
            QQmlApplicationEngine=QtQml.QQmlApplicationEngine,
            QQuickStyle=QtQuickControls2.QQuickStyle)
    except ImportError as exc:
        errors.append(f"PyQt6: {exc}")
    raise QtMissing(INSTALL_HINT + "\n(" + "; ".join(errors) + ")")


class _Namespace:
    def __init__(self, **values):
        self.__dict__.update(values)


def build_palette(qt, colors=None):
    """Dark GravaStar palette for the parts Qt draws itself (scroll bars, tool tips).

    Every control of the settings UI paints itself from GsTheme.js; this only keeps
    the rest from showing up in the desktop's light colours. Never fatal.
    """
    colors = colors or core.GS_COLORS
    palette = qt.QPalette()
    for role_name, color_name in core.QT_PALETTE_ROLES:
        palette.setColor(getattr(qt.QPalette.ColorRole, role_name), qt.QColor(colors[color_name]))
    for role_name, color_name in core.QT_DISABLED_ROLES:
        palette.setColor(qt.QPalette.ColorGroup.Disabled, getattr(qt.QPalette.ColorRole, role_name),
                         qt.QColor(colors[color_name]))
    return palette


def build_bridge_class(qt):
    """The QML-facing object. Defined late because the decorators need the bindings."""

    class Bridge(qt.QObject):
        jobFinished = qt.Signal(int, str, str)       # job id, stdout, stderr
        cacheLine = qt.Signal(str)                   # `--cached` text, every poll
        raiseRequested = qt.Signal()                 # a second launch wants this window
        daemonProblemChanged = qt.Signal()
        languageChanged = qt.Signal()                # interface language (ui.json) changed

        def __init__(self, daemon=None, parent=None):
            super().__init__(parent)
            self._daemon = daemon or core.find_daemon()
            self._problem = ""
            self._language = core.read_language()
            self._timer = qt.QTimer(self)
            self._timer.setInterval(CACHE_POLL_MS)
            self._timer.timeout.connect(self._poll_cache)

        @qt.Property(str, notify=daemonProblemChanged)
        def daemonProblem(self):
            return self._problem

        @qt.Property(str, notify=languageChanged)
        def language(self):
            return self._language

        def _set_language(self, code):
            if code != self._language:
                self._language = code
                self.languageChanged.emit()

        def _set_problem(self, text):
            if text != self._problem:
                self._problem = text
                self.daemonProblemChanged.emit()

        @qt.Slot(int, str)
        def run(self, job_id, args):
            def work():
                out, err = core.run_daemon(args, daemon=self._daemon)
                self.jobFinished.emit(job_id, out, err)
            threading.Thread(target=work, daemon=True).start()

        def start(self):
            """Begin cache polling and check the daemon in the background."""
            self._timer.start()
            self._poll_cache()

            def check():
                ok, message, _info = core.check_daemon(self._daemon)
                self._set_problem("" if ok else message)
            threading.Thread(target=check, daemon=True).start()

        def _poll_cache(self):
            self.cacheLine.emit(core.read_cache_line())
            self._set_language(core.read_language())      # follows the widget / daemon CLI
            if core.consume_raise_request():
                self.raiseRequested.emit()

    return Bridge


def make_message_handler(sink):
    """Qt message handler that logs to a file and to a list/stream."""
    def handler(_mode, _context, message):
        line = f"{time.strftime('%H:%M:%S')} {message}"
        sink(line)
    return handler


def run_app(qt, qml_dir, check=False):
    messages = []
    log_stream = None
    if not check:
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            log_stream = open(LOG_FILE, "w", encoding="utf-8")
        except OSError:
            log_stream = None

    def sink(line):
        messages.append(line)
        print(line, file=sys.stderr)
        if log_stream:
            log_stream.write(line + "\n")
            log_stream.flush()

    qt.qInstallMessageHandler(make_message_handler(sink))

    app = qt.QGuiApplication(sys.argv[:1])
    try:
        app.setPalette(build_palette(qt))
    except Exception as exc:          # a palette problem must never keep the window from opening
        print(f"Dark palette not applied: {exc}", file=sys.stderr)
    app.setApplicationName(APP_ID)
    app.setApplicationVersion(core.APP_VERSION)
    try:
        app.setDesktopFileName(APP_ID)
    except AttributeError:
        pass
    icon = qt.QIcon.fromTheme(APP_ID)
    if icon.isNull() and (HERE / f"{APP_ID}.svg").is_file():
        icon = qt.QIcon(str(HERE / f"{APP_ID}.svg"))
    app.setWindowIcon(icon)

    bridge = build_bridge_class(qt)()
    engine = qt.QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", bridge)
    main_qml = Path(qml_dir) / "Main.qml"
    engine.load(qt.QUrl.fromLocalFile(str(main_qml)))
    roots = engine.rootObjects()
    if not roots:
        print("ERROR: the QML window could not be loaded.", file=sys.stderr)
        return 1, messages

    if check:
        return self_test(qt, app, bridge, roots[0], messages), messages

    bridge.start()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGUSR1, core.request_raise)
    return app.exec(), messages


def pump(app, seconds, until=None):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        if until and until():
            return True
        time.sleep(0.01)
    return until() if until else True


def self_test(qt, app, bridge, window, messages):
    """Exercise the Python <-> QML paths. Returns a process exit code."""
    problems = []
    pump(app, 0.5)

    # 1. cache line -> QML handler -> model properties
    root = window.findChild(qt.QObject, "appRoot")
    if root is None:
        problems.append("the appRoot object was not found in QML")
    else:
        bridge.cacheLine.emit(SAMPLE_CACHE_LINE)
        ok = pump(app, 3.0, lambda: root.property("connected") is True)
        got = {k: root.property(k) for k in ("connected", "batteryText", "dpiText", "currentMid")}
        expected = {"connected": True, "batteryText": "87%", "dpiText": "1600", "currentMid": "01"}
        print(f"Cache → QML: {got}")
        if not ok or got != expected:
            problems.append(f"cache → QML: expected {expected}, got {got}")

    # 1b. language: backend -> QML model -> translated window title (loads I18n.js in real Qt)
    if root is not None:
        titles = {"en": "GravaStar — Mouse settings", "pl": "GravaStar — Ustawienia myszy"}
        for code in ("pl", "en"):
            bridge._set_language(code)
            if not pump(app, 3.0, lambda: window.property("title") == titles[code]):
                problems.append(f"language {code}: the window title is {window.property('title')!r}, "
                                f"expected {titles[code]!r}")
                break
        print(f"Language → QML: {window.property('title')}")

    # 2. QML-side command path: Python worker -> signal back
    results = []
    bridge.jobFinished.connect(lambda i, out, err: results.append((i, out, err)))
    bridge.run(-1, "--version")
    if pump(app, 10.0, lambda: bool(results)):
        _i, out, err = results[0]
        print(f"Daemon command: {out.strip() or err.strip()}")
        if not out.strip():
            problems.append(f"the daemon did not answer --version: {err.strip()}")
    else:
        problems.append("the --version command did not finish within 10 s")

    bad = [m for m in messages if any(tag in m for tag in (
        "ReferenceError", "TypeError", "is not a type", "Unable to assign",
        "Cannot assign", "is not defined", "Binding loop", "not installed",
        "module \"", "Error"))]
    if bad:
        problems.append("QML warnings:\n    " + "\n    ".join(bad[:15]))

    if problems:
        print("Self-test FAILED:")
        for item in problems:
            print("  -", item)
        return 1
    print("QML self-test: OK")
    return 0


def find_qml_dir(explicit=None):
    for candidate in ([Path(explicit)] if explicit else []) + [HERE / "qml"]:
        if (candidate / "Main.qml").is_file():
            return candidate
    return None


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="gravastar-settings",
                                     description="Ustawienia myszy GravaStar (Qt/QML).")
    parser.add_argument("--check", action="store_true",
                        help="self-test: load the QML without a window and check the connection to the daemon")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--style", help="Qt Quick Controls style (Fusion by default)")
    parser.add_argument("--qml-dir", help="katalog z Main.qml (do rozwoju)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"gravastar-settings {core.APP_VERSION}")
        return 0

    qml_dir = find_qml_dir(args.qml_dir)
    if qml_dir is None:
        print("ERROR: qml/Main.qml was not found next to the program.", file=sys.stderr)
        return 1

    daemon_ok = True
    if args.check:
        daemon_ok, lines = core.bridge_self_test()
        print("\n".join(lines))
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # Fusion exists in every Qt 6 build and follows the system palette; KDE's own
    # style is only used when the user asks for it (--style / QT_QUICK_CONTROLS_STYLE).
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", args.style or "Fusion")
    if args.style:
        os.environ["QT_QUICK_CONTROLS_STYLE"] = args.style

    instance_lock = None
    if not args.check:
        instance_lock, running_pid = core.acquire_instance()
        if instance_lock is None and running_pid is not None:
            if core.ask_running_instance_to_raise(running_pid):
                print("The settings app is already running — bringing its window forward.")
                return 0
    try:
        qt = load_qt()
    except QtMissing as exc:
        print(exc, file=sys.stderr)
        return 3
    if args.check:
        print(f"Qt: {qt.name}")
    code, _messages = run_app(qt, qml_dir, check=args.check)
    # `instance_lock` is a plain file descriptor: it stays open (and locked) until exit.
    return code or (0 if daemon_ok else 1)


if __name__ == "__main__":
    sys.exit(main())
