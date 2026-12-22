# Ostatni żołnierz i dobicie z miejsca (#456)

## Punkt odniesienia

Na bazie v131 (`99f25deab6a9906c9f76248f75a3f28c664f3d25`) adapter kontrolera
odtwarza przypadek z [#456](https://github.com/HeisenbergC29/autoplay-xcom2/issues/456).
Ostatni żołnierz na polu 10 ma 5 HP, 2 tarczy i 2 AP. Może zaatakować cel 50
na polu 5 strzałem 120 z miejsca (64 pkt) lub ciosem 40 z dojściem na 6 (65 pkt).
Oba ataki kończą turę. Dla 5 HP celu podglądy dają 5–7 obrażeń i szansę
eliminacji 1. Po usunięciu celu pozostają dwaj przeciwnicy na 1 i 2.
Ich zwykłe trafienia dają łącznie 8 obrażeń na polu 6 oraz 0 na polu 10.

| Wariant kontrolowany | Decyzja v131 |
| --- | --- |
| Odwrót przez 13 na 16 za 60 pkt, szczyt ryzyka na drodze 21 lub 16 | Cios za 65 |
| Brak propozycji ruchu | Cios za 65 |
| Układ #452, po eliminacji celu na obu polach ataku grozi 8, po odwrocie 0 | Odwrót za 60 |

Wszystkie cztery układy sprawdzono przy indeksie celu 0 i 1 oraz z rejestratorem
włączonym i wyłączonym (16 wariantów). Oferty, trasy i oceny są danymi testowymi.
Prognoza sumuje zwykłe trafienia. Nie przewiduje wyboru przeciwnika ani wyniku losowania.

## Wynik kontrolera w v132

W [teście kontrolera](../tests/test_standing_finisher_v132.py) w pierwszych
trzech układach wygrywa strzał 120 za 64 pkt (12 wariantów). W układzie #452
pozostaje odwrót za 60 (4 warianty). Adapter sprawdza końcową akcję, indeks
i pojedyncze wywołanie przekazania strzału na atrapie gry. Nie uruchamia silnika.

Zmiana dotyczy zwycięskiego ciosu z dojściem. Obie akcje muszą zużywać
pozostałe AP. Strzał w ten sam cel musi mieć co najmniej taką samą szansę
dobicia i minimum 50% według wspólnego podglądu obrażeń. Zachowujemy wynik
planera z jedną korektą otwarcia. Dopuszczalna różnica wynosi do 12 pkt.
Priorytety misji, aktywne powiązania i wcześniej uzasadniony odwrót zachowują
pierwszeństwo. Brak propozycji ruchu dopuszcza porównanie ataków. Odrzucona
przez kontroler trasa go nie otwiera.

Po usunięciu celu na końcu dojścia muszą zagrażać co najmniej dwaj inni
napastnicy, a górna granica sumy musi sięgać HP z tarczą. Na starcie górna
granica musi być niższa od obu progów, czyli HP z tarczą i dolnej granicy
po dojściu. Przy szansie poniżej 100% uwzględniamy także odpowiedź celu
na polu startowym. Niepełna prognoza, przeciwnik z możliwością strzału,
większa ekspozycja na starcie, wybuch lub szkodliwe pole blokują zamianę.
Prognoza obejmuje zwykłe ataki wręcz widocznych wrogów. Nie potwierdza ich
gotowości ani dostępności wszystkich specjalnych zdolności.

W `mission-report-v132` znacznik `last_soldier` podaje powód
`safer_standing_finish`, szansę po ponownym odczycie `standing_finish`
i ocenę `standing_score`. W `last_soldier_melee` pola `origin` i
`origin_after_kill` zawierają zakres przed i po eliminacji celu w kolejności
minimum, maksimum, liczba napastników, braki, poziom zagrożenia.
`move=unavailable` oznacza brak drogi. Wysłanie rozkazu potwierdza dopiero
wpis `chosen`. Analizator wyposażenia nadal przyjmuje również v125–v131.

## Wspólna próba w grze

W Blast from the Past na Dowódcy sprawdzić ostatniego żołnierza z załadowaną
bronią i legalnym ciosem z dojściem w ten sam cel, przy co najmniej dwóch innych
zagrożeniach wręcz. Porównać pole startu, koniec dojścia, szanse dobicia, wydany
rozkaz oraz odpowiedź wrogów. Osobno sprawdzić układ, w którym pozostanie na
miejscu po dobiciu nadal grozi śmiercią i dostępny jest odwrót.
Kompilacja w Windows WOTC SDK i próba w grze pozostają do wykonania.
