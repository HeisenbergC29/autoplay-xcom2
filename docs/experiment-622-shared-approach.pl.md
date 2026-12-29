# Oceń wspólny odcinek zasadzki i wyjście pary spod ognia

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#622](https://github.com/HeisenbergC29/autoplay-xcom2/issues/622).

Odróżnić przeszkody w rozpoznaniu grup. Przy braku ukrycia porównać pole wspólnego ostrzału i odłożenie wyjścia przed partnera. Odświeżać obserwację przy ponownej rezerwie, zapisać reakcję lub obserwowalną odmowę. Zachować koszt utraty strzału po wyjściu, sprawdzić przeżycie mimo Aid.

## Próba zbiorcza

Gas Station D28–41 z dwoma rannymi, niepewnym patrolem i jedną reakcją w H1219. D42–44 ruch z utratą linii wobec strzału i Aid. Sprawdzić również presję celu i nieznaną geometrię.

## Zakres zmian

Dla każdej badanej grupy zapisujemy identyfikator oraz przyczynę weryfikacji lub odrzucenia. Gdy para bez ukrycia nie ma bieżącej linii, obaj sprawdzają te same cztery hipotetyczne punkty podejścia. Dodatkowy koszt ponosi prowadzący wychodzący samotnie. Bezpieczny ruch dający wspólny ostrzał może wygrać. Pozostaje limit kolejnych zatrzymań i kontrola legalnej rezerwy. Powtórzenie po ciszy korzysta z nowej geometrii oraz dotychczasowych prób obejścia. Okno oznacza osobno każdego strzelca, reakcję, niewykorzystanie lub brak dowodu. Sam brak strzału nie ujawnia wewnętrznej przyczyny odmowy silnika.

Przy pełnej ocenie nominalnych linii, zdrowiu do 3 i zejściu ze śmiertelnej ekspozycji do zera ruch z zachowanym AP może dostać do 6 punktów po uwzględnieniu kosztu utraty strzału. D42 na danych testowych 62 + 4,97 wobec 64,64. Wcześniejsza bramka critical_retreat pozwala utrzymać wyjście przy dostępnej pomocy. Nie gwarantuje to bezpieczeństwa przed reakcją lub ruchem przeciwnika.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
