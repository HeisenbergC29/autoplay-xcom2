# Dodatkowe podejście przy małym zapasie cywilów (#430)

W Terror Bar na Dowódcy w v111 dwie decyzje w turze 7 (48 i 49) dotyczyły tej samej historii 1419. Przy wymaganych sześciu cywilach gra wykazała siedmiu dostępnych i zero uratowanych. Pięć osób z 2 AP wykorzystało 20 z 24 prób podejścia. Nie wybrano drogi. Raport nie rozstrzyga, czy istniało inne bezpieczne pole. Później gra potwierdziła dwa ratunki. Zakończenie walki z czterema nadal żywymi cywilami poza tą grupą wystarczyło do zaliczenia celu.

## Co sprawdza v120

Zapas to liczba uratowanych plus liczba nadal dostępnych według licznika gry minus liczba wymagana. Dziewięć widocznych znaczników w decyzji 48 nie zmieniało tego, że licznik pokazywał siedem dostępnych osób. Nowa próba wymaga otwartego celu i zapasu 0 lub 1. Przy nieznanym liczniku, wyniku poniżej wymaganego minimum, wykonanym celu lub większym zapasie pozostaje zwykłe porównanie.

1. Najpierw każdy żołnierz ma dotychczasową szansę dojścia do dwóch najbliższych widocznych cywilów, bezpośrednio lub do połowy drogi. Kontroler zachowuje dla danej osoby końce sprawdzonych tras. Jeśli dostępne jest zwykłe podejście, nie szuka kolejnego. Pomija też dodatkowy ruch przy pilnym leczeniu, ratowaniu żołnierza, gotowej interakcji z celem lub ocenie co najmniej 107, której nie przekroczy podejście.
2. Po zakończeniu zwykłych prób całej drużyny można wydać najwyżej cztery pozostałe próby ze wspólnej puli 24. Kontroler zapamiętuje do sześciu osób w kolejności przeglądu. Jedna osoba może wykorzystać najwyżej jedną dodatkową próbę. Każde pobranie niebieskiej listy z `X2ReachableTilesCache.GetAllPathableTiles` kosztuje próbę, nawet gdy lista jest pusta. Przy czterech wolnych próbach i pięciu kwalifikujących się osobach ostatnia może nie otrzymać dodatkowej próby. Zwykłe próby ma już za sobą.
3. Planer przegląda do 24 równomiernie rozłożonych indeksów jednej listy dla każdego z dwóch najbliższych znaczników. Odrzuca wcześniej sprawdzane pola tego żołnierza. Odległość i położenie względem promienia ratunku wyznaczają jedno pole do weryfikacji. Dopiero gra podaje koszt i trasę. Sprawdzane są też kroki pośrednie, wsparcie, ukrycie, ekspozycja, niebezpieczne pola, wybuchowe osłony i zapowiedziane detonacje. Niepewny zasięg opóźnionego efektu wyklucza dodatkową drogę. Planer może przeoczyć dobre wyjście poza próbką lub gdy wybrane geometrycznie pole odpadnie w kolejnej kontroli.
4. Najlepsza zaakceptowana droga konkuruje z bieżącym planem, w tym z legalnym atakiem i leczeniem. Przybliżenie się do cywila bez wejścia w promień nie korzysta z pierwszeństwa pilnego ratunku przed wyjściem ze strefy detonacji. Ostateczny rozkaz przechodzi przez istniejący kontroler. Zmiana historii, wymiana klatki lub wyłączenie sterowania w czasie próby unieważnia porównanie. Ponowne włączenie w tej samej klatce nie odnawia dodatkowej puli.

## Jak czytać `civilian_choice`

| Pole przy zapasie 0 lub 1 | Znaczenie |
|---|---|
| `approach_kind` | Najlepsza oceniona propozycja to `progress` (zbliżenie), `ring` (prognozowane wejście w promień) lub `none` (brak drogi). |
| `alternate_probes` | Ile z 24 prób zużyto po zakończeniu pierwszego przeglądu. Końcowy `probes_left` uwzględnia już ten koszt. |
| `alternate_reason` | Rodzaj najlepszej sprawdzonej dodatkowej drogi, ostatnia przyczyna odrzucenia lub powód pominięcia, np. `ordinary_available`, `priority`, `budget`, `unchanged_frame`. |
| `alternate_choice` | Wynik porównania z bieżącym planem. `skipped` oznacza brak dodatkowej próby, `rejected` brak zaakceptowanej drogi, `kept_plan` zachowanie lepszego planu, `heal` wybór leczenia, `move` wybór drogi. |

Wybór na tym etapie może jeszcze zmienić późniejsze porównanie pilnych działań. Wykonanie rozkazu należy sprawdzić w `chosen` i `result`. Dopiero zdarzenie gry potwierdza ratunek. Prognoza nie zmienia licznika ani punktacji.

## Testy automatyczne

`tests/test_civilian_rescue_choice.py` wykonuje fragmenty planera i kontrolera z podstawionymi danymi gry. Obejmuje pięciu żołnierzy, dostępność drogi dopiero w czwartej dodatkowej próbie, zwykły ratunek ostatniego żołnierza, wyczerpanie puli przez sześć osób, koszt i ryzyko, zagrożenia po drodze, brak wyjścia, zmianę stanu i ponowne włączenie. W wariancie 2 + 4 legalna pewna eliminacja ostatniego przeciwnika ma pierwszeństwo. Po wycofaniu oferty ataku pozostaje bezpieczna droga do cywila. To kontrolowane warianty, bez odtwarzania natywnego przebiegu misji.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Terror Bar na Dowódcy zapisać przebieg od początku misji. Odszukać w `civilian_choice` decyzje, gdy suma uratowanych i dostępnych przekracza wymagane minimum o jeden albo jest mu równa.
2. Przy braku zwykłej drogi sprawdzić wynik dodatkowej próby, wykonawcę, koszt ruchu, zagrożenia po drodze oraz ewentualny rozkaz. Oddzielić postęp w stronę cywila, wejście w promień ratunku i zdarzenie `civilian_rescued` potwierdzone przez grę.
3. Gdy możliwy jest ratunek lub legalny atak kończący walkę, zestawić ich ocenę z wybranym planem. Sprawdzić stan obu celów misji po eliminacji ostatniego wroga. Brak bezpiecznej drogi nie może wymusić ruchu.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**. Przypadki niewystępujące w rozgrywce pozostają niesprawdzone.
