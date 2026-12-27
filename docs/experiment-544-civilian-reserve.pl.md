# Próba dodatkowego podejścia do cywila, #544

## Dowody przed zmianą

W Police Station (S8, v125) od D73 do D93 uratowano 0 cywilów,
pozostało 6, wymagano 6. W D83–88 sześć kolejnych wpisów Q7817,
Q7859, Q7888, Q7986, Q8017 i Q8055 wskazywało brak wolnych prób.
Nie sprawdzono żadnego dodatkowego podejścia. W trzynastu innych
decyzjach ostatnią przeszkodą była ekspozycja, w dwóch ważniejszy
plan. Te dane nie przesądzają, czy istniała bezpieczna droga.
Uwzględniamy stan podczas działania Autoplay. Według testera kody
dotyczące AP i ukrycia były wtedy wyłączone.

## Kontrola na v156

W test_civilian_rescue_choice, przy 6 pozostałych i 6 wymaganych,
tylko żołnierz 100 miał dodatkowe pole (2,1,1). Pięciu żołnierzy
zużyło 20 zwykłych prób i 4 dodatkowe. Wybrano postęp ku cywilowi
20 za 55,51265. W odwrotnej kolejności 100 znalazł się na piątym
miejscu i nie sprawdzono jego drogi. Przy sześciu żołnierzach obie
kolejności dały 24 zwykłe próby, 0 dodatkowych i zachowanie planu
za 2. Gdy szósty żołnierz mógł dojść bezpośrednio do pierścienia
ratunku, wygrał za 105 po 23 próbach w obu kolejnościach.

## Podział pracy w v157

Zapas oznacza liczbę uratowanych plus liczbę dostępnych według licznika
misji pomniejszoną o liczbę wymaganą. W S8 gra wskazywała sześciu
dostępnych, chociaż znaczników było siedem. O rezerwie rozstrzyga
licznik. Nieznana liczba dostępnych, osiągnięcie celu i stwierdzony
brak wystarczającej liczby osób nadal wyłączają tę politykę.

Przy zerowym zapasie kontroler przydziela 23 z 24 prób do pierwszego
przeglądu. Jedna próba oznacza zapytanie o najbliższe dostępne pole
albo odczyt jednej niebieskiej listy w dodatkowym przeglądzie. Pusta
lista też zużywa próbę. Każdy z pierwszych pięciu żołnierzy może
zużyć do czterech zapytań. Dla szóstego pozostają co najmniej trzy
zapytania w zwykłej kolejności.

1. Bezpośrednie podejście do najbliższego cywila.
2. Jeśli ta próba zawiedzie, podejście do połowy drogi.
3. Bezpośrednie podejście do drugiego najbliższego cywila.

Przy pełnym zużyciu 23 prób szósty żołnierz może stracić próbę
do połowy drogi do drugiego cywila. Oba bezpośrednie podejścia
mieszczą się w limicie. Po przeglądzie całej drużyny kontroler
jednorazowo zwraca odłożoną próbę do wspólnej puli. Jeżeli jest
już zwykłe podejście albo ważniejsza akcja, dodatkowe sprawdzenie
pozostaje niewykorzystane. Przy zapasie 1 obowiązuje dotychczasowe
24 bez rezerwy i kolejność skanowania z [#430](experiment-430-civilian-approach.pl.md).

Do dodatkowego przeglądu trafia do sześciu kandydatów. Przy zerowym
zapasie o kolejności decyduje odległość żołnierza do najbliższego
rozpoznanego znacznika w jednostkach siatki gry. Przy równej odległości
pierwszeństwo ma niższe ID. Odległość służy wyłącznie do ustalania
kolejności zapytań. Nadal wolno sprawdzić maksymalnie cztery dodatkowe
listy, najwyżej jedną na żołnierza, w ramach pozostałej puli. Nie ma
gwarancji znalezienia drogi u innego kandydata po wyczerpaniu limitu.

## Sprawdzenie trasy i rozkazu

W X2ReachableTilesCache z SDK WOTC GetClosestReachableDestination
zwraca pole, GetAllPathableTiles udostępnia listę w zadanym limicie
kosztu, a BuildPathToTile zwraca powodzenie i ścieżkę. Odczyt samego
pola nie wystarcza do wydania rozkazu. W pierwszym przeglądzie przy
zerowym zapasie dwa różne cele jednej jednostki mogą zwrócić to samo
pole. Po sprawdzeniu postępu wobec każdego celu współdzielimy
wynik kontroli tej drogi i ryzyko w obrębie pojedynczego wywołania.
Odmowa ze względu na brak postępu do pierwszego cywila nie wyklucza
postępu do drugiego. Odrzuconej niebezpiecznej drogi nie budujemy
drugi raz. Dodatkowa próba nadal wyklucza już badane końce tras.

Dodatkowe podejście wymaga natywnej oferty ruchu i prawidłowych AP,
aktualnej pamięci zasięgu, potwierdzonego kosztu, wsparcia na trasie
oraz kontroli zagrożeń na każdym kroku. Próg dodatkowej ekspozycji
pozostaje równy 8. Rezerwa nie odnawia limitu kontroli ukrycia ani osłon.
Po wydaniu pierwszej dodatkowej próby zapisujemy historię, ramkę, indeks
i gracza z początku sprawdzenia. Pauza, OFF i zmiana gracza w trakcie
wywołania nie uprawniają do wysłania wyniku. Po powrocie do tej samej
ramki nie ponawiamy dodatkowego przeglądu. Kolejna ramka ma osobną pulę.

Przed wykonaniem ruchu do cywila przy zerowym zapasie kontroler ponownie
sprawdza aktywnego gracza, żołnierza, mapę, historię i aktualną ofertę
StandardMove. Decyzja nadal konkuruje z leczeniem i eliminacją ostatniego
zagrożenia. W S6 D102 gra potwierdziła dwa cele mimo tylko dwóch
bezpośrednio odnotowanych ratunków. Nie wolno z góry wykluczać tej drogi
do zwycięstwa. Samo zbliżenie lub wejście w promień nie potwierdza ratunku.
Zachowanie wrogów pozostaje po stronie AI gry.

## Interpretacja raportu

W v157 istniejący odroczony znacznik civilian_choice dla zapasu 0 lub 1
trafia do decision_evidence.decisions[].civilian_probes i podsumowania
tekstowego. Nie ma dodatkowego odczytu mapy ani dodatkowego wpisu.

| Pole | Znaczenie |
|---|---|
| ordinary_probes, alternate_probes, probes_left | Próby zwykłe, dodatkowe i pozostałe. Ich suma wynosi 24. |
| reserved_probes | Część pierwotnej puli odłożona na koniec. Nie dodawać do powyższej sumy. |
| cover_left, concealment_left | Stan limitów kontroli osłon i ukrycia na końcu porównania. |
| alternate_reason | Przyczyna pominięcia, przeszkoda na ostatniej opłaconej drodze lub rodzaj zwycięskiej propozycji. |
| alternate_choice | Skipped oznacza pominięcie, rejected odrzucenie podczas planowania, a move, heal i kept_plan opisują wynik porównania. |
| approach_kind, approach_target | Typ najlepszego podejścia i ID cywila. Progress to zbliżenie, ring to przewidywane wejście w promień. |
| probe_history, probe_player | Ramka i gracz sprzed rozkazu. Analizator odrzuca zduplikowane i sprzeczne zapisy. |

Przyczyny cover_budget i concealment_budget rozróżniają brak środków
na kontrole. Wyczerpanie ostatniej próby po odrzuceniu za ekspozycję
pozostawia przyczynę exposure. Wykonanie rozkazu i odpowiedź gry mają
odrębne wpisy. Brak opcjonalnego znacznika nie rozstrzyga przyczyny.

## Kontrole i scenariusz do zbiorczego testu Windows WOTC

Na atrapach reguł sprawdzono wszystkie 720 kolejności sześciu aktorów
dla każdego z trzech przypadków. Przy braku zwykłej drogi kontroler
wybierał postęp ku cywilowi 20 po 23 zwykłych próbach i jednej
dodatkowej. Gdy żołnierz 105 mógł bezpośrednio wejść w promień cywila
20 albo 21, w obu wariantach wygrywał odpowiedni ratunek bez dodatkowego
zapytania. W każdym przypadku zbudowano jedną ścieżkę. Próby sprawdzają
tę konfigurację, nie odtwarzają nieznanej geometrii S8.

Po wszystkich zadaniach, na wyznaczonej wersji i z samym modem,
przeprowadzić wspólną próbę bez kodów.

1. W misji ratunkowej z sześcioma aktywnymi żołnierzami i zerowym zapasem
   znaleźć decyzję bez dostępnej zwykłej trasy. Porównać liczniki, powód,
   wybraną trasę i odpowiedź gry. Przy bezpiecznym końcu i niebezpiecznym
   kroku pośrednim sprawdzić, czy ruch został odrzucony.
2. Sprawdzić bezpośrednie wejście ostatniego żołnierza w promień oraz
   przypadek z zapasem 1. Zweryfikować przerwanie przez pauzę lub OFF,
   zmianę historii, AP i brak powtórzenia tej samej dodatkowej próby.
3. Porównać przypadek z legalnym atakiem na ostatniego wroga i rzeczywiste
   potwierdzenie celów przez grę. Zachować raport i mod-make.log.

Kompilacja i próba w grze pozostają otwarte. Osobny krok punktu 8
obejmie koszt czekania wobec zagrożenia i ratunku.
