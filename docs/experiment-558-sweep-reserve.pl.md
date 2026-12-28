# #558 · Czuwanie po odrzuceniu niebezpiecznego dojścia Sweep

## Zatrzymania w v125

W Cemetery S5 D75 (T11 H1309) było pięć propozycji za 2. Q6355 pokazuje pięć rezerw w poprzedniej turze i serię dwóch tur bez reakcji. W Q6357–6359 u trzech osób odrzucono po 16 pól. Nie powstała lokalna ścieżka. Po zatrzymaniu Q6360 opisuje no_plan przy zerowym postępie. Dopiero ręcznie w H1310–1314 uruchomiono cztery Overwatch i LongWatch.

W Trainyard S7 D131 (T15 H1751) tylko 63559 miał 2 AP. Gra oferowała Overwatch 64668 na siebie za 2 (Q11182). Q11192 opisuje dwie nieudane próby dojścia i 48 próbek bez potwierdzonego końca. Po wznowieniu D132 nadal dotyczy H1751. Q11220 poprawnie nie ponawia próby. W H1752 (Q11260) czuwanie włączono ręcznie.

Tester potwierdził, że kody używane podczas ustawiania pozycji były wyłączone w trakcie autoplay. Ręczne rozkazy nie dowodzą bezpieczeństwa wcześniejszej pozycji. Kod sweep_local_no_safe_endpoint w tych nagraniach nie pozwala oddzielić zagrożenia od braku danych lub niewystarczającej korzyści.

## Kontrola na v163

W MapSweepRecoveryTests z tests/test_map_sweep_fallback_v57.py po failed_primary(False) i bind_stop_decision wykonawca 99 ma dwa standardowe AP. Początek w 0, lista lokalna [400], własny legalny Overwatch w slocie 0 za 2, brak wcześniejszego postępu. Po dwóch odmowach gry dla 1100 i 12000 sprawdzono lokalne wyjścia w H1560.

| Warunek | Wynik |
| --- | --- |
| Zagrożenie w 200 | sweep_local_unsafe_step, zatrzymanie mimo dostępnego czuwania |
| Ta sama historia po OFF i ON | zatrzymanie bez dodatkowego szukania |
| Wolne przejście | ruch do 400 za 31 |
| Zagrożenie w 400 i droga partnera 100 do 300 | ruch partnera za 31 |
| Brak wsparcia na 400 | sweep_local_no_safe_endpoint |
| Pusta lista | sweep_local_no_progress |

## WOTC SDK

X2Ability_DefaultAbilitySet.uc, AddOverwatchAbility (854–894) sprawdza amunicję i punkty akcji, a efekt rezerwuje punkty. OverwatchShot ma własny koszt rezerwy (638–640). PistolOverwatch używa osobnego rodzaju punktów dla strzału (732–734, 1031–1064). X2Ability_SharpshooterAbilitySet.uc definiuje osobne LongWatch (89–128) i LongWatchShot (178–198). X2Effect_ReserveOverwatchPoints.uc (14–52) uwzględnia typ punktu broni. W XComGameState_Player.uc PlayerTurnCount (31) odróżnia turę gracza od indeksu historii. Przyjęcie czuwania samo w sobie nie jest strzałem.

## v164 · jedna tura osłony

`APX_MissionPlanner.HasUnsafeSweep` sprawdza wyniki jednej osoby po wyczerpaniu dostępnych alternatyw. Co najmniej jedno pole lub ścieżka musi być niebezpieczna. Wszystkie dodatnio ocenione trasy tej osoby, w tym odłożone krótkie podejścia, muszą mieć potwierdzone zagrożenie. Liczą się przeszkadzające efekty pola, wybuch, potwierdzona ekspozycja na efekt opóźniony lub przekroczony próg ekspozycji. Nieznane pole, niepewny koszt, brak pokrycia opóźnionego zagrożenia albo pominięta budowa drogi blokują wyjątek. Brak wsparcia lub zbyt mały zysk same nie wystarczą. Pozostaje wspólny limit 48 próbek i sześciu budów. Dotyczy to badanej próbki, nie wszystkich możliwych dróg na mapie.

`APX_Controller` zachowuje wyłącznie już wybraną propozycję za 2. Najpierw porównuje ruchy całej grupy. Osobno sprawdza zagrożenia w miejscu, aktualne sterowanie, jedyny cel Sweep, termin, ratunek, ewakuację, kontakt, bezpieczeństwo sojuszników i przygotowanie zasadzki. Sprawdza własny cel, broń i jej rezerwę, bieżącą ofertę gry oraz koszt reakcji. W SDK `X2AbilityTemplate.CanAfford` (346–360) stosuje koszty zdolności. `X2AbilityCost_Ammo.CanAfford` (od 27) obsługuje również nieskończoną amunicję pistoletu. Przy pierwszym odmiennym odczycie rozkaz odpada. Nie przewidujemy, że reakcja zajdzie.

`APX_SweepReserve` przechowuje identyfikatory prób bieżącego gracza do końca misji lub potwierdzonego postępu. W chwili wysłania zużywa próbę także w razie odmowy. Kolejna osoba wymaga nowej decyzji w późniejszym stanie tej samej tury. Nowa seria jest możliwa w późniejszej turze po zaakceptowanym ruchu o ocenie powyżej 2, gdy w następnym odczycie historii kontrolowana jednostka rzeczywiście stoi na wybranym polu. Ruch przerwany przed celem ani sam ręczny rozkaz nie odnawiają limitu. Cofnięcie historii nie zwraca prób. Zmiana gracza nie przenosi uprawnień. Stan jest lokalny dla kontrolera misji i nie trafia do zapisu gry. OFF i ON nie kasują go. Czuwanie nie zwiększa licznika postępu i nie wywołuje końca tury.

### Raport i próby kontrolne

- Opcjonalny `sweep_reserve` podaje gracza, turę, historię, żołnierza, zdolność i powód. `unsafe_route` to propozycja. `unproven_route`, `changed`, `priority`, `limit`, `unsafe_origin` i `unfunded` opisują odmowę wyjątku. Odpowiedź gry bierze się z osobnego `chosen` tej decyzji, a ewentualny strzał z dalszej historii. Brak odpowiedzi pozostaje brakiem danych. Rejestrator może pominąć znacznik po wyczerpaniu limitu.
- W kontrolowanej próbie z przeszkodą w 200 pozostało jedno uruchomienie czuwania, ocena 2, licznik postępu 0. Po usunięciu zagrożenia wygrywa 400 za 31, a przy blokadzie 400 i dostępnej drodze partnera wygrywa 300 za 31. Przy dwóch zagrożonych drogach sprawdzono oddzielne decyzje dla Overwatch i LongWatch oraz zatrzymanie w następnej turze.
- Testy w `tests/test_sweep_reserve.py` i `tests/test_map_sweep_fallback_v57.py` wykonują fragmenty UnrealScript przez adaptery Pythona ze sterowanymi odczytami gry. Obejmują m.in. wybór, odczyt oferty przed wysłaniem, odmowę, zmianę właściciela, cofnięcie historii, wyłączony rejestrator oraz odczyt dziennika. Nie uruchamiają silnika.

### Windows WOTC i gra · NOT RUN

[Próba zbiorcza po wszystkich zadaniach](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Na końcowej wersji z poprawką #558 odtworzyć pozycję w Cemetery lub Trainyard z samym Sweep, dwoma AP, legalnym czuwaniem na siebie i bez kontaktu. Zapisać wersję, SHA, historię i rzeczywisty stan zagrożeń. Bez kodów podczas autoplay.

1. Porównać sytuacje z bezpieczną drogą wykonawcy, drogą partnera i z zagrożeniem na obu. W dwóch pierwszych oczekiwany ruch. W trzeciej sprawdzić, czy każda próba czuwania ma własny dowód odrzucenia i własną nową decyzję. Oddzielić przyjęcie, odmowę i późniejszą reakcję.
2. Przy niebezpiecznym miejscu startowym, terminie, ratunku, braku amunicji lub niepełnej próbie sprawdzić brak wyjątku. Sprawdzić również zmianę oferty przed wysłaniem i OFF z ponownym ON w tej samej historii.
3. Bez postępu w nowej turze oczekiwane zatrzymanie. Po potwierdzonym ruchu sprawdzić odnowienie najwcześniej w kolejnej turze. Powtórzyć bez rejestracji i z wyłączonym automatycznym końcem tury. Nie może pojawić się dodatkowy rozkaz końca tury ani rozkaz dla przeciwnika.
