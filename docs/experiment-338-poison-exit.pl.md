# Wyjście z chmury w zasięgu ataku wręcz

[Zadanie #338](https://github.com/HeisenbergC29/autoplay-xcom2/issues/338)

## Jak porównujemy wyjścia

W `mission-report-v80` planer nadal odrzuca ruch, który zwiększyłby
łączną ekspozycję o więcej niż trzy punkty. Sprawdza trasę do 64 pól
włącznie ze startem. Po opuszczeniu początkowej chmury zabrania wejścia
w kolejne zagrożenie. Zmiana historii albo przebudowa świata w trakcie
szukania unieważnia propozycję.

Dla maksymalnie czterech pobliskich wrogów walczących wyłącznie wręcz
planer bierze ich rozpoznaną zdolność o największym zasięgu łącznym.
Łączy jej geometrię z mobilnością i nominalnym budżetem ruchu po
uwzględnieniu kosztu ataku. Dla ciosu połączonego z ruchem używa
korekty zasięgu tej zdolności. Pozostałe kontakty nadal wchodzą do
zwykłej oceny zagrożenia.

W trybie pełnej wiedzy o mapie planer może sprawdzić koszt dojścia
do jednego punktu na prostej do celu na tej samej wysokości. Sprawdza
również widoczność z tego punktu. Inne drogi mogą istnieć. Planer
nie przewiduje wyboru przeciwnika ani wyniku trafienia.

## Jak czytać zapis

Znacznik `poison_exit_candidate` wskazuje najlepszą propozycję wyjścia
dla żołnierza `unit` na pole `end_x`, `end_y`, `end_z`. Aby ustalić,
czy ruch wykonano, porównaj go z ostatecznym rozkazem i stanem po ruchu.

| Pole | Interpretacja |
|---|---|
| `approach` | `in_place` oznacza atak możliwy geometrycznie z miejsca. `cached_cost` oznacza oszacowanie na podstawie mapy. Przy `unverified` pozostaje ryzyko wynikające z dystansu. `outside_sample` oznacza koniec poza zasięgiem badanych zdolności, a `no_profile` brak szczegółowego profilu. |
| `cost`, `move_budget` | Koszt dojścia i jego dopuszczalny limit w jednostkach mobilności. Koszt −1 oznacza brak pomiaru. |
| `distance`, `reach` | Dystans do końca ruchu i zasięg wraz z ruchem w polach dla najsilniejszego uwzględnionego zagrożenia. |
| `nominal_hit`, `possible_tick` | Jedno nominalne trafienie po uwzględnieniu pancerza i jedna możliwa porcja obrażeń od trwającej trucizny. −1 oznacza niewiadomą. Wyjście z chmury nie leczy zatrucia. |
| `melee_penalty` | Największa z korekt za dojście i skutki ciosu względem HP wraz z tarczą. Limit wynosi 24 punkty. |
| `attack_now`, `attack_after_ap` | Wartość najlepszej obecnie legalnej akcji ofensywnej z obsługiwanej listy przed i po odjęciu AP za ruch. |
| `remote_lane` | Prognoza dla najlepszego zachowanego strzału do obecnego celu. 1 oznacza dostępną linię, 0 blokadę, −1 brak prognozy. Po ruchu gra ponownie ustala legalne cele. |
| `score`, `exit_rank` | Pierwsza wartość służy do porównania z innymi rozkazami. Druga porządkuje wyjścia po odjęciu korekty wręcz i do 6 punktów za utratę linii lub do 3 za niepewność. |

Wagi są heurystyczne. Próby w [test_poison_exit_comparison.py](../tests/test_poison_exit_comparison.py)
wykonują przetłumaczone funkcje planera z kontrolowanymi odpowiedziami
gry na pytania o ścieżki, widoczność i dostępne akcje.

## Próba Windows WOTC

1. Na początku własnej tury sprawdź żołnierza w szkodliwej chmurze.
   Zanotuj AP, HP, osłonę energetyczną i osobno aktywny stan zatrucia.
   Przy dwóch drogach wyjścia porównaj odległość od przeciwnika walczącego
   wręcz i przeszkody między nim a każdym z końców ruchu.
2. Przy wyborze ruchu sprawdź, czy żołnierz opuścił pole zagrożenia
   bez powrotu do chmury po drodze. U snajpera porównaj dostępne
   akcje broni głównej i dodatkowej przed ruchem oraz po ruchu.
3. Porównaj oszacowanie z faktyczną drogą przeciwnika, skutkami
   jego akcji oraz kolejnym rozliczeniem zatrucia. Osobno sprawdź
   przypadek jednej drogi i sytuację bez legalnego wyjścia.
