# Szukanie utraconego kontaktu przez rannego

[Zadanie #340](https://github.com/HeisenbergC29/autoplay-xcom2/issues/340)

## Zasada wyboru od v81

Po utracie kontaktu cel nadal wyznacza ostatnia zaobserwowana pozycja.
Planer bada dla każdego żołnierza do 12 kroków jednej trasy w zasięgu
krótkiego ruchu. Wymaga pozostawienia AP, wsparcia oddziału i zgodności
każdego proponowanego skrócenia z przebiegiem drogi wyznaczonej przez grę.
Pomija odwiedzone końce ruchu. Sprawdza też ryzyko na polach przejściowych,
na których nie można się zatrzymać.

Przy pełnej wiedzy i dostępnym budżecie planer porównuje najwyższą
ekspozycję po drodze oraz ekspozycję na końcu z polem startowym. Wykorzystuje
wspólną ocenę zagrożenia, w tym zasięg ataku wręcz i możliwości przeciwników.
Szuka też pierwszego pola z nową linią widzenia od członka grupy, której
nie ma w pamięci niedawnych kontaktów. To prognoza z bieżącego ustawienia.
Nie przesądza o aktywacji grupy ani o wyborze przeciwnika.

W obrębie jednej trasy postęp i osłona konkurują z ryzykiem. Najlepszy
postój każdego żołnierza trafia do wspólnego porównania rozkazów. Ocena
ruchu zaczyna się od 20 i maleje wraz z ryzykiem, brakiem amunicji
i ciężkością ran. Jeśli to jedyny legalny rozkaz, sama korekta za szukanie
kontaktu zostawia go powyżej progu bezczynności. Dotychczasowe kontrole
zagrożeń i faktyczne koszty akcji nadal obowiązują.

W tej heurystyce ciężko ranny ma ubytek HP i najwyżej 2 HP lub mniej
niż 35% maksymalnego zdrowia. Przy jednym naboju w głównej broni z
magazynkiem większym niż jeden sprawdzamy legalne przeładowanie. Jeśli
zostanie zwykły AP, przeładowanie kosztem 1 AP otrzymuje 12 punktów,
a potwierdzone darmowe 21. Przy nieznanym koszcie obowiązuje dotychczasowa
ocena. Pusty magazynek zachowuje priorytet przeładowania. Aktywny licznik
lub zagrożenie celu ochrony cywilów zmniejsza wagę ryzyka ruchu o połowę.
Nawet wtedy przeładowanie może wygrać przy dużym zagrożeniu.

## Odczyt raportu

Znacznik `contact_search_candidate` opisuje propozycję żołnierza `unit`.
Przy wybranym ruchu `move_planner=contact_search` sprawdź też
`chosen.route_contact_assessment`, końcowe `score` i `accepted`.

| Pola | Znaczenie |
|---|---|
| `search_steps`, `probed_steps`, `legal_stops` | Długość proponowanego odcinka, liczba badanych kroków oraz dopuszczonych postojów |
| `hp`, `fragile`, `ammo`, `pressure` | Aktualne HP, ciężkie zranienie, naboje w głównej broni i presja celu |
| `risk_start`, `risk_peak`, `risk_end` | Ekspozycja na starcie, najwyższa od startu do wybranego postoju i końcowa |
| `other_group_step` | Pierwszy krok z przesłanką kontaktu z dodatkową grupą na całej badanej drodze. Gdy numer przekracza `search_steps`, propozycja kończy się wcześniej. Zero oznacza brak takiej obserwacji |
| `exposure_penalty`, `search_score` | Koszt ekspozycji i ocena propozycji przed dalszymi korektami kontrolera |

Wartość −1 w polu amunicji, ryzyka lub kroku dodatkowej grupy oznacza brak
pomiaru. Niepełna wiedza o trasie nie potwierdza bezpieczeństwa.
[Testy](../tests/test_wounded_contact_search.py) wykonują funkcje planera
i fragmenty wyboru rozkazu z podstawionymi ścieżkami, danymi gry i próbkami ryzyka.

## Próba Windows WOTC

1. Po utracie widoczności przeciwnika sprawdź żołnierza z niskim HP,
   dwoma AP i jednym nabojem. Zanotuj dostępność przeładowania
   oraz pozycję drugiego żołnierza zdolnego do ruchu.
2. Przy braku presji czasu porównaj krótsze dojście, otwarcie kontaktu
   z dodatkową grupą i drogę partnera. Sprawdź, jaki rozkaz faktycznie
   wygrał i czy po ruchu pozostała dostępna akcja.
3. Powtórz przy czynnym liczniku oraz bez partnera z legalną trasą.
   Sprawdź też pusty magazynek i brak legalnego przeładowania.
