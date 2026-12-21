# Trzecie krótkie podejście w Sweep (#448)

## Przypadek kontrolny

Po utracie kontaktu pozostał cel Sweep. Żołnierz ma 2 AP i stoi
na (0,0). Zapytania o drogi do (11,0) i (120,0) zwróciły `false`.
Wśród 95 różnych pól umieszczamy trzy podejścia na pozycjach
1, 3 i 5, licząc od zera. Pozostałe 92 pola leżą po stronie x ≤ 0
w zasięgu 9 pól. Próbka 48 pozycji obejmuje parzyste indeksy.
Wszystkie trzy podejścia są więc widoczne dopiero w lukach.

| Pole | Warunki | Wybór do oceny w v127 |
|---|---|---|
| (1,0) | zagrożone | tak |
| (1,−1) | zagrożone | tak |
| (1,1) | pamięć ruchu potwierdza bezpieczną drogę za 1 AP | brak miejsca |

W v127 wpis zawiera `progress:46`, `hazard:2` i zero prób budowy drogi.
Dla wszystkich sześciu kolejności i ośmiu układów zagrożeń v127
znajduje 36 z 42 dostępnych wyjść. Przy tych samych podejściach
na pozycjach 0, 2 i 4 wykorzystuje 42 z 42. To dane syntetyczne.
Kolejność pól zwracanych przez grę i przyczyna zatrzymania w Gas
Station w v125 pozostają nieustalone.

## Zasada wyboru

Zachowujemy pierwsze dwa wstawienia z [v127](experiment-446-sweep-short-progress.pl.md).
Trzecie może trafić wyłącznie w miejsce duplikatu lub pola z postępem
do pół pola włącznie. Musi pochodzić z już odczytanych współrzędnych
i zmniejszać odległość do celu o więcej niż pół, ale mniej niż jedno
pole. Łącznie wolno zastąpić najwyżej jedną czwartą próbki żołnierza.
Przy 11 pozycjach zostają najwyżej dwa wstawienia, przy 12 możliwe są trzy.

Pole przechodzi tę samą ocenę kosztu, ryzyka, wsparcia i pamięci
powrotów. Droga wymaga sprawdzenia wszystkich kroków oraz dostępności
AP. Zwykła droga któregokolwiek żołnierza ma pierwszeństwo.
Budżet drużyny wynosi nadal 48 pozycji i 6 prób budowy drogi.

## Kontrola automatyczna v128

[Test kontrolera](../tests/test_sweep_third_diagonal_v128.py) wykonuje
metody planera i fragment decyzji przed zatrzymaniem. Pamięć ruchu
i odczyty gry mają kontrolowane odpowiedzi. Dla przykładu z tabeli
oczekujemy 45 odrzuceń za postęp, dwóch za zagrożenie i jednej
kandydatury. Zapis powinien zawierać `sweep_short_ends=hazard,hazard,ranked`
oraz jedną próbę budowy drogi.

| Układ | Ruchy v127 | Ruchy v128 | Zatrzymania v128 przy braku wyjścia |
|---|---:|---:|---:|
| Trzy kierunki w próbce | 42/42 | 42/42 | 6/6 |
| Trzy kierunki w lukach | 36/42 | 42/42 | 6/6 |
| Ośmiu sąsiadów w lukach, powtarzające się pozostałe pola | 192/224 | 224/224 | 32/32 |

Sprawdzamy też zagrożenie na kroku pośrednim, dostępność AP, karę
powrotu, zwykłą drogę innego wykonawcy i ponowne włączenie w tej samej
historii. [Próba rejestratora](../tests/test_sweep_endpoints_v126.py)
obejmuje trzy etykiety, zapis przez kolejkę oraz odczyt przez analizator.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past, Gas Station na Dowódcy
obserwować utratę kontaktu przy celu Sweep i żołnierzu z 2 AP.
W miarę możliwości uwzględnić drugiego żołnierza ze zwykłą trasą.
W zapisie `sweep_stop_alternative` sprawdzić, czy przy
`sweep_short_sampled=3` są trzy wyniki `sweep_short_ends` w kolejności
próbki. Suma odrzuceń i `sweep_ranked` powinna dać
`sweep_local_sampled`. Liczba prób dla wstawionych pól
(`sweep_short_probes`) nie może przekraczać `sweep_local_probes`.
Przy `route_source=sweep_stop_step` potwierdzić wykonany rozkaz,
faktyczną drogę i pozostałe AP. Przy zatrzymaniu sprawdzić przyczynę
i brak ponowienia po OFF/ON bez zmiany historii. Brak sytuacji z trzema
wstawieniami pozostawia ten wariant do potwierdzenia w grze.
