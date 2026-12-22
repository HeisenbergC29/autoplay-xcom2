# Odwrót ostatniego żołnierza po porównaniu z dobiciem (#452)

## Przypadek kontrolny na v129

W próbie z kontrolowanymi danymi ostatni żołnierz ma 5 HP, 2 tarczy,
2 zwykłe AP i załadowaną broń. Może odejść z pola 10 przez 13 na 16
lub przejść na 11 i dobić cel na 12. Dalej stoją dwaj inni przeciwnicy
na polach 6 i 7. Obaj mają drogę do ciosu po 4 obrażenia na polu 11.
Po odwrocie żaden nie sięga pola 16.

W v129 wygrywa cios oceniony na 65 przy ruchu za 60. Powód w zapisie
to `keep_ranking`. Oba liczniki pojedynczych śmiertelnych odpowiedzi
wynoszą zero. Z [prognozy](experiment-450-melee-replies.pl.md) wynika,
że po ciosie grozi 11 obrażeń, po dobiciu zostaje 8, po odwrocie 0.
Są to skutki zwykłych trafień pod warunkiem, że wszystkie dojdą do skutku.

## Porównanie w v130

Dla tej samej decyzji `RankMelee` korzysta z gotowej prognozy. Sprawdza
maksymalne obrażenia po ruchu (`move`) i zakres po wyeliminowaniu celu
(`after_kill`). W tym drugim wariancie muszą pozostać co najmniej dwaj
napastnicy. Wszystkie zakresy muszą być kompletne. Górna granica po
odwrocie musi być niższa od zdrowia z tarczą oraz od dolnej granicy po
dobiciu. Tylko wtedy co najmniej jedna śmiertelna suma po dobiciu może
przeważyć na korzyść odwrotu.

* `escape_melee_sum` oznacza, że już dolna granica po dobiciu sięga HP
  z tarczą, jeśli wszyscy uwzględnieni napastnicy trafią.
* `escape_melee_risk` oznacza, że tylko część zakresu sięga tego progu.
  Z samych granic nie wyznaczamy prawdopodobieństwa śmierci.

Porównanie zachowuje dotychczasowe oceny obu akcji. Różnica na korzyść
ataku może wynosić najwyżej 12. Szczyt ekspozycji na trasie nie może
przekroczyć początkowej wartości. Na końcu ruchu spadek musi wynosić co
najmniej 8, a ekspozycja musi być mniejsza od oczekiwanej po ciosie.
Wciąż obowiązują sprawdzenie zagrożeń na całej trasie, ochrona pilnych
zadań i kontrola innych odpowiedzi oraz korzyści z przerwania powiązania.
Jeżeli wcześniejsza reguła wystarcza do wybrania odwrotu, zachowujemy jej
uzasadnienie.

## Wyniki na kontrolowanych danych

[Próby automatyczne](../tests/test_melee_retreat_v130.py) wykonują
metody UnrealScript przez adaptery testowe. Sprawdzenie zakresów używa
rzeczywistych obliczeń moda, a warstwa natywna ma kontrolowane dane.
Przy wariantach poniżej zmieniano warunki przypadku bazowego.

| Wariant | Wynik |
|---|---|
| Po dobiciu 8, po ruchu 0, zdrowie z tarczą 7 | Odwrót przez 13 na 16, wynik ruchu 60, `escape_melee_sum` |
| Po dobiciu 6–8, po ruchu 0 | Ten sam odwrót z powodem `escape_melee_risk` |
| Po dobiciu 6–8, po ruchu 6 | Zakresy się stykają. Brak wskazania do zmiany |
| Pancerz 1, po dobiciu dwa razy po 3 | Cios. Pozostaje zagrożenie za 6 |
| Po ciosie 8, po dobiciu 5 | Cios. Skuteczne dobicie usuwa śmiertelny zakres |
| Niepotwierdzona droga jednego z wrogów | Cios według pierwotnej oceny, prognoza niepełna |
| Na obu polach pozostaje 8 | Cios według pierwotnej oceny |
| Na końcu odwrotu grozi śmiertelny strzał | Cios mimo braku odpowiedzi wręcz na tym polu |
| Ekspozycja po drodze rośnie do 61 przy początkowej 60 | Cios |
| Dobiciem można uwolnić sojusznika albo obowiązuje priorytet misji | Bez zmiany pierwotnego wyboru |
| Odmowa przy ponownym sprawdzeniu ruchu lub ciosu | Wycofanie rekomendacji, `recheck_failed` |
| Historia zmienia się podczas porównania | Rezygnacja z wydania rozkazu w tym przebiegu |

Przy załadowanej broni sprawdzamy ponownie ruch i cios bez żądania
przeładowania. Przy pustej broni i dwóch możliwych kolejnościach płatne
przeładowanie może nastąpić po ruchu. Zweryfikowane bezpłatne przeładowanie
może być pierwsze (`reload_first`). Gdy porównanie wymaga przeładowania,
odmowa przy ponownym sprawdzeniu nadal blokuje zmianę. Kontroler wybiera
jeden rozkaz. Każda dalsza akcja wymaga nowej decyzji. Wyłączenie
rejestratora nie zmienia wyboru. Porównanie ze strzałem z bieżącego pola
pozostaje w części 4B.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past na Dowódcy, sprawdzić sytuację
ostatniego zdolnego do walki żołnierza z załadowaną bronią, możliwością
dobicia, zwykłą drogą odwrotu i co najmniej dwoma innymi widocznymi
napastnikami wręcz. Dla tej samej decyzji porównać wpisy `last_soldier`
i `last_soldier_melee` z możliwością dojścia przeciwników, pancerzem,
zdrowiem, tarczą, drogą, wybranym rozkazem i pozostałymi AP. Odnotować
działania przeciwników w kolejnej turze. Jeżeli sytuacja nie wystąpi,
próba pozostaje otwarta.
