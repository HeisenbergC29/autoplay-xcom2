# Przygotuj wspólną próbę v202 i odtwórz aktualny stan prac

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#648](https://github.com/HeisenbergC29/autoplay-xcom2/issues/648).

Wykonać zbiorczą kontrolę wszystkich zmian, w tym wspólnej zasadzki, dodatkowego kontaktu, ukrycia, okien i drzwi. Powiązać punkty z testami oraz określić warunki odbioru w grze. Zweryfikować ZIP źródeł z wersji przeznaczonej na Windows.

## Próba zbiorcza

Jedna próba po kompilacji WOTC. Siedem etapów Blast from the Past na Dowódcy, każdy wygrany z dodatnim wynikiem i suma co najmniej 80 000. Brak okazji oznaczać osobno.

## Zakres zmian

[Karta próby](trial-v202.pl.md) łączy scenariusze z dokumentacją zmian i podaje procedurę jednego buildu dla całej operacji. [Stan projektu](PROJECT-STATE.pl.md) rozdziela wcześniejsze zmiany, wyniki z gry i nowe źródła. Dodatkowy test przekazuje rzeczywistą ocenę przeszkody do wyboru objazdu i zmienia po jednym warunku. Sprawdza szybę, wyważenie drzwi, bezpieczne dojście i niepewne pole. Wykorzystuje istniejące testy otwarcia, zamknięcia, utraty ukrycia i dodatkowej grupy. Ten etap nie zmienia zachowania moda ani wersji rejestratora.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
