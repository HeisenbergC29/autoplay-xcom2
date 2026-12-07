# Podgląd pola drugiej fazy bomby psionicznej

W Trainyard v66 obserwacje D51 i D53 potwierdziły aktywne pole o środku `(13,52,1)` i nominalnym promieniu 6 m. Druga faza zadała po 5 HP dwóm jednostkom. Zapis v66 zawiera środek i wynik, więc nie pozwala ustalić granicy pola. [Raport](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7484984552)

## Granica dowodu SDK

`XComGameState_Ability.AbilityTriggerEventListener_ValidAbilityLocation` bierze `ValidActivationTiles[0]` i konwertuje go przez `XComWorldData.GetPositionFromTileCoordinates`. Potem `GatherAdditionalAbilityTargetsForLocation` buduje listę przez natywne `GetMultiTargetsForLocation` i stosuje warunki celów. `X2AbilityMultiTarget_Radius.GetValidTilesForLocation` to osobna natywna funkcja obrysu, używana między innymi w `X2TargetingMethod_TopDown` do zaznaczania pól. SDK zawiera deklaracje obu metod, bez ich implementacji C++. Zgodność listy pól z listą jednostek objętych obrażeniami na krawędzi, różnych wysokościach oraz przy jednostkach zajmujących kilka pól pozostaje niepotwierdzona. [Kontrakt bazowy #171](experiment-171-pending-detonation-reader.pl.md)

## Dane dostępne w planerze i raporcie

- `ReadPendingDetonation` potwierdza aktywny, obserwowany środek i przy dodatnim budżecie prosi etap 2 o podgląd w tej samej pozycji co listener. Jeden odczyt wykonuje najwyżej jedno zapytanie. Obsługuje nominalny promień do 12 m i przyjmuje najwyżej 2048 pól z poprawnymi współrzędnymi i obecnym środkiem. Wynik może zawierać tylko potwierdzony środek. `GeometryStatus` pozostaje `-1`.
- `ClassifyDetonationPreviewTile` używa pełnego XYZ podglądu. Dla najwyżej czterech pól detonacji zwraca `1` wewnątrz któregokolwiek podglądu, `0` poza wszystkimi, jeśli komplet dostarczonych pól ma aktualny podgląd, lub `-1`, gdy informacji brakuje. Łączenie kilku stref zalicza potwierdzone członkostwo w podglądzie także przy niekompletnym zestawie. Ważność wymaga tej samej klatki zatwierdzonej historii i tego samego świata. Po zmianie obserwacji odczytaj aktywny efekt i nowy obrys od początku.
- Rejestrator przeznacza najwyżej dwa zapytania na obserwację. Dopisuje do istniejącej migawki `detonation_preview=native_tiles_estimate`, liczebność, zakres Z oraz do ośmiu wpisów własnych jednostek `ID:X:Y:Z:status` w `detonation_preview_own`. `detonation_preview=unknown` oznacza brak poprawnego podglądu przy aktywnym środku. Wnioski o opuszczeniu obszaru obrażeń wymagają dodatkowego dowodu z gry. [#259](https://github.com/HeisenbergC29/autoplay-xcom2/issues/259)

## Próba Windows WOTC

W Trainyard na Dowódcy poczekaj na etap 1. Zapisz obserwację na początku własnej tury. Porównaj `detonation_preview_own` z zaznaczeniem w grze dla żołnierza blisko środka i na brzegu, a w miarę możliwości dla tych samych XY na dwóch wysokościach. Zbierz osobno migawkę po ruchu oraz natywny wynik etapu 2, porównując ID, pozycję i historię bezpośrednio przed detonacją. Po wygaśnięciu sprawdź, czy kolejny odczyt traci podgląd mimo pozostającego znacznika. Gdy strefy się nakładają, porównaj ich zapisy osobno i użyj sumy stref do oznaczenia potencjalnego zagrożenia. Sprawdzenie automatyczne obejmuje kontrakt i klasyfikację na zadanych listach pola. Kompilację i próbę gry odnotujemy po wykonaniu. [Plan prób](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4)
