# #153 — alternatywny ruch po zablokowanym markerze mapy (v57)

Baza: `f7a30ac517f44ec0dd2a79f3730314c3b333b79d`, v56.
[Przydział LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/issues/153).
LEAD przekazał zanonimizowane ustalenie Trainyard T13–T16: 5 NoPlan,
6 żołnierzy po 2 AP, brak bezpośredniego i zapamiętanego kontaktu,
8 znanych przeciwników, cel map_objective. W jednej decyzji 543
próbki: 65 endpoint, 477 gain/risk, 1 późna bramka, 0 native path.
To ostatnie nie dowodzi istnienia bezpiecznej drogi: większość odpadła
zanim zbudowano drogę. Nie czytano surowego raportu.

## Mechanizm i kwalifikacja

FindGoal wybiera map_objective przy ObjectiveLocation oddalonym
o ponad 3 pola; ShouldPursueKnownEnemies wymaga !Goal.bFound.
Jeśli później ChooseMove nie ma konstruktywnej propozycji, dotychczas
nie rozpatrywał tego alternatywnego celu. Odtworzone w teście
rzeczywistej końcówki FindGoal i oryginalnego wyboru.

W przekazanym lokalnym TLE Config/XComMissionDefs.ini definicja
ChallengeAbductionTrainyard ma wyłącznie Sweep z flagami tactical,
strategy i triad; ObjectiveSpawnInfo używa generycznego markera
ObjectiveLocation, nie natywnego celu interakcji. SDK XGGameData
definiuje MissionObjectiveDefinition i znaczenie bIsTacticalObjective,
bIsStrategyObjective i bCompleted. Kod nie identyfikuje misji po nazwie
mapy, nie wnioskuje ukończenia z liczby wrogów. Weryfikuje bieżący
BattleData: dokładnie jeden cel, Sweep, tactical+strategy, nieukończony
i nieaborted. Konserwatywnie wyklucza nawet mieszane misje, w których
inne cele już ukończono (np. ratunek i X4).

CanTryMapSweepFallback dopuszcza wyłącznie map_objective po nieudanych
oryginalnych propozycjach, również deferred/risky/local/memory.
Wymaga bPrioritizeRoutineContact i bSingleBlue: pełny bieżący snapshot,
full intel, włączona istniejąca polityka sequential blue, brak pilności,
aktywnego patrolu, niedawnego lub aktualnego kontaktu, poison escape,
gotowej interakcji. StandardMove AA_Success z istniejącej bramki.
Co najmniej dwa AP, dwa standard AP i dwa AP ruchu według native;
nie odzyskujemy nieudanego drugiego blue. Nie zmieniamy AP, zdolności,
reguł celu, polityki aktywnej zasadzki ani Overwatch.

## Jedna ograniczona alternatywa

SelectMapSweepFallbackGoal korzysta z istniejącej listy znanych wrogów
(1–64; większa/niekompletna lista nie kwalifikuje się), sprawdza aktualny
stan, życie, przynależność wroga, cywili/VIP/kosmetycznych oraz
IsReclaimableControlledSquadmate. Używa dotychczasowego ConsiderGoal
z priorytetem 40 i dystansem; najbliższy autoryzowany cel, stabilne remisy.
Nie czyta stanu akcji wroga i nie prognozuje jego decyzji.

BuildMapSweepFallbackPath: po odrzuceniu markera jedno dodatkowe
native A* (BuildPath), do 63 punktów na początku zwróconego prefiksu,
jedno BuildPathToTile dla najlepszej kwalifikowanej końcówki.
Wymagany rzeczywisty postęp co najmniej jednego pola w stronę
alternatywy; nieodwiedzony koniec, natywna osiągalność, koszt <=
GetMobility, znane pole i istniejące wsparcie. Natywna droga musi
zaczynać się na żołnierzu, kończyć na wybranym końcu i mieć 2–64
węzłów. Wszystkie przemieszczane pola sprawdzane pod hazardem,
wiedzą i wsparciem. Aktualny koszt blue ponownie sprawdzany po budowie.
Nie ma drugiego GetAllPathableTiles/GetClosestReachableDestination,
dodatkowego skanowania próbek lub kolejnej próby, gdy wybrany
najbliższy wróg/koniec nie daje drogi. Natywne A* może mieć wewnętrzny
koszt większy niż limit oglądanych 63 węzłów; nie zmierzono latencji.

TryMapSweepFallback wymaga dodatniego PositionScore gain z
istniejącym MinimumPositionGain, kosztem ruchu 0.25 i PenaltyFor.
Stosuje pełne BlueRouteExposureSafe, AssessRoute (tylko Clear, nie
Caution ani Unknown), BlueRouteExplosiveSafe i InspectPathRisk.
Wszystkie używają tego samego snapshotu i pozostałych liczników
kontrolera; nie przydzielamy nowej puli. Limity #146 (128 pól, 1024
rutynowych par, 512 LOS) i istniejące mniejsze pule zachowane.
Nieudana alternatywa nie publikuje Path/Score/evidence, a istniejący
no_qualified_route dopisuje sweep_fallback z pierwszym rzeczywistym
powodem. Brak kwalifikacji pierwszego blue jest rozróżniony.
Finalne TraceCandidateMove, CanUseMove, porównanie innych rozkazów
i natywne wysłanie ruchu pozostają niezmienione.

W razie sukcesu używamy ScoreOrdinaryRouteCandidate(Gain), z
iAcceptedRoutine=1 i iFirstBlueClear=0. Pierwotny SelectedRouteGoal
pozostaje kluczem RouteTempo; inaczej następny FindGoal i SetGoal
skasowałyby wpisy pamięci. PenaltyFor respektuje ten sam marker
również dla zastępczej drogi. Faktyczny cel pościgu jest osobno w
SelectedContactEvidence: goal_source=map_objective_sweep_fallback,
goal_x/y/z i memory_goal_x/y/z. Dowód trafia w istniejący chosen
z wynikiem accepted; nie dodajemy rekordu przed wynikiem native.
Nie zmieniamy reguł pamięci ani nie nadajemy biletu drugiego blue.

## Regresja odtwarzalna

test_map_sweep_fallback_v57.py wykonuje rzeczywiste fragmenty
FindGoal, oryginalną bramkę A* ChooseRoutePrefix, kwalifikację
lokalnej próbki ChooseMove, wszystkie nowe metody, istniejące
AssessRoute, BlueRouteExposureSafe, BlueRouteExplosiveSafe,
InspectPathRisk, PenaltyFor, finalny CanUseMove i warunek NoPlan.
Natywny A*, reachable cache, pozycje, geometria/LOS, wartości
exposure/cover/support i wynik native to kontrolowane doubles;
nie jest to odtworzenie całej misji. Oryginalny marker -1200 jest
niedostępny w mock A*, jedyna lokalna próbka idzie przeciwnie
i odpada na gain. Znany najbliższy wrogi cel 1100, 8 detektorów.

| Kontrola | Bez recovery | Clear | Caution |
| --- | ---: | ---: | ---: |
| A* | 1 | 2 | 2 |
| BuildPathToTile | 0 | 1 | 1 |
| Dodatkowy pełny skan | 0 | 0 | 0 |
| Pola sprawdzone kontaktu | 0 | 5 | 8 |
| Pary | 0 | 40 | 57 |
| LOS | 0 | 0 | 3 |
| Pełne sprawdzenia cover | 0 | 5 | 0 |
| Wybrany ruch | brak | 5 kroków, 33.75 | brak |
| Pierwszy blue ticket | 0 | 0 | 0 |
| NoPlan przy braku konkurencyjnego ruchu | tak | nie | tak |

Clear: pozostało 984 par / 123 pola / 512 LOS. Caution: 967/120/509.
Dodatkowe przypadki: completed/mixed/aborted/missing Sweep, brak wrogów
lub autoryzacji, zbyt duża lista, native path rejected, niewłaściwy
start/end, limit 64 węzłów, odwiedzony koniec, zagrożenie/wiedza/
wsparcie w środku ścieżki, zmieniony koszt, gain i pełna ekspozycja,
Unknown peek i budżet kontaktu, cover oraz concealment i ich limity.
Test rzeczywistej bramki AP/ready interaction, zachowanie
oryginalnego ruchu, brak ponownego planu drugiego blue i realna
kara pamięci 28 dla powrotu do pola w obrębie markera.

## Weryfikacja i odbiór

Publiczne CI na pełnym HEAD oraz liczby PASS/SKIP w [PR #156](https://github.com/HeisenbergC29/autoplay-xcom2/pull/156).
Weryfikacja SDK ZIP lokalnie: CRC wszystkich 4171 wpisów, deklaracje
X2PathSolver.BuildPath, X2ReachableTilesCache.BuildPathToTile,
IsTileReachable i GetPathCostToTile, GetMobility (XGUnitNativeBase),
NumActionPoints i NumActionPointsForMoving (event w Unit), bMissionAborted,
MissionObjectiveDefinition i MissionObjectives (XGGameData).
TLE potwierdzenie definicji Trainyard z prywatnego configu; surowych
plików nie przeniesiono do repo. Żadnego nowego natywnego API.
Pełny prywatny zestaw, audyt wszystkich referencji SDK i lokalny
git diff --check nie były wykonywane przez HELPER w tej rundzie.
Marker v57, wersja nierozprowadzona; build do prób wskazuje LEAD.

Po scaleniu i wskazaniu paczki v57: Windows WOTC make 0 błędów i
0 ostrzeżeń. Trainyard z tą samą drużyną, bez ręcznego ruchu na
dotychczasowym NoPlan; obserwować native mission type/otwarty Sweep,
marker, powód odrzucenia oryginalnego ruchu, ewentualne pole
route_contact_assessment z goal_source i accepted, AP przed/po,
pozostałe pule i czas decyzji. Przy NoPlan zachować sweep_fallback
reason, nie wymuszać alternatywy. Potwierdzić, że Police Station
(mieszane cele, mission_object), X4 i ratunek bez zmian, aktywna
zasadzka bez dodatkowego recovery. Raporty/logi wyłącznie do LEAD.
Test gry nieudany nie dowodzi braku innej drogi; sukces projektu
wymaga native win oraz znanej dodatniej punktacji.
Windows/game NOT RUN. #140, #154, #155, #151, #152, #141 poza zakresem.
