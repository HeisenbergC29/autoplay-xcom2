# Odrzucenie pól przed budową drogi w Sweep (#444)

W v125 po utracie kontaktu pozostała jedna jednostka z 2 AP. W próbie
lokalnej wszystkie 48 pozycji, w tym dwie dodane na krótkie podejścia,
odpadło przed pierwszym zapytaniem o budowę drogi. Dwa różne przypadki
kontrolne, za mały zysk i za duży koszt, dawały takie samo
`sweep_short_outcome=endpoint_rejected`. Z samego wyniku v125 nie da
się odtworzyć konkretnego powodu.

## Jak czytać wpis v126

Po zbadaniu co najmniej jednej pozycji planer dopisuje trzy informacje
do istniejącego wpisu `sweep_stop_alternative` dla danego żołnierza.

* `sweep_reject` podaje liczbę pozycji odrzuconych na każdym etapie.
  Jedna pozycja trafia tylko do pierwszej pasującej kategorii.
* `sweep_ranked` to liczba pól dopuszczonych do rankingu przed sprawdzeniem
  ścieżek. Razem z sumą odrzuceń daje `sweep_local_sampled`.
  Liczba prób budowy drogi `sweep_local_probes` może być mniejsza,
  np. gdy pierwsza ścieżka wystarczyła lub wyczerpał się budżet.
* `sweep_short_ends` pojawia się tylko po wstawieniu dodatkowych krótkich
  podejść. Zawiera jeden albo dwa wyniki w kolejności oceny próbki.
  `ranked` oznacza wejście do rankingu. Pozostałe wartości wskazują
  pierwszą przyczynę odrzucenia. To podzbiór powyższych liczników.
  Późniejszą kontrolę drogi opisują nadal `sweep_short_probes`
  i `sweep_short_outcome`.

| Klucz | Pierwsza przyczyna odrzucenia |
|---|---|
| `dup` | Powtórzenie pozycji w próbce tej samej jednostki |
| `origin` | Pozycja startowa |
| `progress` | Postęp mniejszy niż jedno pole względem bliższego celu |
| `block` | Pole zablokowane na końcu ruchu |
| `reach` | Pamięć ruchu gry nie potwierdziła osiągalności |
| `unknown` | Nieznane pole lub pozycja poza mapą |
| `support` | Niespełniony warunek dla pozycji bojowej, w tym widoczności lub wsparcia na wysokości |
| `separate` | Za duże oddalenie od wsparcia bez wymaganego zbliżenia |
| `hazard` | Zagrożenie blokujące wejście |
| `blast` | Pole w granicach gotowego wybuchu |
| `delay` | Ryzyko opóźnionego efektu lub brak potwierdzenia bezpieczeństwa w aktywnej ocenie |
| `cost` | Nieprawidłowy koszt lub przekroczenie limitu ruchu, w tym limitu dla krótkiego podejścia |
| `exposure` | Zbyt duży wzrost ekspozycji względem startu |
| `gain` | Zbyt mała korzyść z pozycji po uwzględnieniu ryzyka, wsparcia, kosztu i poprzednich prób |

Przykładowo przy dwóch dodanych polach `sweep_short_ends=cost,gain`
pierwsze odpadło na koszcie, drugie przy ocenie korzyści. Przy zerowej próbce
lub powtórnym włączeniu w tej samej historii brak nowych pól oznacza brak
pomiaru. Zapis dotyczy tylko zbadanych pozycji. Nie rozstrzyga, czy poza
próbką istnieje bezpieczna droga.

## Kontrola automatyczna

W `tests/test_map_sweep_fallback_v57.py` i `tests/test_sweep_endpoints_v126.py`
metody planera i kontrolera działają na podstawionych danych mapy. Testy
sprawdzają kolejność odrzuceń, dwa krótkie podejścia, pięciu wykonawców,
limity 48 próbek i 6 prób budowy drogi oraz ponowienie bez zmiany historii.
Próba szerokości celowo zawyża wszystkie liczniki jednocześnie. Przechodzi
przez kolejkę rejestratora, zapis i parser. Granica 1024 bajtów z testowym
prefiksem jest sprawdzeniem rozmiaru na danych syntetycznych. Rzeczywisty
zapis Windows WOTC wymaga próby w grze.

Wersje v125 i v126 używają tego samego formatu informacji o wyposażeniu.
Test w `tests/test_equipment_report_v125.py` porównuje wynik analizy dla
obu oznaczeń na identycznych zdarzeniach.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past, Gas Station na Dowódcy sprawdzić
utratę kontaktu, gdy pozostał cel Sweep i ostatni żołnierz ma 2 AP.
W `sweep_stop_alternative` porównać liczbę pozycji w próbce, pierwsze powody
odrzucenia, liczbę kandydatów w rankingu i liczbę rzeczywiście sprawdzonych
ścieżek. Przy ponownym włączeniu w tej samej historii sprawdzić, czy
kontroler zachował blokadę ponowienia. Decyzję o ruchu i jej wykonanie
trzeba potwierdzić osobno. Pełny przebieg z kilkoma żołnierzami opisuje
[próba krótkich podejść](experiment-428-short-sweep-approach.pl.md).
