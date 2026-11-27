"""Qt-free part of the GravaStar tray icon (v2.6.0).

Everything the icon has to decide, without Qt: what the cache line means, what the icon and the
tooltip say, in which language, and how the settings app is started. `gravastar_tray.py` only draws
that and puts it into the notification area, so this module can be tested without a desktop.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

# Same names as the daemon's MODEL_NAMES and the widget's profile table (tests keep them equal).
MODEL_NAMES = {
    1: "GravaStar M1",
    2: "GravaStar M2",
    3: "GravaStar X PRO",
    4: "GravaStar X",
    5: "GravaStar X AIR",
}
LOW_BATTERY_PERCENT = 20
CRITICAL_BATTERY_PERCENT = 10

# Colour of the icon per battery level, as names from settings_core.GS_COLORS.
LEVEL_COLORS = {
    "ok": "positive",
    "charging": "positive",
    "low": "accent",
    "critical": "negative",
    "disconnected": "dim",
}

# Polish texts, keyed by the English wording. The ones the widget also shows must read the same
# (tests compare them with I18n.js and with the daemon's catalogue).
TEXTS_PL = {
    "Battery: {pct}%": "Bateria: {pct}%",
    "DPI: {dpi}": "DPI: {dpi}",
    "charging": "ładowanie",
    "Not connected": "Brak połączenia",
    "Open settings": "Otwórz ustawienia",
    "Quit": "Zakończ",
}


def tr(language, message, **fields):
    """`message` in `language` (Polish or the English source text), with {placeholders} filled."""
    text = TEXTS_PL.get(message, message) if language == "pl" else message
    try:
        return text.format(**fields) if fields else text
    except (KeyError, IndexError, ValueError):
        return message.format(**fields) if fields else message


@dataclass(frozen=True)
class TrayStatus:
    connected: bool = False
    model: str = "GravaStar Mouse"
    percentage: "int | None" = None
    charging: bool = False
    dpi: "int | None" = None

    @property
    def level(self):
        if not self.connected:
            return "disconnected"
        if self.charging:
            return "charging"
        if self.percentage <= CRITICAL_BATTERY_PERCENT:
            return "critical"
        if self.percentage <= LOW_BATTERY_PERCENT:
            return "low"
        return "ok"

    @property
    def icon_text(self):
        """The number drawn into the icon: the percentage, or dashes without a mouse."""
        return str(self.percentage) if self.connected else "--"

    def lines(self, language):
        """Model, battery and DPI as text lines (the tooltip, and the head of the menu)."""
        if not self.connected:
            return [self.model, tr(language, "Not connected")]
        battery = tr(language, "Battery: {pct}%", pct=self.percentage)
        if self.charging:
            battery += " (" + tr(language, "charging") + ")"
        result = [self.model, battery]
        if self.dpi is not None:
            result.append(tr(language, "DPI: {dpi}", dpi=self.dpi))
        return result

    def tooltip(self, language):
        return "\n".join(self.lines(language))


def _number(token):
    return int(token) if token.isdigit() else None


def parse_status(line):
    """TrayStatus from a cache line ("87 0 4012 01 F548 1600 …"). Anything odd means 'no mouse'."""
    tokens = (line or "").split()
    if len(tokens) < 6 or tokens[0] == "ERR":
        return TrayStatus()
    percentage = _number(tokens[0])
    if percentage is None or not 0 <= percentage <= 100:
        return TrayStatus()
    try:
        mid = int(tokens[3], 16)
    except ValueError:
        mid = None
    model = MODEL_NAMES.get(mid) or (f"GravaStar Mouse (MID {mid:02x})" if mid is not None else "GravaStar Mouse")
    return TrayStatus(connected=True, model=model, percentage=percentage,
                      charging=tokens[1] == "1", dpi=_number(tokens[5]))


def settings_command(here=None, python=None, which=None):
    """Command line that opens the settings app, or None when it cannot be found.

    The app next to this file is started with the interpreter that runs the tray (so a private
    PySide6 environment is used for both); otherwise a `gravastar-settings` launcher on PATH."""
    here = Path(__file__).resolve().parent if here is None else Path(here)
    python = python or sys.executable
    script = here / "gravastar_settings.py"
    if script.is_file():
        return [python, str(script)]
    import shutil
    launcher = (which or shutil.which)("gravastar-settings")
    return [launcher] if launcher else None
