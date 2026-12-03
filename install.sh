#!/usr/bin/env bash
# GravaStar — installer for any Linux desktop (v2.7.1).
#
# Double-click it (or Zainstaluj-GravaStar.desktop): it opens a terminal window by itself, asks for
# your password once and installs everything that fits your system:
#   - the monitor service (every Linux with Python 3; systemd user service, or XDG autostart without systemd),
#   - the udev rule that lets you use the receiver without root,
#   - the settings app and the tray icon (Qt 6: from your distribution's packages, or a private PySide6),
#   - the Plasma 6 widget (only when KDE Plasma 6 is present).
#
#   ./install.sh                   install or update
#   ./install.sh --uninstall       remove it again (your settings and button backups are kept)
#   ./install.sh --dry-run         only show what would be done
#   ./install.sh --help            all options
set -uo pipefail
shopt -u patsub_replacement 2>/dev/null || true

SELF="${BASH_SOURCE[0]:-$0}"
HERE="$(cd "$(dirname "$SELF")" && pwd)"
SELF_PATH="$HERE/$(basename "$SELF")"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$HERE/gravastar-battery" 2>/dev/null | head -n 1)"
VERSION="${VERSION:-?}"

# ----------------------------------------------------------------------------- language and output
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in pl*) PL=1 ;; *) PL=0 ;; esac
say()  { if [ "$PL" = 1 ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
step() { printf '\n'; if [ "$PL" = 1 ]; then printf '==> %s\n' "$1"; else printf '==> %s\n' "$2"; fi; }
warn() { if [ "$PL" = 1 ]; then printf 'UWAGA: %s\n' "$1" >&2; else printf 'WARNING: %s\n' "$2" >&2; fi; }
die()  { if [ "$PL" = 1 ]; then printf 'BŁĄD: %s\n' "$1" >&2; else printf 'ERROR: %s\n' "$2" >&2; fi; exit 1; }

usage() {
    cat <<'EOF'
GravaStar installer

  ./install.sh [options]

  --uninstall           remove GravaStar (settings and button backups in ~/.config are kept)
  --dry-run             show what would be done, change nothing
  --yes, -y             do not ask questions, take the default answers
  --no-widget           do not install the Plasma 6 widget
  --no-tray             do not install the tray icon
  --no-app              no settings app and no tray icon (service and widget only)
  --tray-autostart      start the tray icon at login (default: yes, except on KDE Plasma with the widget)
  --no-tray-autostart   do not start the tray icon at login
  --skip-qt-install     never install Qt packages (say what is missing instead)
  --pip                 get Qt from PyPI (private PySide6) instead of the distribution
  --restart-plasma      restart plasmashell at the end without asking
  -h, --help            this text
EOF
}

# ----------------------------------------------------------------------------- options
DRY=0; UNINSTALL=0; ASSUME_YES=0
WANT_WIDGET=1; WANT_APP=1; WANT_TRAY=1
TRAY_AUTOSTART=auto; INSTALL_QT=1; FORCE_PIP=0; RESTART_PLASMA=ask
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY=1 ;;
        --uninstall) UNINSTALL=1 ;;
        --yes|-y) ASSUME_YES=1 ;;
        --no-widget) WANT_WIDGET=0 ;;
        --no-tray) WANT_TRAY=0 ;;
        --no-app) WANT_APP=0; WANT_TRAY=0 ;;
        --tray-autostart) TRAY_AUTOSTART=yes ;;
        --no-tray-autostart) TRAY_AUTOSTART=no ;;
        --skip-qt-install) INSTALL_QT=0 ;;
        --pip) FORCE_PIP=1 ;;
        --restart-plasma) RESTART_PLASMA=yes ;;
        -h|--help) usage; exit 0 ;;
        *) printf 'Unknown option: %s\n\n' "$arg" >&2; usage >&2; exit 2 ;;
    esac
done

# ----------------------------------------------------------------------------- double click: open a terminal
pause_at_end() {
    if [ "${GRAVASTAR_PAUSE:-}" = 1 ]; then
        printf '\n'
        if [ "$PL" = 1 ]; then printf 'Naciśnij Enter, aby zamknąć to okno... '
        else printf 'Press Enter to close this window... '; fi
        read -r _ || true
        printf '\n'
    fi
}

relaunch_in_terminal() {
    if [ -t 0 ] || [ -t 1 ]; then return 0; fi      # already in a terminal (also when piped through tee)
    [ "${GRAVASTAR_IN_TERMINAL:-}" = 1 ] && return 0
    [ "$DRY" = 1 ] && return 0
    local inner=(env GRAVASTAR_IN_TERMINAL=1 GRAVASTAR_PAUSE=1 bash "$SELF_PATH" "$@")
    local term as_string
    as_string="$(printf '%q ' "${inner[@]}")"
    for term in x-terminal-emulator konsole gnome-terminal kgx gnome-console xfce4-terminal mate-terminal \
                lxterminal tilix terminator alacritty kitty foot wezterm xterm; do
        command -v "$term" >/dev/null 2>&1 || continue
        case "$term" in
            gnome-terminal)                  exec "$term" -- "${inner[@]}" ;;
            kgx|gnome-console|tilix)         exec "$term" -e "$as_string" ;;
            xfce4-terminal|mate-terminal|terminator) exec "$term" -x "${inner[@]}" ;;
            kitty|foot)                      exec "$term" "${inner[@]}" ;;
            wezterm)                         exec "$term" start -- "${inner[@]}" ;;
            *)                               exec "$term" -e "${inner[@]}" ;;
        esac
    done
    local text_pl="Nie znaleziono emulatora terminala. Otwórz terminal w tym folderze i uruchom: ./install.sh"
    local text_en="No terminal emulator found. Open a terminal in this folder and run: ./install.sh"
    local text="$text_en"; [ "$PL" = 1 ] && text="$text_pl"
    if command -v zenity >/dev/null 2>&1; then zenity --error --text="$text" 2>/dev/null
    elif command -v kdialog >/dev/null 2>&1; then kdialog --error "$text" 2>/dev/null; fi
    printf '%s\n' "$text" >&2
    exit 1
}
relaunch_in_terminal "$@"

# ----------------------------------------------------------------------------- helpers
run() {
    if [ "$DRY" = 1 ]; then printf '  [dry-run] %s\n' "$*"; return 0; fi
    "$@"
}

confirm() {   # confirm "pl question" "en question" default(y|n)
    local default="$3" answer text hint
    if [ "$ASSUME_YES" = 1 ] || [ "$DRY" = 1 ] || [ ! -t 0 ]; then [ "$default" = y ]; return; fi
    if [ "$PL" = 1 ]; then
        text="$1"; hint="[T/n]"; [ "$default" = n ] && hint="[t/N]"
    else
        text="$2"; hint="[Y/n]"; [ "$default" = n ] && hint="[y/N]"
    fi
    read -r -p "$text $hint " answer || answer=""
    case "${answer:-$default}" in [TtYy]*) return 0 ;; *) return 1 ;; esac
}

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
PREFIX="${GRAVASTAR_PREFIX:-/usr/local}"
UDEV_DIR="${GRAVASTAR_UDEV_DIR:-/etc/udev/rules.d}"
SYSTEM_PYTHON="${GRAVASTAR_SYSTEM_PYTHON:-/usr/bin/python3}"
DAEMON_PATH="$PREFIX/bin/gravastar-battery"
UDEV_RULE="$UDEV_DIR/99-gravastar-mouse.rules"
UNIT_NAME="gravastar-battery-monitor.service"
UNIT_DIR="$CONFIG_HOME/systemd/user"
AUTOSTART_DIR="$CONFIG_HOME/autostart"
APP_DIR="$DATA_HOME/gravastar-settings"
VENV_DIR="$DATA_HOME/gravastar-settings-venv"
BIN_DIR="$HOME/.local/bin"
APPLICATIONS_DIR="$DATA_HOME/applications"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
PLASMOID_ID="org.gravastar.linux.battery"
PLASMOID_DIR="$DATA_HOME/plasma/plasmoids/$PLASMOID_ID"
SETTINGS_LAUNCHER="$BIN_DIR/gravastar-settings"
TRAY_LAUNCHER="$BIN_DIR/gravastar-tray"

# Root actions are collected and run once, so the password is asked for once.
ROOT_STEPS=()
root_add() { ROOT_STEPS+=("$1"); }
q() { printf '%q' "$1"; }

run_root_steps() {
    [ "${#ROOT_STEPS[@]}" -gt 0 ] || return 0
    local script status=0
    script="$(mktemp "${TMPDIR:-/tmp}/gravastar-root.XXXXXX")" || return 1
    { printf '#!/usr/bin/env bash\nset -e\n'; printf '%s\n' "${ROOT_STEPS[@]}"; } > "$script"
    if [ "$DRY" = 1 ]; then
        say "Jako administrator zostałoby wykonane:" "These steps would run as administrator:"
        sed 's/^/    | /' "$script"
        rm -f "$script"
        return 0
    fi
    chmod 644 "$script"
    say "Potrzebne są uprawnienia administratora (hasło zapytane zostanie raz)." \
        "Administrator rights are needed (you will be asked for your password once)."
    if [ "$(id -u)" = 0 ]; then
        bash "$script" || status=$?
    elif command -v sudo >/dev/null 2>&1 && { [ -t 0 ] || sudo -n true 2>/dev/null; }; then
        sudo bash "$script" || status=$?
    elif command -v pkexec >/dev/null 2>&1; then
        pkexec bash "$script" || status=$?
    elif command -v sudo >/dev/null 2>&1; then
        sudo bash "$script" || status=$?
    else
        status=127
    fi
    rm -f "$script"
    return "$status"
}

# ----------------------------------------------------------------------------- the system
OS_RELEASE="${GRAVASTAR_OS_RELEASE:-/etc/os-release}"
os_field() { sed -n "s/^$1=\"\{0,1\}\([^\"]*\)\"\{0,1\}$/\1/p" "$OS_RELEASE" 2>/dev/null | head -n 1; }
OS_ID="$(os_field ID)"; OS_LIKE="$(os_field ID_LIKE)"; OS_NAME="$(os_field PRETTY_NAME)"

detect_pm() {
    if [ -n "${GRAVASTAR_PM:-}" ]; then printf '%s' "$GRAVASTAR_PM"; return; fi
    local family=" $OS_ID $OS_LIKE " candidate
    case "$family" in
        *" fedora "*|*" rhel "*|*" centos "*) candidate="dnf" ;;
        *" debian "*|*" ubuntu "*)            candidate="apt-get" ;;
        *" arch "*)                           candidate="pacman" ;;
        *" suse "*|*" opensuse"*)             candidate="zypper" ;;
        *)                                    candidate="" ;;
    esac
    if [ -z "$candidate" ]; then
        for candidate in dnf apt-get pacman zypper; do command -v "$candidate" >/dev/null 2>&1 && break; candidate=""; done
    fi
    if [ -n "$candidate" ] && command -v "$candidate" >/dev/null 2>&1; then
        case "$candidate" in apt-get) printf 'apt' ;; *) printf '%s' "$candidate" ;; esac
    fi
}

qt_ok() {   # qt_ok PYTHON — can this interpreter run the app and the tray?
    "$1" -c 'import PySide6.QtQml, PySide6.QtQuickControls2, PySide6.QtWidgets' 2>/dev/null ||
        "$1" -c 'import PyQt6.QtQml, PyQt6.QtQuickControls2, PyQt6.QtWidgets' 2>/dev/null
}

qt_packages() {   # distribution packages for Qt 6 + Python bindings
    case "$1" in
        dnf)    echo "python3-pyside6" ;;
        apt)    local p list=""
                for p in python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets python3-pyside6.qtqml \
                         python3-pyside6.qtquick python3-pyside6.qtquickcontrols2 qml6-module-qtquick-controls \
                         qml6-module-qtquick-layouts qml6-module-qtquick-templates qml6-module-qtquick-window \
                         qml6-module-qtqml-workerscript; do
                    if ! command -v apt-cache >/dev/null 2>&1 || apt-cache show "$p" >/dev/null 2>&1; then list="$list $p"; fi
                done
                echo "$list" ;;
        pacman) echo "pyside6 qt6-declarative" ;;
        zypper) "$PYTHON3" -c 'import sys; print("python%d%d-pyside6" % sys.version_info[:2])' ;;
    esac
}

pm_install_command() {   # pm_install_command PM packages...
    local pm="$1"; shift
    case "$pm" in
        dnf)    echo "dnf install -y $*" ;;
        apt)    echo "apt-get update -qq || true"; echo "apt-get install -y $*" ;;
        pacman) echo "pacman -S --needed --noconfirm $*" ;;
        zypper) echo "zypper --non-interactive install $*" ;;
    esac
}

plasma6_available() { command -v kpackagetool6 >/dev/null 2>&1; }
is_kde() { case ":${XDG_CURRENT_DESKTOP:-}:" in *KDE*) return 0 ;; *) return 1 ;; esac; }
systemd_user_ok() { command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; }
have_display() { [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; }

# --- restarting plasmashell -------------------------------------------------------------------
# The old shell needs a moment to quit. Starting the new one before that makes it exit at once (one
# shell per session), which leaves the user without a panel. So: stop, wait until it is really gone,
# start, wait until it is really back, and only then say it worked.
PLASMA_WAIT="${GRAVASTAR_PLASMA_WAIT:-15}"
have_pgrep() { command -v pgrep >/dev/null 2>&1; }
plasma_running() { pgrep -x plasmashell >/dev/null 2>&1; }
wait_plasma() {   # wait_plasma up|down  — wait up to $PLASMA_WAIT seconds
    local want="$1" ticks=$(( PLASMA_WAIT * 5 )) i
    for (( i = 0; i < ticks; i++ )); do
        if plasma_running; then [ "$want" = up ] && return 0
        else [ "$want" = down ] && return 0; fi
        sleep 0.2
    done
    return 1
}
plasma_is_a_user_unit() {   # Plasma 6 started by systemd: plasmashell is plasma-plasmashell.service
    command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet plasma-plasmashell.service 2>/dev/null
}
start_plasma_with() {   # start_plasma_with unit|kstart|direct
    case "$1" in
        unit)   systemctl --user start plasma-plasmashell.service >/dev/null 2>&1 ;;
        kstart) command -v kstart >/dev/null 2>&1 || return 1
                setsid kstart plasmashell >/dev/null 2>&1 < /dev/null & ;;
        direct) command -v plasmashell >/dev/null 2>&1 || return 1
                setsid plasmashell >/dev/null 2>&1 < /dev/null & ;;
    esac
    return 0
}
restart_plasma() {   # returns 0 when plasmashell is running again
    local attempts="kstart direct" attempt
    if plasma_is_a_user_unit; then
        attempts="unit kstart direct"
        say "Zamykam Plasmę (usługa systemd)..." "Stopping Plasma (systemd service)..."
        systemctl --user stop plasma-plasmashell.service >/dev/null 2>&1
    else
        say "Zamykam Plasmę..." "Stopping Plasma..."
        kquitapp6 plasmashell 2>/dev/null
    fi
    if have_pgrep; then
        wait_plasma down || { pkill -x plasmashell 2>/dev/null; wait_plasma down; }
    else
        sleep $(( PLASMA_WAIT / 5 ))
    fi
    rm -rf "$HOME/.cache/plasmashell/qmlcache"
    for attempt in $attempts; do
        say "Uruchamiam Plasmę ($attempt)..." "Starting Plasma ($attempt)..."
        start_plasma_with "$attempt" || continue
        if ! have_pgrep; then sleep $(( PLASMA_WAIT / 5 )); return 0; fi
        wait_plasma up && return 0
    done
    return 1
}

render_desktop() {   # render_desktop template target launcher
    local content
    content="$(<"$1")"
    content="${content//@EXEC@/\"$3\"}"
    if [ "$DRY" = 1 ]; then printf '  [dry-run] write %s (Exec=%s)\n' "$2" "$3"; return 0; fi
    mkdir -p "$(dirname "$2")" && printf '%s\n' "$content" > "$2" && chmod 644 "$2"
}

write_launcher() {   # write_launcher target python script
    if [ "$DRY" = 1 ]; then printf '  [dry-run] write launcher %s (%s %s)\n' "$1" "$2" "$3"; return 0; fi
    mkdir -p "$(dirname "$1")"
    printf '#!/bin/sh\nexec "%s" "%s/%s" "$@"\n' "$2" "$APP_DIR" "$3" > "$1" && chmod 755 "$1"
}

install_qt_with_pip() {   # a private PySide6 in $VENV_DIR; sets APP_PYTHON on success
    say "Tworzę środowisko $VENV_DIR..." "Creating the environment $VENV_DIR..."
    if ! "$PYTHON3" -m venv --system-site-packages "$VENV_DIR" 2>/dev/null; then
        if [ "$PM" = apt ]; then
            ROOT_STEPS=("apt-get install -y python3-venv")
            run_root_steps || true
            "$PYTHON3" -m venv --system-site-packages "$VENV_DIR" 2>/dev/null || true
        fi
    fi
    if [ -x "$VENV_DIR/bin/python" ] && "$VENV_DIR/bin/python" -m pip install --quiet PySide6-Essentials; then
        APP_PYTHON="$VENV_DIR/bin/python"
        return 0
    fi
    warn "Nie udało się pobrać PySide6 z PyPI." "Could not get PySide6 from PyPI."
    return 1
}

# ----------------------------------------------------------------------------- uninstall
uninstall() {
    step "Usuwanie GravaStar $VERSION" "Removing GravaStar $VERSION"
    if systemd_user_ok; then
        run systemctl --user disable --now "$UNIT_NAME" 2>/dev/null || true
    fi
    run pkill -f gravastar_tray.py 2>/dev/null || true
    run rm -f "$UNIT_DIR/$UNIT_NAME" "$AUTOSTART_DIR/gravastar-battery-monitor.desktop" "$AUTOSTART_DIR/gravastar-tray.desktop"
    systemd_user_ok && run systemctl --user daemon-reload
    run rm -rf "$APP_DIR" "$VENV_DIR" "$PLASMOID_DIR"
    run rm -f "$SETTINGS_LAUNCHER" "$TRAY_LAUNCHER" "$APPLICATIONS_DIR/gravastar-settings.desktop" \
        "$APPLICATIONS_DIR/gravastar-tray.desktop" "$ICON_DIR/gravastar-settings.svg"
    run rm -rf "$HOME/.cache/gravastar-battery"
    root_add "rm -f $(q "$DAEMON_PATH") $(q "$UDEV_RULE")"
    root_add "command -v udevadm >/dev/null 2>&1 && udevadm control --reload-rules || true"
    run_root_steps || warn "Nie udało się usunąć plików systemowych (demon i reguła udev)." \
                           "Could not remove the system files (daemon and udev rule)."
    command -v update-desktop-database >/dev/null 2>&1 && run update-desktop-database "$APPLICATIONS_DIR" 2>/dev/null
    say "Gotowe. Ustawienia i kopie przycisków w ~/.config/gravastar-battery zostały zachowane." \
        "Done. Your settings and button backups in ~/.config/gravastar-battery were kept."
}

if [ "$UNINSTALL" = 1 ]; then
    uninstall
    pause_at_end
    exit 0
fi

# ----------------------------------------------------------------------------- install
trap pause_at_end EXIT
step "Instalowanie GravaStar $VERSION" "Installing GravaStar $VERSION"
say "System: ${OS_NAME:-${OS_ID:-nieznany}}" "System: ${OS_NAME:-${OS_ID:-unknown}}"
[ "$DRY" = 1 ] && say "Tryb próbny: nic nie zostanie zmienione." "Dry run: nothing will be changed."

PYTHON3="$(command -v python3 || true)"
[ -n "$PYTHON3" ] || die "Brak python3. Zainstaluj Python 3 (np. sudo dnf/apt install python3) i uruchom ponownie." \
                         "python3 is missing. Install Python 3 (e.g. sudo dnf/apt install python3) and run this again."
"$PYTHON3" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' ||
    die "Potrzebny jest Python 3.8 lub nowszy." "Python 3.8 or newer is required."
for needed in gravastar-battery 99-gravastar-mouse.rules gravastar-battery-monitor.service; do
    [ -f "$HERE/$needed" ] || die "W folderze instalatora brakuje pliku $needed (rozpakuj cały zip)." \
                                  "$needed is missing next to the installer (unpack the whole zip)."
done

PM="$(detect_pm)"
APP_PYTHON="$PYTHON3"

# --- 1. what needs root: packages, daemon, udev rule ------------------------------------------
step "Pakiety i pliki systemowe" "Packages and system files"
NEED_PIP=0
if [ "$WANT_APP" = 1 ]; then
    if [ "$FORCE_PIP" = 1 ]; then
        NEED_PIP=1
        say "Qt zostanie pobrane z PyPI (prywatne PySide6)." "Qt will be fetched from PyPI (private PySide6)."
    elif qt_ok "$PYTHON3"; then
        say "Qt 6 dla Pythona jest już zainstalowane." "Qt 6 for Python is already installed."
    elif [ "$INSTALL_QT" = 0 ]; then
        warn "Brak Qt 6 dla Pythona (PySide6 lub PyQt6) — aplikacja i ikona nie ruszą, dopóki go nie zainstalujesz." \
             "Qt 6 for Python (PySide6 or PyQt6) is missing — the app and the tray icon will not start until you install it."
    elif [ -n "$PM" ]; then
        packages="$(qt_packages "$PM")"
        if [ -n "$packages" ] && confirm "Zainstalować pakiety Qt przez $PM ($packages)?" \
                                          "Install the Qt packages with $PM ($packages)?" y; then
            while IFS= read -r line; do
                root_add "$line || echo 'GravaStar: installing the Qt packages failed' >&2"
            done < <(pm_install_command "$PM" $packages)
        else
            NEED_PIP=1
        fi
    else
        NEED_PIP=1
        say "Nie znaleziono obsługiwanego menedżera pakietów (dnf, apt, pacman, zypper) — użyję prywatnego PySide6 z PyPI." \
            "No supported package manager found (dnf, apt, pacman, zypper) — will use a private PySide6 from PyPI."
    fi
fi

root_add "install -D -m 755 $(q "$HERE/gravastar-battery") $(q "$DAEMON_PATH")"
if [ -x "$SYSTEM_PYTHON" ]; then :; else
    root_add "sed -i '1s|.*|#!$PYTHON3|' $(q "$DAEMON_PATH")"
fi
root_add "install -D -m 644 $(q "$HERE/99-gravastar-mouse.rules") $(q "$UDEV_RULE")"
root_add "if command -v udevadm >/dev/null 2>&1; then udevadm control --reload-rules; udevadm trigger --subsystem-match=hidraw; fi"
if ! run_root_steps; then
    die "Instalacja plików systemowych nie powiodła się (brak uprawnień?). Nic więcej nie zostało zmienione." \
        "Installing the system files failed (no permission?). Nothing else was changed."
fi
[ "$DRY" = 1 ] || say "Zainstalowano: $DAEMON_PATH i regułę udev." "Installed: $DAEMON_PATH and the udev rule."

# --- 2. the monitor service ---------------------------------------------------------------------
step "Usługa monitora" "Monitor service"
if systemd_user_ok; then
    if [ "$DRY" = 1 ]; then
        printf '  [dry-run] write %s and enable it\n' "$UNIT_DIR/$UNIT_NAME"
    else
        mkdir -p "$UNIT_DIR"
        sed "s|^ExecStart=.*|ExecStart=$DAEMON_PATH --watch|" "$HERE/gravastar-battery-monitor.service" > "$UNIT_DIR/$UNIT_NAME"
        chmod 644 "$UNIT_DIR/$UNIT_NAME"
        rm -f "$AUTOSTART_DIR/gravastar-battery-monitor.desktop"
        if systemctl --user daemon-reload && systemctl --user enable "$UNIT_NAME" &&
           { systemctl --user restart "$UNIT_NAME" 2>/dev/null || systemctl --user start "$UNIT_NAME"; }; then
            say "Monitor działa jako usługa systemd użytkownika." "The monitor runs as a systemd user service."
        else
            warn "Nie udało się uruchomić usługi. Spróbuj po zalogowaniu: systemctl --user enable --now $UNIT_NAME" \
                 "Could not start the service. After logging in try: systemctl --user enable --now $UNIT_NAME"
        fi
    fi
else
    say "Brak systemd użytkownika — monitor startuje z autostartem pulpitu." \
        "No systemd user session — the monitor starts through the desktop autostart."
    if [ "$DRY" = 1 ]; then
        printf '  [dry-run] write %s and start it\n' "$AUTOSTART_DIR/gravastar-battery-monitor.desktop"
    else
        mkdir -p "$AUTOSTART_DIR"
        cat > "$AUTOSTART_DIR/gravastar-battery-monitor.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=GravaStar monitor
Comment=GravaStar HID DPI event, USB hotplug and battery monitor
Exec=$DAEMON_PATH --watch
Terminal=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF
        pkill -f 'gravastar-battery --watch' 2>/dev/null || true
        setsid "$DAEMON_PATH" --watch >/dev/null 2>&1 < /dev/null &
    fi
fi

# --- 3. settings app and tray icon ------------------------------------------------------------
if [ "$WANT_APP" = 1 ]; then
    step "Aplikacja ustawień i ikona w zasobniku" "Settings app and tray icon"
    if [ "$DRY" = 1 ]; then
        [ "$NEED_PIP" = 1 ] && printf '  [dry-run] %s -m venv --system-site-packages %s && pip install PySide6-Essentials\n' \
            "$PYTHON3" "$VENV_DIR"
    elif [ "$FORCE_PIP" = 1 ] || { [ "$INSTALL_QT" = 1 ] && ! qt_ok "$APP_PYTHON"; }; then
        # the packages (if any) are installed by now; what is still missing comes from PyPI
        if [ "$FORCE_PIP" = 1 ] || confirm "Pobrać prywatne PySide6 z PyPI (ok. 200 MB)?" \
                                            "Download a private PySide6 from PyPI (about 200 MB)?" y; then
            install_qt_with_pip || true
        fi
    fi
    if [ "$DRY" = 0 ] && ! qt_ok "$APP_PYTHON"; then
        warn "Qt 6 dla Pythona nadal nie jest dostępne. Zainstaluj PySide6 (Fedora: python3-pyside6, Debian/Ubuntu: python3-pyside6.qtquickcontrols2, Arch: pyside6) i uruchom instalator ponownie." \
             "Qt 6 for Python is still not available. Install PySide6 (Fedora: python3-pyside6, Debian/Ubuntu: python3-pyside6.qtquickcontrols2, Arch: pyside6) and run the installer again."
    fi

    run rm -rf "$APP_DIR"
    run mkdir -p "$APP_DIR" "$BIN_DIR" "$APPLICATIONS_DIR" "$ICON_DIR"
    run cp -a "$HERE/app/qml" "$APP_DIR/qml"
    run install -m 644 "$HERE/app/settings_core.py" "$HERE/app/gravastar_settings.py" "$HERE/app/tray_core.py" \
        "$HERE/app/gravastar_tray.py" "$APP_DIR/"
    run install -m 644 "$HERE/app/gravastar-settings.svg" "$APP_DIR/"
    run install -m 644 "$HERE/app/gravastar-settings.svg" "$ICON_DIR/gravastar-settings.svg"
    write_launcher "$SETTINGS_LAUNCHER" "$APP_PYTHON" gravastar_settings.py
    render_desktop "$HERE/app/gravastar-settings.desktop.in" "$APPLICATIONS_DIR/gravastar-settings.desktop" "$SETTINGS_LAUNCHER"
    if [ "$WANT_TRAY" = 1 ]; then
        write_launcher "$TRAY_LAUNCHER" "$APP_PYTHON" gravastar_tray.py
        render_desktop "$HERE/app/gravastar-tray.desktop.in" "$APPLICATIONS_DIR/gravastar-tray.desktop" "$TRAY_LAUNCHER"
    fi
    command -v update-desktop-database >/dev/null 2>&1 && run update-desktop-database "$APPLICATIONS_DIR" 2>/dev/null
    command -v kbuildsycoca6 >/dev/null 2>&1 && run kbuildsycoca6 --noincremental >/dev/null 2>&1

    if [ "$DRY" = 0 ] && qt_ok "$APP_PYTHON"; then
        say "Samotest aplikacji (ładuje QML bez okna i sprawdza połączenie z demonem):" \
            "App self-test (loads the QML without a window and checks the connection to the daemon):"
        "$SETTINGS_LAUNCHER" --check || warn "Samotest zgłosił problemy — szczegóły powyżej." "The self-test reported problems — see above."
        [ "$WANT_TRAY" = 1 ] && { "$TRAY_LAUNCHER" --check || warn "Samotest ikony zgłosił problemy." "The tray icon self-test reported problems."; }
    fi

    # tray at login: yes everywhere except on KDE Plasma that gets the widget instead
    if [ "$WANT_TRAY" = 1 ]; then
        autostart="$TRAY_AUTOSTART"
        if [ "$autostart" = auto ]; then
            if is_kde && plasma6_available && [ "$WANT_WIDGET" = 1 ]; then autostart=no; else autostart=yes; fi
        fi
        if [ "$autostart" = yes ]; then
            render_desktop "$HERE/app/gravastar-tray.desktop.in" "$AUTOSTART_DIR/gravastar-tray.desktop" "$TRAY_LAUNCHER"
            say "Ikona w zasobniku będzie startować po zalogowaniu." "The tray icon will start at login."
            if [ "$DRY" = 0 ] && have_display && qt_ok "$APP_PYTHON"; then
                pkill -f gravastar_tray.py 2>/dev/null || true
                setsid "$TRAY_LAUNCHER" >/dev/null 2>&1 < /dev/null &
            fi
        else
            run rm -f "$AUTOSTART_DIR/gravastar-tray.desktop"
            say "Ikona w zasobniku nie startuje automatycznie (na KDE jest widżet). Uruchomisz ją z menu: GravaStar — Ikona w zasobniku." \
                "The tray icon does not start by itself (KDE has the widget). Start it from the menu: GravaStar — Tray icon."
        fi
        case ":${XDG_CURRENT_DESKTOP:-}:" in *GNOME*)
            say "GNOME domyślnie nie pokazuje ikon w zasobniku: zainstaluj rozszerzenie „AppIndicator and KStatusNotifierItem Support” (pakiet gnome-shell-extension-appindicator)." \
                "GNOME does not show tray icons by default: install the “AppIndicator and KStatusNotifierItem Support” extension (package gnome-shell-extension-appindicator)." ;;
        esac
    fi
fi

# --- 4. the Plasma 6 widget --------------------------------------------------------------------
PLASMA_DONE=0
if [ "$WANT_WIDGET" = 1 ]; then
    step "Widżet Plasma" "Plasma widget"
    if plasma6_available; then
        run mkdir -p "$DATA_HOME/plasma/plasmoids"
        run rm -rf "$PLASMOID_DIR"
        run cp -a "$HERE/package" "$PLASMOID_DIR"
        PLASMA_DONE=1
        say "Widżet zainstalowany w $PLASMOID_DIR. Dodaj go do panelu (prawy przycisk → Dodaj widżety → GravaStar)." \
            "Widget installed in $PLASMOID_DIR. Add it to a panel (right-click → Add Widgets → GravaStar)."
    else
        say "Nie wykryto KDE Plasma 6 — widżet pominięty (ikona w zasobniku robi to samo na innych pulpitach)." \
            "KDE Plasma 6 not found — widget skipped (the tray icon does the same job on other desktops)."
    fi
fi

# --- 5. summary -------------------------------------------------------------------------------
step "Gotowe" "Done"
say "  Aplikacja ustawień: menu aplikacji → „GravaStar — Ustawienia myszy” albo polecenie gravastar-settings" \
    "  Settings app: application menu → “GravaStar — Mouse settings” or the command gravastar-settings"
[ "$WANT_TRAY" = 1 ] && say "  Ikona w zasobniku:  polecenie gravastar-tray" "  Tray icon:          the command gravastar-tray"
say "  Paski stanu:        gravastar-battery --waybar | --text | --json" \
    "  Status bars:        gravastar-battery --waybar | --text | --json"
say "  Dziennik aplikacji: ~/.cache/gravastar-battery/settings.log, usługi: journalctl --user -u gravastar-battery-monitor" \
    "  App log:            ~/.cache/gravastar-battery/settings.log, service: journalctl --user -u gravastar-battery-monitor"
say "  Przed pierwszą zmianą przycisków powstaje kopia zapasowa w ~/.config/gravastar-battery/." \
    "  A backup of the buttons is made in ~/.config/gravastar-battery/ before the first change."
say "  Usunięcie: ./install.sh --uninstall" "  Removal: ./install.sh --uninstall"

if [ "$PLASMA_DONE" = 1 ] && [ "$DRY" = 0 ] && command -v kquitapp6 >/dev/null 2>&1 &&
   { command -v kstart >/dev/null 2>&1 || command -v plasmashell >/dev/null 2>&1; } && have_display; then
    if [ "$RESTART_PLASMA" = yes ] || { [ "$RESTART_PLASMA" = ask ] && [ "$ASSUME_YES" = 0 ] && [ -t 0 ] &&
        confirm "Odświeżyć teraz Plasmę (panel mignie na chwilę)?" "Restart Plasma now (the panel flickers briefly)?" y; }; then
        if restart_plasma; then
            say "Plasma działa ponownie, widżet jest załadowany od nowa." "Plasma is back, the widget is loaded afresh."
        else
            warn "Plasma nie wstała sama. Uruchom ją poleceniem: kstart plasmashell (albo: plasmashell --replace &)" \
                 "Plasma did not come back by itself. Start it with: kstart plasmashell (or: plasmashell --replace &)"
        fi
    else
        say "Odśwież Plasmę: kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell" \
            "Refresh Plasma: kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell"
    fi
elif [ "$PLASMA_DONE" = 1 ]; then
    say "Odśwież Plasmę: kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell" \
        "Refresh Plasma: kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell"
fi
exit 0
