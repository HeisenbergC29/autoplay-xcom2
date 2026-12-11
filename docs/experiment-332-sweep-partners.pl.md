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

## Wybór wykonawcy

Kontroler przechowuje do sześciu różnych żołnierzy w obrębie jednej
decyzji. Zachowuje właściciela pierwszej próby. Dołącza osoby, dla
których natywne zapytanie o to samo pole docelowe zwróciło fałsz.
Właściciel sprawdza jeszcze jeden cel. Jeżeli znalazł przejście,
zachowuje poprzednią ścieżkę wykonania. Wadliwy wynik A* lub
odrzucona poprawna ścieżka nie uprawniają do lokalnego obejścia.

Dwa faktyczne niepowodzenia A* do różnych celów u pierwszego
żołnierza pozwalają sprawdzić krótkie podejścia. Kolejny żołnierz
musi samodzielnie potwierdzić ten sam drugi cel na podstawie
dostępnych mu danych. Używa obu celów wyłącznie do pomiaru postępu.
Pole `sweep_query=shared_goal` oznacza użycie wspólnego celu bez
kolejnego zapytania A*. Brak potwierdzenia daje
`sweep_local_partner_goal_unconfirmed`.

Planer dzieli pozostałą liczbę próbek i prób ścieżki przez liczbę
żołnierzy czekających na sprawdzenie wraz z aktualnym. Odlicza tylko
wykorzystaną część. Przy trzech żołnierzach pierwszy dostaje do 16
próbek i dwóch ścieżek. Przy jednym ma do dyspozycji pełne 48 i 6.
Limity dotyczą pracy planera. Każdy sprawdzany wykonawca może
potrzebować osobnego odczytu listy osiągalnych pól z gry.

Pierwsza zaakceptowana droga kończy poszukiwanie. Kontroler przekazuje
jej właściciela i jego pierwotny cel do zwykłego wykonania ruchu. Dla
tej osoby obowiązują jej własne odwiedzone pola, początek ścieżki,
pozostałe AP i kontrola zagrożeń na każdym kroku. Wpisy
`sweep_stop_alternative` zawierają liczniki `sweep_samples_left` i
`sweep_probes_left` po danej próbie. Jeżeli żadna ścieżka nie przejdzie
kontroli, pozostaje zatrzymanie z diagnostyką.

## Weryfikacja

Testy w `tests/test_map_sweep_fallback_v57.py` wykonują przetłumaczone
ciała metod UnrealScript i fragment wyboru w `MakeDecision`. Obiekty
gry, pozycje, wyznaczanie dróg i widoczność zapewniają kontrolowane
dane testowe. Sprawdzamy wybór drugiego żołnierza, odrębne klucze
pamięci, zablokowanie wszystkich tras, limity, brak AP, utratę
uprawnienia do celu, zagrożenie na kroku, zmianę klatki i ręczne OFF.

Po integracji skompilować wspólną paczkę Windows WOTC. W misji z
jedynym pozostałym celem Sweep i co najmniej dwiema osobami z dwoma
AP sprawdzić wpisy dla tej samej klatki. Przy `shared_goal` porównać
wykonawcę i końcowe pole z przyjętym ruchem. Jeden AP powinien
pozostać. Sprawdzić sumę próbek i prób ścieżki oraz brak ponownej
próby po OFF i ON bez zmiany klatki. Brak podwójnego niepowodzenia
A* pozostawia scenariusz do sprawdzenia.
