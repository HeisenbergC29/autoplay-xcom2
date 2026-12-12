# Ocena ryzyka wybuchu przy wyborze pozycji

[Zadanie #366](https://github.com/HeisenbergC29/autoplay-xcom2/issues/366) zmienia prognozę przed akcją od `mission-report-v92`. Odczyt skutków po akcji pozostaje oddzielny w [#364](https://github.com/HeisenbergC29/autoplay-xcom2/issues/364).

## Co pomijało pięć pól

W teście obiekt stoi na (6, 8, 1). Jego zdarzenie obejmuje obszar od (4, 7, 1) do (8, 9, 3). Badane pole (4, 7, 1) leży w narożniku. Przeszukanie tego pola i czterech sąsiadów po osiach omija obiekt zajmujący wyłącznie (6, 8, 1). To kontrprzykład dla sposobu wyszukiwania. Rozmiar konkretnego samochodu na mapie wymaga osobnej obserwacji.

## Dane SDK i granice prognozy

Źródła znajdują się w `XComGame/Classes` SDK WOTC.

- `X2TacticalGameRuleset.uc` inicjuje stany otoczenia. `XComDestructibleActor.GetState` może utworzyć stan, dlatego planista czyta wyłącznie istniejące `XComGameState_Destructible`. `SetInitialState` zapisuje pole obiektu. Wymagana jest widoczność obiektu albo jego pola dla gracza oraz zgodność ID, stanu i wizualizacji. Odczyt pozycji wrogów stosuje `APX_FullIntel.GetKnownEnemies` zgodnie z ustawieniem widoczności. Obiekty bez stanu i niepotwierdzone alternatywne zdarzenia anihilacji pozostają poza prognozą.
- `XComDestructibleActor.GetRadialDamageTiles` przechodzi od minimum do maksimum włącznie po X, Y i Z. Planista używa tych samych `XComDestructibleActor_Action_RadialDamage.GetBlastExtents` bez rozwijania całej objętości. Wymaga włączonego zdarzenia, poprawnych granic i dodatniego `UnitDamage`. Pomija obiekty martwe, zniszczone i w trakcie niszczenia.
- Aktywny efekt `X2Effect_DelayedDestruction` ze zgodnym źródłem i celem albo `IsReadyToExplode()` daje podstawę do odrzucenia końca zwykłego ruchu według [#189](experiment-189-ready-explosion-move.pl.md). Samo przecięcie obszaru nie wyklucza drogi. Pozostanie na takim polu kosztuje 42 punkty oceny, także przy braku wrogów. Wyjątki pilnych tras i wyjścia z trucizny pozostają w planie ruchu.
- Dla pozostałych obiektów `X2Effect_ApplyWeaponDamage.uc` rozdziela `EnvironmentalDamageAmount` i wkład wyposażenia przy uwzględnianiu obrażeń bazowych. `X2Effect_ApplyDirectionalWorldDamage.uc` może zastąpić wartość efektem broni. Prognoza pomija premie amunicji i efekty kierowane we własne pole źródła. `X2Ability_Faceless.CreateScythingClawsAbility` stanowi przykład stożka z kosztem jednego AP, zakończeniem tury i obrażeniami otoczenia. Kod korzysta z danych aktywnej zdolności zainstalowanej u przeciwnika, bez listy nazw.
- Odczyt obejmuje stożek o stałej długości i bezpośrednią akcję pojedynczą. Sprawdza linię do pola obiektu, zasięg i deklarowany koszt ze standardowego budżetu nowej tury. Dla dojścia sprawdza jedną pozycję w zasięgu, zwykłą trasę pieszą na tej samej wysokości w `APX_FlankRoute.Read` oraz koszt ruchu w `APX_FlankForecast.ReadMovementCost`. Musi zostać przynajmniej jeden AP i wystarczająco dużo AP na osobną akcję. Nieznana trasa nie daje dodatniej prognozy. Model może przeoczyć obejście, zmianę poziomu, specjalny ruch lub niestandardowy efekt.
- Linia do pola obiektu i koszt akcji wskazują możliwość uszkodzenia otoczenia. Natywne warunki konkretnego celu, obrót stożka, gotowość, faktyczne uszkodzenie obiektu, wybuch oraz obrażenia jednostek pozostają do potwierdzenia. Planista nie odczytuje bieżących AP, amunicji, odnowienia, zamiaru ani przyszłych losowań przeciwnika.

## Wybór i koszt pracy

Wspólny odczyt na decyzję obejmuje do 256 stanów efektów i 256 stanów obiektów. Zdarzenia gotowe i potencjalne mają osobne limity po 64. Ponowny ID obiektu nie dodaje drugiej kopii. Dla pokrywających się zdarzeń jednego obiektu liczy się suma nominalnych obrażeń w badanym polu. Spośród obiektów obowiązuje najwyższa pojedyncza kara. Ocena kontaktu dotyczy pola obiektu. Wynik jest zapamiętany dla kolejnych pól i żołnierzy, a koszt uwzględnia HP konkretnego żołnierza.

Prognoza sprawdza do 32 kontaktów na obiekt, do 64 deklaracji na kontakt, łącznie do 512 odczytów zdolności i 12 zapytań o drogę na decyzję. Ograniczenia skanu mogą pominąć zagrożenia. Wyczerpanie budżetu prognozy przy znanym obszarze lub budżetu oceny końca ruchu daje ostrożny koszt 42 dla celu. Sam brak danych nie zwiększa korzyści z odejścia.

Przy zwykłym ruchu jednostki korzystającej z osłon pozycja wyjściowa i rzeczywiste pole końcowe konkurują według tej samej skali. Zmniejszenie zagrożenia może uzasadnić krok w bok. Przy takim samym ryzyku na obu polach sam wybuch nie uzasadnia ruchu. Przy braku bezpieczniejszej drogi planista zachowuje legalny postęp jako wariant rezerwowy dla ryzyka potencjalnego. Pozostałe warunki trasy i konkurencja z innymi akcjami nadal obowiązują.

## Sprawdzenie

`tests/test_blast_bounds_v92.py` uruchamia funkcje UnrealScript za pomocą adaptera Pythona, łącznie z odczytem szablonów, kosztami i fragmentami wyboru trasy. Stan mapy, linie widzenia i wynik natywnego wyszukiwania drogi są kontrolowanymi danymi. Test opcjonalny czyta zainstalowane źródła SDK. Audyt odwołań wykonuje `tools/check-sdk-references.py`.

### Powtarzalna próba w Windows WOTC

1. W ramach próby łącznej z [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) zanotuj SHA, rewizję raportu i log kompilacji. Dla porównania bazą jest `9e60967599fe98a5bef570f21eae614b5fd4e39a`. Wersja kodu tej poprawki ma znacznik v92. W późniejszej paczce łącznej sprawdź jej własną rewizję.
2. Użyj tego samego zapisu Legacy Operations → Blast from the Past → Gas Station na Dowódcy przed zwykłym ruchem przy widocznym pojeździe. Wybierz sytuację bez pilnego ratunku, limitu tur i trucizny. Porównaj podobne legalne pola, w tym pole po skosie oraz pole poza zasięgiem. Zachowaj identyczne ustawienia widoczności.
3. Przy dodatnim koszcie pozostania sprawdź znacznik `blast_origin`, ID `blast_unit`, koszt `blast_origin_risk` i flagę `blast_origin_ready`. Flaga dodatnia oznacza potwierdzony stan gotowości. Przy ujemnej fladze koszt pochodzi z prognozy. Znacznik opisuje ocenę przed wyborem akcji. Rzeczywisty ruch potwierdź przez `chosen`, `result` i pole końcowe.
4. Porównaj możliwość dojścia z AP na akcję i przypadek, w którym dojście zużywa całą turę. Dla gotowego zapalnika sprawdź przejście przez obszar z bezpiecznym końcem. Po zniszczeniu obiektu powtórz odczyt w nowej decyzji. Przy braku odpowiedniego układu lub wyborze innej akcji zapisz, które porównanie pozostało nierozstrzygnięte. Źródło faktycznej utraty HP sprawdź osobno w raporcie.

Kompilacja Windows i rozgrywka dla tej poprawki pozostają do wykonania w próbie łącznej.
