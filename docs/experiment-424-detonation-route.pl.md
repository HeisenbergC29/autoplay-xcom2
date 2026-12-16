# Odrzucona droga wyjścia ze strefy detonacji (#424)

W Trainyard v111 zapisano 25 porównań dla poszczególnych żołnierzy. W 13 wpisach wynik wynosił `no_path`. W siedmiu brakowało zachowanej drogi. W sześciu ponowne sprawdzenie zakończyło się ogólnym `retained_exit_other_path_hazard`. Wpisy obejmują powtarzane oceny. Na podstawie starego raportu nie da się ustalić odcinka ani przyczyny odmowy.

## Jak czytać `detonation_choice` od `mission-report-v117`

Wpis nadal opisuje jednego żołnierza w jednej decyzji. `outcome`, `retained_exit`, wynik punktowy, pozycja początkowa i oceniany koniec ruchu zachowują dotychczasowe znaczenie. Przy `no_path` warto czytać łącznie poniższe pola.

| Pole | Znaczenie |
|---|---|
| `scan_reason` | Wynik zwykłego szukania. `not_checked` oznacza brak oceny wyjścia, `verified` oznacza znalezienie sprawdzonej drogi. |
| `scan_limit` | Dodatkowa informacja o ucięciu nieudanego szukania. `cover_budget` oznacza wyczerpanie puli kontroli osłon, `probe_limit` limit prób budowy drogi, `sample_limit` próbkowanie listy pól. Przy kilku ograniczeniach obowiązuje ta kolejność. |
| `retained_exit` i opcjonalne `retained_detail` | Dotychczasowy wynik sprawdzenia zapamiętanej drogi i dokładniejsza przyczyna, jeżeli jest znana. `retained_exit_no_candidate` dotyczy tylko tej drogi. |
| `reject_route` i `reject_step` | Jeden odrzucony odcinek zwykłej (`scan`) albo zapamiętanej (`retained`) drogi. Krok 1 prowadzi z pola żołnierza na pierwsze pole ruchu. |
| `from_x`, `from_y`, `from_z` i `to_x`, `to_y`, `to_z` | Początek i koniec tego odcinka w układzie pól gry. |

### Co zatrzymało sprawdzenie

- `no_candidate` oznacza brak kandydata zmniejszającego ryzyko w dostępnej próbce. `endpoint_unavailable` oznacza odrzucony cel ruchu, `cache_unavailable` brak aktualnych danych ruchu, `path_unavailable` brak poprawnej ścieżki, a `path_changed` zmianę zapamiętanej ścieżki.
- `move_unavailable` oznacza niedostępny ruch. `no_move_ap` oznacza brak punktów ruchu, `ap_exceeded` przekroczenie dostępnych punktów, `unknown_cost` niewiarygodny koszt, `cache_cost_limit` przekroczenie zakresu danych ruchu przy wystarczających punktach.
- `cover_budget` oznacza brak wystarczającej liczby kontroli dla całej drogi. `threat_limit` oznacza przekroczenie limitu widocznych zagrożeń. `concealment_` z końcówką `decision_budget`, `native_los_budget`, `path_sample_limit` lub `detector_sample_limit` informuje o limicie kontroli ukrycia. Sam limit nie dowodzi zagrożenia.
- `explosive_cover` oznacza rozpoznaną możliwość wywołania eksplozji. `explosive_cover_limit` oznacza nierozstrzygniętą ocenę w granicach prognozy, np. wyczerpanie limitu analizowanych zdolności lub dróg podejścia. `explosive_cover_unavailable` oznacza brak aktualnych danych prognozy. W dwóch ostatnich przypadkach odcinek wskazuje miejsce przerwania kontroli. Sam koszt 42 nie dowodzi zagrożenia.
- `tile_hazard` oznacza zagrożenie blokujące pole, `planning_blocked` odmowę planowania na polu, `exposure` wzrost ekspozycji o ponad 8 względem początku. Pozostałe `concealment_*` zachowują powód z oceny ukrycia, np. `concealment_visible_unit`. To ocena ryzyka. Faktyczne wykrycie wymaga potwierdzenia w grze.

Każda droga zachowuje powód pierwszej odmowy w kolejności dotychczasowych kontroli. Ze zwykłego szukania wybieramy pierwszy odrzucony odcinek o znanym indeksie, w dalszej kolejności pierwszą odrzuconą zbudowaną trasę, nieudaną budowę, a na końcu pierwszy błąd kosztu lub celu. Jeżeli tylko zapamiętana droga ma znany odcinek, podajemy jej przykład. Po znalezieniu poprawnej drogi dowolną metodą, przy braku konkretnego kroku i przed oceną następnego żołnierza pomijamy cały przykład. Ograniczony przegląd nie przesądza, czy gdzieś poza próbką istniało wyjście.

## Sprawdzenie automatyczne

`tests/test_detonation_escape.py` wykonuje fragmenty planisty i kontrolera aż do wyboru rozkazu przed wysłaniem go do gry. Podstawia historię, koszty, pola i wyniki wywołań gry. Kontroluje również liczbę wywołań, kolejność odmów, dwa poziomy wysokości i czyszczenie danych. Testy z `tests/test_blast_bounds_v92.py` sprawdzają prognozę wybuchu, ponowne użycie wyniku oraz przekazanie przyczyny do obu rodzajów trasy. `tests/test_concealment_route.py` sprawdza w źródle przekazywanie indeksu tylko dla konkretnego pola.

Pozostają dotychczasowe limity 64 pól, sześciu prób budowy i 24 kontroli osłon na żołnierza oraz współdzielona pula kontroli ukrycia. Informacje pochodzą z istniejących sprawdzeń i trafiają do tego samego opcjonalnego wpisu. Kolejka rejestratora może go pominąć po osiągnięciu limitu. Rezerwa zapisu obrażeń pozostaje bez zmian.

## Kontrola podczas wspólnej próby

1. W Legacy Operations, Blast from the Past, Trainyard włączyć zapis przed oznaczeniem pól przez Psi Bomb. Porównać `detonation_choice` osobno dla każdego zagrożonego żołnierza i numeru decyzji.
2. Przy `no_path` sprawdzić obie przyczyny. Dla znanego kroku porównać obie wysokości i współrzędne z przebiegiem drogi. Przy odmowie przed kontrolą pola, np. braku AP, sprawdzić brak przykładu. Przy wybuchowym obiekcie odróżnić rozpoznane ryzyko od ograniczenia prognozy lub braku aktualnych danych.
3. Przy poprawnej drodze, po ruchu lub zmianie jednostki sprawdzić, czy nie wracają stare współrzędne. Porównać wybrany rozkaz z wykonaniem. Jeżeli dany wariant nie wystąpi, zaznaczyć go jako niesprawdzony.

Zmiana dotyczy diagnostyki. Zmiana wyboru akcji należy do zadania 9/16. Kompilacja Windows WOTC i gra **NOT RUN**.
