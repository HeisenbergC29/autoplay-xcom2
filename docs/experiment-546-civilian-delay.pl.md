# Koszt czekania przy zerowym zapasie cywilów, #546

## Punkt wyjścia w v157

W Police Station (S8, v125) w turze 10 przez D85–87 oddział przeładowywał
broń, a w D88–93 włączał czuwanie. W 39 wpisach candidate było
6 przeładowań, 28 czuwań i 5 czuwań z pistoletem. Q8404 potwierdza
włączenie ostatniego czuwania w H2479. Nie ma przypisanego wyniku strzału
reakcyjnego. Przy zakończeniu w H2547 pozostało pięciu cywilów przy
wymaganych sześciu. Nie da się na tej podstawie wywnioskować, że
dostępna była konkretna interwencja. Według testera kody dotyczące AP
i ukrycia były wyłączone w czasie pracy Autoplay.

Przy wyniku bazowym 44 i szansie eliminacji 0,8 dotychczasowe
CivilianAttackScore daje 68 dla wroga blisko cywila i 44 poza promieniem.
Sama odległość nie rozróżnia przypadków z linią ognia i za ścianą.
Trzeba zachować możliwość uzyskania 188 za ocenioną na 100% eliminację
ostatniego przeciwnika w aktywnym celu Sweep (S6 D102).

W kontroli #544 na sześciu żołnierzach bez zwykłej drogi, dla ekspozycji
8 na kroku pośrednim dodatkowe zbliżenie otrzymuje 43,51265 punktu.
Wygrywa z 2 i 12, przegrywa z 70. Przy 8,1 droga zostaje odrzucona.

## Reguła v158

Model działa przy potwierdzonym zerowym zapasie z licznika misji.
Odczytuje raz na decyzję rozpoznane znaczniki cywilów i znanych
przeciwników zgodnie z ustawieniem pełnego rozpoznania. Wiedza o wrogu
za zasłoną nie udostępnia strzału. Dla każdej jednostki gracza liczy
się jej aktualna oferta z legalnym celem. Wróg pozostaje pod kontrolą AI.

### Co grozi cywilowi

APX_CivilianDelay sprawdza do 24 znaczników i 16 znanych przeciwników.
Każdą broń główną odczytuje dla całej decyzji. Przy broni dystansowej
uwzględnia bieżącą amunicję w magazynku, zasięg broni i wzroku oraz
linię między polami. Dla jednostki walczącej wyłącznie wręcz przyjmuje
zasięg samego uderzenia powiązanego z tą bronią, bez hipotetycznego
dojścia, i sprawdza widoczność pola. Nie wycenia w ten sposób stożka.
Próg to maksymalne zwykłe obrażenia po przybliżonym uwzględnieniu
pancerza wobec HP i tarczy danego cywila. Brak danych potrzebnych do
porównania lub przekroczenie limitu wyłącza premię za zagrożenie.
Niepełny zbiór nie może dać pozornej premii za usunięcie jedynego wroga.

To oszacowanie zagrożenia w aktualnym położeniu. Nie przewiduje wyboru
celu przez AI, późniejszej zmiany pozycji, aktywacji grupy, specjalnych
ataków ani wyniku losowania. W szczególności brak rozpoznanego zagrożenia
bezpośredniego nie oznacza bezpieczeństwa. Osobne porównanie ratunku
z samoleczeniem zachowuje dotychczasową ocenę ryzyka ratownika.

### Co można zrobić teraz

- Przy jednej legalnej ofercie ataku na jedno źródło premia wynosi
  najwyżej 30 razy oszacowanie szansy eliminacji przy pełnym trafieniu
  lub krytyku, podzielone przez liczbę źródeł zagrażających temu samemu
  cywilowi. Draśnięcie nie dostaje tej premii. Gdy wróg zagraża kilku
  osobom, wybieramy największy pojedynczy udział. Nie sumujemy osób ani
  wcześniejszej premii za bliskość. Wyjątkiem pozostaje osobna reguła
  ostatniego wroga w aktywnym Sweep.
- Weryfikujemy pełną niebieską drogę w dotychczasowej puli 24 prób.
  Przewidywane wejście w promień zagrożonego cywila może uzyskać
  do 30 punktów niezależnie od liczby zagrożeń. Jeżeli zamiast
  zbliżenia żołnierz straci możliwość niebieskiego ruchu po najlepszej
  dostępnej akcji oczekiwania, zbliżenie otrzymuje najwyżej taki
  ułamek 30 punktów, o jaki skraca odległość. Próg ekspozycji 8,
  limity kontroli, koszt i bezpieczeństwo całej trasy nadal obowiązują.
  Przy zapasie 0 również zwykłe zbliżenie jest oznaczone jako progress.
- Zachowujemy istniejącą skalę presji 30. Dodatkowe punkty ograniczamy
  do połowy dodatniej różnicy między 107 a bieżącą wyceną. Dzięki
  temu bonus nie przekracza progu ważniejszych działań i nie wyrównuje
  wszystkich dróg do jednej oceny. To heurystyka w punktach planisty.
- Porównujemy najsilniejszą zwykłą ofertę przeładowania lub czuwania
  danego żołnierza. Dla przeładowania sprawdzamy właściciela, broń,
  obsługiwany koszt i dodatki bez wywoływania funkcji darmowego
  przeładowania. W zwykłej walce, jeśli przeładowanie już wcześniej
  przewyższało bazowy wynik aktualnego zwykłego strzału z broni głównej
  lub pistoletu i pozostają AP odpowiedniego typu na ten sam strzał,
  porównujemy obie możliwości z tą samą pojedynczą premią. Reakcja
  władcy, niepewny koszt i zagrożenie na obecnym polu wykluczają takie
  promowanie przeładowania. Czuwanie nie daje gwarancji strzału.
- To porównanie pierwszego rozkazu. Nowa historia wymaga ponownego
  rozpoznania. Nie tworzymy oferty strzału z pustej broni po zakładanym
  przeładowaniu. Przed wysłaniem następuje ponowna kontrola ramki, gracza,
  jednostki i aktualnej oferty. Zachowujemy OFF, pauzę i ograniczenie
  powtórzeń. Nie zmieniamy reguł przy dodatnim zapasie.

### Źródła i ograniczenia

W SDK WOTC sprawdzono X2TacticalGameRuleset.GetGameRulesCache_Unit
(tożsamość i LastUpdateHistoryIndex), XComWorldData.CanSeeTileToTile,
X2WeaponTemplate.iRange, XComGameState_Item.GetClipSize,
X2Ability_DefaultAbilitySet (StandardMove), X2AbilityCost_ActionPoints
(CanAfford, GetPointCost, ApplyCost), X2Ability_WeaponCommon.Add_PistolStandardShot
i X2AbilityCost_QuickdrawActionPoints. Quickdraw zmienia zużycie pozostałych
punktów po strzale. Samo opłacenie strzału nadal wymaga właściwego typu AP.

Raport odróżnia pomiar od wyniku. W istniejącym odroczonym wpisie
civilian_choice zapisujemy powód i plan przed rozkazem. W JSON
decision_evidence.decisions[].civilian_delay zawiera przykładową parę
cywil i zagrożenie, najsilniejszą ofertę oczekiwania zespołu oraz
osobno atak i drogę z własną parą, liczbą zagrożeń, premią i oceną.
W polu wait wewnątrz interwencji jest identyfikator konkurencyjnej
zdolności jej wykonawcy. Może być inny niż najlepszy w całym zespole.
AP równe 1 oznacza zachowanie kosztu w modelu, 0 utratę, a −1 brak
potwierdzenia. Lost_credit podaje część premii utraconą według tej
projekcji. Przy braku potwierdzenia pozostaje puste. Wartości są sprzed
końcowych korekt drużyny i niezależnej kontroli zagrożeń na trasie.

No_intervention oznacza brak wycenionej interwencji przeciw rozpoznanemu
zagrożeniu. Szczegóły blokady drogi zachowuje civilian_probes.
No_direct dotyczy tylko rozpatrywanych źródeł. Unknown i budget
odróżniają braki danych i przekroczenie limitu. Brak opcjonalnego wpisu
nie potwierdza braku ofert. Niezależne pola decyzji i status odpowiedzi
gry rozróżniają przyjęcie, odmowę i powiązany wynik. Trafienie,
eliminacja, reakcja czuwania i zmiana licznika wymagają własnych dowodów.

## Powtarzalne kontrole

W test_civilian_delay_v158 przy 25% pełnego trafienia w aktualne źródło
wynik strzału z pistoletu rośnie z 31,45 do 38,95. Przeładowanie za 35
przegrywa przy ostatnim standardowym AP i wygrywa za 42,5 przy dwóch.
Standardowy AP i punkt tylko na ruch dają zwycięstwo strzału. Ściana
między wrogiem i cywilem przy tym samym dystansie przywraca zwycięstwo
przeładowania za 35. Dodatkowe podejście o jedno z sześciu pól przy
koszcie 8, ekspozycji 8 i ostatnim AP rośnie z 34 do 39. Odmowa gry
pozostaje odmową. To próby na kontrolowanych danych i atrapach SDK.

### Jedna próba Windows WOTC i gry po wszystkich zadaniach

1. Na wyznaczonym wspólnym SHA, w misji ratunkowej bez kodów uzyskać
   zerowy zapas. Porównać w raporcie HP, tarczę, broń, zasięg,
   linię ognia i ID źródła z pozycjami na mapie. Sprawdzić przypadek
   za ścianą i dwóch zagrożeń dla jednego cywila.
2. Przy strzale z pistoletu i przeładowaniu broni głównej sprawdzić
   jeden i dwa dostępne AP, typy AP, zachowanie po przeładowaniu,
   odmowę niedostępnego strzału i ponowną ocenę po wyniku.
3. Porównać zbliżenie, wejście w promień, bezpieczny koniec z ryzykownym
   krokiem pośrednim i brak drogi. Sprawdzić oddzielnie przyjęcie
   rozkazu, wynik oraz zmianę licznika. Zweryfikować czuwanie z reakcją
   i bez niej, pilne leczenie, ostatniego przeciwnika, pauzę i OFF.
