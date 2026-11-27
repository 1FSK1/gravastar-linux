#!/usr/bin/python3
"""GravaStar tray icon — battery and DPI in the notification area of any desktop (v2.6.0).

KDE Plasma has the widget; everywhere else (GNOME with the AppIndicator extension, XFCE, Cinnamon,
MATE, LXQt, ...) this small program does the same job: the icon shows the battery percentage in a
colour that follows the charge, the tooltip lists model, battery and DPI, a click opens the settings
app. It only reads ~/.cache/gravastar-battery/state.txt (written by the monitor service) and never
talks to the receiver itself.

Works with PySide6 or PyQt6 (whichever is installed); it needs the QtWidgets module for the tray.
`--check` draws every icon offscreen and exits.
"""
import argparse
import os
import signal
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import settings_core as core  # noqa: E402
import tray_core  # noqa: E402

APP_ID = "gravastar-tray"
TRAY_LOCK = Path.home() / ".cache" / "gravastar-battery" / "tray.lock"
REFRESH_MS = 1000          # the cache file is tiny and read in-process
TRAY_RETRY_MS = 3000       # the panel may not be ready yet when the tray starts at login
ICON_SIZE = 64
SAMPLE_LINES = (
    "87 0 4012 01 F548 1600 2", "15 1 3700 02 F548 800 1", "7 0 3300 05 F548 3200 1", "ERR no-cache",
)
INSTALL_HINT = ("Neither PySide6 nor PyQt6 (with QtWidgets) is installed. Install one of them with your package manager, e.g.\n"
                "  Fedora: python3-pyside6   Debian/Ubuntu: python3-pyside6.qtquickcontrols2 (and .qtwidgets)\n"
                "  Arch: pyside6   openSUSE: python313-pyside6 (the number follows your Python)\n"
                "or run ./install.sh again, it does that for you.")


class QtMissing(RuntimeError):
    pass


class _Namespace:
    def __init__(self, **values):
        self.__dict__.update(values)


def load_qt():
    """Qt names used by the tray, from PySide6 or PyQt6."""
    errors = []
    for name in ("PySide6", "PyQt6"):
        try:
            module = __import__(name, fromlist=["QtCore", "QtGui", "QtWidgets"])
            QtCore, QtGui, QtWidgets = module.QtCore, module.QtGui, module.QtWidgets
        except ImportError as exc:
            errors.append(f"{name}: {exc}")
            continue
        return _Namespace(
            name=name, Qt=QtCore.Qt, QTimer=QtCore.QTimer, QRectF=QtCore.QRectF, QPointF=QtCore.QPointF,
            QApplication=QtWidgets.QApplication, QSystemTrayIcon=QtWidgets.QSystemTrayIcon,
            QMenu=QtWidgets.QMenu, QAction=QtGui.QAction, QIcon=QtGui.QIcon, QPixmap=QtGui.QPixmap,
            QPainter=QtGui.QPainter, QColor=QtGui.QColor, QFont=QtGui.QFont, QPen=QtGui.QPen,
            QBrush=QtGui.QBrush, QPolygonF=QtGui.QPolygonF, QTextOption=QtGui.QTextOption)
    raise QtMissing(INSTALL_HINT + "\n(" + "; ".join(errors) + ")")


def colour(qt, name):
    return qt.QColor(core.GS_COLORS[name])


def draw_icon(qt, status, size=ICON_SIZE):
    """A dark plate with the battery percentage, coloured by level; a small bolt while charging."""
    pixmap = qt.QPixmap(size, size)
    pixmap.fill(qt.Qt.GlobalColor.transparent)
    painter = qt.QPainter(pixmap)
    try:
        painter.setRenderHint(qt.QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(qt.QPainter.RenderHint.TextAntialiasing, True)
        accent = colour(qt, tray_core.LEVEL_COLORS[status.level])
        border = size / 14
        plate = qt.QRectF(border / 2 + 1, border / 2 + 1, size - border - 2, size - border - 2)
        pen = qt.QPen(accent)
        pen.setWidthF(border)
        painter.setPen(pen)
        painter.setBrush(qt.QBrush(colour(qt, "bg1")))
        painter.drawRoundedRect(plate, size / 5, size / 5)

        text = status.icon_text
        font = qt.QFont()
        font.setBold(True)
        font.setPixelSize(int(size * (0.60 if len(text) <= 2 else 0.44)))
        painter.setFont(font)
        painter.setPen(qt.QPen(accent))
        painter.drawText(plate, text, qt.QTextOption(qt.Qt.AlignmentFlag.AlignCenter))

        if status.charging:
            u = size / 100.0
            bolt = qt.QPolygonF([qt.QPointF(x * u, y * u) for x, y in (
                (70, 4), (50, 34), (62, 34), (54, 62), (86, 26), (72, 26), (80, 4))])
            painter.setPen(qt.QPen(colour(qt, "bg0")))
            painter.setBrush(qt.QBrush(colour(qt, "positive")))
            painter.drawPolygon(bolt)
    finally:
        painter.end()
    return qt.QIcon(pixmap)


def start_settings():
    """Open (or raise) the settings app. Returns True when it was started."""
    command = tray_core.settings_command()
    if not command:
        print("The settings app was not found.", file=sys.stderr)
        return False
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        print(f"Cannot start the settings app: {exc}", file=sys.stderr)
        return False
    return True


class TrayController:
    def __init__(self, qt, app):
        self.qt = qt
        self.app = app
        self.shown = None                     # (status, language) currently displayed
        self.tray = qt.QSystemTrayIcon()
        self.menu = qt.QMenu()
        self.header = [qt.QAction("", self.menu) for _ in range(3)]
        for action in self.header:
            action.setEnabled(False)
            self.menu.addAction(action)
        self.menu.addSeparator()
        self.open_action = qt.QAction("", self.menu)
        self.open_action.triggered.connect(lambda *_: start_settings())
        self.menu.addAction(self.open_action)
        self.quit_action = qt.QAction("", self.menu)
        self.quit_action.triggered.connect(lambda *_: app.quit())
        self.menu.addAction(self.quit_action)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_activated)

        self.refresh()
        self.timer = qt.QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(REFRESH_MS)
        self.retry = qt.QTimer()
        self.retry.timeout.connect(self.ensure_visible)
        self.retry.start(TRAY_RETRY_MS)
        self.ensure_visible()

    def on_activated(self, reason):
        if reason == self.qt.QSystemTrayIcon.ActivationReason.Trigger:
            start_settings()

    def ensure_visible(self):
        """Show the icon as soon as the desktop has a notification area (it may start later)."""
        if not self.tray.isVisible() and self.qt.QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def refresh(self):
        status = tray_core.parse_status(core.read_cache_line())
        language = core.read_language()
        if (status, language) == self.shown:
            return
        self.shown = (status, language)
        self.tray.setIcon(draw_icon(self.qt, status))
        self.tray.setToolTip(status.tooltip(language))
        lines = status.lines(language)
        for index, action in enumerate(self.header):
            action.setText(lines[index] if index < len(lines) else "")
            action.setVisible(index < len(lines))
        self.open_action.setText(tray_core.tr(language, "Open settings"))
        self.quit_action.setText(tray_core.tr(language, "Quit"))


def self_test(qt):
    """Draw every icon and read the cache once; no desktop needed."""
    problems = []
    for line in SAMPLE_LINES:
        status = tray_core.parse_status(line)
        icon = draw_icon(qt, status)
        if icon.isNull() or icon.pixmap(ICON_SIZE, ICON_SIZE).isNull():
            problems.append(f"icon for {line!r} is empty")
    print("OK: icons drawn" if not problems else "PROBLEM: " + "; ".join(problems))
    print("Tray available on this desktop: "
          + ("yes" if qt.QSystemTrayIcon.isSystemTrayAvailable() else "no (the icon waits for one)"))
    return 0 if not problems else 1


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="gravastar-tray",
                                     description="GravaStar: battery and DPI in the notification area.")
    parser.add_argument("--check", action="store_true", help="draw the icons offscreen and exit")
    parser.add_argument("--version", action="store_true")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"gravastar-tray {core.APP_VERSION}")
        return 0
    if args.check:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    lock = None
    if not args.check:
        lock, running_pid = core.acquire_instance(TRAY_LOCK)
        if lock is None and running_pid is not None:
            print("The tray icon is already running.")
            return 0
    try:
        qt = load_qt()
    except QtMissing as exc:
        print(exc, file=sys.stderr)
        return 3
    app = qt.QApplication(sys.argv[:1])
    app.setApplicationName(APP_ID)
    app.setApplicationVersion(core.APP_VERSION)
    app.setQuitOnLastWindowClosed(False)
    try:
        app.setDesktopFileName(APP_ID)
    except AttributeError:
        pass
    if args.check:
        return self_test(qt)
    controller = TrayController(qt, app)          # noqa: F841 - must stay alive for the event loop
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    # `lock` is a plain file descriptor: it stays open (and locked) until exit.
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
