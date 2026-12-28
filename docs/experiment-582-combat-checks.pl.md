# #582 · Kontrole ofert walki

W S9 wśród 489 stanów ofert brakowało indywidualnie zarejestrowanej oceny 16 stanów, w tym 3 pistoletu, po 2 miecza, Aid, Hunker i Reload, jednego StandardShot oraz 4 ruchów z odrębnej ścieżki planowania. Brak wyniku przy ofercie nie rozstrzyga, czy została odrzucona, czy przegrała z lepszą propozycją. Dostępność AA_Success nie ustala też, czy cel przeszedł kontrole planisty.

Źródła w bieżącym kodzie to natywny GameRulesCache_Unit, skan APX_CombatPlanner.ChooseAction, wyniki ScoreAttack, BestSupportTarget i ScoreSelfAction oraz zwykłe aktualizacje APX_MissionRecorder.WriteAvailability. Zapis dotyczy propozycji przed późniejszymi porównaniami na poziomie oddziału.

## Zmiana w v172

Zwykły skan wykonuje pojedynczy zapis etapu lub wyniku dla sprawdzonej oferty. Dla ataków zapis jest na slot, a dla wsparcia na wynik wyszukania odbiorcy. Wybór odbiorcy Aid ma nadal własną diagnostykę. Wycena jest sprzed wyboru całego oddziału. Nie zmieniono oceny ani nie powtórzono odczytu celności. Nowe wiersze nie zawierają tożsamości odrzuconych celów.

Raport wiąże obserwacje ze stanem ekwipunku, instancją, aktywną aktualizacją i historią przed rozkazem. Sprawdza oba źródła, kod, rodzaj wejścia, slot i zgodność oceny z etapem. Odrzucenie oznacza target_checked, dodatni lub inny kwalifikowany wynik oznacza scored. Dopiero osobne wpisy mogą potwierdzić kandydaturę, wybór i wykonanie. Stan bez obserwacji pozostaje nierozstrzygnięty. Brak przypisania w razie nieustalonego przedmiotu.

W jednej aktualizacji znikają identyczne powtórzenia tej samej kontroli. Limit sesji obejmuje 768 unikalnych zapisów i pojedynczy sygnał ograniczenia. Rejestrator pozostawia miejsce na dwa ostatnie zwykłe wpisy i nie używa rezerwy obrażeń. Tekst pokazuje do 16 przykładów, JSON wszystkie powiązane dane.

## Kontrole

- tests/test_combat_checks.py. Skan zwycięskiej i słabszej opcji, zmiana wyniku, brak widoczności, próg trafienia, właściciel, historia, limit, zmiana źródła, odnowienie, uszkodzony zapis oraz przejście przez ZIP do JSON i tekstu.
- 4096 kombinacji dwunastu warunków zgodności. Jedynie w pełni prawidłowy zestaw przyjął punktację. Zachowane wyniki wcześniejszych 9 sesji i 676 decyzji.
- Pełny zestaw z SDK i materiałami gry, 3158 testów zaliczonych, 0 pominiętych. Kontrola odwołań SDK i git diff --check zaliczone.
- Windows SDK WOTC i gra pozostają do próby zbiorczej. Sprawdzić w szczególności niewybrane strzały, korzystanie z osłony, przeładowania i Aid, także po zmianie celu lub broni.
