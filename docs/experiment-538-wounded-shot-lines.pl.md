# Ranny żołnierz i możliwość strzału po ruchu (#538)

## D42 w Gas Station

W S9 przed ruchem grenadiera 63486 zwykły strzał 64144 z broni 63488 miał dwa cele w Q3725. Przy H1274 strzał do Vipera otrzymał 61,82 w Q3749. Ruch na (25,21,1) uzyskał 62. W Q3753 ruch oceniano na podstawie innych miar. Bieżący strzał miał wartość 49,66, zachowany według kosztu AP 45,82, a możliwość strzału z nowego pola pozostała nieustalona. Q3756–3757 dotyczą widoczności w kierunku od przeciwników. Dopiero w H1284 gra zwróciła AA_NoTargets dla tego samego strzału przy 1 AP i dwóch nabojach (Q3762–3765).

## Co można ustalić przed rozkazem

W SDK WOTC X2GameRulesetVisibilityManager.GetVisibilityInfoFromRemoteLocation zwraca informację o istnieniu relacji widoczności. Gdy nie uzyskano relacji, nie można zaufać domyślnej wartości bClearLOS. UITacticalHUD_EnemyPreview sprawdza następnie bClearLOS, EvaluateConditions z LivingHostileGameplayVisibleFilter oraz X2AbilityTarget_Single.ValidatePrimaryTargetOptionFromRemoteLocation. Źródłem jest strzelec na proponowanym polu. Zmiana kierunku sprawdzenia opisuje inne zagrożenie.

[Dotychczasowa ocena](experiment-323-wounded-move-shot.pl.md) oraz [ekspozycja](experiment-334-wounded-exposure.pl.md) zachowują pierwszeństwo uzasadnionego odwrotu. Dla D42 redukcja ryzyka wynosiła 110,7254 i waga zagrożenia ze stanowisk wynosiła 0. Zwrócenie 62 nastąpiło przed naliczeniem kosztu utraty strzału. Dla kontrolnej wagi 0,5 te same wartości dają 34,123 przy braku danych, 4,34 przy utracie wszystkich analizowanych strzałów i 50,16 przy prognozie za 45,82.

## Zasada v154

Zmiana dotyczy zwykłego ruchu bojowego przy zdrowiu poniżej połowy i dodatniej ocenie bieżącego ataku. Nie zmienia wyboru celu misji ani reguł ruchu awaryjnego.

GetMoveAttackOptions zapisuje w trakcie istniejącego skanu dodatnio wycenione strzały, na które wystarczają punkty odpowiedniego typu po niebieskim ruchu. APX_WoundedShots przypisuje każdej takiej pozycji instancję zdolności, broń, cel, natywny indeks i wartość z miejsca. GatherForecasts dopasowuje prognozę do tej samej pozycji. W szczególności gdy znika najlepszy cel i pozostaje drugi, zasięg, szansa i punktacja dotyczą ocalałej pary. Nie dodajemy kolejnego odczytu pamięci akcji, poszukiwania trasy ani wyceny na potrzeby raportu.

| Wynik porównania | Co ustalił planista | Wartość po ruchu przy naliczaniu kosztu |
| --- | --- | --- |
| `no_current_shot_retained_by_ap` | Żaden aktualnie wyceniony strzał nie mieści się w pozostałych AP. | 0 |
| `excluded` | Każdy zachowany strzał wykluczyła potwierdzona przeszkoda, filtr widoczności albo warunek celu. | 0 |
| `unknown` | Brak wystarczających danych do potwierdzenia strzału lub wykluczenia wszystkich par. | Dotychczasowe 65% oszacowania na podstawie AP |
| `nominal_geometry` | Przynajmniej jedna oceniona para przeszła sprawdzenia. | Najlepsza uzyskana prognoza, z własnymi warunkami celu |

Duża redukcja ryzyka (co najmniej 8) przy zerowej wadze zagrożenia ze stanowisk pozwala zachować ocenę odwrotu bez naliczania kosztu utraty strzału. Prognoza dotyczy rozpatrywanych obecnie strzałów. Po ruchu mogą pojawić się nowe cele albo zniknąć wcześniejsze. Wyłącznie aktualna oferta gry może posłużyć do wydania następnego rozkazu.

## Odczyt i ograniczenia

Istniejący wpis `wounded_move_comparison` zawiera identyfikator jednostki, numer historii, pole końcowe, liczbę par i wyniki sprawdzeń. Osobno pokazuje blokadę linii, odrzucenie przez filtr i przez reguły celu. `shot_after_ap` to najwyższa ocena według kosztu AP. `paired_ap` dotyczy konkretnej pary wybranej w prognozie. `shot_after_geometry=-1` oznacza niepewność, a `shot_credit=-1` pominięcie kary. W JSON nieznana geometria i pominięta wartość mają postać null. Widać je w `decision_evidence.decisions[].wounded_shots`. Pole `matches_choice` wiąże propozycję z rodzajem ruchu, wykonawcą oraz współrzędnymi. Odpowiedź gry i faktyczne wykonanie pozostają odrębnymi dowodami.

Niepełny odczyt, brak obsługi typu ataku i limity skanu (64 akcje, 8 celów na ofertę, 16 par) nie upoważniają do wykluczenia wszystkich strzałów. Informacja o znalezionej dodatniej prognozie może pozostać dostępna przy częściowym odczycie. Zmiana historii, przebudowa mapy lub zmiana gracza unieważnia porównanie. Raport nie odtwarza brakujących pomiarów wstecz z późniejszego stanu gry.

## Zbiorczy test Windows WOTC i gry

Po wszystkich zadaniach zbudować wyznaczoną wersję i w ramach jednej serii rozgrywek znaleźć sytuację podobną do D42. Ranny żołnierz ma dwa cele i może odejść za osłonę. Porównać jego własną widoczność z nowego pola z kierunkiem ataku przeciwników. Sprawdzić decyzję z utratą obu linii oraz wariant, w którym pozostaje drugi cel. Zestawić koszt AP i prognozę sprzed ruchu z nagranym wynikiem ruchu oraz nową ofertą tego samego strzelca i broni. Odnotować ewentualną zmianę otoczenia. Porównać również uzasadniony odwrót bez kary i decyzję wygraną przez inną akcję. Przy tym samym stanie wyłączenie rejestracji nie powinno zmieniać rozkazu. Wrogami kieruje gra, a Autoplay może używać wyłącznie legalnych akcji jednostek gracza.
