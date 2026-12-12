# Kolejny Overwatch tego samego żołnierza

[Zadanie #344](https://github.com/HeisenbergC29/autoplay-xcom2/issues/344)

Od `mission-report-v82` planer pamięta, kto w poprzedniej turze uzbroił
Overwatch i nie wydał punktu rezerwy na strzał. Sprawdza przyjęty rozkaz,
zmiany rezerwy, koniec tury gracza i początek kolejnej. Pudło zużywa
reakcję. Strzał partnera i oddzielny koszt Return Fire nie zużywają jej
za innego żołnierza. Brak ramki historii, pominięta tura, zmiana misji
lub ręczne OFF przerywają obserwację. Licznik spokojnych tur całej
drużyny pozostaje osobną informacją.

## Kiedy planer wybiera zmianę stanowiska

1. Po porównaniu zwykłych akcji wygrywa Overwatch o wartości do 5.
   Ten sam żołnierz ma potwierdzony brak reakcji w poprzedniej turze
   i co najmniej dwa zwykłe AP. Pierwszeństwo zachowują cele misji,
   pilna pomoc, ewakuacja oraz aktywne przygotowanie zasadzki.
   Planer patrolu nadal pozwala czekać do trzech potwierdzonych tur.
2. Żołnierz nie ma teraz potwierdzonego celu reakcji ani bezpośredniej
   linii do znanych wrogów. Niepełna geometria pozostawia stary wybór.
   Planer używa pełnego rozpoznania z gry i wspólnych limitów odczytu.
3. Planer sprawdza do 24 pobliskich pól i do czterech tras z pamięci
   ruchu gry. Każda trasa ma najwyżej trzy kroki, koszt jednego ruchu
   w niebieskim zasięgu i pozostawia AP na ten sam rodzaj Overwatch.
   Ocenie podlegają wszystkie kroki, w tym przeszkody, zagrożenia,
   ekspozycja, odległość od drużyny i możliwość wykrycia przez inną grupę.
4. Nowe pole musi dawać bezpośrednią linię do dokładnie jednej grupy
   i osłonę z kierunku każdej takiej linii. W walce przynajmniej jednego
   członka grupy musi widzieć drużyna. Przy zachowanym ukryciu wszystkie
   grupy nadal uczestniczą w sprawdzaniu wykrycia. Pierwszy kontakt
   odkrytego oddziału wymaga jednego kroku i potwierdzenia przez grę.
   Zachowane zostają porównania przygotowania drużyny przed kontaktem.
5. Spośród dopuszczonych tras wygrywa niższa maksymalna ekspozycja,
   a przy remisie krótsza trasa. Gra ponownie ustala dostępne akcje po
   ruchu. Ocena zasięgu, geometrii i AP nie gwarantuje przyszłego strzału.

## Jak czytać raport

Znacznik `repeat_overwatch` podaje żołnierza, bieżącą i poprzednią turę,
zwykłe AP, preferencję ruchu oraz powód. Na przykład `not_full_ap`
oznacza zbyt mały budżet AP, `origin_lane_present` zachowaną linię,
a `covered_lane` dopuszczoną zmianę stanowiska. Powód odrzucenia
opisuje ostatni osiągnięty etap sprawdzania dostępnych wariantów.

Wynik porównania może jeszcze zmienić przygotowanie drużyny lub pilne
wyjście ze strefy zagrożenia. Sprawdź ostateczny rozkaz `chosen`
i pole `route_contact_assessment` z `repeat_overwatch=covered_lane`.
Przy `contact_scope=other_groups` ocena kontaktu dotyczy pozostałych
grup. Do wyceny ekspozycji nadal wchodzą wszyscy znani wrogowie.
Następny rozkaz i ewentualny strzał można zweryfikować w
[rozliczeniu Overwatch](overwatch-orders.pl.md).

## Scenariusz do wspólnej próby WOTC

Wybierz turę, w której dwóch żołnierzy przyjęło rozkaz Overwatch, a tylko
jeden oddał strzał. W kolejnej turze sprawdź żołnierza bez reakcji przy
pełnych AP i przeszkodzie blokującej widoczność. Porównaj sytuację
z bezpiecznym dojściem do lepszego pola i przypadek, w którym wszystkie
dostępne pola zasłaniają widok lub uniemożliwiają następną akcję.
Sprawdź też ostatni AP, ręczne wyłączenie autoplaya i granicę trzech tur
oczekiwania na ten sam patrol.
