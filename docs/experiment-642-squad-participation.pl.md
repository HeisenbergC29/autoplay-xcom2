# Wzmocnij wspólną zasadzkę i zachowaj wybór strzelca przy dobiciu

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#642](https://github.com/HeisenbergC29/autoplay-xcom2/issues/642).

Rozwinąć #618, #622 i #630 bez dublowania oceny uzbrojenia. Porównać liczbę osób mających wspólny ostrzał i koszt zachowania jedynego celu. Zachować priorytet pilnej pomocy, osłony i terminu. Nie zakładać następnego rzutu.

## Próba zbiorcza

G D1–5, D37–39, D62–67, C D98 i D165. Porównać zespoły 2–6, pozycje, AP, zmianę dostępności karabinu i pistoletu oraz brak drogi do przygotowania.

## Zakres zmian

Dla tego samego pola najścia patrolu liczymy wszystkie potwierdzone linie reakcji. W porównaniu spokojnych pozycji utrata pełnego wspólnego ostrzału ustępuje utrzymaniu składu, z zachowaniem bramki samotnego wyjścia. Przygotowanie ataku z ukrycia sprawdza następnych żołnierzy, jeśli pierwsza osoba nie ma legalnego kroku. Wspólne limity sprawdzeń i AP pozostają. W dokładnym modelu dwóch strzelców przy tym samym celu przewaga 0,1 zamiast 1 wystarcza do wybrania strzelca bez alternatywy, o ile drugi ma dodatkowy cel. Remis pozostawia pierwotny wybór. Nie rozszerzamy modelu dwóch losowych strzałów na wyliczenie wyniku całej tury.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
