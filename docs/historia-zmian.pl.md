# Historia zmian (szczegółowa, po polsku)

Krótka lista zmian po angielsku jest w [`CHANGELOG.md`](../CHANGELOG.md). Tu są pełne opisy, w tym tło techniczne decyzji.
Opisy sprzed 2.6.3 wspominają „zdjęcia” myszy: do 2.6.2 były to zdjęcia producenta, od 2.6.3 własne ilustracje.

## Co nowego w 2.7.1 — lżejszy widżet (koniec szarpania przy głośności i otwieraniu okienka)

**Objaw.** Przy zainstalowanym widżecie przewijanie głośności kółkiem myszy na panelu szarpało, a otwieranie okienka widżetu i klikanie w ustawienia
nie było płynne. Po usunięciu widżetu głośność działała normalnie, więc przyczyna leżała w widżecie.

**Przyczyna.** Widżet nie może czytać plików sam (QML nie ma do tego dozwolonego API), więc każdy odczyt to proces uruchamiany przez `plasmashell`,
czyli przez ten sam program, który rysuje panel i okienko głośności (OSD). Takich procesów było za dużo:

- język interfejsu czytało źródło z `interval: 3000`, które co 3 s uruchamiało cały program `gravastar-battery --language` (Python, ok. 90 ms czasu na wywołanie; pomiar: pięć wywołań w środowisku testowym); samo ustawienie języka zmienia się rzadko;
- plik `state.txt` był czytany co 1 s (przy otwartym okienku co 0,12 s, czyli ponad 8 razy na sekundę).

Razem to ok. 80 procesów na minutę przy samej ikonie w panelu i ok. 520 na minutę przy otwartym okienku.

**Co zmieniono.**

- Język: źródło jest jednorazowe (`interval: 0`) i pytane tylko przy starcie widżetu, przy każdym otwarciu okienka oraz zegarem: co 60 s przy zamkniętym
  okienku, co 10 s przy otwartym. Zmiana języka w aplikacji ustawień dociera więc do widżetu najpóźniej przy następnym otwarciu okienka. Odpowiedź, która jeszcze
  nie przyszła, nie jest pytana drugi raz (5 s), a zgubiona nie blokuje dalszych pytań.
- Odczyt baterii: co 5 s, gdy widać samą ikonę (było 1 s), i co 0,3 s przy otwartym okienku albo oknie ustawień wbudowanym w widżet (było 0,12 s). Otwarcie okienka
  odczytuje plik od razu, więc nic się nie opóźnia. Gdy uruchamia się aplikacja ustawień (kliknięcie w zębatkę; start Qt to najcięższa rzecz, jaka się wtedy dzieje),
  szybki odczyt jest wstrzymany. Demon i tak dopytuje DPI co 0,25 s po zdarzeniu, więc 0,3 s nie opóźnia pokazywania zmiany DPI w sposób widoczny.
- Po zmianie: przy samej ikonie ok. 13 procesów na minutę (12 × `cat` i 1 × Python), przy otwartym okienku ok. 206 (200 × `cat` i 6 × Python).
- Zdjęcia z własnego folderu (okienko widżetu i strona Przyciski) są dekodowane w osobnym wątku (`asynchronous: true`), a zdjęcie na stronie Przyciski nie większe niż
  dwukrotność pola 432 × 356 (`sourceSize`); wcześniej zdjęcie z aparatu byłoby dekodowane w całości w głównym wątku.
- `snapshotLightConfirmed()` (po każdym odczycie) tworzy nowy obiekt tylko wtedy, gdy któraś wartość się zmieniła.

**Czego nie zmieniono.** Ramki `GsFrame` mają wygładzaną warstwę (`layer.samples: 4`); rysowane są tylko przy otwartym okienku lub oknie ustawień, więc nie mają wpływu
na głośność przy zamkniętym okienku. Jeśli samo otwieranie okienka nadal będzie szarpać, to kolejny kandydat do sprawdzenia.

**Uwaga o sprawdzeniu.** To jest wynik analizy kodu i liczenia procesów, nie profilowania na prawdziwej Plasmie. Testy (`tests/test_widget_load.py`) pilnują tego, żeby żadne źródło
nie powtarzało polecenia samo, żeby odczyt przy otwartym okienku nie był częstszy niż co 250 ms, a przy samej ikonie niż co 3 s, i żeby język nie wracał do odpytywania co kilka sekund.
Potwierdzenie na prawdziwym komputerze (czy kółko głośności już się nie zacina) czeka na zgłoszenie.

**Dokumentacja** (wcześniej „Unreleased”): w README nazwy obsługiwanych myszy tak, jak są w sklepie, i co dokładnie przetestowano, a czego nie; formularz zgłoszeń pyta o ID odbiornika i rodzaj połączenia.

## Co nowego w 2.7.0 — własne zdjęcie myszy i ładniejsze rysunki

**Własne zdjęcie.** Widżet i aplikacja ustawień potrafią pokazać zdjęcie myszy, które użytkownik położył w
`~/.config/gravastar-battery/pictures/`. Zdjęcia nie należą do repozytorium i nigdzie nie są kopiowane ani wysyłane; folder jest tylko czytany.
Demon ma nowe polecenie `gravastar-battery --pictures [MID]`: wypisuje jedną linię JSON (`dir`, `mouse`, `buttons`, `points`) z adresami `file:///…`
plików, które znalazł, i z położeniem sześciu przycisków. Widżet pyta o to raz na model (przy starcie bez znanego modelu, potem po rozpoznaniu MID),
przez tę samą kolejkę poleceń co odczyt przycisków, więc nic nie dotyka USB.

Zasady (sprawdzają je testy w `tests/test_own_pictures.py`):

- dozwolone rozszerzenia: png, jpg, jpeg, webp; pusty plik, katalog albo plik większy niż 8 MB jest pomijany;
- plik z modelem (`mouse-01.png`) wygrywa z plikiem bez modelu (`mouse.png`); MID jest sprawdzany (1–8 znaków ASCII, litery i cyfry), żeby nie dało się
  wyjść poza folder;
- zdjęcie na stronie Przyciski (`buttons*`, a w zastępstwie `mouse*`) działa tylko razem z `points.json`: sześć par `[x, y]` jako ułamki 0–1, wpis modelu
  albo `"default"`; wpis niepoprawny (zła liczba, liczba spoza zakresu, NaN, tekst) znaczy „bez punktów”, a wtedy zostaje rysunek ze znacznikami;
- po stronie QML `Logic.parsePictures` przyjmuje tylko adresy `file:///…` z rozszerzeniem obrazka, a `Photos.fit` przelicza ułamki na piksele pola 432 × 356,
  w którym zdjęcie jest wpisane w całości i wycentrowane (znaczniki leżą więc tam, gdzie przyciski, niezależnie od proporcji zdjęcia);
- zdjęcie, którego Qt nie może wczytać, jest porzucane i wraca rysunek.

**Nowe rysunki.** Rysunek ogólnej myszy jest ładniejszy: wypukły, błyszczący panel przycisków, matowa obudowa, gumowe kółko, ślizgi chwytu na bokach i świecący
pasek z tyłu; każdy model ma własne wykończenie i kolor światła (M1 stal i błękit, M2 czerń i zieleń, X PRO srebro i fiolet, X grafit i bursztyn, X AIR przydymione
szkło z widocznymi elementami). To nadal ogólna mysz, nie kopia żadnego produktu. Położenia przycisków się nie zmieniły (`Photos.js`).

## Co nowego w 2.6.3 — własne ilustracje myszy i uporządkowana dokumentacja

Do 2.6.2 strona Przyciski i okienko widżetu pokazywały zdjęcia producenta. Teraz są to własne ilustracje: schematyczny widok myszy z góry
(front u góry, przyciski boczne przy lewej krawędzi), taki sam kształt dla wszystkich modeli, różny tylko kolor obudowy. Rysuje je
`tools/make_mouse_art.py` (SVG → PNG przez `rsvg-convert` albo ImageMagick), a znaczniki 1–6 są ustawione według rysunku (`Photos.js`,
test porównuje oba). Pliki `mouse0–4.png` (okienko widżetu) i `photo0–4.png` (strona Przyciski) mają te same nazwy co dawniej.
Dokumentacja jest podzielona: `README.md` (angielski i polski), `CHANGELOG.md`, a szczegóły po polsku w `docs/`.

## Co nowego w 2.6.2 — autor i nowy identyfikator widżetu

Widżet ma nowy identyfikator (`org.gravastar.linux.battery`) i wpisanego autora (1FSK1). Dla Plasmy to nowy widżet: jeśli instalowałeś wcześniejszą wersję,
usuń stary widżet z panelu oraz jego katalog z `~/.local/share/plasma/plasmoids/`, odśwież Plasmę i dodaj widżet „GravaStar Mouse Battery” ponownie.
Demon, aplikacja ustawień, ikona w zasobniku i ustawienia w `~/.config/gravastar-battery` nie zmieniają się.

## Co nowego w 2.6.1 — instalator naprawdę odświeża Plasmę

W 2.6.0 instalator zamykał Plasmę i od razu uruchamiał nową w tle, nie czekając, aż stara skończy się zamykać. Wtedy nowa instancja
kończy się od razu (w sesji działa jedna powłoka Plasmy) i panel znikał. Teraz instalator po kolei:

1. zamyka Plasmę (`kquitapp6 plasmashell`, a gdy Plasma jest usługą systemd użytkownika, `systemctl --user stop plasma-plasmashell.service`),
2. czeka, aż proces `plasmashell` naprawdę zniknie (do 15 s, potem go kończy `pkill -x plasmashell`),
3. czyści `~/.cache/plasmashell/qmlcache`,
4. uruchamia Plasmę (usługa, potem `kstart plasmashell`, potem `plasmashell` wprost) i czeka, aż proces wstanie,
5. pisze, że Plasma działa, albo, jeśli nie wstała, wypisuje polecenie `kstart plasmashell` (albo `plasmashell --replace &`).

Gdyby panel kiedyś zniknął: `kstart plasmashell`. Kroki 1–4 są sprawdzone w `tests/test_installer.py` na atrapach (wolne zamykanie starej powłoki,
powłoka, która się nie zamyka, nieudany `kstart`, usługa systemd, brak `pgrep`). Na prawdziwej Plasmie nie było to jeszcze sprawdzane.

## Co nowego w 2.6.0 — instalator na kliknięcie, ikona w zasobniku i wyjście dla pasków stanu

Widżet działa tylko na KDE Plasma 6, ale reszta (demon i aplikacja ustawień) jest przenośna. Ta wersja dodaje to, czego brakowało,
żeby GravaStar był użyteczny na każdym pulpicie Linuksa:

- **Instalator na kliknięcie.** Dwuklik na `Zainstaluj-GravaStar.desktop` (albo na `install.sh`) sam otwiera okno terminala, raz pyta o hasło
  administratora i instaluje wszystko, co pasuje do systemu. Na końcu okno czeka na Enter, żeby dało się przeczytać wynik.
  Instalator rozpoznaje dystrybucję i instaluje Qt jej własnym menedżerem pakietów:

  | Rodzina | Menedżer | Pakiety |
  |---|---|---|
  | Fedora, RHEL, Rocky, Alma | `dnf` | `python3-pyside6` |
  | Debian, Ubuntu, Mint, Pop!_OS | `apt-get` | `python3-pyside6.qtquickcontrols2` i pozostałe moduły PySide6 oraz `qml6-module-*` (tylko te, które apt zna) |
  | Arch, Manjaro, EndeavourOS | `pacman` | `pyside6 qt6-declarative` |
  | openSUSE | `zypper` | `python3XX-pyside6` (numer zgodny z Pythonem w systemie) |
  | inne | — | prywatny PySide6 z PyPI w `~/.local/share/gravastar-settings-venv` |

  Gdy pakiety dystrybucji nie dadzą Qt (brak sieci, zmieniona nazwa), instalator sam sięga po PySide6 z PyPI. `--pip` wymusza tę drogę.
- **Jedno hasło.** Wszystko, co wymaga roota (pakiety, demon w `/usr/local/bin`, reguła udev), jest zbierane do jednego skryptu i uruchamiane raz
  przez `sudo` (albo `pkexec`, albo od razu, gdy działasz jako root). Reszta instalacji dzieje się w katalogu domowym.
- **Usługa działa też bez systemd.** Z sesją systemd instalator tworzy usługę użytkownika `gravastar-battery-monitor.service`; bez niej wpisuje monitor
  do autostartu XDG i uruchamia go od razu.
- **Odinstalowanie:** `./install.sh --uninstall` usuwa usługę, aplikację, ikonę, widżet, launchery i pliki systemowe. Ustawienia i kopie przycisków
  w `~/.config/gravastar-battery` zostają. `--dry-run` pokazuje, co zostałoby zrobione, i niczego nie zmienia.
- **Ikona w zasobniku** (`gravastar-tray`, także z menu aplikacji): liczba procent baterii w ramce w kolorze stanu (zielony, żółty do 20 %,
  czerwony do 10 %, szary bez połączenia), znaczek błyskawicy podczas ładowania, dymek z modelem, baterią i DPI, menu z „Otwórz ustawienia”
  i „Zakończ”, lewy klik otwiera ustawienia. Powinna działać wszędzie tam, gdzie obszar powiadomień obsługuje StatusNotifierItem (KDE, XFCE, LXQt, Cinnamon, MATE, paski i3/sway z trayem);
  nie była sprawdzana na tych pulpitach.
  **GNOME** domyślnie nie pokazuje takich ikon: potrzebne jest rozszerzenie „AppIndicator and KStatusNotifierItem Support”
  (pakiet `gnome-shell-extension-appindicator`). Na KDE z widżetem ikona nie startuje sama, żeby nie dublować widżetu (`--tray-autostart` to zmienia).
- **Paski stanu** (waybar, polybar, i3blocks, własne skrypty): demon ma dwa nowe wyjścia, które czytają tylko plik pamięci podręcznej i nie dotykają USB:
  - `gravastar-battery --waybar` — jedna linia JSON (`text`, `alt`, `class`, `tooltip`, `percentage`); klasy `ok`, `charging`, `low`, `critical`, `disconnected`.
  - `gravastar-battery --text` — jedna linia, np. `GravaStar M1  87%  DPI 1600`.
  - `gravastar-battery --json` (od 2.0) — wszystkie pola jako JSON.

  Przykład dla waybar:

  ```json
  "custom/gravastar": {
      "exec": "gravastar-battery --waybar",
      "return-type": "json",
      "interval": 5
  }
  ```

  Do stylu: `#custom-gravastar.low { color: #f5c542; }`, `#custom-gravastar.critical { color: #e5484d; }`.

Opcje instalatora: `--yes`, `--no-widget`, `--no-tray`, `--no-app`, `--tray-autostart`, `--no-tray-autostart`, `--skip-qt-install`, `--pip`,
`--restart-plasma`, `--uninstall`, `--dry-run`, `--help`. Polski lub angielski wybierany jest z `LANG`.

Testy: `tests/test_installer.py` uruchamia prawdziwy `install.sh` w piaskownicy (fałszywy `HOME`, prefiks i katalog udev w katalogu tymczasowym oraz
`PATH` złożony wyłącznie z atrap `sudo`, `dnf`, `apt-get`, `pacman`, `zypper`, `systemctl`, `udevadm`, terminali). Sprawdza nazwy pakietów dla każdej rodziny,
układ plików, usługę z systemd i bez, `--uninstall`, ponowne uruchomienie, wybór terminala przy kliknięciu i błędy (brak sudo, odmowa hasła).
Atrapy nie są prawdziwym `apt` ani `pacman`: nazwy pakietów dla Debiana, Archa i openSUSE pochodzą z dokumentacji tych dystrybucji i nie były sprawdzone
na działającym systemie. Ikona w zasobniku jest testowana na atrapie Qt.

## Co nowego w 2.5.4 — suwaki zatrzymują się na pełnych wartościach

Suwaki Jasność i Szybkość animacji (1–10) miały skok ustawiony na 1, ale Qt domyślnie nie przyciąga uchwytu do kroków podczas
przeciągania (`snapMode: NoSnap`). Uchwyt zatrzymywał się więc między kreskami, a do myszy szła zaokrąglona wartość, która
nie zgadzała się z tym, co było widać. Teraz uchwyt przeskakuje z kreski na kreskę (`snapMode: Slider.SnapAlways` w `GsSlider`),
a liczba nad suwakiem zawsze odpowiada pozycji uchwytu.

## Co nowego w 2.5.3 — pasek przewijania nie leży już na treści

Na stronach z przewijaniem (Wydajność, Przyciski, Podświetlenie, Makra) pasek przewijania był rysowany przez styl Qt na samej treści:
ucinał końce suwaków i wartości `7/10`, `8/10` i stał w środku panelu zamiast przy krawędzi. Teraz strony mają własny pasek
(`GsScrollBar`) w osobnym torze 14 px przy prawej krawędzi panelu (`GsPageScroll`): treść kończy się przed nim, a sam pasek jest
cienki, kanciasty, pokazuje się tylko wtedy, gdy strona jest wyższa niż okno, a podczas przeciągania robi się żółty.

## Co nowego w 2.5.2 — okienko widżetu w stylu programu i szybki odczyt DPI

**Wygląd okienka widżetu.** Okienko, które otwiera się po kliknięciu ikony w panelu, jest teraz narysowane tak jak okno ustawień:
prawie czarna ramka ze ściętymi rogami i żółtym akcentem, karta z myszką, kontrolka stanu (zielona po połączeniu, czerwona bez),
nazwa modelu wersalikami z rozstrzelonymi literami, pod nią linia `MID 01 • Connected`, cienka linia z żółtym początkiem i dwa
odczyty: **BATTERY** i **DPI** dużą czcionką mono (DPI na żółto). Zębatka to kanciasty przycisk jak w oknie ustawień. Ikona w panelu
zostaje bez zmian, bo ma pasować do motywu pulpitu.

**DPI pokazywane od razu.** Opóźnienie nie brało się z samej myszki, tylko z drogi do ekranu:

- Widżet co 250 ms uruchamiał cały klient Pythona (`gravastar-battery --cached`), żeby przeczytać jeden wiersz pliku. Teraz czyta plik
  poleceniem `cat` (kilka milisekund), a odczyty startuje własny zegar: co 120 ms, gdy okienko albo okno ustawień jest otwarte,
  i co 1 s, gdy widać tylko ikonę w panelu. Każdy odczyt ma osobną treść polecenia, więc Plasma nie może oddać starej odpowiedzi.
- Aplikacja ustawień czyta ten sam plik w swoim procesie, teraz co 100 ms (było 250 ms).
- Demon czyta DPI w chwili zdarzenia z przycisku (debounce skrócony z 0,12 do 0,05 s) i ponawia odczyt, gdy odbiornik nie odpowie.
  Po zdarzeniu robi jeszcze dwa kontrolne odczyty (po 0,25 i 0,5 s): łapią szybką serię kliknięć i zdarzenie, które połknął odczyt
  czekający na inną odpowiedź. Co 10 s jest też spokojny odczyt kontrolny, który naprawia wszystko, co mimo to umknęło.
- Zapis pliku stanu nie czeka już na dysk (`fsync` usunięty): to pamięć podręczna, a czekanie opóźniało widoczność nowej wartości.

Jeżeli po aktualizacji DPI nadal się spóźnia, uruchom `journalctl --user -u gravastar-battery-monitor -f` i naciśnij przycisk DPI:
każda zmiana pojawia się tam jako `HID DPI event: 1600 -> 3200 DPI` w chwili naciśnięcia. Jeśli wpis jest od razu, a widżet się spóźnia,
przyczyną jest strona Plasmy; jeśli wpisu nie ma albo przychodzi późno, przyczyną jest odbiornik.

## Co nowego w 2.5.1 — procent baterii liczony algorytmem z programu producenta

Procent baterii (widżet, aplikacja, tooltip) pochodzi teraz z tego samego algorytmu, którego używa `HIDUsb.dll` oryginalnego
programu GravaStar. Zastępuje on wcześniejsze szacowanie z 2.3.5/2.3.6 (liniowo z napięcia, co 5 %), które zniknęło z widżetu.
Wartość liczy demon, więc widżet i aplikacja zawsze pokazują to samo; widżet wyświetla ją bez zmian.

**Jak to działa** (odtworzone z disassembly DLL, parametry takie jak w EXE: `UsbServer_SetBatteryOptimizeParam(0, 10000, 300000)`):

- Z napięcia powstaje „poziom z napięcia” — interpolacja liniowa po 21 punktach `BatteryParam` z `Config.ini` (0 %, 5 % … 100 %).
  Od 4110 mV poziom to 100, a przy ładowaniu 99.
- Pokazywana wartość nie jest procentem z odbiornika, tylko goni ten poziom, co 10 s o 1 punkt:
  - **na baterii** spada o 1 punkt na tik, dopóki jest wyżej niż poziom z napięcia; nigdy nie rośnie;
  - **podczas ładowania** rośnie o 1 punkt na tik, dopóki poziom z napięcia jest o więcej niż 10 punktów wyżej;
    gdy poziom z napięcia ma 95+ i pokazane jest 85+, tik trwa 300 s i wartość rośnie o 1 punkt na 5 minut, najwyżej do 99;
  - **100 %** pojawia się dopiero, gdy sam odbiornik zgłosi 100 przez 10 kolejnych tików po 100 ms;
  - poniżej 15 % wartość od razu spada do 15, a 0 z odbiornika daje 0;
  - gdy mysz nie odpowiada (bezczynna), zegar stoi, aż odpowie.
- Przy starcie demon przywraca ostatnio pokazaną wartość (`~/.cache/gravastar-battery/battery-shown.json`): do minuty ją
  bierze bez zmian, do pół godziny pilnuje, żeby nie odbiegła od poziomu z napięcia o więcej, niż pozwala tempo ładowania
  (0,028 %/s) i rozładowania (0,014 %/s), a starszą odrzuca.
- Tabele napięć: M2 (MID 02) ma inne trzy pierwsze punkty (3420, 3480, 3540) niż pozostałe modele (3170, 3230, 3300).
  Uwaga: w `Config.ini` sekcja `[Drive1]` to MID 02, a `[Drive2]` to MID 01.

**Co to zmienia w praktyce.** Po wpięciu kabla wartość nie skacze (odbiornik pokazuje wtedy fałszywe +20 %), tylko rośnie o 1 punkt co 10 s,
a potem co 5 minut, więc dojście do 99 % trwa około godziny. Zmiany są co 1 punkt, nie co 5 % (5 % było wcześniejszą
konwencją; program producenta nie zaokrągla). W dzienniku `gravastar-battery --battery-log` każda linia ma teraz też `shown=` obok
surowego `pct=`.

## Co nowego w 2.5.0 — zapis i odczyt działają dla wszystkich pięciu myszy (MID 01–05)

Do tej pory zapis (DPI, wydajność, podświetlenie, przyciski, makra) był włączony tylko dla M1 / MID 01. Teraz działa dla wszystkich
profili, które program rozpoznaje: **01 M1, 02 M2, 03 X PRO, 04 X, 05 X AIR**. Odczyt ustawień po starcie i ponawianie odczytu,
gdy mysz spała, też obejmują każdy z tych modeli.

**Skąd to wiadomo.** W kodzie programu producenta warstwa odczytu i zapisu (`FunctionSet`, `ProtocolDataUpdate`, `Buttoninterface`)
nie ma żadnych gałęzi zależnych od modelu ani od sensora — ten sam format raportów i te same offsety obsługują każdą mysz.
`Config.ini` ma dla wszystkich pięciu myszy tę samą listę poziomów DPI (`DPIMaxGrade=6`), sześć przycisków (`KeyNumber=6`) i te same
domyślne funkcje przycisków. Od sensora zależą dokładnie dwie rzeczy:
sposób kodowania wartości DPI (`Sensor::WriteDPI`; ten program zapisuje numer poziomu 0–5, a nie wartość, więc go to nie dotyczy)
oraz skala **LOD**.

**LOD zależy od sensora.** `Config.ini` podaje sensor 3395 dla MID 01 i 02 (M1, M2) oraz 3950 dla MID 03, 04 i 05 (X PRO, X, X AIR).
Program producenta dokłada pozycję „0.7mm” (wartość 3) tylko dla sensora 3950 (`SensorLOD::Insert7mm` / `Remove7mm`). Dlatego:

| Mysz | Sensor | Opcje LOD (kolejność jak u producenta → wartość zapisywana) |
|---|---|---|
| M1, M2 | 3395 | 1 mm → 1, 2 mm → 2 |
| X PRO, X, X AIR | 3950 | 0.7 mm → 3, 1 mm → 1, 2 mm → 2 |

Demon odrzuca wartość spoza listy danego modelu (np. 3 dla M1), a widżet i aplikacja pokazują tylko dostępne opcje. Dotychczasowe
etykiety MM1–MM3 zastąpiono nazwami z programu producenta (`1mm`, `2mm`, `0.7mm`; wariant z przyciskami `SensorLODB` jest w
programie nieużywany). Jeśli mysz ma już zapisane 3 (z poprzedniej wersji), lista LOD pokazuje puste pole, ale nadal pozwala wybrać
1 mm lub 2 mm.

**Co jest sprawdzone sprzętowo.** Wyłącznie M1 Pro (MID 01). Dla M2 (ten sam sensor) wynik jest niemal pewny; dla X PRO, X i X AIR
wynika z kodu producenta i nie był sprawdzony na urządzeniu. Zabezpieczenie zostaje: każdy zapis jest odczytywany z powrotem i program
pokazuje sukces tylko wtedy, gdy mysz potwierdziła wartość; w innym razie widać „niepotwierdzone” i wartość wraca do poprzedniej.

Inne zmiany: komunikaty o ograniczeniu do M1 zastąpiono ogólnymi, `gravastar-battery --api` zawiera nowe pole `models` (sensor i lista
LOD dla każdego MID), nowe testy sprawdzają LOD per sensor i odblokowane MID-y. Algorytm ładowania bez zmian.

## Co nowego w 2.3.9 — procent baterii w zakładce Informacje

Procent baterii jest w zakładce **Informacje** (wiersz „Bateria” pod modelem), a nie w nagłówku okna. Nagłówek wrócił do postaci
`GravaStar M1  •  CID 18 / MID 1  •  Połączono` (zmiany 2.3.7 i 2.3.8 poniżej opisują poprzednie miejsce). Wartość jest ta sama co
w widżecie; jasnobiała, a podczas ładowania zielona z dopiskiem „ładowanie”. Gdy mysz nie jest połączona, widać `--%`.

## Co nowego w 2.3.8 — procent w nagłówku nie jest już żółty

Procent baterii w nagłówku okna ustawień jest jasnobiały (kolor tekstu motywu, `Gs.text`) zamiast żółtego; zielony podczas ładowania
bez zmian.

## Co nowego w 2.3.7 — procent baterii w nagłówku okna ustawień

W nagłówku okna ustawień (i aplikacji `gravastar-settings`) jest teraz procent baterii, między nazwą myszy a „CID 18 / MID 1”:
`GravaStar M1  •  85%  •  CID 18 / MID 1  •  Połączono`. Procent jest jasnobiały i pogrubiony (od 2.3.8 nie jest już żółty); podczas ładowania jest zielony i ma dopisek
„ładowanie”. Wartość jest ta sama co w widżecie (podczas ładowania liczona z napięcia, co 5 %), a gdy mysz nie jest połączona,
widać `--%`.

## Co nowego w 2.3.6 — podczas ładowania procent rośnie co 5 %

Odbiornik zgłasza baterię co 5 % (80, 75, 95…), więc widżet podczas ładowania też zmienia wartość skokami po 5 %, a nie o 1–3 %.
Poziom rośnie dopiero wtedy, gdy napięcie osiągnie cały próg (zaokrąglenie w dół, widżet nie twierdzi więcej, niż wie).
Na zapisie z M1 Pro: 75 → 75 → 80 → 85 → 85 → 90 → 90. Maksimum podczas ładowania to 95 %; 100 % pokazuje się dopiero, gdy odbiornik
sam to zgłosi. Krok jest stałą `CHARGE_STEP` w `Logic.js`.

## Co nowego w 2.3.5 — procent podczas ładowania liczony z napięcia

Dziennik z M1 Pro (receiver 3554:f548) pokazał, co naprawdę dzieje się przy ładowaniu:

```
09:57:30 pct=75 charging=0 mV=4009    ← na baterii
09:57:45 pct=95 charging=1 mV=4118    ← kabel wpięty: procent skacze z 75 na 95…
10:04:51 pct=95 charging=1 mV=4176    ← …i stoi na 95 przez cały czas, a napięcie rośnie i się wypłaszcza
```

Procent zgłaszany przez odbiornik **podczas ładowania jest bezużyteczny** (fałszywy skok i potem bez zmian), więc widżet, który
odejmował skok i dodawał „przyrost procentu”, nie miał czego dodawać i stał na poziomie sprzed ładowania. To nie była regresja:
tak samo działa v1.11.10, a stare wersje bez korekty pokazywały po prostu fałszywe 95.

- **Teraz** widżet liczy postęp z **napięcia**: od poziomu sprzed ładowania (przy napięciu pierwszego raportu z ładowania) do 100 %
  przy 4200 mV (typowe napięcie końca ładowania ogniwa litowego). Funkcja `chargingProgress` w `Logic.js`. Na tym samym zapisie
  dawał: 75 → 79 → 83 → 86 → 89 → 91 → 93 % (od 2.3.6 te wartości są zaokrąglone w dół do 5 %).
- Wartość nigdy nie spada w trakcie ładowania i **nie pokazuje 100 %**, dopóki odbiornik sam nie zgłosi 100 po starcie z niższego
  poziomu. Po odłączeniu kabla widżet od razu pokazuje prawdziwy odczyt odbiornika.
- **To jest szacunek, nie pomiar.** Wzór opiera się na jednym zapisie ładowania i założeniu 4200 mV jako pełnej baterii. Ten zapis
  wypłaszczył się przy ok. 4176 mV, więc widżet zatrzymuje się na ok. 93 %, choć ogniwo może mieć już więcej. Po odłączeniu widać
  prawdziwą wartość. Jeśli różni się od widżetu o więcej niż kilka punktów, warto zgłosić, ile pokazywał widżet i ile odbiornik po
  odłączeniu (`gravastar-battery --battery-log`); próg można wtedy dopasować.
- Jeśli instalujesz lub restartujesz Plasmę **w trakcie ładowania**, widżet nie zna poziomu sprzed ładowania i startuje od fałszywego
  odczytu odbiornika (np. 95 %). Po pierwszym odłączeniu kabla wszystko wraca do normy.
- „no-answer” w dzienniku oznacza chwile, gdy bezczynna mysz nie odpowiedziała na zapytanie; widżet wtedy zachowuje ostatni stan.

## Co nowego w 2.3.4 — ładowanie: szybsze odpytywanie i dziennik baterii

Problem: podczas ładowania procent „stoi w miejscu”, a po odłączeniu kabla skacze do prawdziwej wartości.

- **Co sprawdzono w kodzie.** Porównano z v1.11.10 (tam działało) cały tor odczytu baterii: zapytanie do odbiornika,
  parsowanie raportu (`response[6]` procent, `[7]` flaga ładowania, `[8..9]` napięcie), zapis cache i korektę ładowania w widżecie
  (`chargeStartRawPercent`, `lastDischargingPercent`, `max(displayedPercent, chargingEstimate)`). **Wszystko jest identyczne**,
  więc nie znalazłem tam błędu wprowadzonego później. Test `test_battery_reading_path_is_unchanged_since_v1_11` pilnuje, żeby
  parsowanie raportu się nie zmieniło.
- **Co się zmieniło od v1.11.10 i mogło wpływać na odświeżanie.** (1) Co 15 s demon ponownie czytał ustawienia, jeśli któregoś
  nie znał (np. mysz spała przy starcie usługi). Na milczącej myszy to blokuje demona na ok. 2 s, a przy każdej nieudanej próbie
  kasowało też znane wcześniej wartości. (2) Co 3 s widżet pyta o język. To są dodatkowe obciążenia, nie zmiana samego odczytu.
- **Zmiany w 2.3.4**
  - Podczas ładowania demon pyta o baterię **co 5 s** (zamiast co 15 s). Po braku odpowiedzi ponawia po **3 s** (do 5 razy
    z rzędu, potem wraca do 15 s, żeby nie męczyć śpiącej myszy).
  - Brakujące ustawienia są czytane ponownie co 15 s cztery razy, potem co 60 s, i **nie kasują już** wartości znanych wcześniej.
  - **Dziennik baterii** `~/.cache/gravastar-battery/battery-log.txt`: to, co odbiornik naprawdę zgłasza (procent, flaga ładowania,
    napięcie w mV), plus zdarzenia podłączenia/odłączenia USB (`event=usb-add`/`usb-remove`) i brak odpowiedzi. Linia powstaje przy
    zmianie, przy ruchu napięcia o 10 mV i co najmniej raz na minutę; plik jest przycinany do ok. 1500 ostatnich linii.
    Wyświetlisz go poleceniem `gravastar-battery --battery-log`.
- **Czego nie wiadomo.** Autor nie ma tej myszy, więc nie sprawdzono, czy odbiornik **podczas ładowania w ogóle zmienia raportowany
  procent**. Jeśli nie (stoi, dopóki kabel jest wpięty), korekta w widżecie nie ma z czego liczyć przyrostu i pokazuje poziom
  sprzed ładowania, a prawdziwą wartość widać dopiero po odłączeniu. Żadna zmiana w demonie tego nie obejdzie. Dziennik rozstrzyga:
  po 10–15 minutach ładowania widać w `gravastar-battery --battery-log`, czy kolumny `pct` i `mV` się ruszają. Jeśli tak, można poprawić
  obliczenia w widżecie; jeśli stoją, trzeba szacować na podstawie czasu ładowania.

## Co nowego w 2.3.3 — polskie nazwy ustawień wydajności i dymki z wyjaśnieniem

Strona **Wydajność i sensor** ma polskie nazwy wszystkich ustawień, a po najechaniu myszą na **nazwę albo na samą kontrolkę**
pojawia się dymek z opisem: co robi ustawienie i czym się płaci (bateria, opóźnienie, dokładność).

| Było | Jest |
|------|------|
| Lift-off Distance (LOD) | Odległość odcięcia (LOD) |
| Peak Performance | Szczytowa wydajność |
| Czas Peak Performance | Czas szczytowej wydajności |
| Motion Sync | Synchronizacja ruchu |
| Straight Line Correction | Korekcja linii prostej |
| Ripple Control | Wygładzanie ruchu |
| Debounce Time | Eliminacja drgań przycisków |

- Oryginalna angielska nazwa jest w pierwszym zdaniu dymka, żeby łatwo było znaleźć opis w instrukcji producenta.
- Dymek ma styl okna (ciemna płyta, żółta krawędź), bez animacji, zawija tekst przy ok. 340 px i nie otwiera się, gdy lista
  wyboru jest rozwinięta. Gdy mysz jest rozłączona i kontrolki są wyszarzone, dymek nadal działa po najechaniu na nazwę.
- Potwierdzenia pod ustawieniami też mają nowe nazwy, np. „OK Potwierdzono: Synchronizacja ruchu: Włączone.” zamiast samego
  „Włączone”. Angielskie komunikaty też podają nazwę ustawienia.
- Dymki dopisujesz własnym ustawieniom przez `tip: "…"` w `GsCaption`, `LightToggle` albo `LightOptionSelector` (gdy `tip` jest
  pusty, nic się nie tworzy). Teksty są w `main.qml` (`tipReportRate` itd.) i w `I18n.js`.
- **Czego nie sprawdzono**: wygląd dymka w prawdziwym Qt (tylko makieta HTML) i zachowanie ToolTip przy bardzo długich opisach
  tuż przy krawędzi okna (Qt ma je przesunąć, `margins: 8`). **Opisy nie pochodzą z dokumentacji producenta** (autor jej nie ma):
  powstały na podstawie nazw ustawień i tego, co zwykle oznaczają w myszach do gier. Najmniej pewne są **Szczytowa wydajność
  i jej czas** (wiadomo tylko, że producent trzyma je w polach „sleep”, więc opisano je jako utrzymywanie pełnej wydajności
  sensora przed przejściem w oszczędzanie energii), **Wygładzanie ruchu** oraz kierunek skali **MM1–MM3**. Jeśli któryś opis nie
  zgadza się z działaniem urządzenia, popraw tekst w `I18n.js` (polski) i `main.qml` (angielski) albo zgłoś w issue, co robi to
  ustawienie naprawdę.

## Co nowego w 2.3.2 — makro wczytane z myszy wygląda tak, jak je napisałeś

Po wczytaniu makra z myszy skrypt pokazywał się jako długa lista `down SHIFT`, `down H`, `up H`, `up SHIFT`, `down E`…
Powód: mysz przechowuje makro wyłącznie jako zdarzenia (naciśnięcie i puszczenie klawisza lub przycisku, z opóźnieniem),
nigdy jako tekst, który wpisałeś — program odczytywał je jeden do jednego. Teraz zdarzenia są składane z powrotem w polecenia:

| W myszy (zdarzenia) | Skrypt po wczytaniu |
|---------------------|---------------------|
| litery, cyfry, znaki, jedna po drugiej (min. 2 znaki) | `type Hello` |
| naciśnięcie kilku klawiszy i puszczenie ich w odwrotnej kolejności | `key CTRL+SHIFT+T` |
| naciśnięcie i puszczenie przycisku myszy | `click left` |
| opóźnienie inne niż domyślne 10 ms | `delay 300` po poleceniu, którego dotyczy |
| reszta (przytrzymanie, nieznane zdarzenia) | `down`, `up`, `mdown`, `mup`, `raw` |

Przykładowy skrypt wraca teraz dokładnie tak, jak został wpisany:

```
type Hello
delay 300
key ENTER
type 123
```

- Wczytany skrypt zawsze daje po skompilowaniu **dokładnie te same zdarzenia** co makro w myszy (testy sprawdzają to na
  kilkunastu skryptach, na 1500 losowych skryptach i dla każdego znaku i klawisza).
- Ten sam zestaw zdarzeń ma czasem kilka równoważnych zapisów, a mysz nie pamięta, który wybrałeś, więc program wybiera
  najkrótszy: `key A` + `key B` wraca jako `type ab`, pojedyncza litera jako `key A`, a `down CTRL` / `key A` / `up CTRL`
  jako `key CTRL+A`. Komentarze (`# …`) nie są zapisywane w myszy i nie wrócą.
- Dotyczy to też listy „Zapisane w myszy” i przycisku „Wczytaj z myszy”. Makra zapisane wcześniej w pamięci myszy nie
  wymagają ponownego zapisu — zmienił się tylko sposób odczytu.
- **Czego nie sprawdzono**: na prawdziwej myszy; odczyt sprawdzono na symulowanej pamięci i testem „zapis → odczyt → zapis”.

## Co nowego w 2.3.1 — strona Makra pokazuje zapisane makra i pozwala je usunąć

Po pierwszym teście makra okazało się, że strona **Makra** nie mówiła, co jest już zapisane w przyciskach, i nie dało się
łatwo usunąć makra. Poprawki:

- **Zapisane w myszy** — nowa lista na górze strony: każdy przycisk, który ma teraz makro, z numerem 1–6 (jak na stronie
  Przyciski), nazwą, liczbą powtórzeń i zdarzeń. Przy każdym wpisie są dwa przyciski: **Wczytaj** (skrypt trafia do edytora)
  i **Usuń z przycisku**. Lista odświeża się po każdym zapisie i usunięciu. Gdy nic nie jest zapisane, strona to mówi.
- **Usuń z przycisku** przywraca temu jednemu przyciskowi funkcję fabryczną (Lewy, Prawy, Środkowy, Wstecz, Do przodu,
  DPI = następny poziom). Pozostałych przycisków nie rusza. Dane makra zostają w pamięci myszy, ale nic ich już nie
  uruchamia; kolejny zapis makra na tym przycisku je nadpisze. Zwykła kopia zapasowa (Przyciski → „Przywróć z kopii
  zapasowej”) nadal działa.
- **Automatyczne wczytanie** — po wybraniu przycisku, który ma makro, jego skrypt pojawia się w edytorze (tak samo przy
  otwarciu strony). Edytor nigdy nie jest nadpisywany, jeśli wpisałeś w nim coś, czego nie wczytano z myszy — wtedy dostajesz
  komunikat i użyjesz **Wczytaj** z listy.
- **Uwaga (poprawione w 2.3.2, patrz wyżej):** wczytany skrypt wyglądał jak lista zdarzeń `down`/`up`. Zapis do myszy nie
  dodaje makra do **biblioteki makr** — zachowasz je tylko przyciskiem „Zapisz w bibliotece”.
- **Czego nie sprawdzono**: strona nigdy nie była rysowana w prawdziwym Qt; usuwanie sprawdzono na symulowanej pamięci
  myszy (przycisk wraca do funkcji fabrycznej, inne się nie zmieniają), nie na prawdziwej myszy.

## Co nowego w 2.3.0 — zdjęcie myszy i numery przycisków

Strona **Przyciski** pokazuje teraz zdjęcie tej myszy, która jest aktualnie podłączona (M1, M2, X PRO, X, X AIR — wybór według
MID z odbiornika), a na zdjęciu sześć numerowanych znaczników:

| Nr | Przycisk |
|----|----------|
| 1 | Lewy |
| 2 | Prawy |
| 3 | Środkowy (kółko) |
| 4 | Wstecz |
| 5 | Do przodu |
| 6 | DPI |

- Ten sam numer jest przy każdym wierszu listy, więc od razu widać, który przycisk zmieniasz. Podczas edycji znacznik
  wybranego przycisku świeci na żółto (z obwódką), reszta jest ściemniona.
- Najechanie myszą na wiersz podświetla znacznik na zdjęciu, a najechanie na znacznik — wiersz. Kliknięcie znacznika
  otwiera edycję tego przycisku (tak samo jak „Zmień”).
- Karty przycisków są niższe (44 px), a edytor zastępuje listę zamiast pojawiać się pod nią, więc
  wszystkie sześć wierszy mieści się w oknie bez przewijania. Stan operacji (odczyt/zapis) jest pod zdjęciem.
- Domyślny rozmiar okna ustawień to teraz 900 × 700 (było mniejsze). W mniejszym oknie strona wraca do przewijania.
- Nieznany model (MID spoza listy) dostaje zdjęcie M1 i znaczniki jak dla M1.
- Obrazy (od 2.6.3 rysowane przez `tools/make_mouse_art.py`): `package/contents/ui/photo0.png` … `photo4.png` (432 × 356, kopie są w `app/qml/`). Pozycje znaczników są w
  `package/contents/ui/Photos.js` (współrzędne w pikselach zdjęcia, kolejność: Lewy, Prawy, Środkowy, Wstecz, Do przodu, DPI).
  Aby przesunąć znacznik: zmień jego `[x, y]`, uruchom `python3 tools/build_app_qml.py` i zainstaluj ponownie.
- **Czego nie sprawdzono**: okno nigdy nie było tu rysowane w prawdziwym Qt. Sprawdzono statycznie: pliki i rozmiary zdjęć,
  mapowanie MID → zdjęcie, że wszystkie znaczniki leżą na zdjęciu i nie nachodzą na siebie, geometrię (obliczoną) oraz
  budżet wysokości strony przy oknie 900 × 700; wygląd sprawdzono tylko na makiecie HTML. Położenie znaczników ustawiono na
  oko — szczególnie **DPI (6)** oraz para **Wstecz (4) / Do przodu (5)**: zakładam, że przycisk bliżej tyłu myszy to „Wstecz”,
  a bliżej przodu „Do przodu”. Jeśli któryś znacznik jest nie na swoim miejscu, popraw go w `Photos.js`.
- Protokół, demon i cache bez zmian.

## Co nowego w 2.2.0 — okno ustawień w stylu GravaStar

Okno ustawień (aplikacja i wbudowane okno widżetu — to ten sam kod QML) ma nowy wygląd inspirowany sprzętem GravaStar:
pancerna, „mechaniczna” stylistyka ich myszek i klawiatur, a nie kopia programu producenta. Nie ma tu żadnych logo ani znaków
firmowych — tylko język wizualny.

- **Paleta**: prawie czarne i grafitowe („gunmetal”) powierzchnie, jeden akcent — wytarty przemysłowy żółty (`#f2b42b`), cienkie
  linie krawędzi, zielony i czerwony tylko jako znaczenie (połączono / błąd). Kolory są w jednym pliku:
  `package/contents/ui/GsTheme.js` (kopia w `app/settings_core.py` → `GS_COLORS`, test pilnuje zgodności).
- **Kształt**: panele, przyciski, pola i przełączniki mają ścięte narożniki jak płyty pancerza (`GsFrame`), żółta „krawędź lakieru”
  wzdłuż ścięcia, podziurkowane kropki (`GsDots`) jak perforacja obudowy.
- **Typografia**: tytuły i podpisy sekcji WIELKIMI LITERAMI z odstępem między literami, wartości techniczne (DPI, CID/MID,
  liczby) czcionką o stałej szerokości.
- **Nagłówek**: „dioda” stanu (zielona, gdy mysz odpowiada) przypominająca świecący punkt RGB, nazwa modelu i stan połączenia,
  przełącznik języka jako przyciski.
- **Menu boczne**: numery 01–06 zamiast emoji, zaznaczona pozycja ma żółty pasek.
- **Kontrolki**: przyciski (`GsButton`), pola tekstowe i liczbowe (`GsTextField`, `GsSpinBox` z kwadratowymi klawiszami − / +),
  suwaki z podziałką (`GsSlider`), lista wyboru i przełączniki (nadal rysowane ręcznie, jak w 2.0.x), edytor makr (`GsScrollArea`
  + `GsTextArea`).
- Wygląd nie zależy od motywu KDE: okno ma zawsze ciemną paletę, także na jasnym motywie. Aplikacja dodatkowo ustawia ciemną
  paletę Qt (paski przewijania, podpowiedzi). Popup z baterią w panelu **się nie zmienił** — nadal używa motywu Plasmy.
- Ikony menu to teraz tekstowe numery, więc nie ma już zależności od czcionki emoji.
- Dopasowanie do własnych gustów: zmień wartości w `GsTheme.js`, uruchom `python3 tools/build_app_qml.py` i zaktualizuj
  `GS_COLORS` w `app/settings_core.py` (test `tests/test_gs_style.py` powie, jeśli się rozjadą).
- **Czego nie sprawdzono**: okno nigdy nie było tu rysowane (brak Qt w środowisku, w którym powstaje paczka). Sprawdzono
  statycznie: spójność palety, kontrast (tekst ≥ 7:1, tekst drugoplanowy ≥ 4,5:1), typy i importy w każdym pliku QML,
  geometrię ściętych narożników (obliczoną, nie narysowaną) i podziałki suwaka. Proporcje, odstępy, wygląd ścięć i to, czy
  paski przewijania (styl systemowy) dobrze wyglądają na ciemnym tle — wymagają oceny na prawdziwym ekranie. W razie błędu QML uruchom
  `gravastar-settings --check` i dołącz wynik do zgłoszenia.

## Co nowego w 2.1.0 — wybór języka, czystsze okno

- **Język interfejsu**: English (domyślnie) i Polski. Przyciski „English / Polski” są w nagłówku okna ustawień, w prawym górnym rogu
  (tam, gdzie był ✕). Zmiana działa od razu w aplikacji, we wbudowanym oknie widżetu, w podpowiedziach i w komunikatach demona
  (np. „OK … potwierdzono odczytem”). Wybór zapisuje demon w `~/.config/gravastar-battery/ui.json`, więc aplikacja i widżet
  widzą ten sam język; widżet sprawdza go co 3 s.
- Z linii poleceń: `gravastar-battery --language` (pokazuje kod) i `gravastar-battery --set-language pl`. `--api` i `--json` podają
  teraz także `language` (a `--api` listę `languages`); numer API się nie zmienił (zmiany są tylko dodatkowe).
- **Dodanie kolejnego języka**: (1) `LANGUAGES` i tabela w `TRANSLATIONS` w pliku `gravastar-battery` (komunikaty demona),
  (2) wpis w `LANGUAGES` i tabela w `TABLES` w `package/contents/ui/I18n.js` (teksty okna), potem `tools/build_app_qml.py`.
  Teksty bez tłumaczenia pokazują się po angielsku, a testy (`tests/test_i18n.py`, `tests/test_i18n_ui.py`) pilnują, żeby
  w istniejących tabelach niczego nie brakowało i nie zostały nieużywane wpisy.
- Okno ustawień nie ma już ✕ ani przycisku „Zamknij” — zamyka się je ramką okna. W stopce zostaje podpowiedź (albo powód,
  dla którego widżet pokazał wbudowane okno zamiast aplikacji).
- Popup widżetu nie pokazuje już „Połączono • praca na baterii”. Gdy nie ma odczytu, jest tylko szara podpowiedź
  „Waiting for the receiver / Oczekiwanie na odbiornik”; ładowanie widać po ikonie ⚡.
- Komunikaty diagnostyczne (log demona, `gravastar-settings --check`, błędy uruchamiania) są teraz po angielsku, bez przełącznika.
- Domyślna nazwa makra zapisywanego w myszy to zawsze „Macro” (ASCII): to dane w pamięci myszy, a nie napis interfejsu.
- Czego nie sprawdzono: okno Qt/QML nigdy nie było tu uruchamiane (brak Qt w środowisku, w którym powstaje ta paczka);
  zmiana języka w prawdziwym oknie, układ przycisków języka w nagłówku i podpowiedź w popupie wymagają oceny na prawdziwym ekranie.
  `gravastar-settings --check` ładuje QML bez okna i przełącza język, żeby sprawdzić tłumaczenie tytułu okna.

## Co nowego w 2.0.2 — poprawiona kolejność przycisków bocznych

- Wersje 2.0.0 i 2.0.1 (a wcześniej 1.12.0) miały zamienione etykiety slotów 3 i 4: na nieruszanej myszy wiersz „Do przodu”
  pokazywał funkcję „Wstecz” i odwrotnie. Mysz zwraca w slocie 3 funkcję Wstecz (maska 8), a w slocie 4 Do przodu (maska 16),
  więc prawidłowa kolejność to: Lewy, Prawy, Środkowy, **Wstecz, Do przodu**, DPI. Nic w myszy nie było zmienione.
- Ten sam błąd siedział w tabeli ustawień fabrycznych: „Przywróć fabryczne przyciski” w wersjach ≤ 2.0.1 zapisałoby
  przyciski boczne na odwrót. Teraz fabryczne funkcje odpowiadają etykietom, a test sprawdza to dla każdego slotu.
  Jeśli używałeś tego przycisku w starszej wersji, kliknij go jeszcze raz w 2.0.2 (albo użyj „Przywróć z kopii zapasowej”).
- Nie sprawdzono na sprzęcie, który fizyczny przycisk boczny jest „tylnym”; kolejność wynika z tego, co sama mysz ma zapisane.

## Co nowego w 2.0.1 — zębatka otwiera aplikację ustawień

- Zębatka w popupie widżetu uruchamia teraz osobną aplikację `gravastar-settings`. Wbudowane okno ustawień widżetu
  pojawia się tylko awaryjnie: gdy aplikacji nie ma albo wyłącza się zaraz po starcie (np. brak PySide6) — w stopce okna
  widać wtedy powód i polecenie diagnostyczne.
- Aplikacja pilnuje jednej instancji: kolejne kliknięcie zębatki przywołuje istniejące okno zamiast otwierać nowe
  (blokada `~/.cache/gravastar-battery/settings.lock`, sygnał `SIGUSR1`). Na Waylandzie KWin może zamiast wynieść okno
  na wierzch tylko je podświetlić na pasku zadań.
- **Po aktualizacji odśwież Plasmę** (polecenia w sekcji Instalacja) i, jeśli zębatka dalej otwiera stare okno, usuń widżet
  z panelu i dodaj go ponownie — Plasma trzyma stary kod QML w pamięci podręcznej.

## Co nowego w 2.0.0 — architektura warstwowa

Projekt jest teraz podzielony na warstwy, żeby ustawienia nie były przywiązane do Plasmy:

```
gravastar-battery  (demon: jedyny właściciel /dev/hidraw, usługa użytkownika)
   │  cache ~/.cache/gravastar-battery/state.txt   +   gniazdo control.sock (JSON, wersja API 2)
   ├── gravastar-settings   osobna aplikacja Qt/QML (okno ustawień) — działa na każdym pulpicie
   ├── widżet Plasma        pasek/popup + własne okno ustawień (bez zmian)
   └── gravastar-battery --json   dla Waybar, polybar, skryptów
```

- **API demona** (stabilne, numer wersji `API_VERSION = 2`): `gravastar-battery --api` (opis protokołu jako JSON),
  `--version`, `--json` (cache jako pola nazwane, np. `{"api":2,"connected":true,"state":{"pct":87,"dpi":1600,...}}`),
  a przez gniazdo `get api`, `get state`, `get buttons`, `set KLUCZ WARTOŚĆ`. Odpowiedź to jedna linia: `OK …` albo `ERR …`.
  Zmiany niekompatybilne podnoszą numer API; dodawanie pól i poleceń go nie zmienia.
- **Aplikacja `gravastar-settings`**: te same strony co w widżecie (DPI i sensor, Wydajność, Przyciski, Podświetlenie, Makra,
  Informacje). Kod okna jest **generowany** z `package/contents/ui/main.qml` (`tools/build_app_qml.py`), więc widżet
  i aplikacja nie mogą się rozjechać; kolory pochodzą z palety systemowej (`app/qml/theme/Theme.qml`), bez bibliotek KDE.
  Działa z PySide6 albo PyQt6, polecenia do demona uruchamia bez powłoki i tylko z listy dozwolonych.
- **Instalacja aplikacji** idzie do katalogu użytkownika (bez sudo): `~/.local/share/gravastar-settings/`,
  `~/.local/bin/gravastar-settings`, wpis w menu (`.desktop`) i ikona. Instalator zaproponuje `sudo dnf install python3-pyside6`.
  Flatpak nie wchodzi w grę dla demona: potrzebuje dostępu do `hidraw` i reguł udev.
- Diagnostyka: `gravastar-settings --check` ładuje QML bez okna, wstrzykuje przykładową linię cache, sprawdza
  połączenie z demonem i wypisuje ostrzeżenia QML. Dziennik normalnego uruchomienia: `~/.cache/gravastar-battery/settings.log`.
  Styl kontrolek: Fusion (podąża za paletą systemu); inny: `gravastar-settings --style org.kde.desktop`.
- Widżet Plasma nadal zawiera własną kopię okna ustawień (od 2.0.1 tylko jako zapas dla zębatki). Ma ona zniknąć w kolejnym
  kroku, gdy widżet zostanie odchudzony do samego paska i popupu.

**Weryfikacja:** testy bez sprzętu i bez Qt: API demona, rdzeń aplikacji, most Python↔QML na atrapie Qt,
zgodność wygenerowanych plików QML z widżetem, statyczne kontrole QML oraz uruchomienie w node funkcji obsługi cache
i kolejki poleceń z wygenerowanego QML. **Nie uruchomiono** prawdziwego Qt/QML ani myszy — pierwszy start okna
i `gravastar-settings --check` trzeba potwierdzić na komputerze użytkownika.

## Co nowego w 1.11.9 — własne kontrolki LED bez stylu ComboBox/Switch

- Lista efektów i czasu bezczynności zostały całkowicie zastąpione własnym komponentem `LightOptionSelector.qml`. Nie używa `ComboBox`, `ItemDelegate` ani ich mechanizmu podświetlenia; tylko zatwierdzona pozycja ma tło zaznaczenia.
- Przełącznik „Lights off when moving” został zastąpiony komponentem `LightToggle.qml`, z jednym statycznym kółkiem i jednym torem. Nie używa `Button`, `Switch` ani animacji stylu KDE; stan pozostaje widoczny także podczas zapisu.
- Kontrolki LED nie zmieniają już potwierdzonego stanu modelu optymistycznie przed odpowiedzią urządzenia.
- Podczas zapisu ustawienia podświetlenia pozostałe kontrolki LED są chwilowo blokowane; cache odczytywany co 250 ms nie może w tym czasie nadpisać stanu kontrolki starszą wartością. Kolejna zmiana jest możliwa dopiero po komunikacie OK.
- Po błędzie kontrolki wracają do wartości rzeczywiście odczytanych z myszy, zamiast pozostawiać pozornie wybrany stan.
- Zmiany obejmują również RGB i czas wygaszania; nie modyfikują ramek HID ani działającego protokołu zapisu.

**Weryfikacja:** statyczne kontrole QML, testy regresyjne synchronizacji UI oraz dotychczasowe testy formatu raportów i sum kontrolnych LED. Nie uruchomiono Plasma ani fizycznej myszy w środowisku budowania; końcowy wygląd należy potwierdzić na komputerze użytkownika.

## Co nowego w 1.11.6 — korekta protokołu podświetlenia

- Poprawiono wcześniejszy błąd: podświetlenie nie jest zapisywane jako pojedyncze bajty pod adresem `2*offset`.
- Odtworzono dokładną ścieżkę `ProtocolDataUpdate` w `HIDUsb.dll`: tryb, RGB, szybkość i jasność są wysyłane jednym raportem blokowym do selektora `0xA0`.
- Flaga włączenia podświetlenia jest osobnym zapisem pod `0xA7`; OFF zapisuje tylko tę flagę, a tryb 1–6 zapisuje blok `0xA0`, a następnie włącza `0xA7`.
- „Lights off when moving” zapisuje/odczytuje selektor `0xB3`, a czas bezczynności `0xAD`.
- Odczyt bloku LED sprawdza obie sumy kontrolne z pamięci myszy. Jasność i szybkość nie otrzymują już komunikatu OK na podstawie odpowiedzi transportu — sukces wymaga zgodnego odczytu całego bloku.
- Poprawiono również translację selektorów dla istniejących ustawień sensora o offsetach `0x07`, `0x09` i `0x0A`.
- Zapis pozostaje ograniczony do M1 / MID 01.

## Co nowego w 1.11.4

- Naprawiono lewy panel nawigacji w oknie ustawień: delegat przycisków jawnie otrzymuje właściwość `index`, tak jak przyciski DPI.
- Nie zmieniono transportu HID ani obsługi zapisu ustawień.

Widżet baterii i DPI myszy GravaStar/Compx dla KDE Plasma 6.

## Co nowego w 1.10.8

- Uproszczony układ okna szczegółów: po prawej stronie duży procent baterii, bezpośrednio pod nim rzeczywista wartość DPI.
- Usunięto widoczne napięcie baterii.
- Nazwa i grafika myszy są automatycznie dobierane na podstawie rozpoznanego MID.

## Co nowego w 1.10.5

- Zmiana DPI jest obsługiwana zdarzeniowo: monitor nasłuchuje raportu HID `08 0A`.
- Po odebraniu takiego raportu wykonuje pojedynczy odczyt rejestru `0x0004` i aktualizuje lokalny cache.
- Odbiór danych HID odpowiada ścieżce callbacku `Worker::onUsbDataReceived` widocznej w symbolach oficjalnego programu.
- Dodanie/usunięcie odbiornika wykrywane jest przez kernelowe Linux uevents — natywny odpowiednik powiadomień device-change z oficjalnej biblioteki.
- Przy hotplug monitor zamyka stare deskryptory i ponownie wykrywa odbiornik.
- Nie ma już cyklicznego odpytywania USB o DPI co 250 ms.
- Poziom baterii nadal jest odświeżany co 15 sekund; przy braku odpowiedzi zachowywany jest ostatni poprawny odczyt.
- Widżet odczytuje lokalny cache co 250 ms, co nie generuje zapytań do odbiornika.
- Zachowano profile CID/MID oraz grafiki pięciu modeli z konfiguracji GravaStar.

### Zmiany w 1.10.8
- Okno szczegółów jest szersze (440 px) i niższe (150 px).
- Procent baterii i DPI są wyświetlane w jednym wierszu, np. `70%   DPI: 1600`.
- Usunięto napięcie z widoku.


### Zmiany w 1.10.9
- Dodano osobne okno ustawień myszy otwierane przyciskiem zębatki w oknie szczegółów.
- Okno zawiera sekcje DPI i sensor, wydajność, przyciski, podświetlenie, makra i informacje o urządzeniu.
- Odczyt aktualnego DPI i identyfikacji modelu jest podłączony do bieżącego stanu widżetu.


### Zmiany w 1.11.0 — test zapisu ustawień M1
- Analiza rozpakowanego `GravaStar.exe`, plików obiektowych i `HIDUsb.dll` pozwoliła odtworzyć strukturę `FlashDataMap`, offsety setterów `FunctionSet` oraz format raportu `ProtocolDataUpdate`.
- Dodano lokalny Unix socket: proces monitora zachowuje wyłączne połączenie `hidraw`, a okno ustawień wysyła do niego polecenia przez `gravastar-battery --set`.
- Aktywowano testowe zapisywanie: poziomu DPI (0–5), polling rate (125–4000 Hz), Motion Sync, Straight Line Correction i Ripple Control.
- Po każdej zmianie wykonywany jest odczyt odpowiedniego rejestru. Interfejs pokazuje sukces wyłącznie, gdy wartość odczytana zgadza się z wysłaną.
- Test zapisu jest ograniczony do CID 18 / MID 01 (profil M1/M1 Pro). Potwierdzony sprzętowo pozostaje wyłącznie M1 Pro użytkownika; pozostałe modele nie są odblokowane.
- LOD, Debounce, przypisywanie przycisków, podświetlenie i makra pozostają wyłączone — ich mapowanie wartości i/lub protokół nie został wystarczająco zweryfikowany.

**Uwaga testowa:** format ramki zapisu został odtworzony z kodu `ProtocolDataUpdate` w DLL, a tryb `0x02` ustalony z dokładnej ścieżki `UsbServerC_Start` używanej przez oficjalny EXE. To pierwsza wersja testowa zapisu po HID, nie deklaracja potwierdzonej zgodności. Nie wykonuj wielu zmian naraz; zmieniaj po jednej opcji i sprawdzaj komunikat zwrotny oraz zachowanie myszy.


### Zmiany w 1.11.3 — korekta trybu ProtocolDataUpdate
- EXE importuje `UsbServerC_Start`, który zeruje wewnętrzną flagę trybu DLL; funkcji `UsbServer_KeyboardStart` EXE nie importuje.
- `ProtocolDataUpdate` wybiera zatem bajt trybu `0x02`, nie `0x82`.
- Monitor wysyła teraz `0x02` w raporcie HID Feature.
- Pełna ramka wysyłana do odbiornika jest zapisywana w dzienniku usługi, co ułatwi dalszą diagnostykę.
- Po zapisie odczekuje 250 ms i wykonuje ponowny odczyt pola.
- Nie testowaliśmy jeszcze tego wydania na fizycznym odbiorniku; wynik próby na M1 Pro jest potrzebny do potwierdzenia.


Wersja 1.11.3 koryguje bajt trybu raportu zapisu: EXE importuje `UsbServerC_Start`, nie importuje `UsbServer_KeyboardStart`; implementacja `UsbServerC_Start` zeruje flagę DLL, a `ProtocolDataUpdate` emituje wtedy `0x02` (nie `0x82`). Monitor zapisuje teraz `0x02` i loguje pełny raport HID Feature do dziennika usługi.


### Zmiany interfejsu 1.11.9

- Listy trybu efektu i czasu wygaszania korzystają z `LightOptionSelector.qml`, a nie z natywnego `ComboBox` / `ItemDelegate`. W rozwiniętej liście tylko aktualnie zatwierdzona pozycja ma kolor zaznaczenia; wiersz pod kursorem nie dostaje drugiego podświetlenia.
- `Lights off when moving` korzysta z `LightToggle.qml`: pojedynczy własnoręcznie rysowany tor i pojedynczy suwak/kciuk, bez stylu `Button` lub `Switch` i bez animacji.
- Odczyt cache 250 ms nie nadpisuje wartości LED w trakcie komendy zapisu.


### Zmiany interfejsu 1.11.10

- Podświetlenie reaguje od razu: lista trybów, przełącznik, kolory, suwaki i czas wygaszania pokazują nową wartość w momencie kliknięcia (koniec z efektem „stare → nowe”).
- Zapis idzie w tle, po jednej komendzie naraz; dla jednego ustawienia wysyłana jest tylko najnowsza wartość. Jeśli mysz nie potwierdzi zapisu, tylko to jedno ustawienie wraca do ostatniej potwierdzonej wartości.
- Kontrolki nie są już przyciemniane na czas zapisu, a pole komunikatu ma stałą wysokość, więc strona nie skacze.
- Odczyt z cache jest ignorowany podczas zapisu, przeciągania suwaka i 2 s po zapisie, żeby nieaktualna wartość nie migała.
- Wybrany kolor predefiniowany ma grubszą ramkę. Usunięto poziomy pasek przewijania na stronie podświetlenia. Etykieta wersji w oknie ustawień pokazuje poprawny numer.
