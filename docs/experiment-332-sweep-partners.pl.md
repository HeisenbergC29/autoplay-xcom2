# Wspólne szukanie obejścia przy celu Sweep

[Zadanie #332](https://github.com/HeisenbergC29/autoplay-xcom2/issues/332) rozwija
[próbę lokalnego kroku #290](experiment-290-local-sweep-stop.pl.md).
Wersja bazowa to `d1ef1b2bec8b51a3b7b38b5bc41610a2a3afce29`.

## Hipoteza i próba

Gdy dwóch żołnierzy nie może wyznaczyć trasy do tego samego celu,
tylko jeden z nich może mieć bezpieczne przejście w zasięgu pierwszego
punktu akcji. Sprawdzamy ten przypadek w kontrolowanej geometrii.
Dla porównania zamykamy przejście także drugiemu żołnierzowi
i sprawdzamy, czy automat zachowuje powód zatrzymania.

Na całą drużynę przypada najwyżej jedno dodatkowe zapytanie A*,
48 lokalnych próbek pól i sześć lokalnych prób ścieżki na klatkę.
Powtórne włączenie w tej samej klatce nie odnawia limitów.
Dodatkowe próby korzystają z pozostałych limitów widoczności i osłon.
