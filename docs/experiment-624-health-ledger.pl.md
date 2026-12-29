# Powiąż teren, źródła obrażeń, ruchy i regenerację

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#624](https://github.com/HeisenbergC29/autoplay-xcom2/issues/624).

Zachować rozróżnienie między stratą HP, wartością wyniku i niezidentyfikowaną przyczyną. Zarejestrować dowody dotyczące otoczenia i wrogów. Powiązać przyrosty z regeneracją, rozdzielić dodatkowy ruch od rozkazów.

## Próba zbiorcza

Gas Station H550, H692, osobne −6 u 63506, dodatkowy ruch H1310 i pięć przyrostów po 2 HP. Przypadki niejednoznaczne, luki i powtórki.

## Zakres zmian

Pełny odczyt zapisuje oddzielne delty zdrowia, identyfikatory źródła, zdarzenia i przyczyny środowiskowej, zniszczone obiekty, rodzica upadku i metadane wykonawcy zwykłego ruchu. Powiązanie wymaga zgodnej referencji i pojedynczego zdarzenia. Wspólna ramka lub pozycja nie wystarcza. Każdy zaakceptowany ruch wyjaśnia najwyżej jeden odpowiedni wynik. Obserwacja paniki w tym samym cyklu ma osobne pole. Pięć zgodnych par próbek i efektów w v182 daje 10 HP potwierdzonej odnowy. Próbki nie zwiększają tej sumy.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
