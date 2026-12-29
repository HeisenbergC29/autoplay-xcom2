# Ogranicz pauzę do właściwego przedziału i rozlicz zmiany HP w kolejności historii

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#647](https://github.com/HeisenbergC29/autoplay-xcom2/issues/647).

Niedatowana pauza nie może podważać zamkniętego wyniku. Zachować blokadę niepewnych przedziałów oraz rozdział ręcznych rozkazów. Sprawdzić ciąg regeneracja → obrażenie, typ postaci, kontekst końcowy i niewyjaśnione wzrosty HP.

## Próba zbiorcza

Na kopii ZIP v195 porównać 63 i 171 unikalnych par, 32 ręczne rozkazy, C 63481 i trzy odrębne niepotwierdzone zmiany HP.

## Zakres zmian

Niedatowana pauza nadal blokuje otwarte lub niejednoznaczne przedziały. Wynik zamknięty przed pauzą pozostaje dopasowany, także przy opóźnionym potwierdzeniu. Rezerwa ma odrębne okno. Próbki HP wiążemy z czasem sąsiednich statystyk. Deduplikujemy ten sam przyrost lub ubytek w jednej klatce, a sprzeczne klatki pozostają niepewne. Do potwierdzonego końca tej samej rozgrywki rozszerzamy tylko zapis obserwacji HP. Rejestrator dodaje przyrosty HP i typ jednostki, klasę kontekstu, usunięcie z gry i status kosmetyczny. Zapis przyrostu nie przypisuje leczenia.

Kontrola archiwum v195 po korekcie daje 63 + 171 unikalnych par, bez 10 + 22 działań ręcznych. Zachowano oryginalne rekordy, wynik misji i zgony. Faceless 63481 odzyskał 1 HP w H2933, potem stracił 5 w H2963. Nadal bez ustalonego źródła są G H198 (63525, −1), C H3487 (63482, −3, poza mapą) i wzrost Centrala 63442 z 1 do 2 HP widoczny przy zakończeniu. Wersja v182 z kopii zapasowej pozostaje osobną sesją.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
