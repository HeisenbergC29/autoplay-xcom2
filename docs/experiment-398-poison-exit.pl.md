# Wyjście z chmury w ocenie drużyny · #398

## Próba porównawcza

W `mission-report-v106` planista wybierał pole z uwzględnieniem walki wręcz i linii strzału. Kontroler otrzymywał ocenę sprzed tych dwóch korekt. W próbie z dwiema drogami wygrywało pole o ocenie 55,27. Następnie ruch oceniany ponownie na 73,10 pokonywał akcję drugiego żołnierza wartą 60. Błąd występował w obu kolejnościach pól i obu kolejnościach wykonawców.

W `mission-report-v107` do porównania drużyny trafia wartość wybranego wyjścia po tych samych korektach. W przykładzie wygrywa akcja za 60. Przy alternatywie za 54 nadal wygrywa ruch. Po każdej akcji kontroler odświeża stan i ponownie rozpatruje dostępne możliwości.

## Co wpływa na wynik

1. `APX_HazardKnowledge.NeedsPoisonEscape` sprawdza szkodliwość aktualnego pola dla konkretnej jednostki. `IsCleanPoisonExit` sprawdza całą natywną trasę. Pozwala opuścić ciągły początkowy obszar zatrucia. Nie pozwala ponownie wejść w chmurę, przejść przez inne zagrożenie ani zakończyć ruchu w chmurze. Pozostają wymagania widoczności, wsparcia, zasięgu niebieskiego ruchu i dopuszczalnej ekspozycji. Zmiana historii, zastąpienie klatki pod tym samym indeksem lub przebudowa świata unieważnia propozycję.
2. `ActionPointsAfterBlueMove` rozlicza koszt na kopii punktów akcji (AP). `GetMoveAttackOptions` porównuje dostępne ataki dystansowe z dotychczas obsługiwanej listy. Z tego samego odczytu zapamiętuje dwie najlepsze różne pary zdolności i celu spełniające prognozowany koszt. Wartość podstawowa wyjścia uwzględnia połowę utraconej oceny ataku.
3. `PoisonExitShotLane` sprawdza linię z danego pola dla najlepszej zachowanej pary. Przy blokadzie odejmujemy także pozostałą część jej wkładu. Jeżeli pierwszej linii nie udało się potwierdzić, sprawdzamy najwyżej jedną kolejną parę. Potwierdzona linia drugiej pary ogranicza stratę do różnicy wartości. Jeśli brakuje danych o pierwszej linii, pozostaje dotychczasowa ostrożna korekta do trzech punktów. Przyszłe obrażenia i legalność akcji wymagają ponownego odczytu po ruchu.
4. Od oceny pola odejmujemy najsilniejszą z dodatkowych korekt za możliwe dojście i atak wręcz. W zasięgu uwzględniamy mobilność po rezerwacji kosztu ciosu lub korektę ruchu zdolności łączonej. Osobno uwzględniamy jedną możliwą porcję obrażeń z już trwającego zatrucia. Nie mnożymy jej przez czas statusu. Ograniczenia próbkowania podejść opisuje [wcześniejszy eksperyment](experiment-338-poison-exit.pl.md).
5. Spośród dopuszczonych tras wybieramy najwyższy wynik po korektach. Dopiero wtedy działa istniejące `ApplyConstructiveSoftPenalty`. Jeżeli ocena bazowa przekraczała próg 2, korekty nie obniżą jej poniżej mniejszej z wartości bazowej i 3. Dzięki temu jedyna przydatna droga pozostaje w porównaniu. Nadal może przegrać z lepszą akcją. Liczba pozostałych tras nie zmienia oceny tej samej drogi. Żadna korekta nie omija odrzucenia pola lub trasy.

### Przykład bez dodatkowego ryzyka wręcz

W kontrolowanej próbie akcja za 2 AP ma wartość 45. Po ruchu zostaje 1 AP. Poniższe wyniki dotyczą tych samych HP, geometrii trasy i ceny ruchu. Zmieniają się tylko oferty i widoczność.

| Dostępna opcja po odjęciu AP | Wynik ruchu |
|---|---:|
| Brak | 62,60 |
| Akcja warta 21, linia zablokowana | 62,60 |
| Jak wyżej, druga akcja warta 16 ma linię | 70,60 |
| Akcja warta 21 ma linię | 73,10 |

## Podstawa w SDK WOTC

`X2Effect_ApplyPoisonToWorld` posiada osobny czas pola i nakłada efekt po wejściu. `X2StatusEffects.CreatePoisonedStatusEffect` tworzy odświeżany stan jednostki, zmiany mobilności i celności, odrębny zegar i możliwość wcześniejszego ustąpienia. Wartość jednej porcji pochodzi z bieżącego efektu. Wyjście nie leczy zatrucia.

`X2AbilityCost_ActionPoints.CanAfford` i `GetPointCost` korzystają z typu AP i kosztu zainstalowanej akcji. Przykładowo `X2Ability_WeaponCommon.Add_SniperStandardFire` dolicza typowy koszt wyposażenia, który w `X2Item_DefaultWeapons.CreateTemplate_SniperRifle_Conventional` wynosi 2. `Add_PistolStandardShot` wymaga 1 AP. Porównanie korzysta z danych akcji. Nie przypisuje kosztu według nazwy klasy żołnierza. Dla przeciwnika stosujemy nominalną liczbę akcji z `X2CharacterTemplateManager` i geometrię zdolności, w tym `X2AbilityTarget_MovingMelee.MovementRangeAdjustment`. Nie czytamy jego bieżącej gotowości.

## Kontrola zapisu i próba w grze

- W `poison_exit_candidate` porównaj `base_score`, `melee_penalty`, `lane_penalty`, `exit_rank` i `score`. Ostatnie pole zawiera wartość przekazaną kontrolerowi. `attack_now` i `attack_after_ap` to punkty oceny ataku. `lost_attack_ap_value` podaje ich różnicę przed mnożnikiem 0,5. `backup_after_ap` podaje wartość drugiej pary. Dla `remote_lane` i `backup_lane` wartość 1 oznacza linię prognozowaną, 0 blokadę, a −1 brak potwierdzenia lub pominięcie sprawdzenia.
- `poison_clock` rozróżnia brak efektu (`absent`), niepewność (`unknown`), tury, akcje i czas nieograniczony. `poison_remaining` dotyczy ustalonego skończonego czasu. `possible_tick` to jedna możliwa porcja obrażeń, −1 oznacza brak podstaw do wyceny.
- `poison_exit_choice` porównuje najlepszą propozycję i końcowy wybór przed wysłaniem. `offers` liczy oferty wyjścia jednostek, a `comparison` rozróżnia wybór wyjścia, wyższą ocenę innej akcji, remis lub wybór o niższej ocenie. Opcjonalny zapis ustępuje miejsca właściwemu rozkazowi. Sprawdź również jego wynik i pozycję po ruchu.
- Próby `test_poison_exit_v107` i `test_poison_exit_comparison` wykonują tłumaczone metody planisty i fragmenty kontrolera z kontrolowanymi odczytami silnika. Testy źródeł SDK wymagają `APX_SDK_SOURCE_ROOT`.
- Po kompilacji wspólnej paczki w Windows WOTC, w Legacy Operations, Blast from the Past, Gas Station sprawdź dwóch żołnierzy w chmurze, w tym snajpera z 2 AP. Porównaj ofertę z miejsca, pozycję po ruchu, rzeczywiście dostępne akcje, dalsze zatrucie oraz faktyczną drogę przeciwnika. Powtórz przy jednej drodze, zablokowanej linii i pilnej akcji innej jednostki. Wynik prognozy nie przesądza o przyszłym trafieniu.
