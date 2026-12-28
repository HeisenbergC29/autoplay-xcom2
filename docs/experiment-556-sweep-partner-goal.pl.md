# #556 · Wspólny cel Sweep przy różnej ocenie przeciwników

## Trainyard, S7 w v125

W D118 (T14 H1679) żołnierze 63525 i 63551 mieli po dwa punkty akcji. Gra nie zwróciła ścieżki do (20,18,1) dla żadnego z nich (Q10161 i Q10165). Pierwszy spróbował także (17,17,2). Po drugiej porażce odrzucono jego lokalne dojście z powodu narażenia (Q10169). Dla 63551 zapisano `sweep_local_partner_goal_unconfirmed` przy 20 pozostałych próbkach i pięciu próbach budowy drogi (Q10172).

W Q10175 sterowanie przejął tester. StandardMove grenadiera 63551 w H1680 (Q10210) poprzedza wznowienie autoplay w H1681. Tester potwierdził wyłączenie kodów podczas autoplay. Późniejszy ręczny ruch sam w sobie nie potwierdza dostępności bezpiecznej drogi w H1679. Z nagrania nie wynika, czy 63551 mógł niezależnie potwierdzić drugie pole ani jaki cel wtedy preferował.

## Próba kontrolna v162

W MapSweepRecoveryTests z tests/test_map_sweep_fallback_v57.py skala wynosi 100 jednostek współrzędnej na jedno pole. Właściciel 99 stoi w 0 i ma pustą listę lokalną. Partner 100 startuje w -100, jego lista zawiera 400. Obaj bezskutecznie szukają długiej drogi do 1100. Właściciel uzyskuje również odmowę dla 12000. Drugi cel jest dopuszczalny dla obu jednostek.

| Pozycja trzeciego przeciwnika | Cel preferowany przez partnera po wyłączeniu 1100 | Droga wolna | Zagrożenie w 200 |
| --- | --- | --- | --- |
| -12300 | 12000 | ruch do 400 za 33,75 | odrzucona trasa |
| -12100 | -12100 | pominięty partner | pominięty partner |

W drugim wierszu MatchesSweepRetryGoal wymagał, by drugie pole wygrało ranking partnera. Nie odczytano jego pól i nie zbudowano lokalnej drogi. W obu wierszach wyłączenie i włączenie w tej samej historii zachowało ograniczenie do jednej próby. To kontrolowane odczyty gry, bez rekonstrukcji mapy Trainyard.

## Źródła WOTC SDK

- XComGameState_Unit.uc, IsCivilian (7653) i IsEnemyUnit (9605). Wrogość zależy od jednostki, która ocenia przeciwnika.
- X2ReachableTilesCache.uc, GetCacheOriginAndMaxCost (68), BuildPathToTile (75), GetAllPathableTiles (94). Pozycja celu nie zastępuje odczytu dostępnych pól i sprawdzenia ścieżki u wybranego wykonawcy.
- XComGameStateHistory.uc, GetCurrentHistoryIndex (258) i GetGameStateFromHistory (322). Próba należy do konkretnej historii i stanu pod danym indeksem.
- XComGameState_Unit.uc, NumActionPointsForMoving (6490) zlicza typy punktów obsługiwane przez ruch. NumActionPoints (6503) i InternalNumActionPoints (6518) zliczają wskazany typ. Zachowujemy wymóg dwóch punktów standardowych i dwóch dostępnych do ruchu.
- X2TacticalGameRuleset.uc, GetLocalClientPlayerObjectID (112) i GetCachedUnitActionPlayerRef (5462). Przy wysyłaniu polecenia wymagamy zgodności gracza lokalnego z aktualnie działającym.

## Zmiana v163

SelectMapSweepFallbackGoal podczas jednego przejścia przez tę samą listę do 64 przeciwników ustala pierwsze miejsce w rankingu i opcjonalnie sprawdza obecność wymaganego pola. Do potwierdzenia potrzeba zgodności X, Y i Z po wszystkich zwykłych filtrach. Dotyczy to też wrogości, możliwości odzyskania kontrolowanego sojusznika i trybu wiedzy. Przy wyłączonym pełnym rozpoznaniu pole musi być widoczne zgodnie z regułami APX_FullIntel. Zmiana preferencji nie usuwa żadnego zagrożenia z oceny trasy.

SweepPartnerRank porównuje wynik rankingu ze wspólnym polem po potwierdzeniu go w danych tego żołnierza. Pierwszy wykonawca nadal musi uzyskać dwa rzeczywiste niepowodzenia dla różnych celów. Partner musi mieć własną porażkę dla pierwszego pola. Do obliczania postępu wykorzystuje tę samą parę co właściciel. Korzysta z własnej listy osiągalnych pól, pozycji, kosztów i pamięci trasy.

Wspólne ograniczenia nadal wynoszą do sześciu żołnierzy, jedno dodatkowe długie zapytanie, 48 próbek i sześć lokalnych budów w obu przebiegach łącznie. Pierwsza zaakceptowana droga kończy poszukiwanie. Dopiero po bezskutecznym sprawdzeniu zwykłych tras można wykorzystać pozostałe próby na odłożone, krótsze podejścia. Zmiana dopuszcza do tego samego budżetu kolejnych uprawnionych partnerów. Może to zmniejszyć liczbę prób dostępną dla następnego żołnierza. Wyczerpanie limitu nie dowodzi braku drogi.

HasSweepMovePoints sprawdza punkty przed planowaniem, po sprawdzeniu trasy i przed wysłaniem ruchu. MakeDecision kieruje także zwycięski ruch Sweep przed zatrzymaniem do bieżącej kontroli CurrentFireDecision i APX_ContactApproach.Ready. Obowiązują zgodność stanu, gracza, żołnierza, właściciela StandardMove, ścieżki i dostępnej oferty gry. Przeciwnicy pozostają pod kontrolą AI. Dalsza decyzja wymaga odczytu po odpowiedzi gry.

## Interpretacja raportu

Każdy uczestnik zachowuje jeden odroczony wpis sweep_stop_alternative. W próbie z co najmniej dwoma wykonawcami po dwóch nieudanych zapytaniach właściciela raporty tekstowe i JSON dla v163 wiążą odczyty z jedną decyzją i historią. Wartości sweep_query mają następujące znaczenie.

| Wartość | Dowód |
| --- | --- |
| failed | Właściciel nie uzyskał drugiej ścieżki. |
| shared_goal | Partner potwierdził wspólne pole i wybrał je jako najlepszą alternatywę. |
| shared_other | Partner potwierdził wspólne pole i preferował inne. Nadal mierzy postęp względem wspólnej pary. |
| not_checked | Powód pominięcia określa outcome. Brak potwierdzenia wspólnego pola ma osobny kod sweep_local_partner_goal_unconfirmed. |

Warianty shared nie oznaczają dodatkowego zapytania A*. Pole sweep_end to koniec lokalnej ścieżki zaakceptowanej przez planistę. Zewnętrzny wynik outcome może nadal oznaczać odmowę kontrolera. Raport porównuje propozycję dopuszczoną przez kontroler z niezależnym wpisem chosen dla ruchu misji tego samego żołnierza do tego samego pola. Brak odpowiedzi pozostawia matches_order nieustalone. Zgodność z rozkazem, odpowiedź gry i późniejszy efekt są osobnymi obserwacjami. W razie sprzecznych danych porównanie jest pomijane. Starsze sesje nie otrzymują nowych wniosków.

## Weryfikacja

- Testy w test_map_sweep_fallback_v57, test_sweep_endpoints_v126 i test_sweep_progress_v127 wykonują fragmenty metod planisty, MakeDecision, ostatniej kontroli rozkazu, rejestratora i analizy raportu. Odczyty silnika i wykonanie ruchu są symulowane.
- W obu wierszach tabeli partner wybiera drogę [-100, 0, 100, 200, 300, 400] za 33,75 przy pamięci celu -1400. Zagrożenie w 200 blokuje ruch. Partner odczytuje listę raz i buduje jedną drogę. W obu wariantach zapytania długie dotyczą kolejno -1200, 1100, 1100 i 12000. Niepotwierdzone pole nie uruchamia lokalnych prób. Sprawdzono też odrzuconą ofertę, utratę AP przed drugim przebiegiem i przed wysłaniem, brak nagrywania, zmienioną historię, pauzę oraz OFF.
- W próbie z sześcioma osobami wszyscy partnerzy preferowali inny cel. Oddział wykorzystał razem 48 próbek i sześć lokalnych ścieżek. Wznowienie w tej samej historii nie odnowiło limitów. Kontrola szerokości z zawyżonymi licznikami dała 1018 bajtów przy odmowie i 991 bajtów przy propozycji odrzuconej następnie przez kontroler.
- LEAD porównał 3000 układów przestrzennych w każdym z dwóch trybów wiedzy z niezależną oceną odległości i dopuszczalności. Zgodność 6000/6000. Wyniki raportów tekstowych i JSON dla 676 decyzji w dziewięciu starszych sesjach są identyczne z v162.

## Test zbiorczy Windows WOTC i gry · NOT RUN

Po [wykonaniu wszystkich zadań](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794) użyć wskazanego przez LEAD końcowego SHA, oficjalnych DLC i samego moda. Sprawdzić kompilację i rewizję nagrania. W Trainyard bez kodów wczytać stan sprzed zatrzymania typu D118. Porównać cele Sweep dwóch żołnierzy, którym gra nie wyznaczyła drogi do tego samego pierwszego pola. Przy różnej preferencji drugiego celu sprawdzić jego obecność w danych partnera, ocenę całej drogi, AP, pamięć celu, współrzędne w chosen i odpowiedź gry. Przy braku potwierdzenia albo niebezpieczeństwie na trasie oczekiwana jest odmowa tej drogi. Sprawdzić OFF i wznowienie w tej samej historii, pauzę, próbę bez rejestracji, brak zleconej z góry drugiej akcji i zwykłe AI wroga. Warianty, które nie wystąpią, pozostają niezweryfikowane.
