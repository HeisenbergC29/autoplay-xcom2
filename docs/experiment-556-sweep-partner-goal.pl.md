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
