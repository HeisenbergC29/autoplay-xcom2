# #290 — lokalny krok po dwóch nieudanych zapytaniach Sweep

Baza: `6ad96a77fa2b29657b68b2075dcd5cf57787e4d9` (v67).
[Zadanie #290](https://github.com/HeisenbergC29/autoplay-xcom2/issues/290) ·
[Raport czterech etapów v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051) ·
[Poprzedni mechanizm #260](https://github.com/HeisenbergC29/autoplay-xcom2/pull/279).

## Hipoteza i granica dowodu

Trainyard v67 zatrzymał się na D114/T13 oraz D147/T24 po dwóch
odrzuconych zapytaniach `sweep_query=failed` w tej samej historii.
W drugim zatrzymaniu jeden czynny żołnierz miał 2 AP, a dwa cele
były odległe. Nie wynika z tego, że natywny cache nie zawierał
lokalnego kroku. Raport nie dowodzi też, że taki krok istniał ani
że zmieniłby wynik misji. Testy używają kontrolowanej geometrii.

## Kontrakt

- Zachowujemy istniejący wybór zwykłej trasy i #260: tylko sole
  pending Sweep, pierwsze niebieskie AP, brak nadrzędnej akcji
  i zachowany natywny warunek ruchu. Kontroler zatrzymuje jedną
  kandydaturę i ma jeden probe na gracza, historię i klatkę.
- Dodatkowy fallback wymaga dwóch różnych celów, dla których
  `X2PathSolver.BuildPath` rzeczywiście zwrócił false. Zwrócona
  pusta/za krótka lub źle rozpoczynająca się ścieżka dostaje
  `sweep_native_path_invalid_result`; odrzucona ścieżka, brak
  drugiego celu ani brak budżetu nie uruchamiają tego fallbacku.
  Pierwotne pole `sweep_query` opisuje nadal rzeczywisty wynik A*.
- Lokalna enumeracja z `X2ReachableTilesCache.GetAllPathableTiles`
  używa mniejszego z aktualnego limitu cache i mobility. Sprawdzamy
  jego origin. Maksymalnie 48 równomiernie próbkowanych elementów
  listy, bez trzeciego zapytania A*. Sama natywna enumeracja zwraca
  listę; limit 48 dotyczy pracy planera nad jej elementami.
- `SweepLocalProgress`: min(odległości do dwóch celów przed)
  minus min(odległości do dwóch celów po). Wymagamy >= 1.0 pola,
  a następnie gain >= max(1, MinimumPositionGain).
  `SweepLocalGain` zachowuje skalę zwykłego marszu:
  3 * postęp - wzrost ekspozycji + zmiana wsparcia drużyny
  - 0.25 * koszt drogi - kara pamięci oryginalnego markera.
  Nie premiujemy konkretnej mapy, ID, współrzędnych ani typu wroga.
  Próbkujemy oba cele jako geometryczne wskazówki, nie dowód
  przejścia całej drogi. Ranking może świadomie zatrzymać objazd
  wymagający oddalenia się od obu celów.
- Najwyżej 6 prób `BuildPathToTile` według istniejącego rankingu
  kandydatur (pierwszy remis zachowuje kolejność próbki). Własny
  `LocalRouteCandidate` pozostaje wewnątrz APX_MissionPlanner.
  Sprawdzamy rzeczywistą ścieżkę: 2–64 pola, właściwy start i
  koniec, osiągalność, koszt każdego kroku w jednym niebieskim AP,
  wsparcie, uprawnioną wiedzę o polach, natywny hazard i truciznę,
  znane granice gotowej eksplozji, ekspozycję, Clear z kontaktu,
  pokrycie wybuchowe i ryzyko ujawnienia. Wykorzystujemy istniejące
  pozostałe budżety decyzji, bez ich odnawiania. Wcześniejszy stan
  pola lub bezpieczny endpoint nie zastępuje walidacji ścieżki.
- Gdy kontroler dysponuje aktywną migawką opóźnionych zagrożeń
  z tej historii, wymagamy zerowego ryzyka i dodatniego coverage
  dla każdego kroku. Brak aktywnej migawki nie jest twierdzeniem
  o braku ukrytych zagrożeń; nadal działają zwykłe bramki.
- Po znalezieniu ścieżki ponownie sprawdzamy legalny StandardMove
  i dwa standardowe AP/ruchowe AP, pozostawiamy jedno AP. Kontroler
  sprawdza aktualny frame, włączenie autoplaya, scoring i CanUseMove;
  następnie korzysta ze zwykłej natywnej ścieżki dispatch.
  Nie dostaje zgody na drugi niebieski krok. Zachowuje marker
  pamięci i wykluczenie odwiedzonych endpointów.
- Gdy brak zaakceptowanego lokalnego kroku, wcześniejszy stop
  pozostaje. `sweep_stop_alternative` zawiera drugi wynik A* oraz
  `sweep_local_sampled`, `sweep_local_probes`,
  `sweep_local_outcome` (np. brak postępu, brak bezpiecznego
  endpointu, odrzucona ścieżka, budżet, kontakt, ekspozycja).
  Wybrana droga ma `route_source=sweep_stop_local` i
  `goal_source=map_objective_sweep_local`.
  Liczby prób nie są twierdzeniem o wszystkich możliwych ścieżkach.

## Testy i odbiór

Testy `test_map_sweep_fallback_v57.py` wykonują rzeczywiste
ciała metod UC po translacji składni i parametrów out, z
kontrolowaną natywną geometrią/cache, stanem i migawką zagrożeń.
Obejmują numeryczny postęp i gain, ranking i pamięć, coverage,
dwa nieudane zapytania i wybór jednego żołnierza spośród kilku
lub pojedynczego żołnierza, kontroler i jego stop, brak postępu,
odwiedzony endpoint, niebezpieczne pola i kroki, koszt, zły origin,
nieznany kontakt, budżet, limit próbek i prób, brak trzeciego A*
oraz ponowienie tej samej klatki po próbie. Testy negatywne
zachowują #260 dla innych wyników A*. Dokładny HEAD i wyniki CI
w opisie PR. To nie jest wykonanie WOTC.

Po integracji LEAD przypina wspólną paczkę z nową rewizją.
W Windows WOTC SDK skompilować tę paczkę i na Dowódcy przejść
Blast from the Past do Trainyard. W razie dwóch rzeczywistych
`sweep_query=failed` bez nadrzędnej akcji sprawdzić marker,
liczność <=48/<=6 i powód. Jeśli wybrano `sweep_stop_local`,
zweryfikować natywne przyjęcie ruchu, zachowane AP, brak powrotu
na odwiedzony endpoint, brak dodatkowego probe w tej historii
i kolejną decyzję. Jeśli żadna kandydatura nie przeszła, świadomy
stop z powodem jest poprawnym wynikiem tego ograniczonego searchu.
Porównać obydwa typy zatrzymania, nie przypisywać v67 nowej
implementacji. Kompilacja i gra na tej gałęzi: NOT RUN.
