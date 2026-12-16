# Ostatnia możliwość opuszczenia strefy detonacji (#426)

W Trainyard v111 na Dowódcy strzelec w decyzji 132 miał 3 HP, bez tarczy, i 2 AP. Nominalne obrażenia na jego polu wynosiły 5,62. Po strzale z pistoletu pozostało 0 AP. Psi Bomb zabiła strzelca. Z zapisu nie wynika, czy istniało inne bezpieczne wyjście.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Trainyard włączyć zapis przed oznaczeniem pól przez Psi Bomb. Dla każdej oznaczonej jednostki powiązać decyzję z bieżącym HP, tarczą, AP i prognozą obrażeń.
2. Po odrzuceniu zwykłej i zapamiętanej drogi sprawdzić, czy dodatkowa próba poprzedza rozkaz odbierający ostatnią możliwość ruchu. Powiązać wpis `detonation_choice` z wybranym rozkazem oraz potwierdzonym wynikiem gry.
3. Przy braku drogi sprawdzić brak powtórzeń i zatrzymania z powodu samej odmowy. Przy poprawnej drodze porównać pole docelowe ze wszystkimi oznaczeniami i zasięgiem aktywnych wybuchów. Oddzielnie sprawdzić przeładowanie z zachowanym ruchem i pilny ratunek.

Warianty, które nie wystąpią, pozostają niesprawdzone. Kompilacja Windows WOTC i gra **NOT RUN**.
