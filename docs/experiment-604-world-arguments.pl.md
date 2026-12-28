# #604 · Zgodność argumentów wyjściowych przed budowaniem v182

## Obserwacja

W przekazanym dzienniku kompilacji v141 cztery błędy dotyczyły elementów dynamicznej tablicy przekazywanych do parametrów wyjściowych. Te miejsca poprawiono wcześniej. Podczas kontroli źródeł po #603 odtworzyłem również połączenia przez obiekt i pola struktur, których dotychczasowe sprawdzanie lokalnych tablic nie obejmowało.

W `APX_ConeRetreat.ReadShot` wywołanie `Shots.PriceStandard` przekazuje w pozycji 4 element `Action.AvailableTargets`. W `APX_NativeSkill.BestSlot` i `RefreshOrder` analogiczny argument trafia do `SafeTarget`, `ScoreChain` i `ScoreDemolition` w pięciu miejscach. Wszystkie cztery deklaracje mają w pozycji 4 `const out AvailableTarget`. W SDK WOTC `X2GameRuleset.uc` w strukturze `AvailableAction` deklaruje `array<AvailableTarget> AvailableTargets`.

Pierwsze argumenty funkcji świata w `XComWorldData.uc` mają postać `const out Vector` w `GetTileCoordinatesFromPosition` oraz `const out TTile` w `AreOtherUnitsOnTile` i `IsTileBlockedByUnitFlag`. W nowych ścieżkach ewakuacji i odwrotu przekazano bezpośrednio element parametru tablicowego lub pola. Istnieją podobne zapisy w samym SDK, m.in. w `X2TargetingMethod_EvacZone.uc`. To ryzyko zgodności. Nie ma jeszcze logu kompilacji v182, który potwierdzałby błąd w tych miejscach.

## Zakres

Zastosować lokalne kopie celu, położenia i pola trasy. Zachować kolejność wyboru, weryfikację aktualnego celu, ocenę strzału, warunki wycofania, koszt i legalność akcji. Rozszerzyć kontrolę źródeł o brakujące przypadki i sprawdzić ją na źródłach sprzed poprawki i po niej. Brak zmian formatu raportu oraz zasad sterowania. Jedna próba zbiorcza v182.
