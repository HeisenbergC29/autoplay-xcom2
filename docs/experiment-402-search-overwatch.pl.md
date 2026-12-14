# Ponowny Overwatch po utracie kontaktu · #402

## Próba dwóch tur

W pierwszej turze żołnierz uzbraja Overwatch. Historia potwierdza uzyskanie punktu rezerwy i przejście przez koniec tury do początku kolejnej bez użycia reakcji. W drugiej turze pozostał ostatni standardowy AP, w broni głównej został jeden nabój z sześciu. Brak celu w zasięgu wzroku drużyny, została pamięć o kontakcie.

W v108 pierwsza różnica w wycenie pojawia się w `APX_CombatPlanner.ScoreSelfAction`. Przy utraconym kontakcie `ScorePartialReload` daje 1, a `SearchReloadValue` podnosi tę ocenę wyłącznie w przypadku szczególnie rannej postaci z zachowanym standardowym AP. Bez widocznego celu `ScoreOverwatchDefense` zwraca 5. Zwykła trasa poszukiwawcza i wcześniejsza próba zmiany pola przed ponownym Overwatch wymagają co najmniej dwóch AP. Sam zapis poprzedniej reakcji nie przywracał w tym porównaniu przegranego przeładowania.

## Co zmienia v109

1. `APX_RoutineOverwatchEvidence` przechowuje identyfikator przyjętego rozkazu i wynik odczytu rezerwy dla każdego wykonawcy przez jedną turę. Licznik spokojnych tur drużyny pozostaje oddzielny. Wydanie rozkazu, powstanie rezerwy i jej zużycie wymagają osobnych dowodów. Luka, zmiana historii, niepewne uzbrojenie lub brak pełnej granicy tury nie potwierdzają niewykorzystania. Ponowne odczyty tej samej tury nie tworzą kolejnych oczekiwań.
2. `APX_Controller` porównuje wynik istniejącego poszukiwania lub słaby Overwatch z przeładowaniem tego samego żołnierza. Warunkiem jest niewykorzystana w poprzedniej turze rezerwa dla tej samej zdolności. Sprawdza bieżący zestaw natywnych akcji, właściciela, broń główną, cel własny, dostępność oraz koszt AP. Uwzględnia zwycięską drogę już sprawdzoną przez planistę. Nie generuje kolejnej trasy ani nie znosi wymogu pozostawienia AP na odpowiedź.
3. Przy płatnym przeładowaniu pozostaje zwycięski ruch poszukiwawczy. W porównaniu z Overwatch `RepeatLaneGroup` sprawdza aktualny zasięg, linię widzenia i osłonę z miejsca żołnierza. Potwierdzona osłonięta linia sprzyja pozostawieniu reakcji. Niepełna geometria, brak pełnych danych o zagrożeniach lub wyczerpanie limitów odczytu również nie pozwalają zastąpić reakcji płatnym przeładowaniem. Linia i wcześniejsze niewykorzystanie to przesłanki. Przyszły ruch wroga i przyszła możliwość reakcji pozostają niepewne.
4. Ocena płatnego przeładowania bierze zwykłą wartość częściowego uzupełnienia 12 i mnoży ją przez brakującą część magazynka. Odejmujemy 2 za utratę ostatniej odpowiedzi oraz 0,12 za punkt ekspozycji na obecnym polu. Są to wagi planisty. Przy remisie pozostaje poprzedni wybór. Przeładowanie o potwierdzonym koszcie 0 z zachowanym standardowym AP korzysta z istniejącej skali 21. Może poprzedzić ruch. Każdy kolejny rozkaz wymaga nowej decyzji.
5. Ochrona pilnego celu, leczenia, ewakuacji, pozycji zagrożonej i przygotowanej zasadzki pozostaje w mocy. Weryfikujemy historię i świat po odczytach. Wysłanie korzysta ze zwykłego mechanizmu kontrolera. Nadchodząca detonacja zachowuje priorytet.

| Warunki przy jednym naboju | Wartość przeładowania | Wybór w próbie |
|---|---:|---|
| 1 AP, pojemność 6, brak linii, ekspozycja 0 | 8 | przeładowanie |
| Jak wyżej, ekspozycja 25 | 5 | Overwatch przy remisie |
| 1 AP, pojemność 2, ekspozycja 0 | 4 | Overwatch |
| 1 AP, pojemność 1 | brak ubytku | pozostaje zwykły wybór |
| 2 AP i wygrywająca trasa, koszt 1 | zachowanie postępu | ruch |
| 2 AP i wygrywająca trasa, koszt 0 | 21 | przeładowanie i nowa ocena |

## Kontrakty SDK i testy

- `XComGameState_Ability.UpdateAbilityAvailability` sprawdza możliwość aktywacji przed zebraniem celów. `X2AbilityCost_ActionPoints.CanAfford` uwzględnia typy punktów, a `ApplyCost` rozstrzyga ich zużycie, w tym koszt darmowy. `ReadReloadPointCost` korzysta z projekcji na kopii punktów. Nie wywołujemy funkcji ulepszenia `FreeReloadCostFn`, która może zużyć stan gry. Nierozpoznany koszt pozostaje nieznany.
- `XComGameState_Unit.NumReserveActionPoints` oraz konteksty zdolności i granic tury służą do potwierdzenia indywidualnej reakcji w zakończonym oknie. Nie odczytujemy punktów przeciwnika.
- `test_search_overwatch_v109` uruchamia tłumaczone metody, fragmenty kontrolera, odczyt historii, wybór drogi i pomiary geometrii na kontrolowanych danych. Wywołania silnika są zastępowane w próbie. Test deklaracji SDK wymaga prywatnego `APX_SDK_SOURCE_ROOT`. Próby nie potwierdzają rzeczywistego wykonania przez silnik.

## Próba Windows WOTC

W zbiorczym teście Legacy Operations, Blast from the Past, Gas Station porównaj dwie kolejne tury po utracie kontaktu. Zestaw decyzje tego samego żołnierza, gdy ma ostatni nabój i kolejno jeden lub dwa AP. Powtórz z linią reakcji, potwierdzoną reakcją w poprzedniej turze, dostępnym ruchem, darmowym przeładowaniem oraz potwierdzonym oczekiwaniem na zasadzkę w granicach trzech tur.

W opcjonalnym wpisie `search_overwatch` sprawdź `prior` (1 uzbrojona bez strzału, 2 reakcja, −1 niepełne dane), `arm`, `ammo`, `clip`, `cost`, `standard_left`, `lane` (1 osłonięta linia, 0 brak, −1 nieustalone lub pominięte), `exposure`, `search_move`, `incumbent`, `refill` i `reason`. Brak wcześniejszej oferty lub priorytet nadrzędny może wykluczyć wpis. Ujemna wartość pomiaru oznacza brak podstaw do wyceny. Oddzielnie sprawdź właściwy rozkaz, jego wynik, stan amunicji i kolejną decyzję.
