# Ostatni żołnierz pod groźbą przyciągnięcia (#534)

## Gas Station D47

Żołnierz 63468 miał 3 HP, dezorientację i 2 AP. Dla strzału do Sektoida 63513 z 8 HP zapisano 54%, podgląd 3–5, estymatę dobicia 0 oraz ocenę 24,44. Dla Vipera 63509 znamy ocenę 17,16. Brakuje pełnych danych tego strzału. Propozycja ruchu do (18,22,1) uzyskała 20,7781. Przy ryzyku początkowym 11,4289 porównanie zatrzymało się na `new_exposure`. Zera w polach szczytu i końca nie potwierdzają bezpieczeństwa.

Po pudle nastąpiło przyciągnięcie, związanie i podtrzymanie. W SDK WOTC X2Ability_Viper.CreateGetOverHereAbility (726–820) przewiduje koszt jednego punktu i specjalny punkt GOHBind. CreateBindAbility (136–138) dopuszcza ten punkt. Sama geometria nie przesądza o wyborze AI ani trafieniu. Ostatni żołnierz nie może liczyć na [ratunek strzałem drugiej jednostki](experiment-532-bind-shot-chance.pl.md).

## Rozbieżność v151

APX_MissionPlanner używa prognozy [przyciągnięcia po ruchu](experiment-530-pull-after-move.pl.md) i [skutków Bind](experiment-528-bind-impact.pl.md). Osobne porównanie strzału z ruchem w APX_LastSoldier liczy zwykłą ekspozycję wzdłuż drogi. Sprawdza też odpowiedzi wręcz i strzeleckie. Uniknięcie śmiertelnego strzału nie dowodzi uniknięcia związania.

## Zmiana w v152

1. APX_Controller przekazuje APX_LastSoldier odczyt APX_AidExposure z bieżącej decyzji. Warunkiem pozostaje jeden zdolny do działania żołnierz, kwalifikująca się trasa i dostępny atak. Priorytety misji, walka wręcz i wybór celów drużyny pozostają bez zmian.
2. CheckRoute nadal kontroluje koszt, zachowanie strzału, zagrożenia na każdym polu i wzrost ekspozycji na pojedyncze źródło. Dodatkowe ryzyko miejsca początkowego nie podnosi limitu zwykłej ekspozycji w drodze. Po wczesnym odrzuceniu nie ma dodatkowego skanowania.
3. Po przejściu tych kontroli PriceRoute porównuje początek i koniec tej samej drogi. PriceRetreat wykorzystuje istniejące pola tego żołnierza lub uzupełnia brakujące. Po zmianie żołnierza odrzuca jego poprzednie pola. Lista możliwych dróg przeciwnika pozostaje wspólna dla jednej decyzji, z limitem 24 zapytań do solvera na źródło. Przy obu odczytach obowiązuje ta sama mapa, historia, klatka i kontrola gracza. Brak widoku przyciągnięcia zachowuje zwykłe porównanie. Utrata spójności istniejącego widoku przerywa decyzję.
4. Dla każdej pozycji stosujemy maksimum jej zwykłego ryzyka oraz progów wszystkich źródeł. Z pamięci pobieramy próg. Wartość zwykła pochodzi z bieżącego porównania, nawet gdy pierwotna propozycja miała inną ocenę. Wagi 1, 0,60 i 0,35 odpowiadają linii bez ruchu, przykładowej drodze otwierającej linię i niepewnej linii. Nie są prawdopodobieństwami.
5. Nadal wymagamy wystarczającej poprawy, wyjścia spod co najmniej jednej śmiertelnej odpowiedzi i zachowania zabezpieczeń przed innymi odpowiedziami oraz reakcją. Brak próbki drogi Vipera sam nie daje punktu za ucieczkę. Dodatkowo rezygnujemy z promowania odwrotu, gdy choć jedno źródło ma możliwą linię ze związaniem na końcu drogi, bezpośrednio lub po potwierdzonym wariancie ruchu. Przy wielu takich źródłach zapisujemy najniższy identyfikator. Samo przemieszczenie lub niepewna linia wpływa jedynie na próg. Jest to ostrożna reguła dla ostatniego żołnierza. Nie zakłada aktywacji ani trafienia. Nie cofa ruchu, który wcześniej wygrał własnym wynikiem.
6. Po wycenie także zachowany strzał przechodzi końcową kontrolę Ready. Sprawdzamy bieżący rozkaz gracza, właściciela, koszt i legalność. Kolejna akcja wymaga nowej decyzji. Odczyt nie zmienia AP, położenia ani zachowania AI.

## Dane kontrolne

Dla 3 HP bez ochrony i pierwszych obrażeń 2–3 z szansą 25% na dodatkowy punkt próg związania ostatniego żołnierza wynosi 58,5. Po ruchu przeciwnika wynosi 35,1. W testach przyjęto 2 AP, koszt jednego AP za ruch oraz zachowaną linię. Wymagana poprawa wynosi co najmniej 8 i co najmniej 35%.

| Ryzyko zwykłe | Po uwzględnieniu kontroli | Wynik porównania |
| --- | --- | --- |
| 60 → 15 | 60 → 58,5 | Zbyt mała poprawa bezwzględna. |
| 45 → 15 | 45 → 35,1 | Poprawa względna poniżej 35%. |
| 60 → 15 | 60 → 35,1 | Uniknięto śmiertelnego strzału, pozostała możliwość związania po ruchu. |
| 15 → 15 | 58,5 → 15 | Uniknięto śmiertelnego strzału i ograniczono groźbę związania. Ruch zyskuje pierwszeństwo. |

To warianty kontrolne. D47 służy też do osobnej próby odrzucenia drogi na polu pośrednim. Nie znamy historycznego źródła tego weta ani efektu niewykonanych akcji.

## Raport

Znacznik `last_soldier` może trafić do raportu po `chosen`. Analizator łączy go z numerem decyzji i jej historią `route_history`. W JSON pole `last_soldier` opisuje wynik porównania. Rzeczywisty rozkaz i jego skutki wymagają oddzielnych dowodów.

- `pull_gate` przyjmuje `route` po nieudanej kontroli trasy, `unavailable` przy braku wspólnego odczytu, `incomplete` po przerwaniu odczytu lub `priced` po ocenie obu pól.
- `stop_step` liczy od zera na początku ścieżki. Wartość −1 oznacza brak konkretnego pola. `stop_source` podaje źródło nowej ekspozycji lub 0 przy braku danych. Niewyliczone ryzyko ma wartość −1 i w JSON trafia jako null. `risk_peak` opisuje zwykłą ekspozycję w drodze.
- `price_before` oraz `price_after` zawierają zwykłe ryzyko, zastosowany próg, ID przeciwnika i zdolności, linię, możliwość lądowania bez ruchu i po ruchu oraz dane pierwszych obrażeń z v149. `not_checked` w pozycji po ruchu oznacza pominięcie prognozy. `unconfirmed` oznacza, że prognoza nie potwierdziła wariantu lądowania. Szczegóły skanowania wskazanej propozycji zawiera `pull_geometry`, jeśli jest dostępne. Analizator ponownie liczy oba progi i maksimum. `bind_reply` wskazuje odrębne źródło możliwego związania lub 0. `bind_remains` wyjaśnia weto po uniknięciu śmiertelnej odpowiedzi.

## Wspólna próba po zakończeniu kolejki

Skompilować na Windows wyznaczoną przez LEAD wersję zawierającą v152. W WOTC na Dowódcy, z pełnym wywiadem i kodami wyłączonymi przed autoplay, odtworzyć odpowiednik D47. Porównać 3 HP, 2 AP i dwóch przeciwników z wariantami linii dostępnej od razu, po zmianie pozycji i zasłoniętej. Sprawdzić nową ekspozycję po drodze, ograniczenie przyciągnięcia po odejściu, brak zdolności przeciwnika i obecność drugiego żołnierza. Porównać identyfikatory, historię, składniki ryzyka, powód odrzucenia, wybrany legalny rozkaz i odpowiedź AI. Testy fragmentów UnrealScript z atrapami wywołań natywnych nie sprawdzają kompilacji ani zachowania silnika.
