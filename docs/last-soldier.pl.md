# Ostatni żołnierz z jednym lub dwoma punktami akcji

[Wersja pierwotna #352](https://github.com/HeisenbergC29/autoplay-xcom2/issues/352)
i [rozszerzenie #378](https://github.com/HeisenbergC29/autoplay-xcom2/issues/378)
dla `mission-report-v98`.

## Które decyzje porównujemy

Kontroler sprawdza skład drużyny w historii gry. Żywy, zdolny do walki
towarzysz po wydaniu wszystkich AP nadal wyklucza ten tryb. Dla ostatniego
ujawnionego żołnierza porównujemy pierwotnie wybrany strzał w jeden widoczny
cel z najwyżej jedną zwykłą trasą bojową tego samego wykonawcy. Zachowujemy
obie oceny także wtedy, gdy ruch wygrał zwykłe porównanie. Brak drogi
pozostawia ślad w raporcie, o ile strzał dotrwał do końcowego porównania.

Wymagany jest przynajmniej jeden zwykły AP. Przy dwóch punktach odejmujemy
koszt niebieskiego ruchu na kopii listy AP, zachowując ich typy. Jeżeli
pozostały punkt wystarcza do tego samego strzału, sprawdzamy widoczność
i geometrię celu z końca trasy. Nieznana geometria pozostawia dotychczasowy
wybór. Prognoza nie gwarantuje legalności kolejnego strzału. Po ruchu
kontroler ponownie zbiera akcje z gry. Nie zmieniamy pozycji w historii,
nie dopisujemy AP i nie zlecamy drugiej akcji z wyprzedzeniem.

Pierwszeństwo zachowują m.in. ewakuacja, aktywny licznik, pilna pomoc,
ratunek cywilów i reakcja na oznaczone pole. Dla wskazanego celu ostrzału
ruch można promować tylko przy zachowaniu tego samego celu i linii strzału.
Odrzucamy zmianę dla niestandardowego kosztu, nieobsługiwanego podglądu
obrażeń lub efektów oraz strzału pozostawiającego punkty akcji.

## Wartość aktualnego strzału

Przy jednym AP wystarczy, że górny zakres zwykłych obrażeń po pancerzu
sięga zdrowia celu z odpowiednio doliczoną tarczą. Przy dwóch AP próg
ochrony strzału wynosi 50% szansy eliminacji. W zakresie od minimum do
maksimum przyjmujemy jednakowe wagi całkowitych wartości obrażeń.
Zwykłe i krytyczne trafienia liczymy rozłącznie, bez draśnięć. Oddzielnie
uwzględniamy nominalne obrażenia przy chybieniu i deklaracje ulepszeń.
Nie losujemy efektów. Podgląd nie obejmuje wszystkich odporności, premii
kampanii czy efektów pasywnych.

Jeśli wcześniej wygrał ruch, strzał może wrócić tylko przy dwóch AP,
jednym znanym przeciwniku, 100% szansy pełnego trafienia i wystarczających
minimalnych obrażeniach, gdy ruch pozbawia tego strzału. Nadal obowiązują
kontrole trasy i pilnych priorytetów. Ochrona innego korzystnego strzału
jedynie blokuje awans gorzej ocenionego ruchu.

## Warunki wyboru odwrotu

Próg względnej poprawy zaczyna się od 35% przy zachowanej możliwości
strzału po ruchu lub 50% w pozostałych przypadkach. Szanse warunkowe
i ocena eliminacji przy dwóch AP mogą podnieść próg maksymalnie o 40
punktów procentowych. To wagi decyzji, bez interpretacji jako
prawdopodobieństwo przeżycia.

Ruch musi kosztować jeden AP. Kontroler ponownie sprawdza aktualność
decyzji i ograniczenia powrotu na odwiedzone pole. Na trasie nie może być
szkodliwego pola ani ryzyka większego niż w punkcie wyjścia. Poprawa musi
wynieść co najmniej 8 punktów i spełnić wymagany próg procentowy. Wzrost
ryzyka z innego kierunku do co najmniej 8 punktów blokuje zmianę.
Sprawdzenie obejmuje najwyżej 32 pola, 24 znane kontakty i 8 widocznych.

Dodatkowo musi zniknąć przynajmniej jedna rozpoznana możliwość zadania
obrażeń wystarczających do wyczerpania HP i tarczy. Dla ataku wręcz
sprawdzamy nominalny zasięg ruchu i ataku z uwzględnieniem kosztu akcji.
Dla strzału porównujemy linię z aktualnego pola oraz jedną próbę strzału
z sąsiedniego pola po ruchu. Ta próba wymaga potwierdzenia drogi, geometrii
i pozostałych AP. Zachowana groźna odpowiedź, zaobserwowane uzbrojenie
reakcji albo niepełne dane o sprawdzanej odpowiedzi blokują zmianę.
Inne drogi wroga i inne zdolności nadal mogą pozwolić mu zaatakować.

## Odczyt w raporcie

Wyszukaj `kind=last_soldier` i zestaw z `chosen` dla tej samej decyzji.
Zapis dotyczy porównania. Dopiero `chosen` wskazuje rozkaz kontrolera.
Brak opcjonalnego wpisu może wynikać z limitu nagrania lub innego
zwycięskiego rozkazu. Wczesne zakończenie pozostawia część liczb zerową.

| Pole | Znaczenie |
| --- | --- |
| `route_status` | `no_candidate` bez propozycji, `planner_rejected` po odrzuceniu tras przez planer, `ineligible_route` poza porównaniem, `controller_rejected` po odrzuceniu przez kontroler lub `qualified` przed kontrolą bezpieczeństwa |
| `scan_reason`, `priority` | Powód braku trasy i niezależny priorytet, np. `bleeding` przy wykrwawianiu się sojusznika |
| `start_ap`, `standard_ap`, `after_move_ap` | Punkty początkowe, zwykłe i po ruchu. Wartość końcowa −1 oznacza brak projekcji |
| `shot_ap_ok`, `lane` | Wystarczające AP i linia do tego samego celu. 1 oznacza potwierdzenie geometrii, 0 blokadę, −1 brak wyniku lub pominięcie |
| `finish_estimate` | Szacunek eliminacji od 0 do 1. Wartość −1 oznacza brak wyliczenia |
| `nominal_min`, `nominal_max`, `target_health` | Obrażenia po pancerzu oraz zdrowie celu |
| `hit`, `full_hit`, `crit_chance`, `crit_bonus`, `miss_floor` | Szanse w procentach i oddzielne składniki obrażeń |
| `upgrade_kill_pct`, `upgrade_free_pct` | Warunkowe wartości z ulepszeń |
| `risk_before`, `risk_peak`, `risk_after` | Ryzyko startowe, najwyższe na trasie po wyjściu oraz końcowe |
| `required_reduction`, `escaped` | Wymagany względny spadek ryzyka i liczba usuniętych zagrożeń |
| `shot_score`, `move_score`, `move_won` | Pierwotne oceny i wcześniejsze zwycięstwo ruchu |
| `reason`, `prefer_move`, `restore_shot` | Przyczyna, rekomendacja ruchu oraz przywrócenie strzału. Gdy oba znaczniki są fałszywe, zostaje wcześniejszy wybór |

`ap_gate` wskazuje niedozwolony zestaw punktów. `shot_keeps_ap` oznacza,
że strzał już teraz pozostawia punkty. `possible_finish` i `nominal_finish`
opisują ocenę eliminacji. `new_exposure` wskazuje wzrost ryzyka od
konkretnego przeciwnika, również na polu pośrednim. `recheck_failed`
blokuje zmianę po nieudanej ponownej weryfikacji.

## Podstawa w SDK i testy

W katalogu `XComGame/Classes` metody `XComGameState_Unit.NumActionPoints`,
`X2Ability_DefaultAbilitySet.AddStandardMoveAbility` i
`X2AbilityCost_ActionPoints.ApplyCost` określają liczenie typów, typy
dozwolone dla ruchu i kolejność ich zużycia.
`X2Ability_WeaponCommon.Add_SniperStandardFire` oraz
`X2AbilityCost_ActionPoints.GetPointCost` wiążą koszt z wyposażoną bronią.
`X2AbilityTarget_Single.ValidatePrimaryTargetOptionFromRemoteLocation`
jest metodą natywną. SDK podaje jej sygnaturę. Wynik wymaga próby w grze.

Polecenie `python -m unittest discover -s tests -p test_last_soldier.py`
wykonuje metody i fragmenty wyboru kontrolera z symulacją danych gry.
Dwa testy kontraktów wymagają `APX_SDK_SOURCE_ROOT`.

## Powtarzalna próba w Windows WOTC

1. Użyj rewizji v98 przypiętej w [próbie #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).
   Uruchom Legacy Operations → Blast from the Past na poziomie Dowódca.
   Zacznij od Gas Station. Nie poświęcaj drużyny, aby wywołać ten przypadek.
2. Jeśli masz zapis z ostatnim ujawnionym żołnierzem, bez licznika i z widocznym
   celem, porównaj ten sam układ z dwoma AP i po wydaniu jednego AP bez zmiany pola.
   Jeżeli broń wymaga dwóch AP, po ruchu oczekuj `shot_ap_ok=False`.
   Jeśli brak legalnego strzału już na starcie, porównanie nie musi powstać.
3. Dla `escape_lethal_reply` porównaj `chosen`, rzeczywiste pole końcowe,
   listę następnych akcji i odpowiedź przeciwnika. Sprawdź również sytuację,
   w której odpowiedź pozostaje (`reply_remains`), oraz aktywny licznik
   (`priority`). Gdy drugi zdolny żołnierz ma zero AP, tryb powinien pozostać wyłączony.
4. Zbierz nagranie również po porażce. Przypadki niewystępujące w misji
   pozostają niesprawdzone w grze.
