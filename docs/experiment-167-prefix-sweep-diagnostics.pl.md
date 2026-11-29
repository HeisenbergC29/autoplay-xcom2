# #167 — przyczyna odrzuconego prefiksu i wynik zapytania Sweep

Baza `e3ef8f1372d022d5fc0d19a2bd7bac27523d757b` (v58).
[Zadanie #167](https://github.com/HeisenbergC29/autoplay-xcom2/issues/167) ·
[PR #176](https://github.com/HeisenbergC29/autoplay-xcom2/pull/176) ·
[Próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).
Kontynuacja #139 i [#153](experiment-153-map-sweep-fallback-v57.pl.md).
Zakres runtime ograniczony do APX_MissionPlanner.uc; bez edycji
kontrolera, Recordera, AP, wyboru celu, punktacji i bezpieczeństwa.

## Ustalenie LEAD

W Gas Station v58 trzy NoPlan w turach 16/18 wystąpiły przy jednym
aktywnym żołnierzu. Ostatni marker zwykłego celu dał prefiks, lecz
ruch nie został zakwalifikowany. Następna alternatywa Sweep zwróciła
sweep_native_path_unavailable. Nie wiadomo, czy chodziło o niepowodzenie
A*, za krótki rezultat czy niepoprawny start, ani dlaczego odpadł
pierwotny prefiks. Gain/risk rejection lokalnych próbek obejmuje
również porównania pozycji przed budowaniem ścieżki: wysoki licznik
nie dowodzi braku drogi ani nadmiernej ekspozycji. Nie zmieniamy
zachowania na podstawie tak niepełnej przesłanki. Surowe logi u LEAD.

## Pola istniejącego MoveDiagnostic

Gdy wykonano wczesny ChooseRoutePrefix, który zwrócił prawidłową
propozycję (prefix_found=true w końcowym podsumowaniu bez trasy),
zachowujemy dokładny etap jej porzucenia lub zatrzymania w pamięci:

| prefix_outcome | Znaczenie |
| --- | --- |
| hard_endpoint_rejected | Rzeczywista RoutineEndpointBlocked, nie wykonano późniejszej ekspozycji |
| sabotage_score_rejected | Istniejąca negatywna bramka ScoreBerserkerObjectivePath; zwykła ekspozycja nie była sprawdzana |
| exposure_rejected | Rzeczywista odmowa RoutineRouteExposureAllowed |
| second_blue_gate_rejected | Istniejące złożone weto kontakt/cover/pełne blue; zapamiętane wartości |
| retained_contact_fallback | Caution zachowany jako dotychczasowy fallback, nie twarde odrzucenie |
| retained_cover_fallback | Ryzykowny cover zachowany do konkurencji |
| retained_concealment_fallback | Ryzykowne ujawnienie zachowane do konkurencji |
| retained_budget_prefix | Istniejący DeferredBudgetPrefix; nie jest dowodem braku legalnego ruchu |
| retained_memory_fallback | Istniejący MemoryFallbackPath |
| accepted | Prefiks zwrócony do kontrolera; nie oznacza jeszcze wysłania/wykonania |
| no_prefix_returned | Istniejąca funkcja została wywołana, ale nie zwróciła prefiksu |
| not_checked | Bramka rutynowego prefiksu nie dopuściła tego sprawdzenia |

prefix_exposure=checked oznacza wykonanie obu istniejących ExposureRisk
dla początku i końca. prefix_risk_before i prefix_risk_after to właśnie
te wartości, zapisane przed ewentualnym nadpisaniem zmiennych przez
lokalne próbkowanie. prefix_exposure=not_checked nie jest zerowym
ryzykiem. Nie dopisujemy fikcyjnych wartości przy hard endpoint,
sabotage lub braku prefiksu. W second_blue_gate_rejected zachowujemy
prefix_contact_status i prefix_cover_risk; prefix_full_blue_safe
jest booleanem tylko gdy ContactStatus==0 (wykonano złożony test
exposure && explosive); przy innym statusie pozostaje not_checked.
False złożonego testu nie oznacza wykonania obu członów short-circuit.
Early return przed sekcją prefiksu zachowuje wcześniejszy reason
no_legal_move/no_goal/reserve_ap_gate/missing_reachable_cache.

## Jedno istniejące zapytanie Sweep

Pozostawiamy dotychczasowe sweep_fallback i wszystkie przyczyny
następnych bramek. BuildMapSweepFallbackPath rozdziela poprzednie
krótkie OR na trzy w tej samej kolejności, z tym samym early return.
Nie wykonuje ponownie BuildPath. Dodatkowy out string przenosi
sweep_goal_x/y/z wybranego natywnie znanego pola oraz:

| sweep_query | Dowód |
| --- | --- |
| not_checked | Nie osiągnięto istniejącego zapytania (np. brak budżetu, niezakwalifikowany pierwszy blue) |
| failed | BuildPath zwrócił false; nie interpretujemy bufora |
| too_short | BuildPath true, Path.Length < 2; zachowana długość |
| wrong_start | BuildPath true, Path.Length >= 2, pierwszy punkt różny od obecnej pozycji; zachowana długość |
| valid_start | BuildPath true, długość >= 2 i zgodny początek; to nie certyfikat legalności pełnego ruchu |

W trzech nieudanych wariantach sweep_fallback pozostaje zgodne
wstecznie sweep_native_path_unavailable. Gdy zapytanie było poprawne,
ale dalsza bramka zawiodła, zachowujemy zarówno rzeczywisty powód
późniejszy, jak i valid_start. Nie twierdzimy, że poprawny początek
potwierdza pełną ścieżkę, koniec, bezpieczne blue albo cel misji.
Identyfikacja pola pozwala korelować to zapytanie z aktualnym znanym
położeniem celu; nie dodano osobnego skanu jednostek ani dodatkowych
odczytów wroga.

Sprawdzenie alternatywy do **innego sąsiedniego pola** po nieudanym
A* wymagałoby nowego wyszukiwania lub dowodu z aktualnego natywnego
cache osiągalności. Natywny BuildPath ma jedno zadane EndTile, a
nie zbiór alternatyw. Nie dodano takiego zakresu. W istniejącym
udanym długim A* pozostają te same do 63 punktów i jeden BuildPathToTile.

## Weryfikacja

Rzeczywiste funkcje i fragmenty #153/#140/#139:
test_map_sweep_fallback_v57.py sprawdza każdą z trzech odmów
natywnego A* (w tym pustą i jednoelementową ścieżkę), poprawny
początek z późniejszą odmową i niewykonane zapytanie.
Nowe E2E: natywny ChooseRoutePrefix zwraca legalny prefiks markera;
normalne bramki ChooseMove odrzucają go za endpoint lub ekspozycję
1 -> 15 (ponad aktualny próg 12 wzrostu), lokalna próbka nie osiąga gain, istniejąca alternatywa
Sweep kończy się failed / too_short / wrong_start. Rzeczywista
konkurencja kontrolera, NoPlan, StopAutoplay i Marker/Emit zachowują
w jednym no_plan_move_scan oba fakty; brak dodatkowych rekordów.
Dwa zapytania A* (oryginalny marker + istniejąca alternatywa),
jeden build cache dla prefiksu jednego kroku; brak drugiego
skanu. Kontrola identycznego poprawnego prefiksu: konstruktywny
ruch wygrywa, jedno A*, brak Sweep i brak NoPlan. Na etapie bramki
hard endpoint nie wywołano ExposureRisk prefiksu. Przy odrzuceniu
ekspozycji dokładnie dwa odczyty. Późniejsze próbki w istniejącym
adapterze mają jawnie dostarczone oceny; nie jest to pełne wywołanie
MakeDecision/ChooseMove ani rzeczywista geometria WOTC.
Adaptery dotychczasowych testów przeprowadzają wcześniejsze bramki
zamiast odgadywać powód z wyniku i przekazują nowy string out.
Regresja ostatniego miejsca recorder cap pozostaje w starym zestawie.

Prywatny SDK ZIP: CRC 4171/4171 bez błędu. Bezpośrednio sprawdzone
sygnatury X2PathSolver.BuildPath (bool + out array<TTile>, jeden
EndTile) oraz X2ReachableTilesCache.BuildPathToTile i GetAllPathableTiles.
Bez nowych API. Pełny prywatny zestaw, SDK reference audit, Windows
make i próby w grze NOT RUN przez HELPER. CI i dokładny SHA w PR.
Rewizja v58 bez zmiany. Po integracji w Gas Station Legacy 1/1
Commander zweryfikować nowy wpis przy faktycznym NoPlan, bez
interpretowania brakujących dowodów jako niemożliwości ukończenia misji.
