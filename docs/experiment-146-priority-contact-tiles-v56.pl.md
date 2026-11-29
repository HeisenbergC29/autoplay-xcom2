# #146 — priorytet oceny kontaktu przed ruchem (v56)

Baza `33b924b61ce901294a8dd4122ce28016a11cc7c8` (v55,
zawiera read-only #145). [Przydział LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/issues/146#issuecomment-7246577569).
D1 v55: pełny snapshot 8 detektorów, wybrana droga wymagała 7 pól po
starcie, podczas oceny pozostały 4 pola, 182 pary i 453 LOS. Unknown
z powodu decision_budget. Nie wynika z tego, że w rzeczywistej grze
istniała bezpieczna alternatywa. Źródło: zanonimizowane #146, nie surowy raport.

## Polityka i granice

- Wybór rutynowy przed kontaktem nadal próbuje istniejącego native
  ChooseRoutePrefix. Lokalna pętla najpierw zapisuje dotychczasowe
  próbki endpointów po dotychczasowych bramkach i po obliczeniu
  PositionScore, kosztu ruchu i bonusów. Nie buduje dodatkowych ścieżek.
  Maksymalnie 512 próbek; wewnętrzny struct pozostaje w MissionPlanner.
  Tylko przy pełnym snapshot, bInspectContact, bez aktywnego patrolu
  i bez niedawnego kontaktu, do 8 najwyższych optimistic scores
  ma pierwszeństwo (stabilne remisy, oryginalna kolejność pozostałych).
  Wynik jest priorytetem pracy, nie dowodem legalności lub Clear.
  Każdy nadal przechodzi BuildPathToTile, wszystkie kroki hazard/support,
  istniejące koszty kontaktu, pamięci, osłony i concealment.
  Po priorytetowej zmianie kolejności słabszy wynik po kosztach nie
  nadpisuje już lepszego zachowanego kandydata w gałęzi bez osłon.
  Konfiguracja wag, minimalnego postępu, AP i native dostępności bez zmian.
  Poza tą gałęzią nie zmienia się kolejność sprawdzania ścieżek/kontaktu;
  odczyty endpointów są teraz zgromadzone przed pętlą ścieżek.
- W kontrolerze dodatkowy odczyt rosteru liczy własne żywe jednostki
  IsAbleToAct; uwzględnia też takie, które ostatecznie nie mają
  legalnego ruchu. Nie zakłada, że ten predykat gwarantuje AP.
  Bez aktywnej zasadzki i kontaktu każda jednostka ma
  max(1, floor(pozostałe pola / liczba pozostałych jednostek, łącznie
  z bieżącą)), ograniczone do realnie pozostałej puli. Zera nie zwiększamy.
  Po ChooseMove odliczana jest tylko rzeczywiście zużyta część;
  niewykorzystane pola są dostępne kolejnym jednostkom. To nie
  gwarancja pełnej oceny przy bardzo długiej trasie lub większej
  liczbie detektorów. Wczesny żołnierz może dostać mniejszy limit od
  globalnej puli; niewykorzystanej puli późniejszych nie wydajemy
  ponownie na wcześniejsze propozycje.
- Bez podnoszenia MaxTiles=128, MaxRoutineDetectorChecks=1024, MaxLOS=512.
  Aktywny patrol ma stary pełny limit pól, oryginalny wspólny limit par
  i strumieniowy AssessRoute, bez sortowania kontaktu. Nierutynowi
  konsumenci pozostają przy poprzednich limitach. Krok początkowy nie
  jest liczony jako przemieszczane pole. Nie zmieniono samego assessora,
  native geometry ani autoryzacji full intel. Nie ma dodatkowej oceny
  ścieżki po wyborze kontrolera.
- Brak pola na pełny prefiks (decision_budget przy niedostatecznej
  liczbie pól) zachowuje legalny Unknown i jego własny wynik, analogicznie
  do #144 detector_pair_budget. Może konkurować krótszy kwalifikowany
  Clear; gdy kontroler odrzuci jego odwiedzony koniec, prefiks przechodzi
  własne CanUseMove i porównanie wyniku, bez wyjątku pilnego ruchu.
  Unknown nie daje biletu pierwszego blue ani drugiego blue. Jeśli
  nie ma użytecznej ocenionej trasy, legalny fallback nie przepada.

## Diagnostyka

Zamiast logów oceny niewysłanych propozycji w ChooseMove,
DescribeRouteContact zachowuje status, reason, tile_allowance_left,
pairs_left i los_left w momencie oceny konkretnej ścieżki. Osobne
kopie dla prefiksu, lokalnego, risky, memory i odłożonego fallbacku.
Kontroler przenosi dowód wraz ze ścieżką i score. Log
`Dispatched mission contact` oraz zamrożenie dowodu powstają tylko
dla finalnego mission move tuż przed GameStateMoveUnitSingle (po
bramce odwiedzin, porównaniu konkurujących rozkazów, kontroli
wizualizera i wyczyszczeniu ludzkich waypointów).
Dowód zawiera unit, history, steps, end_x/y/z, powód i liczniki
konkretnej oceny oraz osobno global_tiles_left, global_routine_pairs_left
i global_los_left przed wysłaniem. W aktywnej zasadzce pairs_left
oznacza starą wspólną pulę par, global_routine_pairs_left nadal
oznacza niewykorzystaną odrębną pulę rutynową.
Po wywołaniu native dowód trafia w pole route_contact_assessment
tego samego istniejącego rekordu chosen razem z accepted, nie jako
osobny marker. Nie dodaje wpisu przed wynikiem wysłania. Brak dowodu
= brak pola. Weryfikacja IsRecordingMission chroni przed dołączeniem
do innej epoki. Przy jednym wolnym wpisie zachowany jest wynik true
lub false i przedwysłaniowy indeks historii; nie zwiększamy limitu.
Sam log przed dispatch nie jest dowodem akceptacji.

## Korekta po przeglądzie LEAD

[Przegląd](https://github.com/HeisenbergC29/autoplay-xcom2/pull/148#issuecomment-7254082642)
do `a1a426797fc6627923484974f75a5950e3ab0a44`.

Kontroler kopiuje bieżące VisitedPositions danej jednostki do zwykłej
array<TTile> (bez mod-to-mod struct). Rutynowa bramka #146 bez
emergency pomija zablokowany koniec prefiksu przed oceną kontaktu,
zablokowane lokalne próbki przed rankingiem i ponownie sprawdza
rzeczywisty koniec natywnej ścieżki przed oceną. Nie blokuje przejścia
przez pośrednie odwiedzone pole. To samo kryterium jednostka/pole
co zwykły CanUseMove, nie miękka kara RouteTempo ani wizyty innych
jednostek. Brak wyjątku verified reposition dla zwykłej misji;
pilne ruchy i aktywna zasadzka zachowują poprzednie zachowanie.
CanUseMove nadal rozstrzyga finalny wybór, także odłożony fallback.
Nie dodano ponownego pathfindingu ani nowych limitów.

Regresja 11 pól: prefiks Caution zużywa 4 pola/25 par/1 LOS;
dwie lokalne drogi po 7 kroków. Świeża ma zysk 20, odwiedzona
49 minus rzeczywista kara pamięci 28. Stara kolejność: świeża
Clear (40), odwiedzona Unknown i przegrywa. Sortowanie bez filtra:
odwiedzona Clear (41) zużywa ostatnie 7 pól, kontroler odrzuca ją
i świeża przepada. Korekta: wyłącznie świeża otrzymuje 7 pól,
Clear (40) i przechodzi końcowy CanUseMove. W każdej próbie
zużyte 11 pól, 81 par, 1 LOS (z 1024/11/512 pozostaje
943/0/511), w poprawionej 2 zamiast 3 prób oceny.
Wizyta innej jednostki nie blokuje trasy. Osobne przypadki
zablokowanego prefiksu, braku wizyt, wyjątku emergency i patrolu.
Fixture wykonuje rzeczywiste fragmenty UC, w tym aktualną
PenaltyFor, CollectRoutineBlockedEndpoints, RoutineEndpointBlocked,
AssessRoute oraz CanUseMove, z kontrolowanymi ścieżkami i scoringiem.

Druga regresja: faktyczny Emit (cap=100, Sequence=99), rzeczywisty
ChosenMove, IsRecordingMission i builder dowodu. Test true/false:
ostatni wpis chosen z accepted i history=10 mimo zmiany historii
do 12 przy native submission. Następny zwykły Emit zgłasza limit;
nie powstaje dodatkowy marker. Test zmiany obiektu historii,
battle i rewind odrzuca dowód ze starej epoki. Native submission
jest tu kontrolowanym wynikiem, nie uruchomieniem silnika.

## Odtworzenie syntetyczne

Test `test_four_soldiers_best_route_resolved_in_same_budget` porównuje
te same fragmenty kodu z wyłączonymi tylko dwiema nowymi politykami
(kolejność i share) oraz włączonymi. 4 jednostki, 8 detektorów,
prefiks Caution po 4 krokach każdej, 4 lokalne drogi na jednostkę
i dodatkowa najwyżej oceniona 7-krokowa u czwartej. Wartości
pozycyjne, cache native path, aktorzy, LOS, exposure/cover oraz
recorder sink to kontrolowane doubles; wywołania AssessRoute,
próbkowanie z podanymi ocenami, prioritization, native path gate,
pełna kontrola hazardów, fallback, bramki budżetu, TraceCandidateMove,
CanUseMove, porównanie kontrolera i budowa dowodu są rzeczywistymi
fragmentami UC. Nie jest to odtworzenie całego silnika ani pełnej
mapy Gas Station. Starszy wariant nie jest uruchomieniem całego
dawnego binarium.

| Licznik | Wariant odniesienia | Priorytet |
| --- | ---: | ---: |
| Próby oceny | 21 | 8 |
| Zakończone Clear/Caution | 20 | 8 |
| Zbudowane lokalne ścieżki | 17 | 4 |
| Przemieszczane pola sprawdzone | 124 | 44 |
| Pary sprawdzone | 964 | 324 |
| LOS | 4 | 4 |
| Pula pól przed oceną zwycięzcy | 4 | 91 |
| Pula pól po całym wyborze | 4 | 84 |
| Pula par po całym wyborze | 60 | 700 |
| LOS po całym wyborze | 508 | 508 |
| Wybrany ruch | jednostka 4, 7 kroków | ta sama jednostka i droga |
| Ocena | Unknown/decision_budget | Clear/clear_current_snapshot_only |
| Wynik | 52 | 60 |

Warianty: najwyższa trasa ma kontakt w środku, więc inna Clear może
wygrać po kosztach; natywnie odrzucony najwyższy endpoint i hazard w
środku nie dostają oceny kontaktu. Gdy nie mieści się żadna trasa,
zachowany Unknown ma wynik 17 bez biletu i nie ratuje drugiego blue.
Po odmowie odwiedzonego krótkiego Clear (32) dowód dotyczy
faktycznie wybranego długiego prefiksu Unknown (17), a nie Clear.
Silniejszy rozkaz (18) i odwiedzenie obu końców blokują prefiks.
Aktywna zasadzka zachowuje pierwotną kolejność lokalną, pełną pulę
128 pól i 64 par; poprzednia regresja #140 nadal potwierdza
3 dostępne LOS i score 66 dla kontrolowanej geometrii korytarzy.

Publiczne CI [46197411393](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/46197411393)
na `2ad864492665d25e02a227a6d5cb64e5b7aaae8d`: 1104 testy,
1005 PASS / 99 SKIP, 8/8 nowych #146 PASS w Python.
Końcowe CI dokładnego HEAD w rozmowie PR #148; późniejszy test
dodatkowo wiąże predykat priorytetu i format dowodu z kodem.
Zweryfikowano CRC przekazanego ZIP SDK i istniejące deklaracje
XComGameState_Unit.IsAbleToAct (const) oraz
X2ReachableTilesCache.GetPathCostToTile, BuildPathToTile,
GetAllPathableTiles i GetClosestReachableDestination.
Nie dodano nowych native API. Pełny prywatny zestaw, audyt wszystkich
odwołań SDK, lokalny git diff --check i kompilacja Windows nie były
wykonywane przez HELPER w tej rundzie.

## Próba Windows / Gas Station po integracji

LEAD wyznacza paczkę z v56. WOTC make, wymagane zero błędów/ostrzeżeń.
Rozegrać tę samą Gas Station: bez ręcznego ruchu w D1; zachować
wyniki natywne i oficjalność punktacji zgodnie z kontraktem projektu.
Przygotować obserwację wybranego ruchu: pole route_contact_assessment rekordu chosen, pre-dispatch history,
unit, pełny endpoint i kroki, status/reason, pozostałe pule i wynik
ChosenMove; porównać liczbę wybranych Unknown, postępy, utrzymanie
AP/tempa, czas decyzji i to, czy po ruchu faktycznie otwarto kontakt.
W aktywnej zasadzce porównać zachowanie budżetu korytarzy.
Raport i surowe logi trafiają wyłącznie do LEAD. Fixture nie dowodzi
mniejszej latencji, znalezienia bezpiecznej drogi w rzeczywistej grze
ani sukcesu misji. Windows/game NOT RUN. #145 konsument AoE i #141
pozostają poza tym PR.
