# #168 — ślad istniejącej alternatywy przed otwarciem kontaktu

Baza `b94c618527afc9ebc69d8c534ce2687a05058033` (v58).
[Zadanie #168](https://github.com/HeisenbergC29/autoplay-xcom2/issues/168) ·
[PR #177](https://github.com/HeisenbergC29/autoplay-xcom2/pull/177) ·
[Kontrakt #140](https://github.com/HeisenbergC29/autoplay-xcom2/issues/140) ·
[Próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

## Ustalenie i granice

W próbach Gas Station v56/v58 pierwsze wybrane otwarcie kontaktu
miało Caution z natywnej geometrii LOS. W v58 zapis #140 wskazał
aoe_preparation=no_clear_blue_alternative. Pierwsze Poison Spit
objęło dwóch żołnierzy; ten zapis nie rozstrzyga, czy bezpieczny
wariant rozstawienia odpadł podczas rankingu, czy nie został
sprawdzony. Nie zakładamy, że istniał legalny ruch, ani że inny
ruch zapobiegłby atakowi. Surowe raporty pozostają u LEAD.

Ten PR dodaje tylko obserwację do istniejącego wybranego wyniku.
Nie rozszerza listy propozycji, nie wykonuje drugiego ChooseMove,
AssessRoute, LOS, oceny bezpieczeństwa, zapytania cache, kontroli
endpoint ani dodatkowego rekordu. AP, scoring, porządek
kandydatur, limity, pilny cel i weta walki/patrolu bez zmian.

## Kontrakt śladu

Ślad zawiera cztery wartości: Rank, UnitID, Score, Stage.
ChooseMove zeruje trzy skalarne wyjścia (rank, stage, score)
oraz lokalne ID przed pierwszą bramką. Kontroler zna ID
bieżącej jednostki i przekazuje je do agregacji. MakeDecision
przechowuje cztery lokalne skalary jednej obserwacji drużyny.
NotePreparationTrace preferuje dowód
bardziej szczegółowy, przy równym rank >=3 większą zwykłą ocenę,
przy remisie pierwszą kolejność. Dla niższych stanów zachowuje
pierwszy obserwowany powód. Nie dodaje ścieżki do porównania.

| aoe_alt_state | aoe_alt_stage | Co rzeczywiście wiadomo |
| --- | --- | --- |
| no_qualified_evidence | brak | Nie zebrano żadnego z niżej opisanych dowodów; nie znaczy to, że nie istnieje legalne pole |
| not_evaluated | prefix_early_return | Wcześniejszy zwrot prefiksu przed skanem lokalnym |
| not_evaluated | sample_limit | Istniejący limit pominął część natywnej listy |
| not_evaluated | gain_prefilter | Istniejąca ocena przed budowaniem ścieżki odrzuciła próbkę |
| budget_unknown | rzeczywisty powód z AssessRoute | Unknown z decision_budget, detector_pair_budget, tile_budget, detector_budget, los_budget lub group_budget |
| checked_clear | local_rank_replaced | Dotychczasowy lokalny zwycięzca spełniał warunek first-blue Clear, inny kandydat go zastąpił |
| checked_clear | deferred_prefix_outscored | Inny koniec i pełne istniejące first-blue Clear, zwykła ocena nie przekracza zachowanego prefiksu Unknown; także remis |
| checked_clear | memory_rank_replaced | Poprzedni kwalifikowany fallback pamięci został zastąpiony |
| checked_clear | memory_fallback_won | Kwalifikowany lokalny zwycięzca przegrał z fallbackiem pamięci |
| checked_clear | memory_fallback_outscored | Kwalifikowany fallback pamięci przegrał z innym wynikiem |
| checked_clear | controller_endpoint_rejected | Zwrócony first-blue Clear spełniał wcześniejsze warunki #140, lecz istniejący CanUseMove go odrzucił |
| checked_clear | controller_final_rejected | Zachowany kandydat nie przeszedł końcowego istniejącego CanUseMove |
| checked_clear | comparison_rejected | Istniejące ComparePreparation odmówiło wyboru; szczegółowy powód pozostaje w aoe_preparation |

Checked_clear to dowód **wykonanych bramek planera**, a nie
przyznanie natywnej legalności na późniejszym etapie. Stage
wskazuje, gdzie obserwowany kandydat odpadł. W przypadku
lokalnego zwycięzcy stosujemy istniejącą flagę bBestBlueFullyClear,
bSingleBlue oraz normalną już obliczoną pozycję; jednorazowe
przeliczenie ScoreOrdinaryRouteCandidate dla starego BestScore
jest tylko formatem oceny śladu. Dla fallbacku używamy istniejącej
bMemoryFallbackFirstClear i MemoryFallbackScore. Porównujemy
różne końce ścieżek, nie uznajemy ponownego użycia tego samego
końca za utraconą alternatywę. Nie próbujemy dokończyć bramek
kandydatury odrzuconej przed pełną kwalifikacją. Ślad nie jest
pełną inwentaryzacją wszystkich możliwości: np. nieudany
prefiltr, brak dowodu ukończenia części safety albo wcześniejsza
odmowa mogą pozostawić no_qualified_evidence. Nie wywodzimy
Clear z samego statusu kontaktu ani z braku zgłoszonego hazardu.

AoE trace występuje tylko dla ostatecznego zwykłego otwarcia
Caution, gdy MayPrepare potwierdził obecny kontekst i nie wybrano
przygotowania. bAlreadyPrepared, walka, patrol/staging, pilna
pomoc, gotowa interakcja, deadline, ewakuacja oraz niepełny
snapshot zachowują dotychczasowe weta. Jeśli przygotowanie
wygrywa, jego zapis pozostaje niezmieniony. Złożone warunki
CanUseMove rozdzielono wyłącznie po to, aby poznać faktycznie
wykonaną odmowę; kolejność short-circuit i liczba wywołań
nie zmieniają się. Ślad nie jest oceniany ponownie przed
wysłaniem. BuildDispatchedMissionContact -> ChosenMove ->
route_contact_assessment -> Emit zachowuje dotychczasowy limit.

Przykład kontrolowanego testu, nie raport gry:
`aoe_alt_state=checked_clear aoe_alt_stage=local_rank_replaced aoe_alt_unit=11 aoe_alt_score=47 aoe_preparation=no_clear_blue_alternative`.

## Weryfikacja

test_precontact_poison.py używa istniejącego rzeczywistego
wejścia ChooseMove (natywny StandardMove cache, kontekst,
rezerwa AP i ticket), fragmentów zwykłej kwalifikacji prefiksu,
lokalnego rankingu, realnego AssessRoute i pełnych krokowych
testów BlueRouteExposureSafe / BlueRouteExplosiveSafe.
Geometria, natywne wartości ekspozycji, osłon, dostępność ruchu,
pozycje i lokalny gain są kontrolowanymi fixture; to nie
kompilacja UnrealScript ani pełne wykonanie gry.

Scenariusz jednego żołnierza: lokalny Clear ma raw gain55, po
dotychczasowej karze pamięci28 zostaje 27 (normalna ocena47).
Caution raw54 minus24 ma 30 (ocena50), zastępuje Clear.
Oryginalny #140 otrzymuje jedynie Caution, nadal wybiera 50.
Warianty obserwatora wyłączonego i włączonego wykonują ten
sam kod bramek; porównujemy wybraną trasę, ocenę, stan 2 AP
(przed wysłaniem), pozostały budżet kontaktu/LOS/cover,
odczyty native risk/cover, liczbę ocen i cache path calls,
wywołania istniejącego CanUseMove oraz liczbę chosen rekordów.
Nowy jest wyłącznie tekst w istniejącym rekordzie.
Osobne warianty: rzeczywisty Unknown z limitu i wcześniejszy
zwrot legalnego prefiksu, który nie uzyskał pełnej kwalifikacji
first-blue (odrzucona pełna ekspozycja). Brak nowego skanu
lokalnego po zwrocie. Zwrócony Clear przy weto odwiedzonego
punktu i kontrolowanej odmowie końcowej. Testy helperów
obejmują priorytety, remisy, wszystkie wspierane powody Unknown,
brak dowodu i ignorowanie nieznanego powodu. Dotychczasowy
test #140 zachowuje wybór przygotowania46 zamiast otwarcia41,
rezerwę AP po przygotowaniu i limit po native acceptance.

Prywatny SDK ZIP: CRC 4171/4171 bez błędu; sprawdzono istniejące
brak nowych natywnych API. Wcześniejszy przykład kwalifikowanego
typu SDK (BrushComponent/KMeshProps) nie potwierdza dopuszczalności
przekazywania własnej struktury między klasami moda; patrz poprawka
integracyjna poniżej. Pełny prywatny
zestaw, SDK reference audit, Windows WOTC make i gra NOT RUN
przez HELPER. Dokładne SHA i wynik CI w PR. Po integracji w
Gas Station Legacy 1/1 Commander sprawdzić pierwszy wybrany
ruch z Caution oraz aoe_alt_state/stage/score. Nie zmieniano
markera v58 i nie pakowano wersji.


## Ponowny przegląd LEAD — utracona alternatywa przy DeferredBudgetPrefix

Nowa baza `9d88460b93365f6a42bbc5f9e600bf524993fbde` zawiera scalone
#171 i #172. Wspólne pliki tego PR nie były modyfikowane przez te zmiany;
scalono aktualne main w gałąź HELPER, bez nadpisywania ich zawartości.

LEAD odtworzył na produkcyjnych fragmentach ChooseMove przypadek
prefiksu długości 12 kroków, lokalnej trasy 6 kroków, budżetu
64/128/512, local_gain=5 oraz cohesion_gain=8. Prefiks ma Unknown
detector_pair_budget i ocenę 25; lokalna trasa uzyskuje Clear i też 25.
Dotychczasowe porównanie wymaga ścisłej przewagi i zachowuje prefiks.
Przed poprawką ślad pozostawał rangą 2.

W istniejącym odrzuceniu DeferredBudgetPrefix rejestrujemy rangę 3,
deferred_prefix_outscored, identyfikator wykonawcy i zwykłą ocenę,
tylko jeśli bSingleBlue, bInspectContact, ContactStatus==0,
bTempoCurrentPathSafe, CoverRisk<=0, brak bStealthRisk, odrębny koniec
oraz CandidateScore>BestScore. Ostatni warunek izoluje rzeczywistą
przyczynę odrzucenia przez zachowany prefiks, zamiast przypisywać mu
odmowę już przegraną z lokalnym zwycięzcą. Bramka taktyczna i jej
short-circuit pozostają dokładnie takie same. Dodatkowe obliczenie
ScoreOrdinaryRouteCandidate jest czystym skalarem raportu, nie nową oceną
natywną ani korektą rankingu.

Regresje: bezpieczny remis, brak kwalifikacji ekspozycji/wybuchów,
ryzyko osłony lub ścieżki; ponadto rzeczywiste wejście first-blue,
konkurencyjne Caution innej jednostki i istniejący rekord chosen.
Porównanie obserwator off/on obejmuje końce, oceny, AP, budżety,
odczyty risk/cover, path cache i CanUseMove oraz liczbę rekordów.
Scenariusz gry i granice dowodu bez zmian; wyniki końcowego CI w PR.


## Ponowny przegląd LEAD — granica klas moda

LEAD zaakceptował przypadek remisu 25:25, ale wskazał naruszenie
AGENTS.md: własna struktura APX_PreContactPoison.PreparationTrace
była używana przez ChooseMove i Controller. Usunięto tę strukturę.
W ChooseMove zamiast jednego parametru strukturalnego są trzy
opcjonalne wyjścia prostych typów: int PreparationRank,
string PreparationStage, float PreparationScore. Lokalny
PreparationUnitID nie opuszcza metody. Kontroler dołącza
UnitState.ObjectID, a własny ślad drużyny przechowuje jako cztery
lokalne skalary. NotePreparationTrace/NotePreparationBudget
przyjmują cztery wyjścia skalarne; DescribePreparationTrace
przyjmuje je jako wartości. Nie dodano żadnego DependsOn ani
innego obcego typu. Wyjścia są zerowane przed pierwszą bramką
ChooseMove, także dla nieudanego wejścia; opcjonalne parametry
pozostają na końcu podpisu dla pozostałych wywołań.

Porównanie świadków, rank, remisy, wartości i format rekordu
pozostają identyczne. Nie zmieniono istniejących bramek
bezpieczeństwa, natywnych zapytań, budżetów ani wyboru drogi.
Testy wykonują rzeczywiste ciała helperów i adaptują wyłącznie
natywne out-parametry do krotek Pythona; opakowanie dla asercji
nie stanowi typu UC. Test granicy sprawdza brak obcej struktury,
brak mod–mod DependsOn, trzy wyjścia, ID z kontrolera oraz
wykonuje rzeczywisty reset na starych wartościach. Test wejścia
przechodzi przez reset; zachowany scenariusz 25:25 z niezależnym
Caution41 i porównaniem obserwator off/on nadal obowiązuje.
Aktualna baza integracji zawiera #173 (main
3ebbf0b5c946fc67561bc9431cc4883353004e5f). Pełny prywatny audyt
i natywny Windows WOTC make/game pozostają NOT RUN przez HELPER.
Końcowe wyniki CI i dokładny HEAD są w PR.
