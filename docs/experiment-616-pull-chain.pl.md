# Rozpoznaj przyciągnięcie i wykonalność związania po ruchu

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#616](https://github.com/HeisenbergC29/autoplay-xcom2/issues/616).

Odseparować uszkodzoną pozycję spisu od łańcucha, potwierdzić właściciela, identyfikator i gotowość. Uwzględnić ograniczenia ruchu i dostępnego ratunku.

## Próba zbiorcza

D3/42/45, pary zdarzeń H187/190, H1302/1305 i H1540/1543. Zachować D10/14 z możliwością przerwania Bind przy pudle.

## Zakres zmian

v187 stosuje odczyt FindAbility tylko przy niepełnym spisie. Wymaga zgodności identyfikatora, nazwy, szablonu, właściciela i aktualnego spisu. Nie przyjmuje duplikatu. Czyta listy wymaganych i wykluczonych statusów z właściwego warunku. Oddziela brak bezpośredniego strzału ratunkowego teraz od braku sprawnego partnera. W zapisie impact opcjonalny ostatni składnik to 1 przy legalnym celu podstawowego strzału i −1 przy jego potwierdzonym braku. Bez danych nie przyznaje tego dodatkowego kosztu. To sygnał ryzyka, po ruchu Vipera linia i AP mogą się zmienić.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
