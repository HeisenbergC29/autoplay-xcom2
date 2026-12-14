# Ostatni punkt akcji i bezpieczne odejście sojusznika · #400

## Przyczyna

Po zakończeniu leczenia w kontrolowanej próbie żołnierz miał jeden standardowy punkt akcji (AP) i legalną drogę na bezpieczniejsze pole. Jego pozycja blokowała akcję obszarową kolegi. W `mission-report-v107` trasa o wartości 3 trafiała do porównania. Przy wartościach 2 i −4 pierwszą przeszkodą było `APX_AidTiming.RememberMove`. Metoda pomijała ocenę do 2 włącznie, więc `APX_AreaExit.Load` zwracał `no_route`. Dodatkowo `PreferExit` wymagało wyniku ruchu powyżej 2. Próba odtwarza stan po rozliczeniu leczenia. Wcześniejszy raport sam w sobie nie potwierdza, na którym etapie odpadła konkretna trasa.

## Zasada porównania w v108

- Po przejściu zwykłych kontroli ruchu `APX_AreaExit` może zachować osobno jedną trasę o wartości do 2 na żołnierza z ostatnim standardowym AP. Sprawdza bieżący stan niezależnie od nazwy wcześniejszej akcji. Ruch punktowany wyżej zachowuje dotychczasową drogę przez `APX_AidTiming`. Reguły Aid pozostają bez zmian.
- Rozpatrujemy do 6 zablokowanych miejsc, do 16 ofert trasy i do 32 pól na trasę, w obrębie jednej decyzji. Obie kolejności zgłoszeń dają ten sam wynik dla jednej pary. Nie szukamy dodatkowego pola. Dotychczas wygrywająca akcja musi należeć do jednego z uczestników. Pilne zadanie, ratunek, aktywna zasadzka, zagrożenie opóźnione i reakcja władcy zachowują pierwszeństwo.
- `MoveOpportunityPenalty` lub ocena ruchu rannego żołnierza jest już uwzględniona w wartości ruchu. Zachowujemy jej znak. Przyszła akcja wnosi połowę prognozy, maksymalnie 30. Sama prognoza musi przewyższać bieżącą akcję. Suma musi przekroczyć zarówno 2, jak i ocenę tej akcji. Remis pozostawia poprzedni wybór.
- Po potwierdzeniu bieżącego kosztu, natywnej oferty, celu i zasięgu wymagamy jedynej przeszkody, wyjścia całym obrysem poza obszar, sprawdzenia drogi, braku dodatkowego ryzyka na trasie i mniejszej ekspozycji na końcu. Zmiana historii, obiektu świata lub numeru przebudowy unieważnia porównanie. Ponowna kontrola ruchu może jeszcze zatrzymać zamianę.
- Do wykonania trafia najwyżej jeden ruch z jego pierwotną oceną. Po nim planista ponownie pobiera dostępne akcje, wyznacza obszary i sprawdza cele. `PrepareForActivation` ponawia kontrolę przed wykonaniem. Nie zachowujemy rozkazu użycia przedmiotu.

### Próba przy stałej prognozie 38

| Ruch | Dotychczasowa akcja | Suma | Wynik po sprawdzeniu bezpieczeństwa |
|---:|---:|---:|---|
| 3 | 12 | 22 | ruch |
| 2 | 12 | 21 | ruch |
| −4 | 12 | 15 | ruch |
| −4 | 15 | 15 | bez zmiany |
| −4 | 16 | 15 | bez zmiany |
| −17 | 1 | 2 | bez zmiany |

## Podstawa w SDK WOTC

`XComGameState_Unit` udostępnia osobne `IsDead`, `IsAlive`, `IsIncapacitated` i `IsAbleToAct`. Ciało sojusznika oraz postać bez możliwości działania pozostają chronione. `NumActionPoints()` domyślnie liczy standardowe AP. `NumActionPointsForMoving()` sumuje typy akceptowane przez standardowy ruch. Ostatni AP musi spełniać oba warunki, a natywna oferta i koszt całej trasy muszą pozwalać na ruch za jeden punkt. Punkty wykonawcy akcji obszarowej sprawdzamy osobno.

`HasLoot` na jednostce uwzględnia możliwy do zniszczenia łup, zanim `HasAvailableLoot` pozwoli go podnieść. Obiekt interaktywny może zawierać łup przed otwarciem. `XComGameState_LootDrop` przechowuje referencje do przedmiotów na ziemi. Wspólna kontrola obszaru chroni te trzy źródła przy ocenie, weryfikacji odejścia i ponownym przygotowaniu akcji z obrażeniami. Nieznane położenie łupu na ziemi i przekroczenie limitu 32 wpisów powodują odmowę. Rozpoznany efekt dezorientacji bez obrażeń omija wyłącznie warunek łupu.

## Zapis i próba w grze

1. `test_area_exit_v108` i `test_area_exit_v93` wykonują tłumaczone metody i fragmenty kontrolera z kontrolowanymi odczytami silnika. Testy źródeł SDK wymagają `APX_SDK_SOURCE_ROOT`.
2. Po kompilacji wspólnej paczki w Windows WOTC odtwórz w Legacy Operations, Blast from the Past, Gas Station sytuację po leczeniu. Przy jednym AP i dwóch widocznych celach porównaj ruch na bezpieczniejsze pole z pozostaniem. Powtórz z lepszą akcją z miejsca, drugim chronionym celem, łupem w obszarze i brakiem legalnej drogi.
3. `area_exit_gate` podaje liczbę przyjętych miejsc, pierwszy powód odrzucenia przed zapisem miejsca (`first_rejection`) lub blokadę całego porównania (`gate`). `area_exit_review` dla konkretnego miejsca zawiera `comparison`, `last_point_route`, `move_value`, `area_estimate` oraz `winner_before`. `sequence_value` pojawia się po dojściu do porównania wartości. `last_point_route` oznacza użycie osobnej trasy o niskiej ocenie. Sam fakt posiadania jednego AP nie wystarcza do ustawienia tego pola.
4. `qualified` oznacza spełnienie kryteriów. Sprawdź osobno wybrany rozkaz `area_exit`, jego wynik, pozycję i nową decyzję. Po zmianie celów lub pojawieniu się łupu wcześniejsza prognoza nie uprawnia do wykonania akcji. Opcjonalne wpisy podlegają limitom rejestratora i ustępują właściwym rozkazom.
