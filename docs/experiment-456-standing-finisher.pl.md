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

## Wspólna próba w grze

W Blast from the Past na Dowódcy sprawdzić ostatniego żołnierza z załadowaną
bronią i legalnym ciosem z dojściem w ten sam cel, przy co najmniej dwóch innych
zagrożeniach wręcz. Porównać pole startu, koniec dojścia, szanse dobicia, wydany
rozkaz oraz odpowiedź wrogów. Osobno sprawdzić układ, w którym pozostanie na
miejscu po dobiciu nadal grozi śmiercią i dostępny jest odwrót.
Kompilacja w Windows WOTC SDK i próba w grze pozostają do wykonania.
