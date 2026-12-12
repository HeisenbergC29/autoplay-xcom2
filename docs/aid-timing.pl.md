# Aid Protocol a ruch odbiorcy ochrony

[Zadanie #346](https://github.com/HeisenbergC29/autoplay-xcom2/issues/346)

## Scenariusz do wspólnej próby WOTC

Sprawdź turę z dostępnym Aid Protocol oraz legalnym ruchem odbiorcy za
osłonę. Porównaj zmianę pozycji w obecności widocznej reakcji wroga i przy
braku potwierdzenia jej gotowości. Sprawdź również ruch samego specjalisty,
pozostałe AP, innego zagrożonego sojusznika i sytuację z odsłoniętym końcem
trasy. Po ruchu porównaj faktycznie dostępne akcje z wcześniejszą oceną.

## Jak działa porównanie w mission-report-v83

`APX_CombatPlanner.ChooseAction` wycenia zwykły Aid Protocol na podstawie
widocznych przeciwników. Przy rozpoznanych atakach gwarantowanych, pośrednich
lub typu DeadEye sama obrona nie daje korzyści. Wróg z atakiem celowanym
i atakiem omijającym obronę nadal stanowi zagrożenie. Nie wiemy, który wybierze.
Nieznane reguły trafienia pozostają w ocenie. Threat Assessment zachowuje
dotychczasową ocenę ze względu na dodatkową reakcję.

`APX_Controller.MakeDecision` zbiera zwykłe propozycje ruchu w walce z
planera misji, również te z niższą oceną niż ochrona. Po ocenie całej drużyny
`APX_AidTiming` rozpatruje zwycięskie Aid i trasę dokładnie tego odbiorcy
z tej samej decyzji. Obowiązują kontrola odwiedzonych pól, koszt niebieskiego
ruchu, zgodność historii, legalny indeks celu i końcowa kontrola zagrożeń.
Porównanie nie przejmuje ratowania cywilów, pilnego leczenia, przygotowania
zasadzki, odwrotu awaryjnego ani gotowej interakcji. Nie generuje dodatkowej
trasy i nie próbuje przewidzieć decyzji następnej tury.

* Aktywna premia jest przypisana do żołnierza i zwykły ruch jej nie kończy.
  Porównanie sprawdza czas trwania, premię GREMLIN-a, odnowienie i wydatek
  jednego AP. Przy ruchu specjalisty sprawdza obie kolejności wydatków
  i zachowuje ocenione połączenie ochrony z atakiem.
* Po drodze liczą się linie strzału na krokach od pierwszego do docelowego.
  Widoczne uzbrojenie Overwatch ma znaczenie tylko dla takiej linii.
  Odczyt obejmuje najwyżej 256 stanów od poprzedniego końca tury gracza.
  Nie sprawdza rezerw przeciwnika. Późniejszy widoczny strzał lub luka w
  historii pozostawiają niepewność. Widoczna linia jest przybliżeniem.
* Jeśli reakcja jest możliwa i niepotwierdzona, zmiana wymaga ponad połowy
  HP, spadku ekspozycji co najmniej o połowę i braku wzrostu ryzyka na trasie
  ponad początkowe. Bez rozpoznanej linii wymagany spadek wynosi 25%.
  Są to progi planera. Nie wyrażają prawdopodobieństwa trafienia.
* U innego legalnego odbiorcy liczy się ekspozycja, która pozostanie po
  możliwej zmianie pozycji. Brak AP do ruchu lub jawna odmowa StandardMove
  pozwala uwzględnić obecną pozycję. Przy zachowanym ruchu wystarczy jedno
  potencjalnie osłonięte pole, by powstrzymać bezpośrednie przekierowanie.
  Używamy minimum dla pozycji bieżącej, propozycji ruchu i całej dostępnej
  listy pól. To ostrożne oszacowanie, bo trasa do osłony może być niebezpieczna.
  Brak listy lub przekroczenie limitu oznacza niepewność. Limity na decyzję
  wynoszą 16 celów, 16 kontaktów, 16 tras po 32 pola, do 256 pól na
  porównywanego sojusznika i 384 pary pole–kontakt dla całego przeglądu.
  Najpierw sprawdzani są kandydaci o najwyższej bieżącej wartości ochrony.
  Przy remisie decyduje identyfikator żołnierza. Przestawienie listy celów
  przez grę nie zmienia kolejności wykorzystania tego limitu.
* Przekierowanie wymaga przewagi nad wartością ochrony po ruchu o więcej
  niż 2 punkty plus odnowienie ograniczone do 4 tur. Jeśli nie ma lepszego
  odbiorcy, pozycja końcowa spada poniżej progu Aid (ryzyko 6), a ocena
  ruchu z tym marginesem sięga połowy wyceny ochrony na starcie, wygrywa
  sam ruch. Następna decyzja sprawdza stan od początku. Wszystkie te progi
  wymagają oceny w grze.

## Jak odczytać wynik

Wyszukaj `aid_timing` dla tej samej decyzji co `chosen`. Pole `order=0`
zachowuje ochronę, `order=1` oznacza ruch przed ponowną oceną, a `order=2`
zmienia indeks odbiorcy tej samej zdolności. Ostateczny rozkaz może się
zmienić podczas kolejnych kontroli bezpieczeństwa. Marker ma niski priorytet
przy wyczerpaniu limitu nagrania.

Porównaj `origin_risk`, `transit_risk`, `end_risk`, `reaction` i `post_value`.
Przy zmianie celu sprawdź `recipient`, `other`, `other_basis` i `other_value`.
Powtórz próbę z sojusznikiem bez AP, z zablokowanym StandardMove, z samymi
odsłoniętymi polami oraz z jednym potencjalnie bezpiecznym polem. Liczniki
`other_unknown` i `possible_cover` pozwalają rozróżnić brak danych od
możliwej ucieczki. Sprawdź również wersję z Threat Assessment i sytuację
z atakiem niezależnym od obrony. Testy w `tests/test_aid_timing.py` wykonują
kod decyzji na symulowanych danych gry. Kompilacja WOTC i gra pozostają do
wspólnej próby.
