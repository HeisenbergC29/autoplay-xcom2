# Porównaj ryzyko niezależnych grup i spójność całego oddziału

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#636](https://github.com/HeisenbergC29/autoplay-xcom2/issues/636).

Uzupełnić ocenę pól #628, ryzyka utraty ukrycia #630 i wspólnego ostrzału #622 o pozycje pozostałych członków drużyny i niezależne kierunki podejścia. Nie zatrzymywać ratunku ani terminu. Zostawić jedyną legalną trasę.

## Próba zbiorcza

C D150–158, kolejność patroli, dwa rozdzielone zespoły, jeden patrol, termin oraz wariant bez danych. Obserwować koszt rozejścia i ryzyko nowej grupy.

## Zakres zmian

Przy pierwszym spokojnym ruchu ku celowi mapy porównanie pól obejmuje pozostałych sprawnych żołnierzy, także bez AP. Ten sam patrol ma jeden identyfikator niezależnie od kolejności obserwatorów. Dla par bez ukrycia dochodzą punkty podejścia. Widok w ukryciu oznacza warunkowe zagrożenie po odsłonięciu. Nowa grupa obok istniejącego zagrożenia zostawia 10% zysku ponad próg. Wyjście rozciągające szyk o co najmniej 1,5 pola ustępuje sprawdzonej alternatywie. Jedyna droga pozostaje w rezerwie. Obowiązują wcześniejsze ograniczenia dla świeżego alarmu i aktywnej zasadzki. Wspólny ostrzał pozostaje oceniany oddzielnie. Wartości fixed_fronts, team_fronts i adds_front opisują próbki, bez gwarancji przewidzenia wszystkich patroli.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
