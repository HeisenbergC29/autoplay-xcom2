# Punkt 14 · Wybór logu do analizy

[Zadanie #500](https://github.com/HeisenbergC29/autoplay-xcom2/issues/500) · [wcześniejsza obsługa bieżącego logu](experiment-170-launch-only.pl.md)

## Odtworzenie na bazie

Próba na [wersji po #499](https://github.com/HeisenbergC29/autoplay-xcom2/tree/e4537d7cdd06a53c4820740ca05b9e49aab41607) używa małych plików i obniżonych progów w pamięci. Archiwum zawiera bieżący log (76 B), dwie kopie (474 B i 78 B) oraz manifest (2 B). Pierwsza kopia to plik UTF-16 z dwiema sesjami i jednym powtórzonym wpisem. Całość ma 630 B przed kompresją, pięć poprawnych wpisów APXREC i cztery różne sesje.

- Przy limicie 629 B zarówno pełny odczyt, jak i `--launch-only` kończą się komunikatem `Report ZIP exceeds the analysis size limit.` Nie wiadomo, czy za duży jest jeden plik, czy ich suma. Osobny plik pierwszej kopii daje dwie sesje i jedno powtórzenie.
- Przy 630 B i limicie trzech rekordów pełny odczyt kończy się komunikatem `Recording exceeds the analysis record limit.` Wybór bieżącego logu działa, ale daje tylko jedną sesję. Brak opcji wyboru pierwszej kopii w ZIP-ie.
- Przy 630 B i zwykłym limicie rekordów pełna analiza obejmuje cztery sesje, a wybór bieżącego logu jedną.

Rozmiar dotyczy metadanych całego archiwum. Liczbę wpisów sprawdza się podczas analizy odczytanej treści przed usunięciem powtórzeń. Te ograniczenia wymagają różnych sposobów postępowania.
