# Rozliczaj wpływ pasywek i efekty celu w rozkładzie strzału

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#612](https://github.com/HeisenbergC29/autoplay-xcom2/issues/612).

Rozbić odmowy źródła i celu, zachować ostrożność przy nieznanym efekcie. Zestawić trafienie, unik, krytyk, obrażenia przy pudle i tarczę.

## Próba zbiorcza

D12/14/42 oraz tarcza w Police Station. Porównać wejścia i wyniki dla zwycięzcy i alternatywy, o ile wystąpi okazja.

## Zakres zmian

v185 rozróżnia odmowy dotyczące źródła obrażeń, referencji, klasy, wyzwalaczy, powiązań tarczy i Bind, odporności oraz ruptury. Sprawdza rolę i właściciela pasywek. Uwzględnia tabelę z modyfikatorem celownika raz, wyklucza premię obcego przedmiotu. Ekranowana strata, trafienia, draśnięcia, krytyki i pudła z obrażeniami trafiają do istniejącej pary zapisów dla zwycięzcy i konkurenta. Odnowa wymaga osobnego sprawdzenia kolejnej fazy.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
