# Changelog

Short notes in English. Detailed notes in Polish, with the technical background of each change, are in
[`docs/historia-zmian.pl.md`](docs/historia-zmian.pl.md).

## 2.7.1

- Lighter widget. With the widget installed, scrolling the volume with the mouse wheel on the panel lagged, and opening the popup and the
  settings was not smooth: every read the widget makes is a process started by `plasmashell`, which also draws the panel and the volume
  OSD, and there were too many of them. The language was read by starting the whole Python daemon every 3 s; now it is asked at the start,
  when the popup opens and about once a minute. The battery file is read every 5 s while only the panel icon is shown (was 1 s) and
  every 0.3 s while the popup is open (was 0.12 s), which cuts the processes started by the widget from about 80 to 13 a minute with the
  icon alone, and from about 520 to 206 with the popup open. Opening the popup reads at once, and the fast rate pauses while the
  settings app is starting. Not profiled on a real Plasma: the change follows from counting processes, please report if it still stutters.
- Pictures of your own are decoded off the GUI thread and no larger than the picture box needs, so a full-size photo cannot stall the popup.
- The settings snapshot is rebuilt only when a value changed, not after every read.
- README: the supported mice with their shop names and model numbers, and exactly what was tested (mouse, connection, features,
  distributions) and what was not. The compatibility form asks for the receiver ID and the connection too.

## 2.7.0

- Own pictures: put a photo of your mouse into `~/.config/gravastar-battery/pictures/` and the widget popup and the Buttons page
  show it instead of the drawing (see the README). The folder is only read; the files never leave your computer and are not part
  of this repository. `gravastar-battery --pictures [MID]` shows which files it found.
- New drawings for everybody else: a glossy button deck, rubber wheel, matte palm shell and a glowing light bar; every model has its
  own finish and light colour (still a generic mouse, not a copy of any product). Button tags stay where they were.

## 2.6.3

- The mouse pictures (Buttons page, widget popup) are original drawings now: a schematic top view of a generic mouse, drawn by
  `tools/make_mouse_art.py`, instead of product photos. Only the shell colour differs per model. Button tags were re-placed.
- Documentation reorganised: `README.md` (English and Polish), this changelog, details in `docs/`.

## 2.6.2

- Author set to 1FSK1. The Plasma widget has a new id, `org.gravastar.linux.battery`: remove the old widget (panel and
  `~/.local/share/plasma/plasmoids/`) and add it again.

## 2.6.1

- The installer restarts Plasma reliably: it waits until the old shell is gone, starts the new one (systemd unit, `kstart`, or
  `plasmashell`), checks that it came back and prints the command if it did not.

## 2.6.0

- One-click installer (`Zainstaluj-GravaStar.desktop` or `./install.sh`): recognises Fedora/RHEL (`dnf`), Debian/Ubuntu (`apt`),
  Arch (`pacman`) and openSUSE (`zypper`), falls back to a private PySide6 from PyPI, asks for the password once, works with systemd
  or XDG autostart, `--uninstall`, `--dry-run`.
- Tray icon (`gravastar-tray`): battery percentage in a coloured frame, bolt while charging, tooltip with model, battery and DPI.
- Status-bar output: `gravastar-battery --waybar` (JSON) and `--text`; they read only the cache file.

## 2.5.4

- Sliders snap to whole steps while dragging.

## 2.5.3

- The scroll bar has its own lane and no longer covers the content.

## 2.5.2

- The widget popup is drawn like the settings window.
- DPI changes show up within a fraction of a second (event-driven re-reads, one-shot cache reads, no `fsync` on every write).

## 2.5.1

- The battery percentage is computed in the daemon with the algorithm of the vendor software (voltage table, slow ticking), so the
  widget and the app always show the same value. While charging it rises one point per 10 s.

## 2.5.0

- Reading and writing work for all five models (MID 01–05: M1, M2, X PRO, X, X AIR). The LOD scale follows the sensor.

## 2.3.5 – 2.3.9

- Battery percentage while charging estimated from the voltage, then shown in the window header, then moved to the Info tab
  (the estimate was replaced by the 2.5.1 algorithm).

## 2.3.4

- While charging the daemon polls the battery every 5 s and retries quickly after a missing answer; `gravastar-battery --battery-log`
  records the receiver's readings.

## 2.3.3

- Polish names and tooltips for the performance settings.

## 2.3.2

- Macros read back from the mouse are shown as compact scripts (`type`, `key`, `click`, `delay`) instead of a list of key events.

## 2.3.1

- The Macros page lists the macros stored in the mouse and can load or remove them.

## 2.3.0

- The Buttons page shows a picture of the mouse with numbered tags on the six buttons.

## 2.2.0

- New look of the settings window (dark palette with one yellow accent, cut corners, monospace values).

## 2.1.0

- Interface language: English and Polish (`--language`, `--set-language`), shared by the app, the widget and the daemon messages.

## 2.0.2

- Fixed the order of the side buttons (Back, Forward) in the list and in the factory reset.

## 2.0.1

- The gear in the widget opens the settings app; the app allows a single instance.

## 2.0.0

- Layered architecture: the daemon is the only owner of `/dev/hidraw` and offers an API (`--api`, `--json`, control socket);
  the settings app is a separate Qt/QML program that runs on any desktop; the Plasma widget uses the same daemon.

## 1.x

- 1.12: performance settings (LOD, sensor mode, peak performance, debounce), button assignment (shortcuts, media keys, DPI, scroll,
  macros), macro editor; every write is verified by reading it back; automatic backups of the buttons.
- 1.11: writing settings (lighting, DPI, polling rate, ...), report mode and lighting protocol corrections.
- 1.10: settings window, details popup, battery and DPI in one row.
