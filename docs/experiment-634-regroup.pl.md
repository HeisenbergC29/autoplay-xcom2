# Przywróć ruch po rozproszeniu i odrzuceniu dalekiej trasy

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#634](https://github.com/HeisenbergC29/autoplay-xcom2/issues/634).

G D29–33 i C D88–90. Z 2814 próbek 2038 odpada w ocenie zysku i ryzyka. Przy braku presji porównać skrócenie dystansu do reszty składu nawet przy chwilowym oddaleniu od odległego celu. Zachować kontrolę kosztu, całej trasy, osłony i ryzyka. Nie podtrzymywać bezczynnej serii wart.

## Próba zbiorcza

Na dwóch układach z rozproszonym oddziałem sprawdzić ruch powrotny, ponowienie po zmianie stanu i wariant bez dopuszczalnej drogi. Warianty pilne zachowują pierwszeństwo.

## Zakres zmian

Przy zwykłym celu mapy po odrzuceniu dalekiej trasy pierwszy ruch z zapasem AP może zmniejszyć rozciągnięcie całej formacji. Średnia i największa nadwyżka ponad 10 pól obejmują również sojuszników bez AP. Minimalna poprawa wynosi 1,5 pola. Zostają pamięć odwiedzin, odstęp ponad średnicę ryzyka wybuchu, kontrola drogi silnika, widoczności, ukrycia i osłony. Objazd nie przyznaje prawa do drugiego przyspieszonego ruchu. Markery squad_stretch i formation=rally. Bezpieczna odmowa pozostaje możliwa. Log v195 nie zawiera wszystkich odrzuconych pól, więc nie dowodzi dostępności konkretnej drogi.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
