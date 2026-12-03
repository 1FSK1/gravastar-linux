# GravaStar for Linux — v2.7.1

Unofficial Linux support for **GravaStar Mercury wireless gaming mice**: Mercury M1 Pro, Mercury M2, Mercury X PRO, Mercury X and
X AIR (called M1, M2, X PRO, X and X AIR in the vendor software). It shows the battery level and DPI and sets DPI, polling rate, sensor
options, button assignments, macros and RGB lighting, which GravaStar offers only in its Windows program. Comes with a KDE Plasma 6 widget,
a settings window, a tray icon and status-bar output. Not affiliated with GravaStar; the name belongs to its owner.

**English** below, **po polsku** [niżej](#po-polsku).

> **Status in one line.** Tested on one setup: Fedora with KDE Plasma 6 and a GravaStar Mercury M1 Pro on its 2.4 GHz receiver
> (`3554:f548`). Everything else is implemented from the vendor software but **not tested yet**; the tables below say exactly what.
> A report of any result, good or bad, helps ([how to report](#reporting)).

## English

### Supported mice and what was tested

| Mouse (shop name) | Name in the software | MID | Sensor | Status |
|---|---|---|---|---|
| GravaStar Mercury M1 Pro | M1 | 01 | 3395 | **Tested** on the author's mouse |
| GravaStar Mercury M2 | M2 | 02 | 3395 | Not tested; same sensor and code path as the M1 Pro, expected to work |
| GravaStar Mercury X PRO (8K) | X PRO | 03 | 3950 | Not tested; taken from the vendor software |
| GravaStar Mercury X | X | 04 | 3950 | Not tested; taken from the vendor software |
| GravaStar X AIR | X AIR | 05 | 3950 | Not tested; taken from the vendor software |

MID is the model number the mouse reports about itself. The shop names were matched to the names in the software by hand; if one is
wrong, please say so. The 3950 sensor adds a 0.7 mm lift-off option. A GravaStar mouse that is not in this list is not supported yet.

| Connection | Status |
|---|---|
| 2.4 GHz USB receiver `3554:f548` | **Tested** |
| Other IDs from the vendor configuration: `3554:f549`, `3554:f54b`, `3554:f575`, `3554:f576`, `3554:f577` (USB cable, other receiver variants) | Allowed by the udev rule, not tested |
| Bluetooth | Not supported: the program talks to the USB receiver |

What works on the tested M1 Pro:

| Feature | Status |
|---|---|
| Battery percentage and charging state | **Tested**: the readings were measured on the mouse |
| DPI read-out | **Tested** |
| Performance settings (polling rate, sensor mode, lift-off distance, Motion Sync, Peak Performance, Debounce ...) | Works on the M1 Pro; every change is read back from the mouse and shown as confirmed only if the mouse agrees. The range of Debounce values is unconfirmed |
| Buttons | Reading and the order of the six buttons are confirmed; every write is read back, after an automatic backup. The DPI + / − button functions are unconfirmed |
| Macros | Implemented from the vendor protocol; the meaning of the repeat count and of the delays is unconfirmed |
| Lighting | Implemented from the vendor protocol; the effect on the LEDs is not independently confirmed |

And on the software side:

| Software | Status |
|---|---|
| Fedora with KDE Plasma 6: installer, monitor service, widget, settings window | **Tested** |
| Other distributions (Debian/Ubuntu, Arch, openSUSE ...) | Untested: the installer's package names come from those distributions' documentation and were checked only against stand-in commands |
| Tray icon on other desktops, status-bar output (`--waybar`, `--text`) | Untested |
| Automated tests (run on GitHub on every push) | Pass. They cover the protocol with a simulated mouse memory, the installer with stand-in commands and the QML logic, but no real mouse and no real Qt window |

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

### Light on the desktop

The widget lives inside `plasmashell` (the process that also draws the panel and the volume OSD), and every read it makes is a small process,
so it keeps them few. Since v2.7.1 it reads the battery from the cache file (a one-line `cat`, no USB) every 5 s while only the panel icon is
shown and every 0.3 s while the popup is open, asks for the interface language only at the start, when the popup opens and about once a minute,
and decodes pictures of your own off the GUI thread. Up to v2.7.0 it started a Python process every 3 s and a `cat` every second (8 times a
second with the popup open); on some setups that made the volume wheel on the panel stutter and the popup open unevenly. This is based on
counting processes, not on profiling a real Plasma: if something still feels slow, [report it](#reporting) with the `plasmashell` CPU use.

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

Open a *Compatibility report* issue: distribution, desktop, mouse model, the receiver ID (`lsusb | grep 3554`), `gravastar-battery --version`
and what worked.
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

Nieoficjalna obsługa bezprzewodowych myszy **GravaStar Mercury** w Linuksie: Mercury M1 Pro, Mercury M2, Mercury X PRO, Mercury X i X AIR
(w programie producenta nazywają się M1, M2, X PRO, X i X AIR). Pokazuje baterię i DPI oraz ustawia DPI, częstotliwość raportowania, opcje
sensora, przypisania przycisków, makra i podświetlenie RGB, czyli to, co producent daje tylko w programie na Windows. Jest w zestawie widżet
KDE Plasma 6, okno ustawień, ikona w zasobniku i wyjście dla pasków stanu. Projekt nie jest powiązany z GravaStar.

### Obsługiwane myszy i co przetestowano

| Mysz (nazwa w sklepie) | Nazwa w programie | MID | Sensor | Stan |
|---|---|---|---|---|
| GravaStar Mercury M1 Pro | M1 | 01 | 3395 | **Przetestowana** na myszy autora |
| GravaStar Mercury M2 | M2 | 02 | 3395 | Nieprzetestowana; ten sam sensor i ta sama ścieżka kodu co M1 Pro, powinna działać |
| GravaStar Mercury X PRO (8K) | X PRO | 03 | 3950 | Nieprzetestowana; dane z programu producenta |
| GravaStar Mercury X | X | 04 | 3950 | Nieprzetestowana; dane z programu producenta |
| GravaStar X AIR | X AIR | 05 | 3950 | Nieprzetestowana; dane z programu producenta |

MID to numer modelu, który mysz sama zgłasza. Nazwy ze sklepu dopasowano do nazw w programie ręcznie; jeśli któraś jest błędna, napisz o tym.
Sensor 3950 ma dodatkową opcję wysokości odrywania 0,7 mm. Myszy GravaStar spoza tej listy nie są jeszcze obsługiwane.

| Połączenie | Stan |
|---|---|
| Odbiornik USB 2,4 GHz `3554:f548` | **Przetestowane** |
| Pozostałe identyfikatory z konfiguracji producenta: `3554:f549`, `3554:f54b`, `3554:f575`, `3554:f576`, `3554:f577` (kabel USB, inne odbiorniki) | Dopuszczone w regule udev, nieprzetestowane |
| Bluetooth | Nieobsługiwane: program rozmawia z odbiornikiem USB |

Co działa na przetestowanej M1 Pro:

| Funkcja | Stan |
|---|---|
| Procent baterii i stan ładowania | **Przetestowane**: odczyty zmierzono na myszy |
| Odczyt DPI | **Przetestowane** |
| Ustawienia wydajności (częstotliwość raportowania, tryb sensora, wysokość odrywania, Motion Sync, Peak Performance, Debounce ...) | Działa na M1 Pro; każda zmiana jest odczytywana z myszy i pokazana jako potwierdzona tylko wtedy, gdy mysz się zgadza. Zakres wartości Debounce jest niepotwierdzony |
| Przyciski | Odczyt i kolejność sześciu przycisków potwierdzone; każdy zapis jest odczytywany z powrotem, po automatycznej kopii zapasowej. Funkcje przycisków DPI + / − są niepotwierdzone |
| Makra | Zrobione według protokołu producenta; znaczenie liczby powtórzeń i opóźnień jest niepotwierdzone |
| Podświetlenie | Zrobione według protokołu producenta; wpływ na diody nie jest niezależnie potwierdzony |

A po stronie oprogramowania:

| Oprogramowanie | Stan |
|---|---|
| Fedora z KDE Plasma 6: instalator, usługa monitora, widżet, okno ustawień | **Przetestowane** |
| Inne dystrybucje (Debian/Ubuntu, Arch, openSUSE ...) | Nieprzetestowane: nazwy pakietów w instalatorze pochodzą z dokumentacji tych dystrybucji i sprawdzono je tylko na zastępczych poleceniach |
| Ikona w zasobniku na innych pulpitach, wyjście dla pasków stanu (`--waybar`, `--text`) | Nieprzetestowane |
| Testy automatyczne (uruchamiane na GitHubie przy każdym wysłaniu zmian) | Przechodzą. Sprawdzają protokół na symulowanej pamięci myszy, instalator na zastępczych poleceniach i logikę QML, ale bez prawdziwej myszy i bez prawdziwego okna Qt |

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
- Zgłoszenia: formularz *Compatibility report* (dystrybucja, pulpit, model myszy, wynik `lsusb | grep 3554`, wersja, co działa).

### Lekki dla pulpitu

Widżet działa w procesie `plasmashell` (to on rysuje też panel i okienko głośności), a każdy jego odczyt to mały proces, więc widżet stara się ich uruchamiać
jak najmniej. Od v2.7.1 czyta baterię z pliku cache (jednowierszowe `cat`, bez USB) co 5 s, gdy widać samą ikonę w panelu, i co 0,3 s przy otwartym okienku;
o język interfejsu pyta tylko przy starcie, przy otwarciu okienka i mniej więcej raz na minutę, a zdjęcia z własnego folderu dekoduje poza głównym wątkiem.
Do v2.7.0 uruchamiał co 3 s proces Pythona i co sekundę `cat` (8 razy na sekundę przy otwartym okienku); na części komputerów powodowało to szarpanie
przy przewijaniu głośności kółkiem na panelu i nierówne otwieranie okienka. To wynik liczenia procesów, nie profilowania na prawdziwej Plasmie:
jeśli coś nadal wolno działa, proszę [zgłosić](#reporting) razem z użyciem procesora przez `plasmashell`.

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
