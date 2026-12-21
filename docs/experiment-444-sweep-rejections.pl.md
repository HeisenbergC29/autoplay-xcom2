# Odrzucenie pól przed budową drogi w Sweep (#444)

W v125 po utracie kontaktu pozostała jedna jednostka z 2 AP. W próbie
lokalnej wszystkie 48 pozycji, w tym dwie dodane na krótkie podejścia,
odpadło przed pierwszym zapytaniem o budowę drogi. Dwa różne przypadki
kontrolne, za mały zysk i za duży koszt, dawały takie samo
`sweep_short_outcome=endpoint_rejected`. Z samego wyniku v125 nie da
się odtworzyć konkretnego powodu.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past, Gas Station na Dowódcy sprawdzić
utratę kontaktu, gdy pozostał cel Sweep i ostatni żołnierz ma 2 AP.
W `sweep_stop_alternative` porównać liczbę pozycji w próbce, pierwsze powody
odrzucenia, liczbę kandydatów w rankingu i liczbę rzeczywiście sprawdzonych
ścieżek. Przy ponownym włączeniu w tej samej historii sprawdzić, czy
kontroler zachował blokadę ponowienia. Decyzję o ruchu i jej wykonanie
trzeba potwierdzić osobno. Pełny przebieg z kilkoma żołnierzami opisuje
[próba krótkich podejść](experiment-428-short-sweep-approach.pl.md).
