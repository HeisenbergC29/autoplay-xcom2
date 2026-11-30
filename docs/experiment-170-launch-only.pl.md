# #170 — analiza wyłącznie bieżącego Launch.log

[Zadanie #170](https://github.com/HeisenbergC29/autoplay-xcom2/issues/170) · [PR #181](https://github.com/HeisenbergC29/autoplay-xcom2/pull/181)

## Użycie

Gdy archiwum kolektora zawiera bieżący log oraz backupy, a ich łączna liczba
poprawnych rekordów APXREC przekracza 100 000, można jawnie wybrać bieżący plik:

```powershell
python tools/analyze-mission-log.py report.zip --launch-only --json mission.json
```

Bez flagi nadal analizujemy wszystkie logi w ZIP-ie w kolejności archiwum,
z dotychczasową deduplikacją i limitem. Surowy Launch.log analizujemy bez flagi.
`--launch-only` wymaga ZIP-a zawierającego zwykły wpis `Logs/Launch.log`;
normalizacja separatorów i wielkości liter pozostaje taka sama jak dotąd.
Nie szukamy kopii, podobnych nazw ani najnowszego pliku po znaczniku czasu.
Wszystkie sesje w bieżącym logu pozostają w analizie. Brak właściwego wpisu
lub wejście niebędące ZIP-em z flagą oznacza czytelny błąd CLI (kod 2).
Nie jest to wybór jednej najnowszej misji ani potwierdzenie jej wyniku.

## Granice i pochodzenie

Najpierw `validate_zip_entries` sprawdza metadane wszystkich wpisów,
także manifestu, backupów i opcjonalnego save. Dotychczasowe ograniczenia:
32 wpisy, 128 MiB na wpis i 256 MiB sumy rozpakowanych rozmiarów;
zakaz ścieżek bezwzględnych, segmentów `..`, dwukropka, symlinków
i duplikatów po normalizacji. Dopiero potem wybieramy zawartość.
W trybie launch-only wybrany wpis musi być zwykłym plikiem (ZIP-y bez
jawnych bitów typu są dozwolone; wpisy katalogowe i specjalne nie).
Nie wypakowujemy archiwum, nie dekodujemy pominiętych treści,
nie weryfikujemy CRC ich payloadów. Natywne czytanie wybranego pliku
nadal sprawdza jego ZIP CRC.

Limit 100 000 poprawnych rekordów przed deduplikacją pozostaje w
`analyze_logs`; nie podwyższamy go i nie resetujemy na plik/sesję.
`input_logs`, `log_file`, `log_line`, źródła natywnej punktacji oraz
pozostały format raportu pozostają bez zmian, ale obejmują tylko odczytane
logi. Wynik może stracić starsze dowody obecne wyłącznie w backupach.
Nie zmieniamy reguł oceny misji, źródeł punktacji, collectora ani runtime.

## Dowód

Testy wyłącznie z syntetycznymi ZIP-ami i logami, bez dostępu do raportów
użytkownika. Regresja CLI: 50 001 poprawnych rekordów w bieżącym pliku
oraz 50 001 w backupie, łącznie 100 002 przed deduplikacją; domyślne
wejście ma zostać odrzucone, launch-only zachowuje obie sesje w bieżącym
pliku i pochodzenie rekordów. Druga próba sprawdza dokładnie 100 000
i 100 001 rekordów w samym Launch.log. Testy granic metadanych nie
alokują plików po 128 MiB: osobno sprawdzają rzeczywiste małe ZIP-y
z obniżonymi limitami i dokładne domyślne granice na metadanych.
Sprawdzamy również dekodowanie UTF-8/UTF-8 BOM/UTF-16 LE/BE,
nieczytanie pomijanych wpisów, błędy nazw, duplikaty, linki,
katalogi/specjalne typy i niezmieniony raport dla pojedynczego logu.
Wynik końcowego CI i przypięty SHA w PR.

Windows WOTC make i gra nie są potrzebne do wykonania tej zmiany
narzędziowej i nie zostały uruchomione. Marker wersji pozostaje bez zmian.
