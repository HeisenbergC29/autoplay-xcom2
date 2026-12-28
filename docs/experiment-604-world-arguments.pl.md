# #604 · Zgodność argumentów wyjściowych przed budowaniem v182

## Obserwacja

W przekazanym dzienniku kompilacji v141 cztery błędy dotyczyły elementów dynamicznej tablicy przekazywanych do parametrów wyjściowych. Te miejsca poprawiono wcześniej. Podczas kontroli źródeł po #603 odtworzyłem również połączenia przez obiekt i pola struktur, których dotychczasowe sprawdzanie lokalnych tablic nie obejmowało.

W `APX_ConeRetreat.ReadShot` wywołanie `Shots.PriceStandard` przekazuje w pozycji 4 element `Action.AvailableTargets`. W `APX_NativeSkill.BestSlot` i `RefreshOrder` analogiczny argument trafia do `SafeTarget`, `ScoreChain` i `ScoreDemolition` w pięciu miejscach. Wszystkie cztery deklaracje mają w pozycji 4 `const out AvailableTarget`. W SDK WOTC `X2GameRuleset.uc` w strukturze `AvailableAction` deklaruje `array<AvailableTarget> AvailableTargets`.

Pierwsze argumenty funkcji świata w `XComWorldData.uc` mają postać `const out Vector` w `GetTileCoordinatesFromPosition` oraz `const out TTile` w `AreOtherUnitsOnTile` i `IsTileBlockedByUnitFlag`. W nowych ścieżkach ewakuacji i odwrotu przekazano bezpośrednio element parametru tablicowego lub pola. Istnieją podobne zapisy w samym SDK, m.in. w `X2TargetingMethod_EvacZone.uc`. To ryzyko zgodności. Nie ma jeszcze logu kompilacji v182, który potwierdzałby błąd w tych miejscach.

## Zakres

Zastosować lokalne kopie celu, położenia i pola trasy. Zachować kolejność wyboru, weryfikację aktualnego celu, ocenę strzału, warunki wycofania, koszt i legalność akcji. Rozszerzyć kontrolę źródeł o brakujące przypadki i sprawdzić ją na źródłach sprzed poprawki i po niej. Brak zmian formatu raportu oraz zasad sterowania. Jedna próba zbiorcza v182.

## Implementacja i odtworzenie

W obliczeniach strzału jedna lokalna kopia celu służy do odczytu szans, obrażeń i wyceny. W pętli wyboru powstaje kopia dla aktualnego indeksu. Przy odświeżaniu pobieramy ją od nowa z bieżącej oferty po sprawdzeniu unikatowości, granic i identyfikatora. Do kontroli zajętości i wybuchu trafia to samo pole danej iteracji. Konwersja środka ewakuacji korzysta z lokalnego wektora po sprawdzeniu, że istnieje dokładnie jedna pozycja.

Uruchomić `python -m unittest discover -s tests -p "test_source_checks.py" -v` i `python tools/check-sdk-references.py --sdk <katalog-źródeł-SDK>`. Do porównania historycznego użyć bieżącego narzędzia z katalogiem źródeł moda z commitu `b383737` i z aktualnego PR. Funkcja `value_restrictions` rozpoznaje 9 ryzykownych argumentów przed zmianą i 0 po zmianie. Na źródłach v141 z `8833534` nadal wskazuje 12 wystąpień w 7 wierszach, w tym wszystkie 6 wierszy błędów z dziennika. Liczba wskazań narzędzia nie jest liczbą błędów kompilatora.

Kontrola obejmuje proste deklaracje pól, zmiennych i parametrów, metodę danego typu, zwykłe wywołania, jawne odwołania statyczne, `AvailableAction.AvailableTargets`, wymienione trzy wejścia świata i makro `XWORLD`. Nie rozstrzyga dowolnych zagnieżdżonych typów ani zachowania silnika. Pięć istniejących wywołań `CanSquadSeeLocation` z elementem ścieżki jest bez zmian w stosunku do `641ca5f`. Nie rozszerzamy tej ostrożności na wszystkie funkcje SDK bez danych z kompilatora.

## Kontrole

Lokalnie 3222 zaliczonych, 0 pominiętych, w tym 3 nowych testów kontroli źródeł. Zestaw obejmuje również dotychczasowe próby od decyzji do odczytu ZIP. Odwołania SDK dla 72 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Zachować .build/mod-make.log. Sprawdzić te same scenariusze v182 z docs/trial-v182.pl.md, w tym kilka celów, zmianę dostępności, zajęte pole pośrednie i wolną strefę ewakuacji.
