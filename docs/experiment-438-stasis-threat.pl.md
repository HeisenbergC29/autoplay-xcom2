# Stasis a bezpośredni strzał przy zagrożeniu rannego

Zadanie [#438](https://github.com/HeisenbergC29/autoplay-xcom2/issues/438) obejmuje horyzont do początku kolejnej tury gracza. Porównanie dotyczy akcji dostępnych w bieżącym stanie gry.

## Co się zmienia w mission-report-v124

W [raporcie v111](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7755136818) operator Psi w Trainyard dwukrotnie strzelał, mając zakwalifikowane Stasis. D54 i D128 dały po 30 punktów za kontrolę, czyli dotychczasowe maksimum. W D54 kolejny żołnierz miał już dostępny strzał w tego samego przeciwnika. W D128 operator miał 4 z 12 HP i strzelał do innego wroga. Późniejsze trafienia nie są danymi wejściowymi planera.

[Planer walki](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_CombatPlanner.uc) nadal porównuje akcje w kolejności gry, w obu dotychczasowych rankingach. Zostawia pierwszy równy wynik. Zmienia się tylko wartość kontroli na pojedynczym, widocznym i legalnym wrogim celu. Koszt, szablon i natywny indeks celu pozostają bez zmian. Wybrany rozkaz podlega dalszym kontrolom, w tym ucieczce przed detonacją. Po akcji następuje ponowny odczyt gry.

1. Pozostaje dotychczasowa ocena ryzyka na polu operatora i kosztu ochrony przeciwnika. Może ją zastąpić silniejsza prognoza dla **jednego** rannego żołnierza, także operatora. Dwóch rannych pod ostrzałem tego samego wroga nie podwaja korzyści.
2. Dla strzału z miejsca `EstimateStandingShotDamage` wymaga rozpoznanej broni, zdolności i geometrii. Używa górnej nominalnej wartości obrażeń po pancerzu. Dla wroga walczącego wyłącznie wręcz wymagamy bieżącego zasięgu ciosu, rozpoznanego efektu obrażeń i broni źródłowej. Używamy jej średnich bazowych obrażeń po pancerzu. Sam zasięg ruchu nie dowodzi dojścia. To ograniczone prognozy. Nie odczytujemy zamiaru, aktualnych AP, amunicji ani odnowienia umiejętności przeciwnika.
3. `ThreatRiskAtTile` uwzględnia m.in. dystans, osłonę i właściwości broni. Wagi są heurystyczne. Przy ryzyku co najmniej 6 mnożymy 78 przez trzy współczynniki ograniczone do przedziału 0–1. Są to ryzyko podzielone przez 16, udział HP zagrożonych po odjęciu tarczy i 1,5 raza odsetek utraconych HP. Odejmujemy 6 za AP. Wynik może osiągnąć 72. Tarcza pochłaniająca cały prognozowany cios, pełne zdrowie lub brak danych o ataku nie podnoszą wyceny.
4. Od tej prognozy odejmujemy proporcjonalnie koszt zablokowania najlepszego dostępnego strzału **innego** żołnierza w cel Stasis. Szacujemy część aktualnego zdrowia z tarczą utraconą przy strzale z uwzględnieniem szansy trafienia oraz obu końców zakresu po pancerzu. Dla 74% i 6–8 przeciwko 15 HP to ok. 34,5%. Prognoza 72 spada do ok. 47,14. Nie rezerwujemy strzału. Zostaje wyższa z dotychczasowej i skorygowanej oceny.
5. Strzał operatora zachowuje wynik `ScoreAttack` wraz z dotychczasowymi korektami, w tym szansą eliminacji. Nie doliczamy ponownie utraty jego strzału, obrażeń ani usunięcia zagrożenia. Strzał do innego wroga nie wyłącza źródła zagrożenia. Stasis nie dostaje punktów za odwołanie aktywnych efektów.

## Zakres odczytu i zapis

Skład pobieramy dla bieżącego wyboru. Dodatkowa ocena obsługuje do ośmiu lokalnych żołnierzy, z zachowaniem limitu 32 celów na ofertę kontroli. Tylko gdy prognoza przewyższa dotychczasowy wynik, sprawdzamy utratę ostrzału. Na jednego sojusznika obowiązuje limit 128 ofert i 32 celów na obsługiwaną ofertę, a na jeden cel kontroli do 16 podglądów strzałów łącznie. Przekroczenie limitu, niedostępna pamięć ofert lub zmiana historii podczas porównania pozostawia dotychczasowy wynik. Porównanie strzałów obejmuje bezpośrednie, pojedyncze trafienia ze standardowym celowaniem i rozpoznanym układem efektów. Inne ataki wciąż konkurują w ogólnym rankingu.

W `stasis_evaluation` sprawdzić `gate`, `score` i `reason`. Dla prognozy zapisywane są `threatened`, `source_risk`, `hit_damage`, `hp`, `shield`, `operator_risk`, `wound_value` i `blocked_share`. Identyfikator 0 oznacza brak dodatniej prognozy dla rannego. Wartość −1 w `blocked_share` oznacza pominięty lub nierozstrzygnięty odczyt, rozróżniany przez powód. `partial` sygnalizuje niepełne dane o możliwym ataku. Pole `comparison` porównuje najlepsze Stasis z najlepszym obsługiwanym strzałem operatora. Towarzyszą mu `shot_target`, `shot_score`, `shot_kill_chance` w skali 0–1 i `same_target`, jeśli taki strzał wystąpił. To zapis kandydatów przed wyborem akcji drużyny.

## Źródła i testy

W prywatnym SDK WOTC sprawdzono `XComGame/Classes/X2Ability_PsiOperativeAbilitySet.uc` (Stasis, koszt 1 AP, DeadEye, usunięcie podtrzymywanego Bind, zegar źródła), `X2Condition_StasisTarget.uc` (m.in. wykluczenie Chosen) i `X2Effect_Stasis.uc` (wyzerowanie AP i rezerwy, brak AP na początku tury celu oraz odporność na obrażenia). Kontrola trwa do początku następnej tury źródła. Nie przyznajemy korzyści z dodatkowego ataku po Stasis.

[Testy](../tests/test_single_target_stasis.py) wykonują przetłumaczone fragmenty UC, w tym zwykły wybór akcji, wycenę obrażeń i obie listy rankingowe. Odpowiedzi gry, m.in. geometrię, wyposażenie i podglądy obrażeń, podajemy w kontrolowanych przypadkach. Do sprawdzenia nadal aktywnego pola Psi Bomb używamy osobnej symulacji rzeczywistej kontroli drogi ucieczki. Liczby z przykładów testowych nie dowodzą, że w historycznej D128 dostępna była potwierdzona linia strzału.

## Scenariusze do wspólnej próby

W Legacy Operations, Blast from the Past na Dowódcy porównać sytuacje w Trainyard, w których operator Psi ma dostępne Stasis i bezpośredni strzał.

- D54 w v111. Sprawdzić możliwość dalszego ostrzału tego samego przeciwnika w bieżącej turze. Stasis zapewnia celowi odporność na obrażenia.
- D128 w v111. Przy niskich HP operatora lub jego sojusznika porównać zagrożenie ze strony celu kontroli ze strzałem w innego przeciwnika. Osobno obserwować aktywne oznaczenia obszarowe.

Porównać prognozę w `stasis_evaluation` z rozkazem w `chosen`, jego wynikiem w `result` i faktycznymi zdarzeniami do następnej tury. Brak podobnej okazji w rozgrywce oznacza brak obserwacji.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
