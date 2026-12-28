# Zachowaj role przy kontakcie i porównaj strzał snajpera

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#618](https://github.com/HeisenbergC29/autoplay-xcom2/issues/618).

Przed kontaktem uwzględnić koszt utraty strzału po ruchu oraz użyteczną rolę każdego żołnierza. Porównać kolejność również przy karabinie snajperskim.

## Próba zbiorcza

D1–7 i D15. Porównać legalne oferty, ochronę ratunku i granatów, AP, wybór jednego rozkazu oraz ponowną ocenę po wyniku.

## Zakres zmian

v188 dodaje preferencję zachowania pełnej puli AP na załadowaną broń przed kontaktem. Przy braku potwierdzonej linii i wsparcia koszt preferencji wynosi 9, przy potwierdzonym utraconym strzale pozostaje 12. Porównanie kolejności przyjmuje karabin snajperski, uwzględnia faktyczny koszt i odróżnia powtórzony cel pistoletu od celu dodatkowego. Nie usuwa pistoletu ze zwykłego rankingu. Analizator zapisuje squad_roles według ostatnich obserwacji sprzed każdej decyzji. Opcja przygotowania oznacza ofertę do sprawdzenia, bez obietnicy skutecznego granatu lub reakcji.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
