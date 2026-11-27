# GravaStar for Linux — v2.7.0

Unofficial Linux support for GravaStar wireless mice (M1, M2, X PRO, X, X AIR): battery, DPI, polling rate, buttons, macros, lighting
and performance settings. Not affiliated with GravaStar; the name belongs to its owner.

**English** below, **po polsku** [niżej](#po-polsku).

> **Status.** Developed and tested on one machine: Fedora with KDE Plasma 6 and a GravaStar M1 Pro (receiver `3554:f548`).
> Other distributions, the other four models (their protocol tables come from the vendor software) and the tray icon on other
> desktops are **untested**; please tell us what you find (see [Reporting](#reporting)). The installer's package names for Debian/Ubuntu,
> Arch and openSUSE come from those distributions' documentation and were checked only against stand-in commands in
> `tests/test_installer.py`.

## English

### What is in the box

| Part | What it does | Where it runs |
|---|---|---|
| `gravastar-battery` | Monitor service, the only program that talks to the receiver (`/dev/hidraw`); API for the others | any Linux with Python 3.8+ |
| `gravastar-settings` | Settings window: DPI, performance, buttons, macros, lighting, info | any desktop, needs Qt 6 for Python (PySide6 or PyQt6) |
| `gravastar-tray` | Tray icon with battery percentage and DPI | desktops with a StatusNotifier tray (KDE, XFCE, LXQt, Cinnamon, MATE ...; GNOME needs the AppIndicator extension) |
| Plasma widget | Battery and DPI in the panel, gear opens the settings window | KDE Plasma 6 only |
| `--waybar`, `--text`, `--json` | One-line output for status bars and scripts, read from the cache file only | anywhere |

The interface speaks English and Polish.

### Install

Unpack the archive, then double-click `Zainstaluj-GravaStar.desktop` (on GNOME first right-click, "Allow Launching"), or run

```bash
./install.sh            # install or update
./install.sh --dry-run  # only show what would be done
./install.sh --uninstall
```

The installer recognises the distribution, asks for your password once and installs the monitor service, the udev rule (so the
receiver works without root), the settings app, the tray icon and, on KDE Plasma 6, the widget. Qt comes from the distribution:

| Family | Manager | Packages |
|---|---|---|
| Fedora, RHEL, Rocky, Alma | `dnf` | `python3-pyside6` |
| Debian, Ubuntu, Mint, Pop!_OS | `apt-get` | `python3-pyside6.*` modules and `qml6-module-*` (only those apt knows) |
| Arch, Manjaro, EndeavourOS | `pacman` | `pyside6 qt6-declarative` |
| openSUSE | `zypper` | `python3XX-pyside6` (number follows the system Python) |
| other | none | private PySide6 from PyPI in `~/.local/share/gravastar-settings-venv` (`--pip` forces it) |

Options: `--yes`, `--no-widget`, `--no-tray`, `--no-app`, `--tray-autostart`, `--no-tray-autostart`, `--skip-qt-install`, `--pip`,
`--restart-plasma`, `--help`. The service is a systemd user service, or an XDG autostart entry without systemd. Your settings and
button backups in `~/.config/gravastar-battery/` are kept on uninstall.

On KDE, refresh Plasma after installing the widget (the installer offers to do it):

```bash
kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell
```

### Use

- Settings window: application menu → "GravaStar — Mouse settings", or `gravastar-settings`. Every write is verified by reading it back.
  A backup of the button assignment is made before the first change.
- Status bars, for example waybar:

  ```json
  "custom/gravastar": { "exec": "gravastar-battery --waybar", "return-type": "json", "interval": 5 }
  ```

  Classes: `ok`, `charging`, `low` (up to 20 %), `critical` (up to 10 %), `disconnected`. `gravastar-battery --text` prints
  `GravaStar M1  87%  DPI 1600`; `--json` prints all fields.
- Your own mouse picture: see [below](#your-own-mouse-picture).
- Diagnostics: `gravastar-battery --cached` (raw line), `--api`, `--version`, `gravastar-settings --check` (self-test),
  `systemctl --user status gravastar-battery-monitor.service`, `journalctl --user -u gravastar-battery-monitor -f`,
  `gravastar-battery --battery-log`, `gravastar-battery --pictures 01` (which own pictures were found) and the app log
  `~/.cache/gravastar-battery/settings.log`.

### Your own mouse picture

The widget popup and the Buttons page show a drawing of a generic mouse. To see a picture of your own mouse instead, put files into
`~/.config/gravastar-battery/pictures/` (png, jpg or webp, up to 8 MB each). The folder is only read: nothing is copied or sent anywhere.

| File | Used for |
|---|---|
| `mouse.png` or `mouse-01.png` | the small picture in the widget popup |
| `buttons.png` or `buttons-01.png` | the picture on the Buttons page (without it, the mouse picture is used) |
| `points.json` | where the six buttons are on that picture |

`-01` is the model: 01 M1, 02 M2, 03 X PRO, 04 X, 05 X AIR. A file with the model wins over the one without, so one folder can hold
pictures of several mice. `points.json` holds one list of six `[x, y]` pairs per model, or under `"default"`:

```json
{ "default": [[0.24, 0.18], [0.74, 0.18], [0.50, 0.21], [0.13, 0.66], [0.13, 0.50], [0.50, 0.40]] }
```

`x` and `y` are fractions of the picture width and height (0 = left or top, 1 = right or bottom); the order is Left, Right, Middle,
Back, Forward, DPI, the numbers 1 to 6 on the page. The Buttons page uses a picture of yours only together with these six points, so
that the numbered tags always sit on the buttons; without `points.json` it keeps the drawing. Changes show up after the widget is
restarted (refresh Plasma) or the settings app is opened again. A picture that cannot be loaded is replaced by the drawing.

### Safety

The app writes settings (buttons, macros, lighting, performance) into the mouse's memory. Writing was derived from the vendor
software's protocol and is verified by reading back, but use it at your own risk and change one setting at a time on a model that
has not been tested yet. Details on what is and is not verified: [`docs/funkcje.pl.md`](docs/funkcje.pl.md) (Polish).

### Reporting

Open a *Compatibility report* issue: distribution, desktop, mouse model, `gravastar-battery --version` and what worked.
"It works" is as useful as "it does not". If something fails, add the output of the diagnostic commands above.

### Development

```bash
python3 -m pytest -q                  # no mouse and no Qt needed (Qt layers are tested against stand-ins)
python3 tools/build_app_qml.py        # regenerate app/qml from package/contents/ui (--check to verify)
python3 tools/make_mouse_art.py       # redraw the mouse pictures (needs rsvg-convert or ImageMagick)
```

Layout: `gravastar-battery` (daemon), `app/` (settings app and tray), `package/` (Plasma widget and the shared QML),
`install.sh`, `tests/`, `tools/`, `docs/`, [`PROTOCOL_NOTES.md`](PROTOCOL_NOTES.md) (protocol), [`CHANGELOG.md`](CHANGELOG.md).

Author: 1FSK1. License: MIT.

## Po polsku

Nieoficjalna obsługa bezprzewodowych myszy GravaStar (M1, M2, X PRO, X, X AIR) w Linuksie: bateria, DPI, częstotliwość raportowania,
przyciski, makra, podświetlenie i ustawienia wydajności. Projekt nie jest powiązany z GravaStar.

**Stan testów.** Sprawdzone na jednym komputerze: Fedora z KDE Plasma 6 i mysz GravaStar M1 Pro. Pozostałe dystrybucje, cztery inne
modele i ikona w zasobniku na innych pulpitach są **nieprzetestowane**; będziemy wdzięczni za zgłoszenia.

### Instalacja

Rozpakuj archiwum i kliknij dwukrotnie `Zainstaluj-GravaStar.desktop` (w GNOME najpierw prawy przycisk → „Zezwól na uruchamianie”)
albo w terminalu uruchom `./install.sh`. Instalator rozpozna system (Fedora, Debian/Ubuntu, Arch, openSUSE), raz zapyta o hasło i zainstaluje
demon, regułę udev, usługę monitora, aplikację ustawień, ikonę w zasobniku oraz, na KDE Plasma 6, widżet. `./install.sh --dry-run` pokazuje,
co zostałoby zrobione, `./install.sh --uninstall` usuwa wszystko (ustawienia i kopie przycisków w `~/.config/gravastar-battery` zostają).

Po instalacji widżetu odśwież Plasmę (instalator zapyta, czy zrobić to za ciebie):

```bash
kquitapp6 plasmashell; rm -rf ~/.cache/plasmashell/qmlcache; kstart plasmashell
```

### Użycie

- Okno ustawień: menu aplikacji → „GravaStar — Ustawienia myszy” albo `gravastar-settings`. Każdy zapis jest sprawdzany odczytem;
  przed pierwszą zmianą przycisków powstaje kopia zapasowa.
- Paski stanu (waybar, polybar, i3blocks): `gravastar-battery --waybar`, `--text`, `--json`.
- Diagnostyka: `gravastar-battery --cached`, `gravastar-settings --check`, `systemctl --user status gravastar-battery-monitor.service`,
  `journalctl --user -u gravastar-battery-monitor -f`, `gravastar-battery --battery-log`.
- Zgłoszenia: formularz *Compatibility report* (dystrybucja, pulpit, model myszy, wersja, co działa).

### Własny obrazek myszy

Okienko widżetu i strona Przyciski pokazują rysunek ogólnej myszy. Żeby zobaczyć zdjęcie własnej myszy, wrzuć pliki do
`~/.config/gravastar-battery/pictures/` (png, jpg albo webp, do 8 MB). Folder jest tylko czytany: nic nie jest kopiowane ani wysyłane.

- `mouse.png` albo `mouse-01.png`: małe zdjęcie w okienku widżetu (`-01` to model: 01 M1, 02 M2, 03 X PRO, 04 X, 05 X AIR; plik z modelem
  wygrywa z plikiem bez modelu).
- `buttons.png` albo `buttons-01.png`: zdjęcie na stronie Przyciski (gdy go nie ma, służy zdjęcie myszy).
- `points.json`: gdzie są sześć przycisków, jako ułamki szerokości i wysokości zdjęcia (0 = lewo lub góra, 1 = prawo lub dół), w kolejności
  Left, Right, Middle, Back, Forward, DPI (numery 1–6 na stronie), np.
  `{"default": [[0.24,0.18],[0.74,0.18],[0.50,0.21],[0.13,0.66],[0.13,0.50],[0.50,0.40]]}`; dla jednego modelu klucz `"01"` itd.

Strona Przyciski używa własnego zdjęcia tylko razem z tymi sześcioma punktami (żeby numerowane znaczniki leżały na przyciskach); bez
`points.json` zostaje rysunek. Zmiany widać po odświeżeniu Plasmy albo ponownym otwarciu aplikacji. Zdjęcie, którego nie da się wczytać,
jest zastępowane rysunkiem. `gravastar-battery --pictures 01` pokazuje, jakie pliki zostały znalezione.

### Dokumentacja

[`docs/historia-zmian.pl.md`](docs/historia-zmian.pl.md) (szczegółowa historia zmian), [`docs/funkcje.pl.md`](docs/funkcje.pl.md)
(funkcje, makra, ograniczenia), [`PROTOCOL_NOTES.md`](PROTOCOL_NOTES.md) (protokół), [`CHANGELOG.md`](CHANGELOG.md).
Autor: 1FSK1. Licencja: MIT.
