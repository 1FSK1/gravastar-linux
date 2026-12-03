# Funkcje, protokół i ograniczenia (po polsku)

Opis szczegółów protokołu i dalsze uwagi: [`PROTOCOL_NOTES.md`](../PROTOCOL_NOTES.md).

## Funkcje podświetlenia

- Siedem trybów: OFF, Rainbow Moving, Single Color Breathing, Rainbow Fixed, Neon, Rainbow Flicker i Colorful Fixed.
- 14 oryginalnych presetów RGB A–N oraz ręczne ustawianie R/G/B w zakresie 0–255.
- Jasność i szybkość 1–10 (do urządzenia trafiają wartości surowe 0–9).
- Wygaszanie przy ruchu i 11 czasów bezczynności od 10 sekund do 40 minut.

**Weryfikacja:** pakiety, selektory i sumy kontrolne zostały sprawdzone testami bez sprzętu oraz porównane z disassembly DLL. Nie było możliwości fizycznego sprawdzenia LED na urządzeniu w środowisku budowania; po instalacji trzeba potwierdzić zachowanie na myszy. Wersja nie oznacza ustawienia jako zapisanego, jeżeli odczyt flash nie zgadza się z żądaną wartością.

## v1.12.0 — Wydajność, Przyciski i Makra

Wszystkie strony okna „GravaStar — Ustawienia myszy” są teraz aktywne (profil M1 / MID 01).
Każdy zapis jest weryfikowany odczytem z pamięci myszy; przy błędzie widżet pokazuje komunikat
i wraca do ostatniej potwierdzonej wartości.

### Wydajność

- Częstotliwość raportowania, Motion Sync, Straight Line Correction, Ripple Control (jak dotąd).
- **LOD** (MM1–MM3, kolejność jak w programie producenta), **tryb sensora** (LP / HP),
  **Peak Performance** (przełącznik + czas: 30 s … 40 min), **Debounce** (0–8, wartość surowa).
- Zmiany są widoczne od razu i zapisywane w tle (ta sama kolejka co podświetlenie).

### Przyciski

Sześć przycisków: Lewy, Prawy, Środkowy, Wstecz, Do przodu, DPI. Dostępne funkcje:
przycisk myszy, **skrót klawiszowy** (do 3 klawiszy, np. `CTRL+SHIFT+T`, `ALT+F4`, `WIN+D`),
**klawisze multimedialne** (odtwarzanie, głośność, kalkulator, przeglądarka…), DPI (pętla / + / −),
przewijanie (góra, dół, lewo, prawo), Fire key, przełączniki podświetlenia, przełącznik częstotliwości
raportowania, przełącznik profilu, wyłączenie oraz makro.

Zabezpieczenia:

- przed pierwszą zmianą powstaje kopia zapasowa w `~/.config/gravastar-battery/`
  (`buttons-backup-original.json` — stan sprzed pierwszej zmiany; `buttons-backup.json` — z bieżącej sesji),
- przycisk „Przywróć z kopii zapasowej” i „Przywróć fabryczne przyciski” na stronie Przyciski,
- widżet odmawia konfiguracji bez ani jednego lewego przycisku myszy (tak jak program producenta),
- dane skrótu/makra są zapisywane przed przypisaniem funkcji do przycisku.

### Makra

Makro to prosty skrypt (limit 70 zdarzeń, naciśnięcie i puszczenie liczą się osobno):

```
key CTRL+C        # naciśnij i puść skrót
delay 100         # czekaj 100 ms po poprzedniej akcji
click left        # kliknięcie: left right middle back forward
down SHIFT        # przytrzymaj (up SHIFT — puść)
mdown right       # przytrzymaj przycisk myszy (mup right — puść)
type Hello 1      # wpisz tekst (układ US, tylko ASCII)
```

Skrypt jest sprawdzany na żywo. „Zapisz w myszy i przypisz” zapisuje makro w pamięci myszy dla wybranego
przycisku; „Wczytaj z myszy” odczytuje je z powrotem jako skrypt; biblioteka makr
(`~/.config/gravastar-battery/macros.json`) przechowuje gotowe skrypty. Klawisze przytrzymane na końcu
makra są puszczane automatycznie.

### Co NIE zostało zweryfikowane na prawdziwej myszy

Stan z wydania 1.12.0 (od tamtej pory M1 Pro potwierdzono sprzętowo w wielu miejscach; aktualne zestawienie jest w tabelach w
[`README.md`](../README.md)). Wersja powstała z analizy programu producenta i testów na symulowanej pamięci myszy. Szczególnie dotyczy to: kodów skrótów i makr (`PROTOCOL_NOTES.md`), znaczenia DPI + / −
(typ 2, p1 = 2/3), semantyki powtórzeń makra (p2), opóźnień w makrze (czy liczone przed czy po zdarzeniu),
zakresu Debounce, opisów LOD w milimetrach oraz odstępów między blokami zapisu (20 ms). Niezgodny zapis
zakończy się komunikatem błędu (odczyt kontrolny), a ustawienia przycisków można przywrócić.
Nieobsługiwane: edycja poziomów DPI, blokada DPI, zdarzenie „Move XY” w makrach, tryb „corded”.
## Własny obrazek myszy

Od 2.7.0 widżet i aplikacja mogą pokazać zdjęcie własnej myszy zamiast rysunku: pliki w `~/.config/gravastar-battery/pictures/` (`mouse*.png`, `buttons*.png`,
`points.json`), opis w [`README.md`](../README.md). To tylko wygląd; nie zmienia niczego w myszy ani w protokole.

## Obciążenie pulpitu przez widżet

Widżet działa w procesie `plasmashell` i każdy jego odczyt to osobny proces. Od 2.7.1: bateria jest czytana z pliku cache co 5 s (ikona w panelu) albo co 0,3 s (otwarte okienko),
język tylko przy starcie, przy otwarciu okienka i raz na minutę. Szczegóły i liczby: [`historia-zmian.pl.md`](historia-zmian.pl.md).

## Ograniczenia

Raport `08 0A` został zaobserwowany na GravaStar M1 Pro podczas zmiany DPI. Interpretujemy go jako wyzwalacz ponownego odczytu DPI. Na innych modelach/rewizjach odbiorników zachowanie wymaga potwierdzenia. Nieznane CID/MID i nieobsługiwane PID są odrzucane.

## Zdarzenia USB i HID

W oficjalnym pakiecie GravaStar `HIDUsb.dll` znajdują się eksporty `SetUsbChangedCallBack`, `StartUsbChanged`, `StopUsbChanged` oraz `UsbServer_ReadCurrentDPI`. Symbole aplikacji zawierają również `Worker::onUsbDataReceived` i `Worker::OnUsbChangedEventA`. W Linuksie nie ładujemy windowsowej DLL; stosujemy natywne odpowiedniki: asynchroniczny odczyt raportów z `hidraw` oraz subskrypcję `NETLINK_KOBJECT_UEVENT` dla hotplug. Raport `08 0A` uruchamia jednorazowe zapytanie DPI `0x0004`.

Uwaga: na M1 Pro potwierdziliśmy raport `08 0A` podczas zmiany DPI. Zachowanie pozostałych modeli i rewizji odbiorników nadal wymaga testów sprzętowych.
