"""Qt-free core of the GravaStar settings app.

Everything that can be tested without a display lives here: locating the daemon,
running its commands (always without a shell, only from an allow-list), reading the
cache and checking that the daemon speaks a compatible API version. The Qt layer in
`gravastar_settings.py` only forwards these calls to QML.
"""
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
from pathlib import Path

APP_VERSION = "2.7.1"
MIN_API = 2                      # oldest daemon API this app understands
CACHE_FILE = Path.home() / ".cache" / "gravastar-battery" / "state.txt"
INSTANCE_LOCK = Path.home() / ".cache" / "gravastar-battery" / "settings.lock"
LANGUAGE_FILE = Path.home() / ".config" / "gravastar-battery" / "ui.json"
DEFAULT_LANGUAGE = "en"
LANGUAGE_CODE = re.compile(r"^[a-z]{2,8}(?:-[A-Za-z0-9]{1,8})?$")
COMMAND_TIMEOUT = 85.0           # QML watchdog fires at 90 s

# Palette of the settings UI. The QML side keeps the same values in GsTheme.js
# (tests/test_gs_style.py compares them); here they colour what QML does not draw
# itself: scroll bars, tool tips and the system parts of the window.
GS_COLORS = {
    "bg0": "#0a0b0d", "bg1": "#111316", "bg2": "#181b1f", "bg3": "#21252a",
    "line": "#2b3036", "lineStrong": "#3d444c",
    "text": "#e9ebee", "muted": "#9ba2ab", "dim": "#646b74",
    "accent": "#f2b42b", "accentHi": "#ffc84a", "accentLow": "#9a741c",
    "accentFill": "#26f2b42b", "accentOn": "#16120a",
    "positive": "#79d98c", "negative": "#ff6b5c", "negativeFill": "#26ff6b5c", "scrim": "#d90a0b0d",
}

# QPalette role -> palette name. Only opaque colours: Qt palettes have no use for alpha here.
QT_PALETTE_ROLES = (
    ("Window", "bg0"), ("WindowText", "text"), ("Base", "bg0"), ("AlternateBase", "bg1"),
    ("Text", "text"), ("Button", "bg2"), ("ButtonText", "text"), ("BrightText", "accentHi"),
    ("ToolTipBase", "bg3"), ("ToolTipText", "text"), ("Highlight", "accent"),
    ("HighlightedText", "accentOn"), ("PlaceholderText", "dim"), ("Link", "accent"),
    ("Light", "bg3"), ("Midlight", "line"), ("Mid", "lineStrong"), ("Dark", "bg1"),
    ("Shadow", "bg0"),
)
QT_DISABLED_ROLES = (("WindowText", "dim"), ("Text", "dim"), ("ButtonText", "dim"))

# Sub-commands QML may start. Anything else is refused, whatever the arguments are.
ALLOWED_COMMANDS = frozenset({
    "--set", "--buttons", "--macro-lib", "--macro-lib-save", "--macro-lib-delete",
    "--macro-check", "--api", "--version", "--json", "--cached", "--language", "--set-language",
    "--pictures",
})


def find_daemon(environ=None, here=None):
    """Path of the `gravastar-battery` executable, or None."""
    environ = os.environ if environ is None else environ
    override = environ.get("GRAVASTAR_DAEMON")
    if override:
        return override if Path(override).is_file() else None
    candidates = [Path("/usr/local/bin/gravastar-battery")]
    found = shutil.which("gravastar-battery")
    if found:
        candidates.append(Path(found))
    here = Path(__file__).resolve().parent if here is None else Path(here)
    candidates.append(here.parent / "gravastar-battery")          # source checkout
    candidates.append(here / "gravastar-battery")
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def split_arguments(text):
    """Split a command string from QML into argv, or raise ValueError."""
    try:
        argv = shlex.split(text)
    except ValueError as exc:
        raise ValueError(f"niepoprawne argumenty: {exc}") from exc
    if not argv:
        raise ValueError("puste polecenie")
    if argv[0] not in ALLOWED_COMMANDS:
        raise ValueError(f"niedozwolone polecenie: {argv[0]}")
    if any("\x00" in part for part in argv):
        raise ValueError("niepoprawny znak w argumencie")
    return argv


def run_daemon(text, daemon=None, timeout=COMMAND_TIMEOUT):
    """Run one daemon command. Returns (stdout, stderr); never raises."""
    daemon = daemon or find_daemon()
    if not daemon:
        return "", "ERR gravastar-battery was not found (run install.sh)."
    try:
        argv = split_arguments(text)
    except ValueError as exc:
        return "", f"ERR {exc}"
    try:
        done = subprocess.run(
            [daemon] + argv, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return "", "ERR Timed out waiting for the daemon's reply."
    except OSError as exc:
        return "", f"ERR Cannot start the daemon: {exc}"
    return done.stdout, done.stderr


def read_cache_line(cache_file=None):
    """Same text as `gravastar-battery --cached`: the cache line or 'ERR no-cache'."""
    try:
        value = (cache_file or CACHE_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        value = ""
    return value or "ERR no-cache"


def read_language(language_file=None):
    """Interface language chosen in the widget/app (`ui.json`, written by the daemon CLI).

    Anything unreadable or odd falls back to English; QML ignores codes it has no table for."""
    try:
        data = json.loads((language_file or LANGUAGE_FILE).read_text(encoding="utf-8"))
        code = data.get("language")
    except (OSError, ValueError, AttributeError):
        return DEFAULT_LANGUAGE
    return code if isinstance(code, str) and LANGUAGE_CODE.match(code) else DEFAULT_LANGUAGE


def check_daemon(daemon=None, runner=run_daemon):
    """Compatibility check. Returns (ok, message, info_dict_or_None)."""
    daemon = daemon or find_daemon()
    if not daemon:
        return False, "gravastar-battery was not found. Run install.sh.", None
    out, err = runner("--api", daemon=daemon, timeout=10.0)
    text = out.strip()
    old_daemon = ("The installed daemon is older than 2.0 (it does not know --api). "
                  "Run install.sh again.")
    if not text:
        return False, old_daemon, None
    try:
        info = json.loads(text.splitlines()[0])
    except ValueError:
        # A pre-2.0 daemon ignores --api and prints something else (or nothing).
        return False, old_daemon, None
    try:
        api = int(info["api"])
    except (KeyError, TypeError, ValueError):
        return False, "The daemon returned an unintelligible reply to --api.", None
    if api < MIN_API:
        return False, "The daemon's API is older than this app needs. Run install.sh again.", info
    return True, "", info


def bridge_self_test(daemon=None):
    """Lines for `gravastar-settings --check` that do not need Qt."""
    daemon = daemon or find_daemon()
    lines = [f"Settings app {APP_VERSION}",
             f"Daemon: {daemon or 'NOT FOUND'}"]
    ok, message, info = check_daemon(daemon)
    if info:
        lines.append(f"Daemon API: {info.get('api')} (version {info.get('version')}, "
                     f"language {info.get('language', '?')})")
    lines.append("Daemon compatibility: OK" if ok else f"Daemon compatibility: ERROR — {message}")
    lines.append(f"Cache: {read_cache_line()[:60]}")
    return ok, lines


# ---- one settings window at a time -----------------------------------------------------
# The widget's gear starts the app every time it is clicked. The first instance holds a
# lock; later ones ask it (SIGUSR1) to come to the front and exit.

_raise_requested = False


def acquire_instance(lock_path=None):
    """Try to become the only window. Returns (fd, None) when we are first, (None, pid)
    when another instance runs, (None, None) when that cannot be decided (start anyway)."""
    path = Path(lock_path) if lock_path else INSTANCE_LOCK
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        return None, None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        try:
            text = os.pread(fd, 32, 0).decode("ascii", errors="ignore").strip()
            pid = int(text) if text.isdigit() else None
        except OSError:
            pid = None
        os.close(fd)
        return None, pid
    except OSError:
        os.close(fd)
        return None, None
    try:
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"{os.getpid()}\n".encode("ascii"), 0)
    except OSError:
        pass
    return fd, None


def is_settings_process(pid):
    """True when `pid` is a running gravastar settings app (guards against a stale pid)."""
    try:
        cmdline = Path(f"/proc/{int(pid)}/cmdline").read_bytes()
    except (OSError, ValueError):
        return False
    return b"gravastar_settings" in cmdline


def ask_running_instance_to_raise(pid):
    if not pid or not is_settings_process(pid):
        return False
    try:
        os.kill(int(pid), signal.SIGUSR1)
    except OSError:
        return False
    return True


def request_raise(_signum=None, _frame=None):
    """SIGUSR1 handler: only sets a flag; the Qt timer picks it up on the main thread."""
    global _raise_requested
    _raise_requested = True


def consume_raise_request():
    global _raise_requested
    requested, _raise_requested = _raise_requested, False
    return requested
