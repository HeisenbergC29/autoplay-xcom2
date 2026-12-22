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

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past na Dowódcy, sprawdzić sytuację
ostatniego zdolnego do walki żołnierza z załadowaną bronią, możliwością
dobicia, zwykłą drogą odwrotu i co najmniej dwoma innymi widocznymi
napastnikami wręcz. Dla tej samej decyzji porównać wpisy `last_soldier`
i `last_soldier_melee` z możliwością dojścia przeciwników, pancerzem,
zdrowiem, tarczą, drogą, wybranym rozkazem i pozostałymi AP. Odnotować
działania przeciwników w kolejnej turze. Jeżeli sytuacja nie wystąpi,
próba pozostaje otwarta.
