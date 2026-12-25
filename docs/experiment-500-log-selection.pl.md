# Punkt 14 · Wybór logu do analizy

[Zadanie #500](https://github.com/HeisenbergC29/autoplay-xcom2/issues/500) · [wcześniejsza obsługa bieżącego logu](experiment-170-launch-only.pl.md)

## Odtworzenie na bazie

Próba na [wersji po #499](https://github.com/HeisenbergC29/autoplay-xcom2/tree/e4537d7cdd06a53c4820740ca05b9e49aab41607) używa małych plików i obniżonych progów w pamięci. Archiwum zawiera bieżący log (76 B), dwie kopie (474 B i 78 B) oraz manifest (2 B). Pierwsza kopia to plik UTF-16 z dwiema sesjami i jednym powtórzonym wpisem. Całość ma 630 B przed kompresją, pięć poprawnych wpisów APXREC i cztery różne sesje.

- Przy limicie 629 B zarówno pełny odczyt, jak i `--launch-only` kończą się komunikatem `Report ZIP exceeds the analysis size limit.` Nie wiadomo, czy za duży jest jeden plik, czy ich suma. Osobny plik pierwszej kopii daje dwie sesje i jedno powtórzenie.
- Przy 630 B i limicie trzech rekordów pełny odczyt kończy się komunikatem `Recording exceeds the analysis record limit.` Wybór bieżącego logu działa, ale daje tylko jedną sesję. Brak opcji wyboru pierwszej kopii w ZIP-ie.
- Przy 630 B i zwykłym limicie rekordów pełna analiza obejmuje cztery sesje, a wybór bieżącego logu jedną.

Rozmiar dotyczy metadanych całego archiwum. Liczbę wpisów sprawdza się podczas analizy odczytanej treści przed usunięciem powtórzeń. Te ograniczenia wymagają różnych sposobów postępowania.

## Wynik po zmianie

| Próg w kontrolowanej próbie | Cały raport | `--launch-only` | `--log-entry Logs/Launch-backup-a.log` | Osobny plik kopii |
| --- | --- | --- | --- | --- |
| 629 B na ZIP | 630 B przy limicie 629 B | Ten sam błąd sumy | Ten sam błąd sumy | 2 sesje |
| 630 B i 3 rekordy | Przekroczenie przy 4. wpisie | 1 sesja | 2 sesje | 2 sesje |
| 630 B i 100 000 rekordów | 4 sesje | 1 sesja | 2 sesje | 2 sesje |

W pierwszej kopii pozostają dwa różne wpisy oraz jedno rozpoznane powtórzenie. Wynik pełnej analizy obejmuje też bieżącą sesję oraz sesję z drugiej kopii.

## Jak wybrać wejście

[Przykłady poleceń w instrukcji rejestrowania](mission-recording.pl.md). Wskazując kopię, użyj pełnej ścieżki widocznej w ZIP-ie. Wielkość liter i ukośniki są normalizowane. Jeśli nazwa nie pasuje, komunikat wymienia dostępne ścieżki zwykłych logów. Analizator nie wyszukuje według czasu, fragmentu nazwy ani wzorca. Nie można łączyć obu opcji lub wielokrotnie podawać `--log-entry`.

| Co przekroczono | Obowiązujący limit | Jak kontynuować |
| --- | --- | --- |
| Liczba pozycji | 32 w całym archiwum | Wskaż osobny plik lub utwórz mniejszy raport. |
| Rozmiar pojedynczej pozycji | 128 MiB przed kompresją, również dla osobnego logu | Odszukaj mniejszy plik. Wyjęcie za dużego logu z ZIP-a nie zmniejszy jego rozmiaru. |
| Łączny rozmiar | 256 MiB przed kompresją, łącznie z kopiami, manifestem i zapisem gry | Odszukaj oryginalny plik lub skopiuj z zaufanego ZIP-a tylko wybrany log do osobnego katalogu. Podaj plik bez opcji ZIP. Jeżeli gra nie została ponownie uruchomiona, do zebrania bieżącego logu można też użyć `tools/collect-mission-recording.ps1 -BackupLogs 0` bez zapisu gry. |
| Rekordy APXREC | 100 000 poprawnych wpisów w odczytanych logach łącznie, przed usunięciem powtórzeń | Wybierz jeden log mieszczący się w limicie. Jeśli już sam go przekracza, wybór tego samego pliku nic nie zmieni. |

Progi są włączne. Rozmiar komunikowany jest w bajtach. Błąd liczby rekordów podaje numer pierwszego wpisu ponad limit, bo analiza kończy się w tej chwili. Wybór działa dopiero po sprawdzeniu metadanych całego ZIP-a. Kontrola obejmuje ścieżki, kolizje nazw po normalizacji, typy specjalne, dowiązania i rozmiary również przy pominiętych pozycjach. Analizator czyta wyłącznie żądane logi bez wypakowywania plików. CRC pominiętych treści nie jest sprawdzane.

W JSON z CLI `input_scope.mode` określa tryb (`all_logs`, `launch_only`, `log_entry`, `standalone`), a `input_scope.omitted_logs` liczbę pozostałych logów w analizowanym ZIP-ie. Dla osobnego pliku zero dotyczy tylko podanego wejścia. `input_logs` zawiera nazwy odczytanych plików w kolejności ZIP-a. `log_file` i `log_line` wskazują źródło wpisu. Tekst podaje wybrane pliki oraz liczbę pominiętych logów, jeśli takie są. Pominięte logi mogą zawierać dowody z tej samej sesji lub inne misje. Wybranie pliku nie potwierdza kompletności historii.

Kody zakończenia to `0` po wykryciu sesji lub ulepszeń Legacy, `1` przy ich braku i `2` dla błędów wejścia lub zapisu. Użyj nowej ścieżki JSON. Istniejący plik pozostaje bez zmian.

## Sprawdzenie

Z katalogu repozytorium uruchom `python -m unittest discover -s tests -p test_mission_log_launch_only.py -v`. Próby obejmują rzeczywiste wywołania CLI, małe archiwa i sprawdzenie pełnych domyślnych wartości granicznych na samych metadanych.

Windows WOTC i misja **NOT RUN**. Bez osobnej paczki dla analizatora. Wspólna próba w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) po przyjęciu planu. Na zebranym ZIP-ie porównać zakres pełnego raportu, bieżącego logu i wskazanej kopii z liczbą sesji oraz pochodzeniem wpisów. Jeśli brak kopii, odnotować brak obserwacji. Rewizja pozostaje `mission-report-v141`. Bez zmian taktyki i punktacji.
