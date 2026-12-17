# Dodatkowe podejście przy małym zapasie cywilów (#430)

W Terror Bar na Dowódcy w v111 dwie decyzje w turze 7 (48 i 49) dotyczyły tej samej historii 1419. Przy wymaganych sześciu cywilach gra wykazała siedmiu dostępnych i zero uratowanych. Pięć osób z 2 AP wykorzystało 20 z 24 prób podejścia. Nie wybrano drogi. Raport nie rozstrzyga, czy istniało inne bezpieczne pole. Później gra potwierdziła dwa ratunki. Zakończenie walki z czterema nadal żywymi cywilami poza tą grupą wystarczyło do zaliczenia celu.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Terror Bar na Dowódcy zapisać przebieg od początku misji. Odszukać w `civilian_choice` decyzje, gdy suma uratowanych i dostępnych przekracza wymagane minimum o jeden albo jest mu równa.
2. Przy braku zwykłej drogi sprawdzić wynik dodatkowej próby, wykonawcę, koszt ruchu, zagrożenia po drodze oraz ewentualny rozkaz. Oddzielić postęp w stronę cywila, wejście w promień ratunku i zdarzenie `civilian_rescued` potwierdzone przez grę.
3. Gdy możliwy jest ratunek lub legalny atak kończący walkę, zestawić ich ocenę z wybranym planem. Sprawdzić stan obu celów misji po eliminacji ostatniego wroga. Brak bezpiecznej drogi nie może wymusić ruchu.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**. Przypadki niewystępujące w rozgrywce pozostają niesprawdzone.
