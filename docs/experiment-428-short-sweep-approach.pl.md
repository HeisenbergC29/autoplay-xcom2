# Krótkie podejście w Sweep przed zatrzymaniem (#428)

W Cemetery na Dowódcy w v111 w turze 7 decyzja 51 zakończyła się zatrzymaniem. Pięć osób z 2 AP wykorzystało kolejno 9, 9, 10, 10 i 10 próbek. Każda próba skończyła się wynikiem `sweep_local_no_safe_endpoint`. Do budowy lokalnej drogi nie doszło. Raport nie rozstrzyga, czy poza próbką istniało bezpieczne podejście. W decyzji 52 po ponownym włączeniu historia nadal miała indeks 884 i próba się nie powtórzyła.

## Co zmienia v119

Po dwóch nieudanych próbach dojścia do różnych celów Sweep planer nadal pobiera listę niebieskich pól z pamięci gry raz na żołnierza. Zaczyna od tej samej równomiernej próbki. Gdy lista jest dłuższa od przydziału, a przydział ma co najmniej cztery miejsca, do dwóch miejsc (najwyżej ¼ przydziału) może przeznaczyć na krótkie podejścia znalezione między indeksami. Kolejność na liście nie określa odległości.

* Dla próbki o rozmiarze `n` odczytuje dodatkowo najwyżej `min(4, floor(48 / (n − 1)))` współrzędnych z każdej z `n − 1` luk, bez powtarzania indeksów. Daje to najwyżej 48 dodatkowych odczytów współrzędnych na osobę, a dla podziału z Cemetery łącznie najwyżej 172. Nie ma ponownego pobrania listy ani osobnego przejścia po całej liście. Na tym etapie nie ma pytań do gry o koszt, bezpieczeństwo lub drogę.
* Pole musi skrócić odległość do bliższego z dwóch celów o co najmniej jedno pole i leżeć w promieniu do 4,5 pola, ograniczonym też przez dostępny zasięg niebieskiego ruchu. To ten sam umowny pułap krótkiego ruchu, jaki występuje przy ponawianiu Overwatch. Przy doborze miejsc liczy się postęp pomniejszony o ¼ odległości od żołnierza.
* Planer zachowuje każde odrębne krótkie podejście z wymaganym postępem, również to z pierwotnej próbki. Najpierw zastępuje duplikat albo pole bez wystarczającego postępu, w dalszej kolejności najsłabsze geometrycznie spośród dłuższych podejść. Gdy wszystkie miejsca zajmują różne krótkie podejścia, pozostawia próbkę bez zmian. Każde zachowane pole nadal musi przejść ocenę.
* Wszystkie miejsca w próbce obciążają wspólny limit 48. Duplikat u tego samego żołnierza nie wywołuje kolejnej oceny, nawet gdy pierwsza zakończyła się odrzuceniem. Inny żołnierz ma własny punkt startowy i własną drogę. Do sześciu lokalnych budów trasy i jedno dodatkowe A* pozostają wspólne dla drużyny.
* Nowo dodane pola muszą zmieścić się również w limicie kosztu 4,5 z pamięci gry, łącznie z krokami pośrednimi. Zwykła próbka zachowuje dotychczasowe warunki. Wszystkie kandydatury konkurują według dotychczasowego zysku pozycji (domyślnie co najmniej 4). Krótki wariant nie dostaje premii. Nadal obowiązują kontrole całej trasy, kontaktu, ukrycia, zagrożeń i osłon, aktualności stanu oraz legalnego ruchu z pozostawieniem punktu akcji.

W `sweep_stop_alternative` liczniki `sweep_short_sampled` i `sweep_short_probes` obejmują tylko **dodane** pola i próby budowy do nich. Są już wliczone w `sweep_local_sampled` i `sweep_local_probes`. Bliskie pole obecne w pierwotnej próbce pozostaje zwykłym polem.

| `sweep_short_outcome` | Jak odczytać wynik dla żołnierza |
|---|---|
| `not_checked` / `not_needed` | Nie doszło do próbkowania albo przydział nie wymagał lub nie pozwalał na wymianę. |
| `no_match` | W odczytanych lukach nie było nowego krótkiego podejścia spełniającego kryteria geometryczne. |
| `already_short` | Znaleziono dodatkowe podejście, ale wszystkie miejsca zajmowały już odrębne krótkie podejścia z postępem. |
| `endpoint_rejected` | Żadne dodane pole nie przeszło oceny końca drogi. |
| `ranked` | Przynajmniej jedno dodane pole weszło do rankingu, ale do żadnego nie budowano drogi. |
| `sweep_local_…` | Przyczyna odrzucenia ostatniej próby budowy lub sprawdzenia krótkiej drogi. |
| `verified` | Planer sprawdził krótką drogę. Decyzję kontrolera i wykonanie trzeba potwierdzić osobno. |

## Sprawdzenie na danych syntetycznych

W `tests/test_map_sweep_fallback_v57.py` przechodzimy przez wybór drużyny w kontrolerze i funkcje planera. Listy pól, pozycje, zagrożenia i wyniki natywnych wywołań są podstawione. Wariant pięcioosobowy ma tylko jedno legalne wyjście u ostatniej osoby, w luce między indeksami 0 i 4. Pozostałe warianty sprawdzają m.in. zagrożenie po drodze, utratę AP, koszt objazdu, wyczerpanie limitów, brak wyjścia i zmianę historii.

W dodatkowym porównaniu przesuwano jedyne legalne pole po wszystkich indeksach listy ostatniego żołnierza, zachowując przydział dziesięciu pól. Dla 37 pozycji v118 wybrała drogę 10 razy, v119 37 razy. Dla 101 oraz 300 pozycji wynik za każdym razem wzrósł z 10 do 46. To miara pokrycia indeksów w tym przykładzie. Na długiej liście można nadal pominąć dobre pole, a nowe podejście może zastąpić bezpieczny dłuższy ruch i nie przejść kontroli.

W teście odwrotnym bezpieczne podejście jest już na jednym z dziesięciu zwykłych indeksów. Pole znalezione w luce ma zbyt mały zysk albo jest niebezpieczne. W obu wariantach planer powinien zachować bezpieczną drogę przy każdym z dziesięciu ustawień. Po zamianie miejsc bezpiecznego i zagrożonego pola powinien wybrać podejście z luki. W próbie z pełną próbką różnych krótkich podejść sprawdzamy `already_short` oraz wykonawcę i drogę z pierwotnej próbki.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Cemetery włączyć zapis przed turą, w której pozostał cel Sweep i nie ma bezpośredniej walki. Odszukać próby po niepowodzeniu wyznaczenia drogi do dwóch różnych celów.
2. W obrębie jednej decyzji odczytać `sweep_stop_alternative` dla kolejnych żołnierzy. Sprawdzić `sweep_short_outcome`, sumy `sweep_local_sampled` (do 48) i `sweep_local_probes` (do 6) oraz co najwyżej jeden rozkaz ruchu. Przy ruchu sprawdzić wykonawcę, przebytą trasę, zmianę odległości do celu i pozostałe punkty akcji.
3. Przy braku drogi sprawdzić przyczynę zatrzymania. Jeżeli po ponownym włączeniu stan gry jest ten sam, próba nie powinna się powtórzyć. Po zmianie stanu sprawdzić, czy nowe dane pozwalają na ponowną ocenę.

Warianty niewystępujące w rozgrywce pozostają niesprawdzone. Kompilacja Windows WOTC i gra **NOT RUN**.
