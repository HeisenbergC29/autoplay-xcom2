# #554 · Krótkie dojście zamiast kolejnego czuwania

## Gas Station, S9 w v141

W D31–32, D34–35, D37–38 i D40 po czuwaniu nie nastąpił strzał. Po D41 grenadier zareagował. Brak strzału sam w sobie nie przesądza o jakości decyzji. Grenadier 63486 przesunął się w D33 i D36, specjalista 63468 w D39.

| Specjalista, 2 AP | Ryzyko początku głównej trasy | Osobne porównanie krótkiego dojścia z czuwaniem za 2 |
| --- | --- | --- |
| D31, H1005 | Q2897, 1,8717 → 19,6233 | brak rozstrzygających danych |
| D34, H1067 | Q3104, 2,2366 → 58,6975 | Q3102, postęp 1,6973, odrzucono z powodu narażenia |
| D37, H1129 | Q3313, 5,1477 → 67,1592 | Q3311, postęp 1,8079, odrzucono z powodu narażenia |

W Q3102 i Q3311 odczyty obu linii wynosiły zero. Wartości ryzyka w drugiej kolumnie dotyczą innej próby. Starszy raport nie pozwala ustalić, czy istniało bezpieczne obejście. Zatrzymania Sweep w S5 i S7 pozostają osobnym tematem.

## Kontrola na v161

W tests/test_overwatch_progress.py w konfiguracji RepeatProgress użyto wzoru APX_MissionPlanner.TileDistance z połową różnicy wysokości. Start (1,2), cel (6,3), wszystkie pola na poziomie 0. Koszt ruchu 4, minimum 4, czuwanie 2, pamięć 0, ryzyko w punkcie wyjścia i na pośrednich polach 1. Linie ognia zasłonięte.

| Koniec | Pośrednie pola | Ryzyko końca | Ocena ustawienia |
| --- | --- | --- | --- |
| (4,1) | (2,2), (3,2) | 8 | 0 |
| (4,2) | (2,2), (3,2) | 8 | 0 |
| (4,3) | (2,2), (3,2) | 8 | 0 |
| (4,4) | (2,2), (3,3) | 8 | 0 |
| (4,5) | (2,3), (3,4) | 1 | 2 |

Końce (4,1) i (4,5) skracają odległość o tyle samo, √26 − √8 ≈ 2,270592. Przy limicie czterech tras w 60 ze 120 kolejności wygrywał ruch do (4,5) za 7,811777, w pozostałych 60 czuwanie. Każda próba budowała cztery trasy. To kontrolowane dane wejściowe.

## WOTC SDK

X2ReachableTilesCache.uc udostępnia GetCacheOriginAndMaxCost (68), BuildPathToTile (75), GetPathCostToTile (78) i GetAllPathableTiles (94). Odczyt listy nie potwierdza bezpieczeństwa ścieżki. XComGameState_Player.uc przechowuje PlayerTurnCount (31). Indeks historii decyzji nie zastępuje numeru tury gracza.

## Reguła v162

Porównanie dotyczy żołnierza, któremu w poprzedniej turze potwierdzono przyjętą, niewykorzystaną rezerwę. APX_RoutineOverwatchEvidence.HadSilentOrder sprawdza jego ID, gracza, granicę tury, zgodność historii oraz brak nowej oczekującej rezerwy. Wznowienie przez OFF i ON nie daje dowodu kolejnej tury. Reakcja partnera nie rozstrzyga o tej osobie.

W APX_Controller.CompareRepeatOverwatch i APX_MissionPlanner.ChooseRepeatOverwatchMove pozostają pierwszeństwo pilnych działań, ochrona uzasadnionego oczekiwania, aktualna linia strzału i szukanie osłoniętej linii. Próba krótkiego postępu wymaga własnego nieudanego zapytania Sweep tego żołnierza po wcześniejszym działaniu oddziału. Nie uruchamia ponownie wyszukiwania przed zatrzymaniem.

1. Z tej samej próbki do 24 pól planista zachowuje różne końce skracające odległość do celu o przynajmniej jedno pole. RankRepeatSteps wybiera pierwsze cztery w kolejności postępu. Dopiero przy równym postępie porównuje istniejącą ocenę SquadPositionScore. Ta ocena uwzględnia m.in. oddalenie od wsparcia, zbyt mały odstęp i ryzyko wspólnego rażenia. Przy równej ocenie mniejsze X, następnie Y i Z rozstrzygają remis.
2. RepeatSupport zapisuje odczyt tylko na czas tej decyzji, także przy wartości zerowej lub ujemnej. Sprawdza ustawienie dla remisujących pól konkurujących o pierwsze cztery miejsca i dla wycenianych tras. Przy dużej liczbie remisów oznacza to więcej odczytów ustawienia drużyny, najwyżej po jednym na kandydata i jeden dla początku. Nie zmienia ogólnego sortowania pozostałych ruchów.
3. Nadal obowiązują najwyżej cztery próby budowy tras do trzech kroków. Wspólne limity mogą zmniejszyć ich liczbę. Potwierdzenie kosztu jednego ruchu, dostępnych AP na reakcję, kontaktu, zagrożeń na każdym kroku, maksymalnego narażenia i ograniczeń wsparcia pozostaje konieczne. Ocena ustawienia użyta do rozstrzygnięcia remisu trafia do SweepLocalGain tylko raz. Przyrost musi osiągnąć wymagane minimum i przewyższać ocenę czuwania.
4. Przed wysłaniem krótkiego ruchu lub zachowanego czuwania kontroler ponownie sprawdza bieżący rozkaz, właściciela, gracza, historię, pauzę i OFF. Po ruchu nie ma zapisanego rozkazu czuwania. Następna decyzja korzysta ze stanu po odpowiedzi gry. Przeciwnicy pozostają pod kontrolą AI gry.

Wynik jest stabilny dla tego samego zestawu kandydatów i dostępnych danych. Pierwsze 24 pola nadal wyznacza lista gry. Pominięta trasa może być bezpieczna nawet wtedy, gdy cztery lepiej ocenione końce okazały się niedostępne.

## Raport

Jeden odroczony wpis repeat_overwatch w v162 zawiera gracza, historię, jednostkę, zdolność, turę poprzedniej rezerwy, ocenę czuwania i wynik porównania. W gałęzi krótkiego postępu JSON i tekst pokazują dodatkowo następujące dane.

- steps oznacza liczbę różnych końców zakwalifikowanych do sprawdzenia postępu. checked obejmuje też próby zatrzymane na warunku linii. builds liczy próby budowy ścieżki, skipped pominięte końce. To liczby dla tej gałęzi, nie dla całej mapy.
- cut_tie oznacza remis postępu po obu stronach czwartego miejsca. cutoff podaje pole na czwartej pozycji w rankingu i jego ocenę ustawienia. destination oznacza koniec proponowanego ruchu. Mogą to być różne pola.
- Do czterech próbek step wskazuje sprawdzane końce i wyniki. step_lane_unknown oznacza brak jednoznacznego ustalenia linii, step_lane_not_clear wykrytą grupę, a qualified spełnienie warunków trasy i minimum punktowego. Odrzucenie podczas końcowej kontroli ruchu pozostaje osobnym powodem.
- matches_order porównuje niezależny wpis chosen z jednostką i polem ruchu misji albo jej zdolnością i celem własnym. Brak odpowiedzi pozostawia wartość nieustaloną. Wynik przyjęcia rozkazu i późniejsza reakcja wymagają odrębnych danych. Starsze nagrania nie otrzymują wyjaśnień wstecz.

## Kontrole i scenariusz do testu zbiorczego

Testy w tests/test_overwatch_progress.py i tests/test_repeat_overwatch.py wykonują fragmenty kodu planisty, historii i kontrolera ze sterowanymi odczytami gry. Obejmują kolejkę odroczoną i analizę raportów. W próbie z tabeli ruch do (4,5,0) wygrał 120/120 razy. Po przeniesieniu korzystnej oceny i niskiego ryzyka na (4,1,0) ruch w drugą stronę wygrał 120/120 razy. Wynik w obu przypadkach to 3 × (√26 − √8) + 2 − 0,25 × 4 ≈ 7,811777. Zagrożenie na drodze i brak bezpiecznego końca zachowały czuwanie.

Dodatkowa kontrola LEAD objęła 4800 porównań z niezależnym pełnym sortowaniem dla 0–24 kandydatów, w tym 2505 remisów na granicy czterech miejsc. Każdy wybór i oznaczenie remisu były zgodne. Po ponownej analizie dziewięciu starszych sesji z 676 decyzjami raporty tekstowe i JSON pozostały identyczne z v161.

**Windows WOTC i gra · NOT RUN.** Do [testu zbiorczego po wszystkich zadaniach](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794) użyć końcowego SHA wskazanego przez LEAD, samodzielnego moda i oficjalnych DLC. Sprawdzić kompilację i rewizję. W Gas Station bez kodów wczytać zapis sprzed niewykorzystanej rezerwy specjalisty. W następnej turze po ruchu partnera zestawić dostępne AP, broń i linie z próbą Sweep oraz wpisem repeat_overwatch. Przy remisie sprawdzić czwarte pole, weryfikację drogi i docelową pozycję z chosen. W wariancie bez bezpiecznego dojścia oczekiwane pozostaje legalne czuwanie. Sprawdzić decyzję po odpowiedzi gry, brak automatycznego drugiego rozkazu, pauzę, OFF i ponowne włączenie w tej samej historii, próbę bez rejestracji oraz zachowanie AI wroga. Warianty, które nie wystąpią, pozostają niezweryfikowane.
