# #552 · Wsparcie przy pierwszym kontakcie

## Co wiadomo z Gas Station (S9, v141)

W D2 Q446 po ruchu 63480 pozostałby 1 AP. Dla 63501 przewidziano zero bezpośrednich odpowiedzi, koszt gotowości 2,5 i ocenę trasy 70,5744. Częściowy odczyt Q451 dotyczył innej trasy 63486. Q462 rejestruje ruch 63480 na (27,16,5). Q464 dla tej trasy ma 0 linii wsparcia i prepared=False. Nie da się przypisać przyczyny.

W D3 Q484 są dwie groźby, zero dopasowanych strzałów i koszt gotowości 12. Q505 to ruch 63468 na (18,22,1) za 68. Brak wpisu o przygotowaniu pozostawia je nieustalone. D4 i D5 to już samodzielne decyzje po zmianie stanu. Do celu 63502 strzelają 63486 (70%, Q552) i 63468 (85%, Q615). W Q553 i Q616 kolejność pary była poza zakresem przy 4 i 3 aktorach z AP. Nie ma podstaw do przypisywania tych strzałów przygotowaniu w D2.

## Kontrola na v160

Dla każdej próby użyto świeżej konfiguracji z tests/test_revealed_contact_preparation.py. Zachowano zwiadowcę 1 na początku i zmieniano tylko kolejność partnerów w Roster. Strzelcy 2/22 i 3/23 mają odpowiednio 4 i 3 nominalnych obrażeń na AP, snajper ma karabin 4/24 (10 za 2 AP) oraz pistolet 4/25 (2 za 1 AP).

| Dostępne odczyty widoczności | Ruch 1 | Czuwanie 2/22 | Czuwanie 4/24 |
| --- | --- | --- | --- |
| 1 | 6 | 0 | 0 |
| 2 | 2 | 2 | 2 |
| 3, 4 lub 40, każda seria osobno | 0 | 0 | 6 |

Przy 40 odczytach v160 zużywa cztery dla trzech partnerów. Z jednym AP snajpera wygrywa 2/22. Gdy wszystkim brakuje amunicji, zasięgu, widoczności lub zgody na akcję, gdy ich pola są niebezpieczne albo budżet wynosi zero, pozostaje ruch. To kontrolowane próby, które nie wyjaśniają wstecz Q464.

## Źródła WOTC SDK

* X2GameRulesetVisibilityManager.uc, GetVisibilityInfoFromRemoteLocation (173) przyjmuje identyfikatory źródła i celu, pole, wynik i opcjonalną historię. Klucz odczytu widoczności nie zawiera broni.
* X2AbilityTarget_Single.uc, ValidatePrimaryTargetOptionFromRemoteLocation (22) jest metodą stylu celu. UITacticalHUD_EnemyPreview.uc (139) sprawdza ją dla pola podglądu. Sama widoczność nie przesądza o dopuszczalności strzału.
* X2GameRuleset.uc, AvailableAction i GameRulesCache_Unit (41–71) oraz X2TacticalGameRuleset.uc, GetGameRulesCache_Unit (545 i dalej) wiążą ofertę z jednostką i bieżącym indeksem historii.
* X2AbilityCost_ActionPoints.uc, CanAfford i GetPointCost (33–72) odróżniają dostępność punktów dozwolonych typów od kosztu wymaganego do rozpoczęcia akcji. X2AbilityCost_Ammo.uc, CanAfford (27–55) odróżnia odmowy kosztu amunicji i ładunków. GetValidWeaponRange w XComGameState_Ability.uc (2999) korzysta ze stylu celu zdolności.

## Co zmienia v161

APX_Controller korzysta z kontaktu wybranej bezpiecznej trasy w bieżącym stanie. Nadal obowiązują pierwszeństwo pilniejszych działań, veto ratunku, limitu czasu, walki i zasadzki oraz sprawdzenia zagrożeń. Wejście do porównania wymaga znanego kontaktu na trasie i dopuszczalnego ruchu. Liczba prognozowanych bezpośrednich strzałów po ruchu jest osobną informacją. Czuwanie to dostępna teraz akcja partnera na nim samym. Przeciwnik jest tylko celem sprawdzenia możliwej przyszłej reakcji.

1. Jeden obiekt APX_SquadPlanner na decyzję zbiera różnych partnerów pod kontrolą gracza poza zwiadowcą. Sprawdza stan, rezerwę, pole i jednorazowo odczytuje bieżącą listę ofert. Po przekroczeniu 96 przeglądanych jednostek pozostawia ruch, bo początek listy mógłby zależeć od kolejności. Odrzuca listę powyżej 80 ofert danego partnera. Przy zerowym budżecie widoczności nie zaczyna skanowania.
2. Z każdej listy zachowuje jedną dostępną akcję. Sprawdza właściciela, cel własny, blokadę powtórki, koszt, źródło zgodne z reakcją, amunicję, warunki celu i zasięg właściwe dla każdej broni. Porównuje nominalne obrażenia podstawowe dzielone przez wymagany koszt uruchomienia w AP (minimum 1). Wartość nie wyraża kosztu końca tury, prawdopodobieństwa reakcji ani oczekiwanych obrażeń. Przy remisie wybiera mniejsze ID zdolności u tej samej osoby, następnie mniejsze ID żołnierza między osobami.
3. Sprawdza widoczność dla kolejnych partnerów od najwyższej wartości, raz na pozycję danej osoby względem tego samego przeciwnika. Zużywa najwyżej 12 prób z pozostałej puli. Tylko dwie lub więcej potwierdzonych linii uzasadniają jeden rozkaz czuwania najlepszego potwierdzonego partnera przed ruchem. W pozostałych przypadkach pozostaje trasa. Nie dodaje się punktów trasy do obrażeń na AP.
4. Przed wysłaniem kontroler ponownie sprawdza aktualny rozkaz, w tym dostępność, pole, cel, lokalnego gracza, turę, historię, pauzę i OFF. Brak zgodności oferty pozwala na jedno ponowne planowanie w tym samym stanie. Rzeczywista odmowa silnika zatrzymuje automat i nie zużywa przygotowania. Po przyjęciu kontroler ponownie ocenia sytuację w następnej decyzji. Nie ma zapamiętanego rozkazu ruchu. Pozostaje dotychczasowe ograniczenie jednego przygotowania w turze i zamknięcie okna po wejściu w walkę.

**Koszt przy małym budżecie.** Aby uszeregować kandydatów przed sprawdzeniem widoczności, trzeba rozpatrzyć również oferty dalszych partnerów. Limit odczytów widoczności pozostaje taki sam. Gdy linia snajpera jest zasłonięta, przy dwóch próbach wiadomo tylko o jednej dobrej linii i pozostaje ruch. Przy trzech dostępna jest druga potwierdzona linia i wygrywa 2/22. Niesprawdzony partner mógłby zmienić decyzję.

## Odczyt raportu

Jeden opcjonalny wpis revealed_contact_preparation w obecnej kolejce daje opening_support w JSON i tekście. Pole gate opisuje etap porównania. two_lanes oznacza wybór czuwania, below_two za mało potwierdzonych linii, budget ograniczenie sprawdzeń, unknown brak rozstrzygającej odpowiedzi, no_partners brak innych lokalnych żołnierzy, no_offer brak odpowiedniej propozycji, roster_limit ucięcie przeglądu, contact problem z kontaktem, changed zmianę stanu, a spent zamknięte okno. Zera przy pominiętym przeglądzie oznaczają brak odczytów.

- partners i eligible obejmują odpowiednio różnych partnerów oraz tych z dopuszczalną propozycją przed sprawdzeniem linii. used liczy wywołania, unknown niewiadome, skipped pominiętych, support_lanes potwierdzone linie. best, arm, weapon, arm_ap i nominal_damage_per_ap opisują najlepszą potwierdzoną opcję nawet przy jednej linii.
- Do 12 próbek probe podaje ID żołnierza, zdolności i broni oraz wynik albo przyczynę wykluczenia. Zera identyfikatorów oznaczają brak danego powiązania. dropped liczy dalsze próbki. Wpis może nie zmieścić się w kolejce lub w limicie sesji.
- prepared i choice dotyczą porównania. Osobny wpis chosen opisuje odpowiedź na wysłany rozkaz. Raport porównuje jednostkę i zdolność z celem własnym lub ruch misji i jego pole docelowe. Brak wpisu albo inna propozycja nie potwierdzają odmowy. Wynik rozkazu i ewentualny późniejszy strzał wymagają osobnych dowodów. Starsze sesje nie otrzymują tych wyjaśnień.

## Próby automatyczne i test zbiorczy

W kontrolowanej próbie v161 dla wszystkich sześciu kolejności oraz obu porządków broni jedno sprawdzenie daje ruch 1, dwa lub trzy dają czuwanie 4/24. Z puli 40 schodzą trzy odczyty. Testy w tests/test_revealed_contact_preparation.py wykonują fragmenty kodu planisty i kontrolera z podstawionymi funkcjami gry, kolejkę rejestratora i oba raporty. Obejmują odmowę i świeże planowanie, utratę oferty, brak danych oraz ten sam wybór z rejestracją i bez niej.

Dodatkowa kontrola LEAD zestawiła wynik z tabelą dostępną niezależnie od planisty. Dla snajpera z 1 lub 2 AP sprawdzono 16 układów załadowania czterech broni, 8 układów zasłonięcia trzech partnerów, 3 limity (1–3), 6 kolejności żołnierzy i 2 kolejności broni. W każdej kombinacji niezależny skrypt uporządkował wartości 5, 4, 3 i 2 z jednym wynikiem na osobę, ograniczył liczbę osób do budżetu i policzył widoczne linie. Uzyskano 9216 zgodnych wyborów i liczb odczytów. Przy dwóch próbach ruch pozostał w 2640 przypadkach, czuwanie 2 w 216, 3 w 72, a 4 w 144. Ponowne przetworzenie 676 decyzji w dziewięciu sesjach dało ten sam tekst i JSON co v160.

**Windows WOTC i gra · NOT RUN.** Do [testu zbiorczego po wszystkich zadaniach](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794) użyć końcowego SHA wyznaczonego przez LEAD z tą zmianą. Zbudować mod, sprawdzić rewizję i uruchomić sam mod z oficjalnymi DLC. W odtworzonym zapisie bez kodów przed pierwszym kontaktem na Gas Station porównać trasy bez presji i z co najmniej dwoma odblokowanymi partnerami, w tym snajperem z bronią boczną. Zestawić aktualne oferty i linie z wpisem, pole trasy z ruchem, a wybraną zdolność z rzeczywistą odpowiedzią. Sprawdzić również naturalny przypadek braku linii lub amunicji, pauzę i OFF, działanie bez nagrywania, brak automatycznego drugiego rozkazu i zwykłe AI przeciwnika. Sprawdzić osobno pierwszy kolejny wybór po zmianie stanu i ewentualne faktyczne reakcje. Jeśli wariant nie wystąpi, zostawić go jako niezweryfikowany.
