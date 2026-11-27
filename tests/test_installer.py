"""install.sh (v2.6.0), run for real inside a sandbox.

The installer talks to the package manager, sudo, systemd, udev, terminals and Plasma. None of those
may be touched by a test, so every run gets
  - a fake HOME, prefix and udev directory under tmp_path,
  - a PATH that holds nothing but stand-ins (symlinks to the harmless real tools plus recording stubs
    for sudo, dnf, apt-get, pacman, zypper, systemctl, udevadm, pkill, setsid, terminals, ...),
  - an os-release fixture per distribution.
Every stub appends its name and arguments to one log, so a test can say exactly which command ran.
"""
import os
import pty
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.sh"
SEP = "\x1f"
BASH = shutil.which("bash")

# harmless real tools the installer needs; found outside PATH shims on purpose
REAL_TOOLS = ("bash", "sh", "sed", "head", "tail", "install", "cp", "mkdir", "mktemp", "cat", "rm", "chmod",
              "dirname", "basename", "env", "touch", "tr", "sort", "grep", "ls", "ln", "mv", "tee", "uname",
              "date", "wc", "cut", "awk", "readlink", "sleep", "true", "false", "test", "printf", "echo")

OS_RELEASES = {
    "fedora": 'ID=fedora\nPRETTY_NAME="Fedora Linux 43 (KDE Plasma Desktop Edition)"\n',
    "rocky": 'ID="rocky"\nID_LIKE="rhel centos fedora"\nPRETTY_NAME="Rocky Linux 9.4"\n',
    "ubuntu": 'ID=ubuntu\nID_LIKE=debian\nPRETTY_NAME="Ubuntu 24.04 LTS"\n',
    "debian": 'ID=debian\nPRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\n',
    "mint": 'ID=linuxmint\nID_LIKE="ubuntu debian"\nPRETTY_NAME="Linux Mint 22"\n',
    "arch": 'ID=arch\nPRETTY_NAME="Arch Linux"\n',
    "manjaro": 'ID=manjaro\nID_LIKE=arch\nPRETTY_NAME="Manjaro Linux"\n',
    "opensuse": 'ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\nPRETTY_NAME="openSUSE Tumbleweed"\n',
    "unknown": 'ID=nixos\nPRETTY_NAME="NixOS 24.11"\n',
}

STUB_HEAD = """#!/bin/sh
line="NAME"; us="$(printf '\\037')"
for a in "$@"; do line="$line$us$a"; done
printf '%s\\n' "$line" >> "$GS_LOG"
"""

PM_STUB_BODY = """for a in "$@"; do case "$a" in install|-S) : > "$GS_QT_FLAG" ;; esac; done
"""

PYTHON_STUB = """#!/bin/sh
log() { line="python3"; us="$(printf '\\037')"; for a in "$@"; do line="$line$us$a"; done; printf '%s\\n' "$line" >> "$GS_LOG"; }
case "$*" in
    *"import PySide6.QtQml"*|*"import PyQt6.QtQml"*)
        [ -n "$GS_QT" ] && exit 0
        [ -f "$GS_QT_FLAG" ] && exit 0
        exit 1 ;;
    *"-m venv"*)
        log "$@"
        [ -n "$GS_VENV_FAIL" ] && exit 1
        for dir; do :; done
        mkdir -p "$dir/bin"
        cp "$GS_STUBS/venv-python.template" "$dir/bin/python"
        chmod 755 "$dir/bin/python"
        exit 0 ;;
    *gravastar_settings.py*|*gravastar_tray.py*)
        log "$@"
        exit 0 ;;
esac
exec "$GS_REAL_PYTHON" "$@"
"""

VENV_PYTHON = """#!/bin/sh
V="$(cd "$(dirname "$0")/.." && pwd)"
log() { line="venv-python"; us="$(printf '\\037')"; for a in "$@"; do line="$line$us$a"; done; printf '%s\\n' "$line" >> "$GS_LOG"; }
case "$*" in
    *"-m pip install"*)
        log "$@"
        [ -n "$GS_PIP_FAIL" ] && exit 1
        : > "$V/pip-done"
        exit 0 ;;
    *"import PySide6.QtQml"*|*"import PyQt6.QtQml"*)
        [ -f "$V/pip-done" ] && exit 0
        exit 1 ;;
    *) log "$@"; exit 0 ;;
esac
"""


class Box:
    """One sandbox: fake home, stand-in PATH, recorded calls."""

    def __init__(self, root):
        self.root = root
        self.home = root / "home"
        self.bin = root / "bin"
        self.stubs = root / "stubs"
        self.prefix = root / "prefix"
        self.udev = root / "udev"
        self.tmp = root / "tmp"
        self.osrel = root / "os-release"
        self.log = root / "calls.log"
        for d in (self.home, self.bin, self.stubs, self.tmp):
            d.mkdir(parents=True, exist_ok=True)
        self.log.write_text("")
        for tool in REAL_TOOLS:
            real = shutil.which(tool, path="/usr/bin:/bin")
            if real:
                (self.bin / tool).symlink_to(real)
        (self.stubs / "venv-python.template").write_text(VENV_PYTHON)
        self._write("python3", PYTHON_STUB.replace("NAME", "python3"))
        self._write("id", '#!/bin/sh\nif [ "$1" = -u ]; then echo "${GS_UID:-0}"; else exec %s "$@"; fi\n'
                    % shlex.quote(shutil.which("id", path="/usr/bin:/bin")))
        for name in ("systemctl", "udevadm", "update-desktop-database", "kbuildsycoca6"):
            self.stub(name)
        # plasmashell is "running" while the flag file exists
        (root / "plasma-running").write_text("")
        self.stub("pgrep", '[ -f "$GS_PLASMA_FLAG" ] || exit 1\n')
        self.stub("pkill", 'case "$*" in *"-x plasmashell"*) rm -f "$GS_PLASMA_FLAG" ;; esac\n')
        self.stub("kquitapp6", 'if [ -n "$GS_QUIT_SLOW" ]; then ( sleep "$GS_QUIT_SLOW"; rm -f "$GS_PLASMA_FLAG" ) & '
                               'else rm -f "$GS_PLASMA_FLAG"; fi\n')
        self.stub("kstart", '[ -f "$GS_PLASMA_FLAG" ] && echo early >> "$GS_LOG.race"\n'
                            '[ -z "$GS_KSTART_FAILS" ] && : > "$GS_PLASMA_FLAG"\n')
        # setsid runs the Plasma starters (the real one would detach them); anything else is only recorded
        self.stub("setsid", 'case "$1" in kstart|plasmashell) "$@" ;; esac\n')
        self.stub("sudo", 'if [ "$1" = -n ]; then exit 0; fi\n'
                          '[ -n "$GS_SUDO_FAIL" ] && exit 1\ncat "$2" >> "$GS_LOG.root"\nexec "$@"\n')
        # systemctl --user show-environment succeeds only when the test asks for a systemd session
        self.stub("systemctl", 'case "$*" in\n'
                               '  "--user show-environment") [ "${GS_SYSTEMD:-0}" = 1 ]; exit $? ;;\n'
                               '  "--user is-active --quiet plasma-plasmashell.service") [ -n "$GS_PLASMA_UNIT" ]; exit $? ;;\n'
                               '  "--user stop plasma-plasmashell.service") rm -f "$GS_PLASMA_FLAG" ;;\n'
                               '  "--user start plasma-plasmashell.service") [ -z "$GS_UNIT_START_FAILS" ] && : > "$GS_PLASMA_FLAG" ;;\n'
                               'esac\n')
        self.os("fedora")

    def _write(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)

    def stub(self, name, body=""):
        self._write(name, STUB_HEAD.replace("NAME", name) + body + "exit 0\n")

    def unstub(self, name):
        (self.bin / name).unlink()

    def pm(self, name):
        self.stub(name, PM_STUB_BODY)
        if name == "apt-get":
            self.stub("apt-cache", 'case " $GS_APT_MISSING " in *" $2 "*) exit 1;; esac\n')

    def os(self, name):
        self.osrel.write_text(OS_RELEASES[name])

    def env(self, **extra):
        env = {
            "HOME": str(self.home), "PATH": str(self.bin), "LANG": "en_US.UTF-8", "TMPDIR": str(self.tmp),
            "GRAVASTAR_PREFIX": str(self.prefix), "GRAVASTAR_UDEV_DIR": str(self.udev),
            "GRAVASTAR_OS_RELEASE": str(self.osrel), "GRAVASTAR_IN_TERMINAL": "1",
            "GRAVASTAR_SYSTEM_PYTHON": str(self.bin / "python3"),
            "GS_LOG": str(self.log), "GS_STUBS": str(self.stubs), "GS_QT_FLAG": str(self.root / "qt-flag"),
            "GS_REAL_PYTHON": sys.executable, "GS_PLASMA_FLAG": str(self.root / "plasma-running"),
            "GRAVASTAR_PLASMA_WAIT": "1",
        }
        env.update({k: v for k, v in extra.items() if v is not None})
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
        return env

    def run(self, *args, stdin="", **extra):
        proc = subprocess.run([BASH, str(INSTALL), *args], env=self.env(**extra), input=stdin,
                              capture_output=True, text=True, timeout=120)
        assert "command not found" not in proc.stderr, proc.stderr
        self.settle()
        return proc

    def settle(self):
        """Programs started with `setsid ... &` may still be writing to the log when the installer exits."""
        last = None
        for _ in range(40):
            size = self.log.stat().st_size
            if size == last:
                return
            last = size
            time.sleep(0.05)

    def calls(self, name=None):
        out = []
        for line in self.log.read_text().splitlines():
            parts = line.split(SEP)
            if name is None or parts[0] == name:
                out.append(parts if name is None else parts[1:])
        return out

    def tree(self, *dirs):
        found = {}
        for d in dirs:
            if d.exists():
                for p in sorted(d.rglob("*")):
                    if p.is_file():
                        found[str(p.relative_to(self.root))] = p.read_bytes()
        return found

    # shortcuts for paths the installer writes
    @property
    def data(self):
        return self.home / ".local" / "share"

    @property
    def config(self):
        return self.home / ".config"

    @property
    def app_dir(self):
        return self.data / "gravastar-settings"

    @property
    def venv(self):
        return self.data / "gravastar-settings-venv"

    @property
    def settings_launcher(self):
        return self.home / ".local" / "bin" / "gravastar-settings"

    @property
    def tray_launcher(self):
        return self.home / ".local" / "bin" / "gravastar-tray"

    @property
    def unit(self):
        return self.config / "systemd" / "user" / "gravastar-battery-monitor.service"

    @property
    def plasmoid(self):
        return self.data / "plasma" / "plasmoids" / "org.gravastar.linux.battery"


@pytest.fixture
def box(tmp_path):
    return Box(tmp_path)


def installed(box):
    return box.tree(box.home, box.prefix, box.udev)


# --------------------------------------------------------------------------- the files themselves
def test_installer_is_executable_and_valid_bash():
    assert os.access(INSTALL, os.X_OK)
    assert (INSTALL.read_text(encoding="utf-8").splitlines()[0]) == "#!/usr/bin/env bash"
    subprocess.run([BASH, "-n", str(INSTALL)], check=True)


def test_help_lists_exactly_the_options_the_parser_accepts():
    text = INSTALL.read_text(encoding="utf-8")
    start = text.index('for arg in "$@"; do')
    parser = text[start:text.index("\ndone", start)]
    accepted = set()
    for patterns in re.findall(r"^\s+(-[^)\n]*)\)", parser, re.M):
        accepted |= set(re.findall(r"--?[a-z][a-z-]*", patterns))
    help_text = subprocess.run([BASH, str(INSTALL), "--help"], capture_output=True, text=True, check=True).stdout
    documented = set()
    for line in help_text.splitlines():
        if re.match(r"^\s+-", line):
            documented |= set(re.findall(r"(?<![\w-])--?[a-z][a-z-]*", line.strip().split("   ")[0]))
    assert accepted and accepted == documented, accepted ^ documented


def test_unknown_option_is_refused(box):
    proc = box.run("--bogus")
    assert proc.returncode == 2
    assert "Unknown option" in proc.stderr
    assert installed(box) == {}


def test_double_click_launcher_is_executable_and_asks_for_a_terminal():
    path = ROOT / "Zainstaluj-GravaStar.desktop"
    assert os.access(path, os.X_OK)
    text = path.read_text(encoding="utf-8")
    assert "Terminal=true" in text
    assert "Type=Application" in text
    assert re.search(r"^Name\[pl\]=Zainstaluj", text, re.M)
    assert "install.sh" in text


def _desktop_exec(path_for_k):
    """The Exec line of the double-click launcher, expanded the way a file manager does it."""
    line = next(l for l in (ROOT / "Zainstaluj-GravaStar.desktop").read_text(encoding="utf-8").splitlines()
                if l.startswith("Exec="))
    args = shlex.split(line[len("Exec="):])
    return [re.sub(r"%(.)", lambda m: "%" if m.group(1) == "%" else (path_for_k if m.group(1) == "k" else ""), a)
            for a in args]


@pytest.mark.parametrize("form", ["path", "uri"])
def test_double_click_launcher_runs_the_installer_next_to_it(box, tmp_path, form):
    folder = tmp_path / "unpacked folder"       # a space, as in "Moje pobrane"
    shutil.copytree(ROOT, folder, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "tests"))
    location = folder / "Zainstaluj-GravaStar.desktop"
    arg = str(location) if form == "path" else "file://" + str(location).replace(" ", "%20")
    command = _desktop_exec(arg)
    proc = subprocess.run(command, env=box.env(), capture_output=True, text=True, timeout=120, input="")
    assert proc.returncode == 0, proc.stderr
    assert "Installing GravaStar" in proc.stdout
    assert (box.prefix / "bin" / "gravastar-battery").is_file()


# --------------------------------------------------------------------------- dry run
def test_dry_run_changes_nothing_and_runs_no_commands(box):
    box.pm("dnf")
    box.stub("kpackagetool6")
    proc = box.run("--dry-run", GS_SYSTEMD="1", XDG_CURRENT_DESKTOP="KDE", DISPLAY=":0")
    assert proc.returncode == 0, proc.stderr
    assert "Dry run: nothing will be changed." in proc.stdout
    assert "[dry-run]" in proc.stdout
    assert installed(box) == {}
    assert box.tree(box.tmp) == {}, "the temporary root script must be removed"
    for name in ("dnf", "sudo", "setsid", "pkill", "kquitapp6", "kstart", "udevadm", "update-desktop-database"):
        assert box.calls(name) == [], name
    assert [c for c in box.calls("systemctl") if "show-environment" not in c] == []


def test_dry_run_prints_the_root_script_once(box):
    box.pm("dnf")
    proc = box.run("--dry-run")
    assert proc.stdout.count("These steps would run as administrator:") == 1
    assert "dnf install -y python3-pyside6" in proc.stdout
    assert "install -D -m 755" in proc.stdout and "99-gravastar-mouse.rules" in proc.stdout


# --------------------------------------------------------------------------- which packages per distribution
@pytest.mark.parametrize("distro,pm", [("fedora", "dnf"), ("rocky", "dnf"), ("arch", "pacman"),
                                       ("manjaro", "pacman"), ("opensuse", "zypper")])
def test_package_command_per_distribution(box, distro, pm):
    box.os(distro)
    box.pm(pm)
    proc = box.run()
    assert proc.returncode == 0, proc.stderr
    version = "python%d%d-pyside6" % sys.version_info[:2]
    expected = {
        "dnf": ["install", "-y", "python3-pyside6"],
        "pacman": ["-S", "--needed", "--noconfirm", "pyside6", "qt6-declarative"],
        "zypper": ["--non-interactive", "install", version],
    }[pm]
    assert box.calls(pm) == [expected]
    # the package manager "installed" Qt, so no private PySide6 is needed
    assert not box.venv.exists()
    assert box.calls("venv-python") == []


@pytest.mark.parametrize("distro", ["ubuntu", "debian", "mint"])
def test_apt_family_gets_the_split_pyside_packages(box, distro):
    box.os(distro)
    box.pm("apt-get")
    proc = box.run(GS_APT_MISSING="qml6-module-qtquick-templates")
    assert proc.returncode == 0, proc.stderr
    calls = box.calls("apt-get")
    assert ["update", "-qq"] in calls
    install = next(c for c in calls if c[:2] == ["install", "-y"])
    for needed in ("python3-pyside6.qtqml", "python3-pyside6.qtquick", "python3-pyside6.qtquickcontrols2",
                   "python3-pyside6.qtwidgets", "qml6-module-qtquick-controls"):
        assert needed in install
    assert "qml6-module-qtquick-templates" not in install, "packages apt does not know are left out"


def test_unknown_distribution_uses_whatever_manager_is_on_the_path(box):
    box.os("unknown")
    box.pm("pacman")
    box.run()
    assert box.calls("pacman")


def test_unknown_distribution_without_manager_falls_back_to_pypi(box):
    box.os("unknown")
    proc = box.run()
    assert proc.returncode == 0, proc.stderr
    assert "No supported package manager found" in proc.stdout
    assert any(c[:4] == ["-m", "pip", "install", "--quiet"] and c[-1] == "PySide6-Essentials"
               for c in box.calls("venv-python"))


def test_recognised_distribution_whose_manager_is_missing_does_not_crash(box):
    box.os("fedora")                       # no dnf stub on the PATH
    proc = box.run()
    assert proc.returncode == 0, proc.stderr
    assert "No supported package manager found" in proc.stdout


def test_qt_already_present_means_no_package_manager_call(box):
    box.pm("dnf")
    proc = box.run(GS_QT="1")
    assert proc.returncode == 0, proc.stderr
    assert "already installed" in proc.stdout
    assert box.calls("dnf") == []
    assert not box.venv.exists()


def test_skip_qt_install_only_warns(box):
    box.pm("dnf")
    proc = box.run("--skip-qt-install")
    assert proc.returncode == 0, proc.stderr
    assert box.calls("dnf") == []
    assert not box.venv.exists()
    assert "Qt 6 for Python" in proc.stderr
    # the app files and the daemon are still installed
    assert (box.app_dir / "gravastar_settings.py").is_file()
    assert (box.prefix / "bin" / "gravastar-battery").is_file()


def test_pip_option_gets_a_private_pyside_even_when_the_distribution_has_qt(box):
    box.pm("dnf")
    proc = box.run("--pip", GS_QT="1")
    assert proc.returncode == 0, proc.stderr
    assert box.calls("dnf") == []
    assert (box.venv / "bin" / "python").is_file()
    assert "exec \"%s\"" % (box.venv / "bin" / "python") in box.settings_launcher.read_text()


def test_pip_option_wins_over_skip_qt_install(box):
    proc = box.run("--pip", "--skip-qt-install")
    assert proc.returncode == 0, proc.stderr
    assert (box.venv / "bin" / "python").is_file()


def test_pip_fallback_after_packages_did_not_provide_qt(box):
    box.pm("dnf")
    # a dnf that does not leave Qt behind (no network, package renamed ...)
    box.stub("dnf", "")
    proc = box.run()
    assert proc.returncode == 0, proc.stderr
    assert box.calls("dnf")
    assert (box.venv / "bin" / "python").is_file()
    assert str(box.venv / "bin" / "python") in box.tray_launcher.read_text()


def test_failing_pip_still_installs_everything_else_and_says_what_is_missing(box):
    proc = box.run("--pip", GS_PIP_FAIL="1")
    assert proc.returncode == 0, proc.stderr
    assert "Could not get PySide6 from PyPI" in proc.stderr
    assert "still not available" in proc.stderr
    assert (box.prefix / "bin" / "gravastar-battery").is_file()
    assert (box.udev / "99-gravastar-mouse.rules").is_file()
    # the launchers fall back to the system interpreter
    assert str(box.bin / "python3") in box.settings_launcher.read_text()


# --------------------------------------------------------------------------- a full install
def full_install(box, desktop="KDE", **extra):
    box.pm("dnf")
    box.stub("kpackagetool6")
    return box.run("--yes", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP=desktop, **extra)


def test_full_install_places_every_file(box):
    proc = full_install(box)
    assert proc.returncode == 0, proc.stderr
    daemon = box.prefix / "bin" / "gravastar-battery"
    assert daemon.read_bytes() == (ROOT / "gravastar-battery").read_bytes()
    assert os.access(daemon, os.X_OK)
    rule = box.udev / "99-gravastar-mouse.rules"
    assert rule.read_bytes() == (ROOT / "99-gravastar-mouse.rules").read_bytes()
    # app
    for name in ("settings_core.py", "gravastar_settings.py", "tray_core.py", "gravastar_tray.py",
                 "gravastar-settings.svg"):
        assert (box.app_dir / name).read_bytes() == (ROOT / "app" / name).read_bytes(), name
    assert (box.app_dir / "qml" / "Main.qml").is_file()
    assert (box.data / "icons" / "hicolor" / "scalable" / "apps" / "gravastar-settings.svg").is_file()
    # launchers
    for launcher, script in ((box.settings_launcher, "gravastar_settings.py"),
                             (box.tray_launcher, "gravastar_tray.py")):
        assert os.access(launcher, os.X_OK)
        assert launcher.read_text() == '#!/bin/sh\nexec "%s" "%s/%s" "$@"\n' % (box.bin / "python3", box.app_dir, script)
    # desktop entries: quoted launcher, no placeholder left
    for name, launcher in (("gravastar-settings.desktop", box.settings_launcher),
                           ("gravastar-tray.desktop", box.tray_launcher)):
        text = (box.data / "applications" / name).read_text()
        assert "@EXEC@" not in text
        assert f'Exec="{launcher}"' in text
    # widget
    assert (box.plasmoid / "metadata.json").is_file()
    assert (box.plasmoid / "contents" / "ui" / "main.qml").is_file()


def test_full_install_runs_the_self_tests(box):
    full_install(box)
    scripts = [c[0] for c in box.calls("python3") if c[-1] == "--check"]
    assert [Path(s).name for s in scripts] == ["gravastar_settings.py", "gravastar_tray.py"]


def test_systemd_service_is_written_with_the_real_daemon_path_and_started(box):
    full_install(box)
    text = box.unit.read_text()
    assert f"ExecStart={box.prefix}/bin/gravastar-battery --watch\n" in text
    assert "/usr/local/bin" not in text or str(box.prefix) == "/usr/local"
    assert text.count("ExecStart=") == 1
    assert "Restart=always" in text
    calls = [c for c in box.calls("systemctl") if "show-environment" not in c]
    assert calls == [["--user", "daemon-reload"], ["--user", "enable", "gravastar-battery-monitor.service"],
                     ["--user", "restart", "gravastar-battery-monitor.service"]]
    assert not (box.config / "autostart" / "gravastar-battery-monitor.desktop").exists()


def test_without_systemd_the_monitor_starts_through_xdg_autostart(box):
    box.stub("kpackagetool6")
    proc = box.run("--yes", GS_QT="1")                     # GS_SYSTEMD unset: no user session
    assert proc.returncode == 0, proc.stderr
    assert not box.unit.exists()
    entry = (box.config / "autostart" / "gravastar-battery-monitor.desktop").read_text()
    assert f"Exec={box.prefix}/bin/gravastar-battery --watch" in entry
    assert "NoDisplay=true" in entry
    assert box.calls("setsid")[0] == [str(box.prefix / "bin" / "gravastar-battery"), "--watch"]


def test_shebang_is_rewritten_only_when_the_system_python_is_missing(box):
    full_install(box)
    assert (box.prefix / "bin" / "gravastar-battery").read_text().splitlines()[0] == "#!/usr/bin/python3"
    other = Box(box.root / "second")
    other.stub("kpackagetool6")
    other.run("--yes", GS_QT="1", GRAVASTAR_SYSTEM_PYTHON=str(other.root / "no-such-python"))
    first = (other.prefix / "bin" / "gravastar-battery").read_text().splitlines()[0]
    assert first == "#!" + str(other.bin / "python3")


def test_udev_rules_are_reloaded_as_part_of_the_root_script(box):
    full_install(box)
    assert box.calls("udevadm") == [["control", "--reload-rules"], ["trigger", "--subsystem-match=hidraw"]]


def test_running_the_installer_twice_gives_the_same_result(box):
    full_install(box)
    first = installed(box)
    assert full_install(box).returncode == 0
    assert installed(box) == first


def test_update_removes_files_a_newer_version_no_longer_ships(box):
    full_install(box)
    stale = box.app_dir / "old_module.py"
    stale.write_text("x")
    full_install(box)
    assert not stale.exists()


# --------------------------------------------------------------------------- tray autostart
def test_kde_with_the_widget_does_not_autostart_the_tray(box):
    full_install(box, desktop="KDE")
    assert not (box.config / "autostart" / "gravastar-tray.desktop").exists()
    assert (box.data / "applications" / "gravastar-tray.desktop").is_file()


def test_gnome_autostarts_the_tray_and_mentions_the_extension(box):
    proc = full_install(box, desktop="GNOME")
    entry = box.config / "autostart" / "gravastar-tray.desktop"
    assert f'Exec="{box.tray_launcher}"' in entry.read_text()
    assert "appindicator" in proc.stdout.lower()


def test_kde_without_the_widget_still_gets_the_tray_at_login(box):
    full_install(box, desktop="KDE")                       # widget installed, so no autostart ...
    other = Box(box.root / "second")
    other.stub("kpackagetool6")
    other.run("--yes", "--no-widget", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="KDE")
    assert (other.config / "autostart" / "gravastar-tray.desktop").is_file()
    assert not other.plasmoid.exists()


def test_tray_autostart_flags_override_the_default(box):
    full_install(box, desktop="KDE")
    forced = Box(box.root / "second")
    forced.stub("kpackagetool6")
    forced.run("--yes", "--tray-autostart", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="KDE")
    assert (forced.config / "autostart" / "gravastar-tray.desktop").is_file()
    refused = Box(box.root / "third")
    refused.run("--yes", "--no-tray-autostart", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="XFCE")
    assert not (refused.config / "autostart" / "gravastar-tray.desktop").exists()


def test_a_running_tray_is_replaced_when_a_display_is_present(box):
    full_install(box, desktop="GNOME", DISPLAY=":0")
    assert box.calls("pkill") == [["-f", "gravastar_tray.py"]]
    assert [str(box.tray_launcher)] in box.calls("setsid")


def test_no_display_means_no_tray_is_started(box):
    full_install(box, desktop="GNOME")
    assert box.calls("setsid") == []


def test_no_tray_option_installs_no_tray_files(box):
    full_install(box, desktop="GNOME")
    other = Box(box.root / "second")
    other.run("--yes", "--no-tray", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="GNOME")
    assert (other.settings_launcher).is_file()
    assert not other.tray_launcher.exists()
    assert not (other.data / "applications" / "gravastar-tray.desktop").exists()
    assert not (other.config / "autostart" / "gravastar-tray.desktop").exists()


def test_no_app_option_leaves_only_service_and_widget(box):
    box.stub("kpackagetool6")
    proc = box.run("--yes", "--no-app", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="KDE")
    assert proc.returncode == 0, proc.stderr
    assert not box.app_dir.exists()
    assert not box.settings_launcher.exists() and not box.tray_launcher.exists()
    assert box.unit.is_file()
    assert box.plasmoid.is_dir()


def test_widget_is_skipped_without_plasma_6(box):
    proc = box.run("--yes", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="GNOME")
    assert "KDE Plasma 6 not found" in proc.stdout
    assert not box.plasmoid.exists()


# --------------------------------------------------------------------------- Plasma refresh
def restart_plasma(box, **extra):
    box.stub("kpackagetool6")
    return box.run("--restart-plasma", GS_SYSTEMD="1", GS_QT="1", XDG_CURRENT_DESKTOP="KDE", DISPLAY=":0", **extra)


def plasma_up(box):
    return (box.root / "plasma-running").exists()


def test_plasma_is_restarted_only_when_asked(box):
    full_install(box, DISPLAY=":0")
    assert box.calls("kquitapp6") == []
    other = Box(box.root / "second")
    proc = restart_plasma(other)
    assert proc.returncode == 0, proc.stderr
    assert other.calls("kquitapp6") == [["plasmashell"]]
    assert ["kstart", "plasmashell"] in other.calls("setsid")
    assert plasma_up(other)
    assert "Plasma is back" in proc.stdout


def test_the_new_shell_is_started_only_after_the_old_one_is_gone(box):
    # kquitapp6 returns at once, the old shell is still alive for another 0.8 s (this was the bug in 2.6.0)
    proc = restart_plasma(box, GS_QUIT_SLOW="0.8", GRAVASTAR_PLASMA_WAIT="5")
    assert proc.returncode == 0, proc.stderr
    assert not Path(str(box.log) + ".race").exists(), "kstart ran while the old plasmashell was still there"
    assert plasma_up(box)
    assert len(box.calls("kstart")) == 1


def test_a_shell_that_will_not_quit_is_terminated(box):
    box.stub("kquitapp6")                                  # does nothing: plasmashell keeps running
    proc = restart_plasma(box)
    assert proc.returncode == 0, proc.stderr
    assert ["-x", "plasmashell"] in box.calls("pkill")
    assert plasma_up(box)


def test_second_attempt_starts_plasmashell_directly(box):
    box.stub("plasmashell", ': > "$GS_PLASMA_FLAG"\n')
    proc = restart_plasma(box, GS_KSTART_FAILS="1")
    assert proc.returncode == 0, proc.stderr
    assert ["plasmashell"] in box.calls("setsid")
    assert plasma_up(box)
    assert "Plasma is back" in proc.stdout


def test_when_plasma_does_not_come_back_the_command_is_printed(box):
    proc = restart_plasma(box, GS_KSTART_FAILS="1")
    assert proc.returncode == 0
    assert not plasma_up(box)
    assert "Plasma did not come back by itself" in proc.stderr
    assert "kstart plasmashell" in proc.stderr


def test_plasma_managed_by_systemd_is_restarted_through_its_unit(box):
    proc = restart_plasma(box, GS_PLASMA_UNIT="1")
    assert proc.returncode == 0, proc.stderr
    assert box.calls("kquitapp6") == []
    unit = [c for c in box.calls("systemctl") if "plasma-plasmashell.service" in c and "is-active" not in c]
    assert unit == [["--user", "stop", "plasma-plasmashell.service"], ["--user", "start", "plasma-plasmashell.service"]]
    assert box.calls("kstart") == []
    assert plasma_up(box)


def test_a_unit_that_does_not_start_falls_back_to_kstart(box):
    proc = restart_plasma(box, GS_PLASMA_UNIT="1", GS_UNIT_START_FAILS="1")
    assert proc.returncode == 0, proc.stderr
    assert ["kstart", "plasmashell"] in box.calls("setsid")
    assert plasma_up(box)


def test_restart_without_pgrep_does_not_hang_or_fail(box):
    box.unstub("pgrep")
    proc = restart_plasma(box)
    assert proc.returncode == 0, proc.stderr
    assert "Plasma is back" in proc.stdout


def test_the_qml_cache_is_cleared_between_stop_and_start(box):
    cache = box.home / ".cache" / "plasmashell" / "qmlcache" / "old.qmlc"
    cache.parent.mkdir(parents=True)
    cache.write_text("x")
    restart_plasma(box)
    assert not cache.exists()


def test_without_a_restart_the_command_is_printed(box):
    proc = full_install(box)
    assert "kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell" in proc.stdout


def test_yes_never_restarts_the_panel(box):
    full_install(box, DISPLAY=":0")
    assert box.calls("kquitapp6") == []


# --------------------------------------------------------------------------- administrator rights
def test_root_steps_run_once_through_sudo_when_not_root(box):
    box.pm("dnf")
    proc = box.run("--yes", GS_UID="1000", GS_QT="")
    assert proc.returncode == 0, proc.stderr
    sudo = [c for c in box.calls("sudo") if c[0] != "-n"]
    assert len(sudo) == 1 and sudo[0][0] == "bash"
    script = Path(str(box.log) + ".root").read_text()
    assert script.count("#!/usr/bin/env bash") == 1 and "set -e" in script
    assert "dnf install -y python3-pyside6" in script
    assert f"install -D -m 755 {ROOT}/gravastar-battery {box.prefix}/bin/gravastar-battery" in script


def test_root_steps_need_no_sudo_when_already_root(box):
    box.run("--yes", GS_UID="0", GS_QT="1")
    assert box.calls("sudo") == []


def test_pkexec_is_used_when_sudo_is_missing(box):
    box.unstub("sudo")
    box.stub("pkexec", 'exec "$@"\n')
    proc = box.run("--yes", GS_UID="1000", GS_QT="1")
    assert proc.returncode == 0, proc.stderr
    assert [c[0] for c in box.calls("pkexec")] == ["bash"]
    assert (box.prefix / "bin" / "gravastar-battery").is_file()


def test_no_way_to_become_root_stops_before_touching_the_home(box):
    box.unstub("sudo")
    proc = box.run("--yes", GS_UID="1000", GS_QT="1")
    assert proc.returncode == 1
    assert "Installing the system files failed" in proc.stderr
    assert installed(box) == {}


def test_refused_password_stops_the_install(box):
    proc = box.run("--yes", GS_UID="1000", GS_QT="1", GS_SUDO_FAIL="1")
    assert proc.returncode == 1
    assert installed(box) == {}


def test_a_failing_package_install_does_not_block_the_daemon(box):
    box.pm("dnf")
    box.stub("dnf", "exit 1\n")
    proc = box.run("--yes")
    assert proc.returncode == 0, proc.stderr
    assert "installing the Qt packages failed" in proc.stderr
    assert (box.prefix / "bin" / "gravastar-battery").is_file()
    assert (box.venv / "bin" / "python").is_file()          # and Qt then comes from PyPI


# --------------------------------------------------------------------------- uninstall
def test_uninstall_removes_everything_it_installed_and_keeps_the_settings(box):
    full_install(box, desktop="GNOME", DISPLAY=":0")
    keep = box.config / "gravastar-battery" / "macros.json"
    keep.parent.mkdir(parents=True)
    keep.write_text("{}")
    cache = box.home / ".cache" / "gravastar-battery" / "state.txt"
    cache.parent.mkdir(parents=True)
    cache.write_text("87 0")
    box.log.write_text("")
    proc = box.run("--uninstall", GS_SYSTEMD="1")
    assert proc.returncode == 0, proc.stderr
    assert sorted(installed(box)) == [str(keep.relative_to(box.root))]
    assert ["--user", "disable", "--now", "gravastar-battery-monitor.service"] in box.calls("systemctl")
    assert box.calls("pkill") == [["-f", "gravastar_tray.py"]]
    assert "were kept" in proc.stdout


def test_uninstall_also_removes_the_private_pyside_and_the_xdg_autostart_monitor(box):
    box.run("--yes", "--pip", GS_QT="1", XDG_CURRENT_DESKTOP="GNOME")
    assert box.venv.exists()
    assert (box.config / "autostart" / "gravastar-battery-monitor.desktop").exists()
    box.run("--uninstall")
    assert installed(box) == {}
    assert not box.venv.exists()


def test_uninstall_dry_run_removes_nothing(box):
    full_install(box)
    before = installed(box)
    proc = box.run("--uninstall", "--dry-run", GS_SYSTEMD="1")
    assert proc.returncode == 0, proc.stderr
    assert installed(box) == before


# --------------------------------------------------------------------------- double click: own terminal
TERMINAL_CASES = [
    ("x-terminal-emulator", ["-e"]),
    ("konsole", ["-e"]),
    ("gnome-terminal", ["--"]),
    ("xfce4-terminal", ["-x"]),
    ("mate-terminal", ["-x"]),
    ("terminator", ["-x"]),
    ("alacritty", ["-e"]),
    ("xterm", ["-e"]),
    ("kitty", []),
    ("foot", []),
    ("wezterm", ["start", "--"]),
]


def relaunch_env(box):
    return dict(GRAVASTAR_IN_TERMINAL=None)


@pytest.mark.parametrize("terminal,lead", TERMINAL_CASES)
def test_without_a_terminal_the_installer_opens_one(box, terminal, lead):
    box.stub(terminal)
    proc = box.run("--yes", "--no-widget", **relaunch_env(box))
    assert proc.returncode == 0, proc.stderr
    assert installed(box) == {}, "the outer run only opens the window"
    assert box.calls(terminal) == [lead + ["env", "GRAVASTAR_IN_TERMINAL=1", "GRAVASTAR_PAUSE=1", "bash",
                                           str(INSTALL), "--yes", "--no-widget"]]


@pytest.mark.parametrize("terminal", ["kgx", "gnome-console", "tilix"])
def test_terminals_that_take_one_command_string_get_a_quoted_line(box, terminal):
    box.stub(terminal)
    folder = box.root / "with space"
    folder.mkdir()
    shutil.copy(INSTALL, folder / "install.sh")
    for name in ("gravastar-battery", "99-gravastar-mouse.rules", "gravastar-battery-monitor.service"):
        shutil.copy(ROOT / name, folder / name)
    proc = subprocess.run([BASH, str(folder / "install.sh"), "--yes"], env=box.env(GRAVASTAR_IN_TERMINAL=None),
                          capture_output=True, text=True, input="", timeout=60)
    assert proc.returncode == 0, proc.stderr
    (call,) = box.calls(terminal)
    assert call[0] == "-e" and len(call) == 2
    words = shlex.split(call[1])
    assert words == ["env", "GRAVASTAR_IN_TERMINAL=1", "GRAVASTAR_PAUSE=1", "bash",
                     str(folder / "install.sh"), "--yes"]


def test_terminal_preference_order(box):
    for name in ("xterm", "konsole", "x-terminal-emulator"):
        box.stub(name)
    box.run("--yes", **relaunch_env(box))
    assert box.calls("x-terminal-emulator") and not box.calls("konsole") and not box.calls("xterm")
    box.unstub("x-terminal-emulator")
    box.log.write_text("")
    box.run("--yes", **relaunch_env(box))
    assert box.calls("konsole") and not box.calls("xterm")


def test_no_terminal_at_all_shows_a_dialog_and_fails(box):
    box.stub("zenity")
    proc = box.run("--yes", **relaunch_env(box))
    assert proc.returncode == 1
    assert "No terminal emulator found" in proc.stderr
    (call,) = box.calls("zenity")
    assert call[0] == "--error" and "./install.sh" in call[1]
    assert installed(box) == {}


def test_kdialog_is_the_second_choice_for_the_error(box):
    box.stub("kdialog")
    proc = box.run("--yes", **relaunch_env(box))
    assert proc.returncode == 1
    assert box.calls("kdialog")[0][0] == "--error"


def test_polish_error_when_no_terminal(box):
    proc = box.run("--yes", LANG="pl_PL.UTF-8", **relaunch_env(box))
    assert proc.returncode == 1
    assert "Nie znaleziono emulatora terminala" in proc.stderr


def test_a_real_terminal_is_never_replaced(box):
    box.stub("konsole")
    master, slave = pty.openpty()
    try:
        proc = subprocess.run([BASH, str(INSTALL), "--yes", "--no-widget"], env=box.env(GRAVASTAR_IN_TERMINAL=None),
                              stdin=slave, capture_output=True, text=True, timeout=120)
    finally:
        os.close(master)
        os.close(slave)
    assert proc.returncode == 0, proc.stderr
    assert box.calls("konsole") == []
    assert (box.prefix / "bin" / "gravastar-battery").is_file()


def test_dry_run_never_opens_a_terminal(box):
    box.stub("konsole")
    proc = box.run("--dry-run", **relaunch_env(box))
    assert proc.returncode == 0
    assert box.calls("konsole") == []


def test_the_window_waits_for_enter_only_in_the_relaunched_copy(box):
    done = "Press Enter to close this window"
    assert done not in box.run("--yes", "--no-app").stdout
    assert done in box.run("--yes", "--no-app", GRAVASTAR_PAUSE="1").stdout
    assert done in box.run("--uninstall", GRAVASTAR_PAUSE="1").stdout


# --------------------------------------------------------------------------- language and robustness
def test_polish_locale_gives_polish_output(box):
    proc = box.run("--yes", "--no-app", LANG="pl_PL.UTF-8")
    assert "Instalowanie GravaStar" in proc.stdout and "Usługa monitora" in proc.stdout
    assert "Installing" not in proc.stdout


def test_lc_all_beats_lang(box):
    proc = box.run("--yes", "--no-app", LANG="pl_PL.UTF-8", LC_ALL="C")
    assert "Installing GravaStar" in proc.stdout


def test_version_in_the_banner_comes_from_the_daemon(box):
    version = re.search(r'^VERSION = "(.*)"$', (ROOT / "gravastar-battery").read_text(), re.M).group(1)
    proc = box.run("--dry-run", "--no-app")
    assert f"Installing GravaStar {version}" in proc.stdout
    assert version != "?"


def test_missing_files_next_to_the_installer_are_reported(box, tmp_path):
    lonely = tmp_path / "lonely"
    lonely.mkdir()
    shutil.copy(INSTALL, lonely / "install.sh")
    proc = subprocess.run([BASH, str(lonely / "install.sh"), "--dry-run"], env=box.env(), capture_output=True,
                          text=True, input="", timeout=60)
    assert proc.returncode == 1
    assert "is missing next to the installer" in proc.stderr


def test_installer_never_writes_into_its_own_folder(box):
    before = {str(p.relative_to(ROOT)): p.stat().st_mtime_ns for p in ROOT.rglob("*")
              if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts}
    full_install(box)
    after = {str(p.relative_to(ROOT)): p.stat().st_mtime_ns for p in ROOT.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts}
    assert before == after


def test_every_file_the_installer_copies_exists_in_the_project():
    text = INSTALL.read_text(encoding="utf-8")
    for name in re.findall(r'"\$HERE/([A-Za-z0-9_./*-]+)"', text):
        assert (ROOT / name).exists(), name


def test_plasmoid_id_in_metadata_matches_the_directory_the_installer_uses():
    import json
    metadata = json.loads((ROOT / "package" / "metadata.json").read_text(encoding="utf-8"))
    match = re.search(r'^PLASMOID_ID="([^"]+)"$', INSTALL.read_text(encoding="utf-8"), re.M)
    assert match and metadata["KPlugin"]["Id"] == match.group(1)
    assert metadata["KPlugin"]["Authors"] == [{"Name": "1FSK1"}]
