# Sprawdź odbiorcę odnowy i koszt leczenia po trafieniu

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#614](https://github.com/HeisenbergC29/autoplay-xcom2/issues/614).

Sprawdzić delegat, obiekt, ograniczenia i fazę. Oddzielić dodatkową odnowę od istniejącej rany, zachować kontrolę po stabilizacji i wariant bez celu.

## Próba zbiorcza

D5/17 oraz Trainyard po stabilizacji. Porównać dopłatę za nowe rany i legalne oferty RevivalProtocol.

## Zakres zmian

v186 sprawdza odziedziczoną funkcję niezależną deklaracją w osobnym polu klasy abstrakcyjnej. Odrzuca związanie z obiektem domyślnym, sprawdza instancję, role, fazę, limit, wyzwalacze i pacjenta. Przy dokładnym strzale rozkłada dodatkowe leczenie między wyniki. Śmierć, utrata samej tarczy i rana już zużywająca cały limit odnowy nie dopłacają HP. Nadal działa kontrola ostatniego AP i pilności. Nie wywołuje funkcji efektów. Zachowanie równoważności delegatów w skompilowanym WOTC wymaga sprawdzenia w raporcie.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
