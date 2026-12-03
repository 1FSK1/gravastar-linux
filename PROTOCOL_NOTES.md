# Notatki z analizy protokołu GravaStar (M1 / MID 01)

## Zakres i źródła

Analiza bazuje na rozpakowanym `GravaStar.exe`, plikach obiektowych `functionset.obj` i `lamplight.obj`, `Config.ini`, `moc_lamplight.cpp` oraz disassembly `HIDUsb.dll` — szczególnie funkcjach `ProtocolDataUpdate`, `ProtocolDataParser`, `ReadFalshData` i `ReadAllFlashData`.

## Ważna korekta do 1.11.5

Wersja 1.11.5 błędnie założyła, że każdy offset `FlashDataMap` jest kodowany na przewodzie jako `2 * offset`, a pola podświetlenia można zapisywać niezależnymi raportami. Nie jest to prawdą dla wszystkich pól. `ProtocolDataUpdate` ma osobne, jawne selektory dla poszczególnych bajtów oraz specjalny, zbiorczy raport podświetlenia. Dlatego odczyt zwrotny w 1.11.5 mógł dotyczyć innego adresu, a komunikaty o jasności/szybkości nie były wiarygodnym potwierdzeniem.

## Translacja offsetów `FlashDataMap` na selektory protokołu

Poniższe przyporządkowanie odtworzono z unrollowanych gałęzi `ProtocolDataUpdate` w DLL:

| Offset `FlashDataMap` | Selektor na przewodzie |
|---:|---:|
| `0x00` | `0x00` |
| `0x01` | `0x02` |
| `0x02` | `0x04` |
| `0x03` | `0x06` |
| `0x04` | `0x08` |
| `0x05` | `0x0A` |
| `0x06` | `0xA9` |
| `0x07` | `0xAB` |
| `0x08` | `0xAD` |
| `0x09` | `0xAF` |
| `0x0A` | `0xB1` |
| `0x0B` | `0xB3` |
| `0x0C` | `0xB5` |
| `0x0D` | `0xB7` |
| `0x0E` | `0xB9` |
| `0x3F` | `0x4C` |
| `0x40` | `0x4E` |
| `0x41` | `0x50` |
| `0x42` | `0x52` |

Dla ustawień używanych w tym widżecie oznacza to m.in. `motion_sync` (`0x07`) → `0xAB`, `light_off_time` (`0x08`) → `0xAD`, `angle_snapping` (`0x09`) → `0xAF`, `ripple` (`0x0A`) → `0xB1` i `light_move_off_led` (`0x0B`) → `0xB3`.

## Raporty odczytu i zapisu

`UsbServer_ReadFalshData(address, length)` koduje odczyt jako `08 08 00 addr_hi addr_lo length ...`. Funkcja odczytu obsługuje porcje do 10 bajtów. Widżet sprawdza długość odpowiedzi oraz checksum ramki raportu, a dla podświetlenia dodatkowo sumy kontrolne danych w bloku.

Zapis jednego bajtu przez `ProtocolDataUpdate` ma payload 17-bajtowy:

`08 07 00 00 [selector] 02 [value] [0x55-value] 00 ... [frame-checksum]`

Końcowa suma ramki to `(0x55 - suma pierwszych 16 bajtów) & 0xFF`. Typ raportu to Feature; Linux używa `HIDIOCSFEATURE(17)`. Ścieżka startowa oficjalnego EXE (`UsbServerC_Start`) zeruje flagę DLL, dlatego dla jednobajtowego raportu tryb wynosi `0x02`.

## Podświetlenie — dokładny układ bloku

Settery `FunctionSet` modyfikują następujące offsety `FlashDataMap`:

| Setter EXE | Offset mapy | Dane |
|---|---:|---|
| `SetLightOffTime` | `0x08` | czas bezczynności |
| `SetMoveOffLed` | `0x0B` | wygaszanie LED podczas ruchu |
| `SetLightMode` | `0x43` | tryb 0–6 |
| `SetLightColor` | `0x44`–`0x46` | RGB |
| `SetLightSpeed` | `0x47` | surowa szybkość |
| `SetLightBrightness` | `0x48` | surowa jasność |
| `SetLightMode` | `0x49` | flaga LED on/off |

Jednak zapis nie wysyła tych offsetów pojedynczo. DLL generuje:

1. **Blok `0xA0`** — jeden raport `08 07 00 00 A0 07`, po którym występuje sześć bajtów: `mode, R, G, B, speed, brightness`, następnie suma `(0x55 - suma tych sześciu bajtów) & 0xFF`. Reszta raportu jest dopełniona zerami, a ostatni bajt stanowi sumę kontrolną całej ramki. W trybie startowym EXE byte długości/trybu bloku ma wartość `0x07` (nie `0x87`).
2. **Flaga `0xA7`** — oddzielny raport jednobajtowy: wartość `0` lub `1`, a następnie jej dopełnienie `0x55 - value`. Bajt kontrolny tej flagi znajduje się w pamięci pod `0xA8`.
3. **Czas bezczynności** — pojedynczy zapis pod selektorem `0xAD`.
4. **Wygaszanie podczas ruchu** — pojedynczy zapis pod selektorem `0xB3`.

`ProtocolDataParser` przy odczycie pełnego bloku `ReadAllFlashData(0, 0xC0)` mapuje bajty pamięci `0xA0`–`0xA5` do pól mapy `0x43`–`0x48`. Weryfikuje checksum `0xA6` jako `0x55 - suma(0xA0..0xA5)`. Flagę włączenia pobiera z `0xA7` i weryfikuje `0xA8` jako `0x55 - wartość(0xA7)`. Wersja 1.11.6 robi taki sam odczyt zakresu `0xA0..0xA8` przed i po zmianie.

### Zachowanie trybów

`0` = OFF, `1` = Rainbow Moving, `2` = Single Color Breathing, `3` = Rainbow Fixed, `4` = Neon, `5` = Rainbow Flicker, `6` = Colorful Fixed. `SetLightMode(0)` wyłącza flagę `0x49` (na przewodzie `0xA7`) bez potrzeby zmiany poprzedniego trybu. Tryby 1–6 aktualizują blok `0xA0`, a potem ustawiają flagę `0xA7` na `1`.

### Wartości interfejsu

- Jasność i szybkość: EXE pokazuje zakres 1–10 i zapisuje `value - 1`, czyli surowe 0–9.
- Czas bezczynności: wartości `1, 3, 6, 30, 60, 90, 120, 150, 180, 210, 240`, wyświetlane jako 10 s, 30 s, 1 min, 5 min, 10 min, 15 min, 20 min, 25 min, 30 min, 35 min i 40 min.
- `on_RippeControl_clicked`: zaznaczenie wysyła `1` do `SetMoveOffLed`, odznaczenie wysyła `0`.
- Presety A–N: A `#FF0000`, B `#00FFFF`, C `#00FF00`, D `#FF00FF`, E `#FFFF00`, F `#FF5000`, G `#0000FF`, H `#E3007F`, I `#2EA6DF`, J `#601985`, K `#FFFFFF`, L `#8BB224`, M `#FF9B33`, N `#D071AD`.

## Weryfikacja i ograniczenia

Testy bez sprzętu sprawdzają translację selektorów, pozycje bajtów raportu `0xA0`, obie sumy kontrolne bloku LED oraz checksum ramki HID. Kod wysyła `OK` tylko po odczycie właściwego adresu / bloku i zgodności żądanej wartości. Nie można jednak potwierdzić działania fizycznych diod bez przetestowania konkretnego odbiornika i myszy; w tym środowisku nie jest podłączony sprzęt użytkownika. Zapisy pozostają włączone wyłącznie dla MID 01.


## 1.11.8 — synchronizacja graficznych kontrolek podświetlenia

Warstwa HID pozostaje bez zmian względem 1.11.6. W QML kontrolki nie traktują kliknięcia jako zapisanego stanu. Na czas pojedynczego polecenia LED ustawiane jest `lightCommandPending`; kontrolki są blokowane do chwili odpowiedzi monitora HID. Dopiero odpowiedź `OK` (którą demon wydaje po zgodnym odczycie zwrotnym) zatwierdza żądaną wartość w modelu QML. Błąd zwalnia blokadę bez zatwierdzania kliknięcia.

`ComboBox` efektów i czasu bezczynności używa delegata bez podświetlenia hover, a jedynie z wyróżnieniem aktualnego `currentIndex`. Przełącznik ruchu używa statycznego wskaźnika z pojedynczym kółkiem zamiast animowanego wskaźnika dostarczanego przez styl KDE.


## UI 1.11.8 — brak podwójnego zaznaczenia

Nagranie użytkownika pokazało, że wcześniejszy delegat `ComboBox` wiązał `highlighted` ze zapisanym `currentIndex`, podczas gdy popup Qt jednocześnie przesuwał własny `highlightedIndex`. Przy najechaniu na inną pozycję mogły wyglądać na zaznaczone dwa wiersze. Teraz delegat używa wyłącznie `highlightedIndex`. Przełącznik został zastąpiony zwykłym przyciskiem z jedną ręcznie rysowaną szyną i jednym suwakiem/kółkiem, którego stan jest wyłącznie HID-potwierdzony; natywny `Switch` nie jest już wykorzystywany.


## v1.12 — odczyt/zapis wydajności, przycisków, skrótów i makr

Źródła: `functionset.obj` (settery i `SetKeyFunction`), `buttoninterface.obj` (handlery kliknięć),
`macro.obj`, `sensor*.obj`, `HIDUsb.dll` (`ProtocolDataUpdate`). Wszystkie sumy kontrolne danych to
`(0x55 - suma bajtów) & 0xFF`; ramka raportu: `08 07 00 hi lo n dane… chk` (n ≤ 10, `chk = (0x55 - suma 16 bajtów) & 0xFF`).
Odczyt: `08 08 00 hi lo len` (max 10 bajtów).

### Wydajność (jednobajtowe zapisy `value, 0x55-value`)

| Pole | Offset mapy | Selektor | Wartości |
|---|---:|---:|---|
| LOD | `0x05` | `0x0A` | 1, 2, 3 (lista producenta: pozycja 0→3, 1→1, 2→2; etykiety MM1–MM3) |
| Debounce | `0x06` | `0xA9` | indeks listy producenta (0–8 w widżecie; zakres niepotwierdzony) |
| Tryb sensora | `0x0E` | `0xB9` | 0 = LP, 1 = HP (2 = corded — nieustawiane) |
| Peak Performance | `0x0C` | `0xB5` | 0 / 1 |
| Czas Peak Performance | `0x0D` | `0xB7` | 3, 6, 30, 60, 90, 120, 150, 180, 210, 240 (30 s … 40 min) |

### Przyciski

Tabela funkcji: adres `0x60 + 4·i` (i = 0 lewy, 1 prawy, 2 środkowy, 3 wstecz, 4 do przodu, 5 DPI),
4 bajty `typ, p1, p2, chk` zapisywane po jednym slocie. Fabrycznie: `(1,1,0) (1,2,0) (1,4,0) (1,8,0) (1,16,0) (2,1,0)`.
Kolejność 3 i 4 potwierdzona odczytem z M1 Pro bez żadnych zmian użytkownika: slot 3 ma maskę 8 (Wstecz),
slot 4 maskę 16 (Do przodu). Wersje 2.0.0–2.0.1 miały te etykiety i tabelę fabryczną zamienione.

| Typ | Znaczenie | p1 / p2 |
|---:|---|---|
| 0 | wyłączony | — |
| 1 | przycisk myszy | maska: 1 lewy, 2 prawy, 4 środkowy, 8 wstecz, 16 do przodu |
| 2 | DPI | p1 = 1 pętla (potwierdzone w UI producenta); 2 i 3 = DPI+ / DPI− (z handlerów ukrytych przycisków; niepotwierdzone) |
| 3 | przewijanie poziome | p1 = 1 lewo, 2 prawo |
| 4 | fire key | p1 = powtórzenia 0–3, p2 = odstęp 10–255 ms |
| 5 | skrót / multimedia | dane w `0x100 + 0x20·i` |
| 6 | makro | p1 = numer przycisku z danymi makra, p2 = powtórzenia (semantyka niepotwierdzona) |
| 7 | przełącznik częstotliwości raportowania | — |
| 8 | podświetlenie wł./wył. | p1: 0 całe, 1 wskaźnik DPI, 3 logo, 4 pasek |
| 9 | przełącznik profilu | — |
| 10 | blokada DPI | p1 = kod DPI (tylko wyświetlane) |
| 11 | przewijanie pionowe | p1 = 1 góra, 2 dół |

### Skróty i multimedia (adres `0x100 + 0x20·i`)

`[N][N × (flaga|b1, b2, b3)][chk]`, `N = 2·M`, `M ≤ 3`: M naciśnięć (flaga `0x80`) w kolejności, potem M puszczeń
(flaga `0x40`) w odwrotnej; `chk = 0x55 - suma(buf[0 : 3N+1])`. `b1`: 0 modyfikator (b2 = maska 1 Ctrl, 2 Shift, 4 Alt, 8 Win),
1 klawisz (b2 = kod HID klawiatury), 2 klawisz konsumencki (b2 = młodszy, b3 = starszy bajt kodu).
Kody konsumenckie z handlerów producenta: `0xCD` odtwarzaj/pauza, `0xB5` następny, `0xB6` poprzedni, `0xB7` stop,
`0xE2` wycisz, `0xE9`/`0xEA` głośność ±, `0x183` odtwarzacz, `0x18A` e-mail, `0x192` kalkulator, `0x194` eksplorator,
`0x221` szukaj, `0x223` strona główna, `0x224` wstecz, `0x225` dalej, `0x226` zatrzymaj, `0x227` odśwież, `0x22A` ulubione.
Klawisz multimedialny to zawsze typ 5 z `p1 = p2 = 0`.

### Makra (adres `0x300 + 0x180·i`, dane makra są przypisane do numeru przycisku)

`[nameLen][nazwa 30 B, reszta 0xFF][E][E × (flaga|b1, b2, b3, opóźnienie_hi, opóźnienie_lo)][chk]`, E ≤ 70,
`chk = 0x55 - suma(buf[0x1F : 0x20 + 5E])`, długość zapisu `0x21 + 5E`. `b1`: 1 klawisz, 0 modyfikator
(maski 1/2/4/8 lewe i 0x10/0x20/0x40/0x80 prawe), 4 przycisk myszy (1/2/4/8/16). Zapis idzie w porcjach po 10 bajtów
(`08 07 00 hi lo n …`), z 20 ms przerwy między porcjami i odczytem kontrolnym całego bloku.

### Niepotwierdzone

DPI + / − (typ 2, p1 = 2/3), znaczenie p2 dla makra, czy opóźnienie makra liczone jest przed czy po zdarzeniu,
zakres Debounce, tryb „Move XY” makr, opóźnienia sprzętowe między porcjami. Widżet nie zapisuje niczego,
czego nie odczyta z powrotem, i przed pierwszą zmianą robi kopię zapasową tabeli przycisków, skrótów i makr.

## v2.0 — API demona dla programów zewnętrznych

Demon jest jedynym właścicielem `/dev/hidraw`; wszystkie programy (widżet Plasma, aplikacja `gravastar-settings`,
skrypty) rozmawiają z nim przez lokalne pliki. `API_VERSION` (obecnie 2) rośnie tylko przy zmianie niekompatybilnej.

- **Cache** `~/.cache/gravastar-battery/state.txt`: jedna linia, pola rozdzielone spacją w kolejności `STATE_KEYS`
  (`pct charging voltage mid pid dpi dpi_index report_rate motion_sync angle_snapping ripple light_mode light_red
  light_green light_blue light_speed light_brightness light_enabled light_move_off_led light_off_time lod debounce
  sensor_mode sleep_switch sleep_time`). `-` i `NA` oznaczają brak odczytu. Nowe pola mogą być tylko dopisywane na końcu.
- **Gniazdo** `~/.cache/gravastar-battery/control.sock` (UNIX, jedna linia żądania → jedna linia odpowiedzi `OK …`/`ERR …`):
  `set KLUCZ WARTOŚĆ`, `get buttons`, `get state`, `get api`. Ładunki `get` to zwarty JSON.
- **CLI**: `--api` (statyczny opis, działa bez demona), `--version`, `--json` (cache jako `{"api","connected","state"}`;
  `pid` zawsze tekst hex, liczby jako liczby, brak odczytu jako `null`), `--cached`, `--set`, `--buttons`,
  `--macro-lib*`, `--macro-check`.
- Klient powinien porównać `api` z wersją, którą zna. Aplikacja ustawień wymaga `api >= 2` i przy starszym demonie
  pokazuje baner z prośbą o ponowne uruchomienie `install.sh`.


## v2.1.0 — język interfejsu

- Plik `~/.config/gravastar-battery/ui.json`: `{"language": "en"}` (domyślnie `en`; `pl` jest drugim językiem). Nieczytelny plik
  albo nieznany kod to angielski. Zapis atomowy przez `gravastar-battery --set-language KOD`; demon sprawdza `stat` pliku
  przy każdym tłumaczeniu, więc zmiana działa bez restartu usługi.
- `--language` drukuje kod; `--api` ma dodatkowo `language` i `languages` (`[{"code","name"}]`), `--json` ma `language`.
  Numer `API_VERSION` zostaje 2 (zmiany tylko dodatkowe).
- Odpowiedzi `OK …`/`ERR …` są już przetłumaczone przez demona. Klient rozpoznaje je po prefiksie `OK`/`ERR`, nigdy po treści.


## v2.2.0 — wygląd okna ustawień (bez zmian w protokole)

- Demon, cache, gniazdo i CLI bez zmian; `API_VERSION` zostaje 2. Zmienił się tylko numer wersji (`2.2.0`).
- Okno ustawień rysuje wszystko samo: paleta w `GsTheme.js` (`.pragma library`), komponenty `Gs*.qml` (ramka ze ściętymi
  narożnikami `GsFrame` oparta o `QtQuick.Shapes`, przyciski, pola, suwak, spinbox). Nie używa już `Kirigami.Theme`, więc
  katalog `app/qml/theme/` (singleton udający Kirigami) został usunięty.
- `tools/build_app_qml.py` kopiuje `Gs*.qml` i `GsTheme.js` do `app/qml/` bez zmian; generator przerywa pracę, jeśli
  w oknie ustawień pojawi się `Kirigami`.
- `app/settings_core.py` ma kopię palety (`GS_COLORS`) i listę ról `QPalette` (`QT_PALETTE_ROLES`); aplikacja ustawia z niej
  ciemną paletę Qt przed załadowaniem QML (paski przewijania, podpowiedzi). Błąd tego kroku nie przerywa startu.
- Nie dodano żadnej animacji (po poprzednich problemach z migotaniem przełączników).


## v2.3.0 — zdjęcia myszy na stronie Przyciski (bez zmian w protokole)

- Demon, cache, gniazdo i CLI bez zmian; `API_VERSION` zostaje 2. Zmienił się tylko numer wersji (`2.3.0`).
- `main.qml`: `setMouseProfile` ustawia także `root.mousePhoto` (`photo0.png`…`photo4.png`) według MID: 01 M1, 02 M2, 03 X PRO,
  04 X, 05 X AIR; nieznany MID → `photo0.png`.
- Nowe pliki: `MouseShot.qml` (zdjęcie + znaczniki + stan), `SlotTag.qml` (numerowany znacznik), `Photos.js` (współrzędne
  znaczników w pikselach zdjęcia 432 × 356), `photo0.png`…`photo4.png`. `ButtonsPage.qml` przepisany: niższe karty, edytor
  zamiast listy, połączenie najechania/kliknięcia znaczników z wierszami.
- `tools/build_app_qml.py` kopiuje także zasoby binarne (`ASSET_FILES`) i porównuje je bajt po bajcie w `--check`.
- Numeracja przycisków w interfejsie (1 Lewy, 2 Prawy, 3 Środkowy, 4 Wstecz, 5 Do przodu, 6 DPI) to kolejność gniazd
  z `ButtonsPage`, nie numer w protokole myszy.


## v2.3.1 — strona Makra: lista zapisanych makr, usuwanie (bez zmian w protokole)

- Demon, cache i protokół bez zmian; `API_VERSION` zostaje 2. Zmienił się tylko numer wersji (`2.3.1`).
- `MacrosPage.qml` czyta `host.buttonsInfo` (pole `macro` z `--buttons`) i pokazuje przyciski z makrem.
- „Usuń z przycisku” to zwykłe `--set button_N SPEC` ze specyfikacją fabryczną z `Logic.factorySpec(N)`
  (`mouse:left`, `mouse:right`, `mouse:middle`, `mouse:back`, `mouse:forward`, `dpi:loop`) = `BUTTON_DEFAULTS` w demonie;
  test porównuje obie tabele. Blok makra w pamięci myszy nie jest kasowany — przycisk po prostu przestaje na niego wskazywać.
- Makro odczytane z myszy jest zapisem zdarzeń (`down`/`up`), nie oryginalnym skryptem (`type`, `key`, `click` są
  rozwijane przy kompilacji).


## v2.3.2 — odczyt makra składa zdarzenia w polecenia (bez zmian w protokole)

- Demon, cache i protokół bez zmian; `API_VERSION` zostaje 2. Zmienił się tylko numer wersji (`2.3.2`) i pole `script`
  w `--buttons` (`buttons[].macro.script`) oraz w odczycie makra: `macro_events_to_script` buduje `type`, `key A+B`, `click`
  i `delay` zamiast samych `down`/`up`.
- Zasada: skrypt po skompilowaniu daje te same zdarzenia (flaga, b1, b2, b3, opóźnienie). Opóźnienie dotyczy ostatniego
  zdarzenia polecenia, więc w środku grupy (np. między literami `type`) wszystkie opóźnienia muszą być domyślne (10 ms);
  inaczej grupa się kończy i następuje `delay N`.
- `type` łączy minimum dwa znaki zapisywane jako `[SHIFT↓] klawisz↓ klawisz↑ [SHIFT↑]` (układ US); spacja na początku lub końcu
  tekstu nie wchodzi do `type` (polecenie przycina tekst), tylko jako `key SPACE`.
- `key` łączy serię naciśnięć (różnych klawiszy/modyfikatorów) zakończoną ich puszczeniem w odwrotnej kolejności;
  `click` to naciśnięcie i puszczenie tego samego przycisku myszy. Reszta zostaje `down`/`up`/`mdown`/`mup`/`raw`.
- Strumień zdarzeń zapisany przez inny program (np. puszczenie bez naciśnięcia) też się odczyta, ale może się nie skompilować —
  pokaże to sprawdzanie skryptu.


## v2.3.3 — polskie nazwy i dymki na stronie Wydajność (bez zmian w protokole)

- Protokół, cache i `API_VERSION` bez zmian. Zmieniły się teksty: nowe nazwy w `I18n.js`, nowy `GsTip.qml` (dymek) i pole `tip`
  w `GsCaption`, `LightToggle`, `LightOptionSelector`.
- Demon: potwierdzenia przełączników (`motion_sync`, `angle_snapping`, `ripple`, `sleep_switch`) mają postać
  `{ustawienie}: {Włączone|Wyłączone}` (`TOGGLE_LABELS`); `Debounce {value}` jest tłumaczone; polskie „Czas szczytowej wydajności”.
- Opisy w dymkach są napisane na podstawie nazw pól protokołu (`sleep_switch`, `sleep_time`, `ripple`…) i typowego znaczenia
  tych opcji, nie dokumentacji producenta.


## v2.3.4 — częstotliwość odpytywania baterii i dziennik (bez zmian w protokole)

- Protokół, cache (25 pól) i `API_VERSION` bez zmian; raport baterii `0x04` jest parsowany jak w v1.11.10.
- Pętla `watch_one_receiver`: odstęp do następnego zapytania o baterię wylicza `battery_poll_delay` — 5 s przy fladze ładowania,
  3 s po braku odpowiedzi (maks. 5 prób z rzędu), inaczej 15 s. Ponowne czytanie nieznanych ustawień ma osobny zegar
  (`settings_retry_delay`: 15 s ×4, potem 60 s) i z `keep_known=True` nie nadpisuje znanych wartości.
- `~/.cache/gravastar-battery/battery-log.txt`: linie `RRRR-MM-DD GG:MM:SS pct=P charging=C mV=V`, `… no-answer` albo
  `… event=usb-add|usb-remove|…`. Wypisuje je `gravastar-battery --battery-log`. Zapis nigdy nie przerywa pętli (błąd dysku jest ignorowany).


## v2.3.5 — procent podczas ładowania z napięcia (bez zmian w protokole)

- Zmierzone na M1 Pro (receiver `3554:f548`), raport baterii `0x04`: po wpięciu kabla `response[6]` (procent) skacze o ok. +20 punktów
  i potem stoi (95 % przez 7 minut), `response[7]` = 1, a napięcie `response[8..9]` rośnie 4118 → 4176 mV i się wypłaszcza.
  Na baterii: 4017 mV ≈ 80 %, 4009 mV ≈ 75 %.
- Widżet: `Logic.chargingProgress(startShown, startRaw, raw, startMv, mv)` — liniowo od `startShown` przy `startMv` do 100 % przy
  `FULL_CHARGE_MV = 4200`, maksymalnie 99 %, chyba że odbiornik zgłosi 100 po starcie z niższej wartości. Pokazywana wartość
  nie maleje podczas ładowania. Cache i demon bez zmian.


## v2.3.6 — procent podczas ładowania co 5 % (bez zmian w protokole)

- `Logic.chargingProgress` zwraca wielokrotność `CHARGE_STEP = 5` (zaokrąglenie w dół, nie mniej niż poziom sprzed ładowania),
  maksymalnie `100 - CHARGE_STEP`; 100 tylko wtedy, gdy odbiornik zgłosi 100 po starcie z niższej wartości.


## v2.5.0 — wszystkie profile MID 01–05 i LOD zależny od sensora (bez zmian w protokole)

- Dowody z kodu producenta (disassembly wszystkich `.obj`): `FunctionSet`, `ProtocolDataUpdate` i `Buttoninterface` nie mają gałęzi
  zależnych od MID ani od sensora. Raporty, offsety `FlashDataMap`, selektory, zapis przycisków (0x60/0x100) i makr (0x300) są wspólne.
- `Config.ini`, sekcje `[Drive1..5]`: sensor `3395` dla MID 01/02, `3950` dla MID 03/04/05; ta sama lista `DPIGrade`, `DPIMaxGrade=6`, `KeyNumber=6` i identyczne `KeyParam1..6`.
- Zależne od sensora: `Sensor::WriteDPI` (kodowanie wartości DPI — program zapisuje indeks poziomu 0–5, więc bez znaczenia) oraz skala LOD:
  `SensorLOD::Insert7mm` dodaje na początku listy „0.7mm” (wartość 3), gdy lista ma 2 pozycje; `Remove7mm` usuwa ją, gdy ma 3.
  Pozycje bazowe to „1mm” (wartość 1) i „2mm” (wartość 2). `SensorLODB` (przyciski MM0…) nie jest nigdzie tworzony.
- Demon: `MOUSE_SENSORS`, `LOD_VALUES_BY_SENSOR`, `lod_values_for(mid)`; `parse_simple_setting(key, value, mid)` waliduje LOD według
  modelu; `set_mouse_setting`, `get buttons`, odczyt początkowy i ponawianie odczytu działają dla każdego `mid in SUPPORTED_MIDS`.
  `--api` ma nowe pole `models`: `{"01": {"sensor": "3395", "lod": [1, 2]}, ..., "03": {"sensor": "3950", "lod": [1, 2, 3]}}`.
- Interfejs: `supportedMids`, `mouseSupported`, `lodHasShortOption`, `lodRaws`, `lodLabels` w `main.qml`.
- Stan weryfikacji: MID 01 potwierdzony sprzętowo (M1 Pro); MID 02 — ten sam sensor i ten sam kod; MID 03–05 — tylko z kodu producenta.


## v2.5.4 — przyciąganie suwaków do kroków (bez zmian w protokole i demonie)

- Tylko interfejs: `GsSlider` ma `snapMode: Slider.SnapAlways`. Wcześniej uchwyt spoczywał na wartościach ułamkowych (domyślne `NoSnap`),
  a `Binding` przywracający wartość z myszy nie odpalał się, gdy zaokrąglona liczba była ta sama co poprzednia.

## v2.5.3 — pasek przewijania stron (bez zmian w protokole i demonie)

- Tylko interfejs: `GsPageScroll` (ScrollView z `rightPadding: 14` i paskiem `GsScrollBar` ustawionym ręcznie przy prawej krawędzi:
  `parent`, `x`, `y`, `height` jak w stylu Basic) zastępuje zwykłe `ScrollView` na czterech stronach. `availableWidth` nie obejmuje toru,
  więc układ treści kończy się przed paskiem.

## v2.5.2 — szybszy odczyt DPI i okienko w stylu programu (bez zmian w protokole)

- Zdarzenie `08 0A` nadal oznacza „DPI się zmieniło”; wartość czytana jest z rejestru `0x0004` (`08 08 00 00 04 01 …`), nigdy z samego zdarzenia.
  Odczyt w `refresh_dpi` ma dwie próby po 0,14 s (`fast`, bez czyszczenia kolejki).
- Zdarzenia przychodzące w trakcie oczekiwania `query_report` na inną odpowiedź są odrzucane (filtrowanie po id raportu). Dlatego po każdym
  zdarzeniu `DpiRefresher` planuje `DPI_RECHECKS = 2` odczyty co `DPI_RECHECK_SECONDS = 0.25`, a bez zdarzeń odczyt kontrolny co `DPI_POLL_SECONDS = 10`.
  Zdarzenie wpadające w okno debounce (0,05 s) nie dostaje własnego odczytu, ale też planuje dopytania.
- Plik `state.txt` jest zapisywany przez `os.replace` z pliku tymczasowego, bez `fsync`; pusty plik po awarii czytany jest jako „brak cache”.
- Widżet: `batterySource` to źródło jednorazowe (`interval: 0`) uruchamiane przez `cachePoll` (do 2.7.0: 120 ms przy otwartym popupie lub oknie ustawień,
  1000 ms inaczej; od 2.7.1: 300 ms i 5000 ms, zob. v2.7.1 niżej); polecenie `cat "$HOME/.cache/gravastar-battery/state.txt"` dostaje końcówkę `# <licznik>`, żeby nazwa źródła była za każdym razem inna.
  Utracona odpowiedź (2 s) nie zatrzymuje odpytywania. Aplikacja ustawień dostaje te same linie z `Bridge._poll_cache` (100 ms).

## v2.5.1 — algorytm baterii z programu producenta (bez zmian w protokole)

Źródło: disassembly `HIDUsb.dll` (struktura globalna pod `0x1800230a0`) i `Worker::DeviceConnect` / `Worker::run` w EXE.

- EXE wywołuje `UsbServer_SetBatteryOptimizeEnable(1)`, `UsbServer_SetBatteryOptimizeParam(0, 0x2710, 0x493E0)` (10 000 ms i 300 000 ms;
  pierwszy argument 0 wyłącza dodatkowe wyrównanie „skok o ponad 30 punktów”) oraz `UsbServer_SetBatteryOptimizeSection` z listą
  `BatteryParam` z `Config.ini` (21 liczb, kolejność jak w pliku).
- Układ struktury (od `0x1800230a0`): `+0x00` pokazany procent, `+0x0c..+0x5c` tabela 21 napięć, `+0xb8` raport odbiornika
  (bajt 0 procent, bajt 1 flaga ładowania, bajty 2–3 napięcie), `+0xbc` poziom z napięcia, `+0x80/0x88/0x90` zegar (włączony / ostatni tik /
  interwał), `+0xd0` licznik tików ze 100 %.
- `0x1800061c0` — napięcie → poziom: `napięcie ≥ tabela[20]` → 99 (flaga ładowania == 1) lub 100; wynik 0 i 15 zamieniany na 1 i 16;
  w sekcji `i` poziom to `5*(i-1) + (V - tabela[i-1]) / ((tabela[i] - tabela[i-1]) / 5)` w arytmetyce całkowitej; `V < tabela[0]` → 1.
- `0x1800063e0` — funkcja zegara: ładowanie: `(poziom ≥ 95 i pokazane ≥ 85)` → interwał 300 s i +1 do 99, w przeciwnym razie +1, gdy
  `poziom - pokazane > 10`; raport 100 → licznik, przy 10 pokazuje 100 (tik co 100 ms); bateria: gdy `pokazane > poziom` → −1 (0 przy raporcie 0,
  nie więcej niż 15 przy raporcie ≤ 15). `0x180011a40` — obsługa raportu: raport 0 → 0, raport ≤ 15 przy pokazanych > 15 → 15,
  zmiana flagi ładowania restartuje odliczanie, raport ≥ 100 przy pokazanych < 100 uruchamia tik 100 ms. Brak odpowiedzi zatrzymuje zegar.
- `0x180005e10` — start: wartość zapisana (czas i procent; EXE przechowuje ją w rejestrze Windows) jest używana tak, jak jest, gdy ma < 60 s;
  starsza niż 1800 s jest ignorowana; pomiędzy ograniczana granicami `zapisane + 0,028·t` i `zapisane − 0,014·t` (stałe `0x18001c708`, `0x18001c700`).
- `Config.ini`: `[Drive1]` = MID 02 (trzy pierwsze punkty 3420, 3480, 3540), `[Drive2]` = MID 01 oraz `[Drive3..5]` = MID 03–05
  (3170, 3230, 3300); pozostałe punkty identyczne.
- Demon: `BATTERY_TABLES`, `battery_level_from_voltage`, `BatteryOptimizer` (`update`, `tick`, `lost`, `due_in`, `restored_level`),
  `load_shown_battery` / `save_shown_battery`; pętla obserwatora tika zegar i zapisuje pokazaną wartość. Widżet nie szacuje już nic
  (`Logic.chargingProgress` usunięte).

## v2.6.0 — wyjście dla pasków stanu, ikona w zasobniku, instalator

Nic w protokole HID się nie zmienia. Nowe elementy czytają wyłącznie plik `~/.cache/gravastar-battery/state.txt` (25 pól, `STATE_KEYS`).

- `status_summary(cache_text)` zwraca `connected`, `model`, `percentage`, `charging`, `dpi` i `class`. Model z pola `mid` (`MODEL_NAMES`: 01 M1, 02 M2,
  03 X PRO, 04 X, 05 X AIR; tabela identyczna z `profiles` w `main.qml`, pilnuje tego test). Klasa: `disconnected` (brak procentu 0–100),
  `charging`, `critical` (≤ 10 %), `low` (≤ 20 %), `ok`.
- `--waybar`: `{"text", "alt", "class": [klasa], "tooltip", "percentage"}`; tekst `87%` albo `15% ⚡`, `--` bez połączenia. `--text`:
  `Model  87%  DPI 1600` albo przetłumaczone „Not connected”. Oba używają języka z `ui.json` (`tr`).
- `app/tray_core.py` (bez Qt) powtarza progi i teksty demona, a `tests/test_tray.py` porównuje je z demonem i z `I18n.js`. `app/gravastar_tray.py` rysuje ikonę
  w `QPainter` (płytka, ramka w kolorze klasy, liczba, błyskawica) i odświeża stan co 1 s. `QSystemTrayIcon` wymaga StatusNotifierItem (KDE, XFCE, …);
  GNOME ma go dopiero z rozszerzeniem AppIndicator.
- `install.sh`: kroki wymagające roota trafiają do jednego skryptu (`ROOT_STEPS`) uruchamianego przez `sudo bash` albo `pkexec bash`; polecenia pakietów mają
  doklejone `|| echo`, żeby nieudana instalacja Qt nie zatrzymała instalacji demona. Wykrywanie menedżera: `ID` i `ID_LIKE` z `os-release`, potem
  dostępność polecenia. Prywatny PySide6: `python -m venv --system-site-packages` i `pip install PySide6-Essentials`.
  Zmienne do testów: `GRAVASTAR_PREFIX`, `GRAVASTAR_UDEV_DIR`, `GRAVASTAR_OS_RELEASE`, `GRAVASTAR_PM`, `GRAVASTAR_SYSTEM_PYTHON`, `GRAVASTAR_IN_TERMINAL`, `GRAVASTAR_PAUSE`.
- Klik bez terminala: gdy ani stdin, ani stdout nie jest terminalem, instalator uruchamia sam siebie w pierwszym znalezionym emulatorze
  (`x-terminal-emulator`, `konsole`, `gnome-terminal`, `kgx`, `xfce4-terminal`, … `xterm`) z `GRAVASTAR_IN_TERMINAL=1 GRAVASTAR_PAUSE=1`.

## v2.6.1 — restart Plasmy w instalatorze

`restart_plasma` w `install.sh`: stop (`kquitapp6` albo jednostka `plasma-plasmashell.service`, gdy jest aktywna), oczekiwanie na zniknięcie procesu
(`pgrep -x plasmashell`, przy braku pgrep stały czas), czyszczenie `qmlcache`, próby startu `unit` → `kstart` → `direct` z oczekiwaniem na proces po każdej.
Limit czekania: `GRAVASTAR_PLASMA_WAIT` (domyślnie 15 s). Przyczyna błędu z 2.6.0: `kstart` ruszał przed końcem zamykania starej powłoki.

## v2.6.2 — metadane widżetu

`package/metadata.json`: `KPlugin.Id` = `org.gravastar.linux.battery` (musi być równe katalogowi, do którego kopiuje `install.sh`, czyli `PLASMOID_ID`), autor 1FSK1.
Nic w protokole ani w demonie się nie zmienia.

## v2.6.3 — ilustracje myszy

Obrazy `mouse0–4.png` (284 × 360, okienko widżetu) i `photo0–4.png` (432 × 356, strona Przyciski) są rysowane przez `tools/make_mouse_art.py`:
schematyczny widok myszy z góry, ten sam kształt dla wszystkich modeli, różny kolor. `BUTTON_CENTERS` w generatorze to położenia przycisków w rysunku;
`Photos.js` ma te same liczby w pikselach obrazu 432 × 356 (porównuje je `tests/test_button_photos.py`). Nic w protokole się nie zmienia.

## v2.7.0 — własne obrazki myszy (bez zmian w protokole USB)

Nowe polecenie demona `--pictures [MID]` (tylko odczyt plików; API pozostaje 2, zmiana jest dodatkowa). Odpowiedź to jedna linia JSON:
`{"dir": "...", "mouse": "file:///...|", "buttons": "file:///...|", "points": [[x, y] × 6]}`, gdzie `x`, `y` to ułamki 0–1 zdjęcia, w kolejności slotów
Left, Right, Middle, Back, Forward, DPI. Pliki: `~/.config/gravastar-battery/pictures/{mouse,buttons}[-MID].{png,jpg,jpeg,webp}` i `points.json`
(`{"default": ..., "01": ...}`). Zasady wyboru i sprawdzania są opisane nad `custom_pictures` w `gravastar-battery`; widżet i aplikacja
(`Logic.parsePictures`, `Photos.fit`, `MouseShot.qml`) tylko je wykonują. Polecenie jest na liście dozwolonych poleceń aplikacji ustawień.

## v2.7.1 — lżejszy widżet (bez zmian w demonie i protokole)

Zmiany tylko w widżecie (`main.qml`, `MouseShot.qml`; aplikacja ustawień dostaje je przez `tools/build_app_qml.py`). `cachePoll` odczytuje `state.txt` co 5000 ms przy
samej ikonie i co 300 ms przy otwartym okienku lub oknie wbudowanym (`root.watched`; wstrzymane na czas uruchamiania aplikacji ustawień, `settingsLaunching`);
`onExpandedChanged` odczytuje od razu. `languageSource` jest jednorazowe (`interval: 0`, polecenie z końcówką `# <licznik>` jak w `batterySource`); pytają je
`languageRefresh` (60 s, 10 s przy otwartym okienku, `triggeredOnStart` = pierwszy odczyt) i otwarcie okienka. Polecenia `--language` i `--set-language` bez zmian.
Wcześniejsze wartości (120 ms / 1000 ms i język co 3000 ms) opisuje sekcja v2.5.2 powyżej.
