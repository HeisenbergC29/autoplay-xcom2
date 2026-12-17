# Krótki krok przed powtórzeniem Overwatch (#436)

## Punkt odniesienia

W Trainyard v111 w turach 9–11 oddział wydał 18 rozkazów Overwatch bez późniejszego strzału. W 13 przypadkach żołnierz miał już tylko 1 AP. W D95, D96, D97, D103 i D107 miał 2 AP i poprzednią rezerwę bez reakcji. W tych pięciu decyzjach zwykłe podejście odrzucono, a porównanie pól przed kolejnym Overwatch zakończyło się wynikiem `no_covered_lane`. W turze 10 inni żołnierze wykonali już trzy działania, w turze 11 cztery. Raport nie potwierdza istnienia bezpieczniejszej drogi.

## Wybór w v123

[Kontroler](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_Controller.uc) zachowuje cel podejścia konkretnego żołnierza tylko w bieżącej decyzji. Zwykła próba nie znalazła ruchu, jedynym pozostałym zadaniem było Sweep, a próba dojścia do wybranego wroga zwróciła `sweep_native_path_unavailable`. Odrzucenie istniejącej drogi za niebezpieczeństwo nie wystarcza. Inny wykonawca może mieć inny cel. Przy braku wcześniejszych istotnych działań nadal obowiązuje osobna [kontrola przed zatrzymaniem](experiment-428-short-sweep-approach.pl.md).

[Gdyby wygrał kolejny Overwatch](repeat-overwatch.pl.md) o ocenie do 5, potrzebne jest potwierdzenie niewykorzystanej rezerwy tego żołnierza z poprzedniej tury. Pudło zużywa reakcję. Niepełna historia, samo powtórzenie decyzji ani strzał innego żołnierza nie tworzą takiego dowodu. Priorytet zachowują pilne działania, bezpieczeństwo i przygotowanie zasadzki. [Rozliczenie](overwatch-orders.pl.md) nadal wyłącza najwyżej trzy potwierdzone tury oczekiwania na ten sam patrol dla jego uczestników.

[Planer](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_MissionPlanner.uc) porównuje pozycje w następującej kolejności.

1. Obecny cel lub wiarygodna linia reakcji z miejsca chronią wybrany rozkaz. Nieznana geometria na starcie nie uprawnia do ruchu. Potrzebne są co najmniej dwa zwykłe AP, legalny ruch i możliwość opłacenia tej samej reakcji po niebieskim ruchu.
2. Pierwszeństwo zachowuje dotychczasowe szukanie osłoniętej linii reakcji. Próba otwarcia kontaktu nadal wymaga jednego kroku i sprawdzenia pozostałych grup. Znaleziona linia, której nie udało się potwierdzić jako bezpiecznej, nie otwiera dodatkowej próby.
3. Przy braku takiej linii ujawniony żołnierz bez bieżącego kontaktu może skrócić odległość do swojego celu Sweep o co najmniej jedno pole. Wykorzystujemy tę samą listę do 24 pozycji w zasięgu do 4,5 jednostki kosztu ruchu. Dalsze pozycje sprawdzamy pod kątem widoczności dopiero po ocenie dotychczasowych krótkich otwarć. Do czterech różnych kandydatów wybieramy według postępu. Na całe porównanie przypadają najwyżej cztery próby budowy drogi z pamięci gry. Nie ma ponownego szukania dalekiej trasy.
4. Wymagamy potwierdzonego braku bezpośredniej linii reakcji na nowym polu i sprawdzenia drogi z **wszystkimi** znanymi obserwatorami. Każdy krok trasy o długości do trzech kroków musi przejść kontrole ruchu, wsparcia, wykrycia, zagrożeń, detonacji i wybuchowych obiektów. Niepewność na drodze wyklucza tę propozycję. Powrót na odwiedzone w tej turze pole jest zablokowany.
5. Używamy istniejącego `SweepLocalGain`. Od trzykrotności postępu w polach odejmujemy wzrost ekspozycji między startem a najbardziej narażonym krokiem, ćwierć kosztu drogi i karę za niedawną wizytę. Uwzględniamy zmianę oceny ustawienia względem sojuszników. Zysk musi osiągnąć skonfigurowane minimum (domyślnie 4) i przewyższyć ocenę rozkazu. Remis pozostawia Overwatch. Po przyjętym ruchu zapamiętujemy pozycję względem celu misji bez uprawnienia do automatycznego drugiego ruchu.

## Dowody i ograniczenia

W SDK WOTC `X2Ability_DefaultAbilitySet.SniperRifleOverwatch` wymaga typowego kosztu broni. `X2AbilityCost_ActionPoints.GetPointCost` uwzględnia ten koszt również przy sprawdzeniu dostępności akcji, której punkty rezerwuje później efekt. Planer sprawdza typy pozostałych AP na kopii. Natywne metody `X2ReachableTilesCache.GetAllPathableTiles`, `BuildPathToTile` i `GetPathCostToTile` dostarczają propozycji i kosztów. Po ruchu następuje ponowna ocena aktualnych rozkazów. Ani zachowane AP, ani pole ostrzału nie gwarantują przyszłego strzału.

We wpisie `repeat_overwatch` porównać `arm_score`, `move_preferred`, `reason` oraz `origin_lane` i `new_lane`. Dodatnia wartość linii identyfikuje grupę, 0 oznacza odczyt bez bezpośredniej linii, a −1 brak rozstrzygającego odczytu. Przy ocenie kroku widoczne są, w miarę postępu sprawdzeń, `progress`, `travel_cost`, `origin_risk`, `peak_risk`, `memory_cost` i `step_gain`. Dla wybranego ruchu szukać `repeat_overwatch=sweep_progress` w danych trasy. Wpis porównania może opisywać także odrzuconą propozycję. Wykonanie rozstrzygają `chosen` i `result`, późniejszą reakcję oddzielnie `overwatch_orders`.

[Testy](../tests/test_overwatch_progress.py) wykonują przetłumaczone fragmenty kontrolera, historii, oceny AP, widoczności i drogi z podstawionymi wynikami silnika. W kontrolowanym przykładzie postęp o dwa pola za koszt 4 przy niezmienionym ryzyku i wsparciu daje 5 punktów. Wygrywa z Overwatch za 2, przegrywa przy remisie 5 do 5. Zwiększenie ryzyka na polu pośrednim o 2 obniża wynik do 3, poniżej progu. Są to przykłady działania porównania. Nie rozstrzygają, czy w historycznych pięciu decyzjach istniała lepsza droga.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past na Dowódcy obserwować podejścia w Trainyard. Po niewykorzystanej rezerwie sprawdzić przy 2 AP, czy żołnierz ma linię reakcji z miejsca, może ją uzyskać po krótkim ruchu lub może bezpiecznie skrócić odległość do celu Sweep. Zestawić wpis porównania z faktycznym rozkazem, jego wynikiem i nową oceną po ruchu.

Porównać sytuację z ostatnim AP, wymaganiem pełnych AP na uzbrojenie reakcji, pudłem w poprzedniej turze oraz potwierdzonym oczekiwaniem na patrol. Sprawdzić osobno trzecią i czwartą turę. Brak takiej sytuacji w rozgrywce oznacza brak obserwacji.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
