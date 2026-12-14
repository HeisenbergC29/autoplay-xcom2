# Kto powinien podejść po utracie kontaktu · #404

## Dwa miejsca, w których ginęła różnica

W próbie v98 w turach 4–5 działało poszukiwanie ostatnio widzianego przeciwnika. W turze 6 zapis wskazuje już zwykły ruch lokalny. W pierwszej decyzji obie propozycje miały po 80 punktów. Wybrana droga Centrala nie wykazała kontaktu w bieżącej próbce. W następnej decyzji zaakceptowana droga rannego grenadiera wykazała geometrię kontaktu. Central miał już tylko jeden standardowy AP. Nie ma dowodu, że mógł wtedy wykonać analogiczny ruch z zachowaniem odpowiedzi. Samo pojawienie się przeciwników nie potwierdza jednoczesnej aktywacji dwóch grup. Ryzyko otoczenia w podglądzie nie dowodzi wybuchu.

* Podczas poszukiwania `BuildContactSearchPath` odrzucał brak punktów po krótkim ruchu. Dodatnia liczba punktów nie wystarcza do opłacenia konkretnej akcji. `CanEndSearchPrefix` sprawdzał dystans formacji, który uwzględnia też sojusznika po zużyciu AP. `SearchOrderValue` porównywał koszt ekspozycji, stan ciężko rannego i zapas amunicji bez informacji o możliwej odpowiedzi i wsparciu.
* Po wygaśnięciu pamięci `ScoreOrdinaryRouteCandidate` ogranicza zysk pozycji do 60, więc po dodaniu 20 różne propozycje mogą dać 80. Przy równych ocenach kontroler zachowuje wcześniejszy wybór. Nie można odzyskać wszystkich różnic w pierwotnych ocenach na podstawie tych dwóch liczb.

## Zmiana w v110

W teście przed poprawką obaj wykonawcy mieli po dwa standardowe AP, taką samą ekspozycję i dodatkową grupę już na pierwszym kroku. Żołnierz z 2/5 HP i trzema nabojami wygrywał ze zdrowym z ostatnim nabojem w obu kolejnościach. Zależnie od zmiany jednej obserwacji w v110 wynik jest następujący.

| Założenie próby | Wybór w obu kolejnościach |
|---|---|
| Obie drogi otwierają kontakt, brak potwierdzonego wsparcia | Zdrowszy wykonawca |
| Zdrowszy może z miejsca odpowiedzieć na zagrożenie ze strony tej samej jednostki | Ranny zachowuje przewagę amunicji |
| Osłaniający musi opuścić zagrożone pole | Zdrowszy wykonawca |
| Tylko droga rannego omija nową grupę | Ranny wykonawca |
| Zwykła droga bez kontaktu i druga otwierająca kontakt, po 80 punktów przed porównaniem | Żołnierz idący drogą bez wykrytego kontaktu |

`ReviewContactMover` porównuje dostępność pojedynczej odpowiedzi z broni głównej i wsparcie wobec tej samej jednostki. Dla poszukiwania wybiera wykrytego przeciwnika wyłącznie wtedy, gdy wybrany odcinek dosięga pierwszej dodatniej próbki kolejnej grupy. W przeciwnym razie sprawdza żywy kontakt powiązany z zapamiętanym polem. Dla zwykłej trasy wykorzystuje potwierdzony numer w aktualnej liście wykrywania. Odczyty poza widocznością wymagają pełnego rozpoznania. Nie przyznają celów ataku. Przyjęty limit wynosi do 12 wspólnych odczytów widoczności na porównanie, do 96 przeglądanych jednostek i do 6 sprawdzanych partnerów. Liczy się odległość od końca drogi do sojusznika, domyślnie do 8 pól, oraz jego możliwość działania z własnego, niezagrożonego miejsca.

Brak potwierdzonej odpowiedzi kosztuje 1,5 punktu. Przy prognozie otwarcia bez wsparcia dochodzi 1 plus 4 razy brakująca część HP. To wagi planisty. Pod presją podczas poszukiwań koszty maleją o połowę. W zwykłym ruchu porównanie następuje po ograniczeniu zysku pozycji, przed wyborem wykonawcy. Obejmuje zwykłe podejście ujawnionego żołnierza przy braku pilniejszych potrzeb. Nie dodaje ponownie wyceny terenu, grupy ani ekspozycji. Pozostaje ochrona jedynej legalnej drogi i natywne sprawdzenie rozkazu. Wysoka wartość opuszczenia niebezpiecznego miejsca wciąż może uzasadnić ruch rannego.

W poszukiwaniu `ChooseRoutePrefix` sprawdza zagrożenia aktywne na wszystkich krokach. W obrębie zapowiedzianego wybuchu obiektu można przejść, lecz nie wolno wybrać tam postoju. Osobno dla potencjalnego wybuchu używamy jednej czwartej największej oceny na wybranym odcinku, także przy powtarzaniu obiektu na kolejnych polach. Odczyt ograniczony lub pułap 42 przy pełnym rozpoznaniu uruchamia ostrożną wycenę dla tej drogi. Oddzielny `ScoreDetonationMove` nadal obsługuje opóźnione efekty zdolności. Obserwacja szkody wymaga zdarzenia w grze.

## SDK i zakres sprawdzenia

- `XComGameState_Unit.GetCurrentStat` i `GetMaxStat` dostarczają bieżące i maksymalne HP. `X2AbilityCost_ActionPoints.GetPointCost`, `CanAfford` i `ApplyCost` uzasadniają rozróżnienie kosztu, typu punktów i zużycia po ruchu. Projekcja `ActionPointsAfterBlueMove` pracuje na kopii. Sojusznik stojący w miejscu wykorzystuje swój bieżący zestaw AP bez potrącania kosztu ruchu.
- `X2TacticalGameRuleset.GetGameRulesCache_Unit` zwraca właściciela i indeks historii. `ReadPreparationWeaponOptions` sprawdza bieżący stan, powiązanie wyposażenia, obsługiwane akcje i koszt. `AA_NoTargets` pozwala co najwyżej ocenić prognozę. `XComWorldData.CanSeeTileToTile` oraz `X2AbilityTarget_Single.GetHitRange` dostarczają danych geometrycznych. Obsługiwane są rozpoznane strzały pojedyncze i powiązane reakcje. Pistolet, przedmiot lub nietypowa umiejętność mogą dać inne możliwości.
- `test_contact_choice_v110` wykonuje tłumaczone metody, fragment wyboru kontrolera i osobną próbę odczytu dostępnych akcji. Mapa, lista akcji i stan silnika pochodzą z kontrolowanych danych. Testy obejmują zmianę stanu, niepełny odczyt, obie kolejności, ograniczenia i pilne priorytety. Nie odtwarzają symulacji całej misji.

## Wspólna próba Windows WOTC

Legacy Operations, Blast from the Past, Gas Station, Dowódca. Po utracie widoczności porównaj dwa podejścia z zapasem AP, najpierw w czasie obowiązywania pamięci, następnie po jej wygaśnięciu. Powtórz z możliwością osłony z miejsca, po zużyciu AP partnera i z inną geometrią. Gdy pojawi się zagrożenie otoczeniem, sprawdź osobno pole przejściowe i końcowe.

W `contact_search_candidate` odczytaj `hp`, `max_hp`, `after_move_ap`, `risk_peak`, `risk_end`, `other_group_step` (−1 brak pełnej oceny, 0 brak dodatniej próbki, wartość dodatnia wskazuje krok), `ready_stops_skipped`, `scenery_peak`, `scenery_limited` i `search_score`. W obu trybach, także w `routine_contact_candidate`, porównaj `contact_id`, `opening_forecast`, `response_lane` (1 przewidywana, 0 niepotwierdzona, −1 nieustalona), `support_id` (dodatni identyfikator, 0 brak potwierdzenia, −1 niepełne dane) i `readiness_cost`. Po zwykłym podejściu sprawdź `base_score` i `contact_score`. Oddziel wpisy kandydatów od wysłanego rozkazu, jego wyniku i ponownej oceny. Na decyzję przypada najwyżej jeden rozkaz. Kompilacja WOTC i próba w grze oczekują na wspólną paczkę.
