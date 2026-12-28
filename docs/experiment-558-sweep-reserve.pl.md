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
