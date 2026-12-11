# Ocena ruchu rannego żołnierza

Porównanie dotyczy zakwalifikowanego zwykłego ruchu bojowego rannej
jednostki, która ma dostępny atak. Rozwija porównanie ruchu i strzału
z zadania #323. [Zadanie #334](https://github.com/HeisenbergC29/autoplay-xcom2/issues/334)

Dla maksymalnie ośmiu obserwowanych jednostek planer porównuje
geometrię tej samej broni przed ruchem oraz na polu docelowym.
Używa kierunkowej osłony, odległości i linii widzenia. Dla każdej
aktualnej linii porównuje nominalne obrażenia po uwzględnieniu pancerza
z sumą HP i tarczy. Wynik skaluje stosunkiem ekspozycji po ruchu do
ekspozycji przed ruchem. Największa z ocen kieruje korektą premii za
odwrót. Dzięki temu nowa linia innego wroga może przeważyć nad poprawą
osłony przed pierwszym. Niepełny odczyt pola docelowego odpowiada
połowie możliwej korekty. Brak odczytu pola początkowego odbiera
premię za poprawę przy znanym zagrożeniu na końcu.

Wpis `wounded_move_comparison` podaje nominalne obrażenia w obu
położeniach, wagę utrzymującego się zagrożenia i status kompletności.
Ocena dotyczy kierunków z aktualnej pozycji przeciwnika. Osobna ocena
ruchu nadal obejmuje przeciwników walczących wręcz. Przewidywany
strzał, ruch i legalny Aid Protocol rywalizują w zwykłym rankingu
opartym na aktualnym stanie.

W testach z kontrolowanymi danymi legalna ochrona pozostaje lepsza,
gdy ekspozycja na tę samą broń się utrzymuje. Przejście za pełną
osłonę z zachowaną linią i poprawą własnego strzału wyprzedza ochronę.
Pozostałe scenariusze obejmują nową linię drugiego wroga, zniknięcie
linii, ominięcie osłony przez dany atak i niepełny odczyt.

W zbiorczej próbie Windows WOTC sprawdzić w Gas Station ruch rannego
żołnierza, gdy dostępne są osłona, strzał i ochrona partnera. Porównać
oceny przed wyborem akcji. Po ruchu potwierdzić dostępność strzału z
nowego pola i ewentualne ponowne rozważenie Aid Protocol.
