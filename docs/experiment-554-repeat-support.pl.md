# #554 · Krótkie dojście zamiast kolejnego czuwania

## Gas Station, S9 w v141

W D31–32, D34–35, D37–38 i D40 po czuwaniu nie nastąpił strzał. Po D41 grenadier zareagował. Brak strzału sam w sobie nie przesądza o jakości decyzji. Grenadier 63486 przesunął się w D33 i D36, specjalista 63468 w D39.

| Specjalista, 2 AP | Ryzyko początku głównej trasy | Osobne porównanie krótkiego dojścia z czuwaniem za 2 |
| --- | --- | --- |
| D31, H1005 | Q2897, 1,8717 → 19,6233 | brak rozstrzygających danych |
| D34, H1067 | Q3104, 2,2366 → 58,6975 | Q3102, postęp 1,6973, odrzucono z powodu narażenia |
| D37, H1129 | Q3313, 5,1477 → 67,1592 | Q3311, postęp 1,8079, odrzucono z powodu narażenia |

W Q3102 i Q3311 odczyty obu linii wynosiły zero. Wartości ryzyka w drugiej kolumnie dotyczą innej próby. Starszy raport nie pozwala ustalić, czy istniało bezpieczne obejście. Zatrzymania Sweep w S5 i S7 pozostają osobnym tematem.

## Kontrola na v161

W tests/test_overwatch_progress.py w konfiguracji RepeatProgress użyto wzoru APX_MissionPlanner.TileDistance z połową różnicy wysokości. Start (1,2), cel (6,3), wszystkie pola na poziomie 0. Koszt ruchu 4, minimum 4, czuwanie 2, pamięć 0, ryzyko w punkcie wyjścia i na pośrednich polach 1. Linie ognia zasłonięte.

| Koniec | Pośrednie pola | Ryzyko końca | Ocena ustawienia |
| --- | --- | --- | --- |
| (4,1) | (2,2), (3,2) | 8 | 0 |
| (4,2) | (2,2), (3,2) | 8 | 0 |
| (4,3) | (2,2), (3,2) | 8 | 0 |
| (4,4) | (2,2), (3,3) | 8 | 0 |
| (4,5) | (2,3), (3,4) | 1 | 2 |

Końce (4,1) i (4,5) skracają odległość o tyle samo, √26 − √8 ≈ 2,270592. Przy limicie czterech tras w 60 ze 120 kolejności wygrywał ruch do (4,5) za 7,811777, w pozostałych 60 czuwanie. Każda próba budowała cztery trasy. To kontrolowane dane wejściowe.

## WOTC SDK

X2ReachableTilesCache.uc udostępnia GetCacheOriginAndMaxCost (68), BuildPathToTile (75), GetPathCostToTile (78) i GetAllPathableTiles (94). Odczyt listy nie potwierdza bezpieczeństwa ścieżki. XComGameState_Player.uc przechowuje PlayerTurnCount (31). Indeks historii decyzji nie zastępuje numeru tury gracza.
