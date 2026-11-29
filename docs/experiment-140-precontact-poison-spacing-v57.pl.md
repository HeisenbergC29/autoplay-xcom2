# #140 — przygotowanie przed pierwszym otwarciem kontaktu, trwałe AoE (v57)

Baza: `f7a30ac517f44ec0dd2a79f3730314c3b333b79d` (v56).
[Przydział LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/issues/140).
Zanonimizowany przypadek v56 Gas Station: wybrana pierwsza droga
Caution/revealed_native_geometry_los, następny ruch rozproszył jednego
żołnierza, dwaj inni strzelali i zostali objęci jednym Poison Spit.
Po 1 HP straty; native win +10900. Nie znamy faktycznej dostępności
bezpiecznego rozstawienia w tej próbie. Nie czytano surowego raportu.

## Polityka

- W trakcie istniejącego MakeDecision zachowaj jedną najwyżej ocenioną
  zwykłą kandydaturę mission z Clear i istniejącym iCandidateFirstBlue > 0,
  bez emergency. Warunek rzeczywistej CanUseMove przed zachowaniem.
  To ticket z już wykonanych pełnych sprawdzeń planera: native blue,
  hazard/support całej trasy, ekspozycja, explosive/cover, concealment,
  kompletny bieżący kontakt. Nie wykonujemy drugiego wyszukiwania
  ścieżki, BuildPathToTile ani AssessRoute. Przy remisie pierwsza.
  To pojedyncza propozycja, nie optymalizacja całej formacji.
- Po zakończeniu dotychczasowej konkurencji wybór rozpatruje tylko
  finalny mission move z Caution wynikającym z rzeczywistego
  revealed_native_geometry_los albo moving_soldier_detection.
  Unknown/budget/destructive_traversal nie uruchamiają polityki.
  Bez aktywnej zasadzki, bieżącego/pamiętanego kontaktu, pilnego
  leczenia, gotowej natywnej interakcji, deadline, krwawienia lub
  ewakuacji; bez ponownego ChooseInteraction (zapamiętano jego wynik).
  Nie zastępujemy wybranego strzału, leczenia, ratunku, loot ani X4.
- Ponowna końcowa bramka CanUseMove bez wyjątków odwiedzin, sprawdzenie
  zgodności startu obu tras, tej samej historii, własnego żywego
  działającego żołnierza, dwóch AP / standard AP / movement AP,
  HasLegalMove, braku poison escape i kosztu native <= GetMobility.
  Nie nadajemy AP, nie obniżamy wymagań legalności ani pełnych
  sprawdzeń planera. Nie oceniamy utraconego hipotetycznego strzału:
  zakres tylko przed kontaktem, zwykła punktacja ruchu zachowana.
  Ruch blue kosztuje jeden rzeczywisty AP; nie wymuszamy strzału po nim.
- Najwyżej jedna zaakceptowana zmiana rozstawienia na własną turę
  (po native success; reset tury, zmiany/rewind epoki i OFF).
  Ruch zapisuje swoją zwykłą pamięć route goal, ale bez biletu drugiego
  blue. Jeżeli nie ma lepszego kandydata, pozostaje oryginalny opener,
  nawet jeśli jego Caution jest nieuniknione. Nie tworzymy NoPlan.

## Dane i geometria

APX_PreContactPoison jest odrębnym Object, wewnętrzne structy nie
przechodzą przez granice klas. ReadUnitPoisonFields z #145/#147
czyta aktualne wyposażone zdolności z istniejącej listy autoryzowanych
hostiles. Maksymalnie 16 wrogów (większa lista => brak przygotowania),
32 potwierdzone koperty (overflow => brak przygotowania), istniejący
limit 128 zainstalowanych wierszy na wroga. Żywy aktywny wrogi
punktowy footprint, nie reclaimable controlled ally. Wiersz: source
ID >0 i potwierdzony status, dokładny world effect i cylinder,
znane dodatnie nominalne range/radius/height/field turns, known
ground-only true. Górna granica range/radius 1000 m jako guard.
Nie używamy nazwy Vipera, broni lub zdolności. Brak potwierdzonego
wiersza nie oznacza braku innych AoE. Nie czytamy enemy AP/ammo/
cooldown/charge/intent. Trwałość pola oddzielona od bezpośredniego
statusu, nie zastępujemy jej iNumTurns statusu.

SDK: XComWorldData.GetPositionFromTileCoordinates zwraca wektor
w jednostkach świata, WORLD_UNITS_TO_METERS_MULTIPLIER=1/64.
Jedna para własnych żywych jednostek o UnitSize=1, ten sam poziom
TTile.Z, poziomy dystans <= 2*radius i dystans 3D środka pary od
aktualnego castera <= throw. To próbka geometryczna możliwości
wspólnego pola (nie dowód native target, LOF, wysokości powierzchni
czy trafienia). Przyjmujemy obecne pozycje wrogów, nie przewidujemy
ruchu, ataku, gotowości lub odporności. Lista obejmuje wszystkie
potwierdzone koperty z obecnego snapshotu, nie dowodzi że caster
należy do grupy, która otworzyła kontakt (assessor nie zwraca
tożsamości detektora). Ryzyko może być niedoszacowane (np. środek
nie w zasięgu, ale inny legalny center w zasięgu; inne poziomy,
unsupported AoE), lub przeszacowane (native przeszkody/ground/
immunities). Nie jest przewidywaną liczbą trafień.

Up to 12 własnych żywych jednostek (także downed potencjalne cele,
bez cywili, kosmetycznych i usuniętych), wyklucz nieobsługiwane
footprinty lub overflow. Licz unikalne pary, nie wielokrotność
wrogich zdolności. Trzy porównania: bieżące ustawienie, tylko
zmiana końca wybranego openera, tylko zmiana końca kandydata
przygotowania. Bez mutacji historii. Maks. 66 par * 32 koperty
* 3 = 6336 prostych sprawdzeń geometrii; dodatkowe odczyty #145
mają swoje istniejące limity. Bez zwiększenia budżetów kontaktu,
osłon lub concealment. Nie mierzono czasu odczytu w grze.

Premia = min(22, 13 * (min(current_pairs, opening_pairs) -
prepared_pairs)), tylko jeśli redukcja >0, ordinary score >2,
i wynik ściśle większy niż opening score. Stare koszty/AP/ocena
propozycji są uwzględnione przez actual ChooseMove, niczego nie
przeliczamy jako gwarantowane uniknięcie obrażeń.

Dowód wybranej drogi pozostaje w tym samym rekordzie chosen
(accepted) z route_contact_assessment. Pole aoe_preparation
wskazuje prepared/pairs_current/pairs_opening/pairs_prepared/
envelopes/ordinary_score/opening_score/preparation_score/opener_unit
albo konkretny powód zachowania openera. Bez nowego rekordu
przed native accepted. Zachowana proweniencja move_planner=mission.

## Odtworzenie syntetyczne

Testy test_precontact_poison.py używają rzeczywistego #145 readera
dla wyposażonej RenamedPersistentField (12 pól = 18 m, promień 4 m,
wysokość 3 m, field turns 2), 8 znanych hostiles, dwóch własnych
żołnierzy, aktualnych bramek ChooseMove i AssessRoute, rzeczywistego
CanUseMove/TraceCandidateMove oraz nowej końcowej konkurencji.
Natywne pozycje, cache, AP, LOS, współczynniki pozycji oraz
pełne sprawdzenia cover/exposure są kontrolowanymi doubles,
nie uruchomieniem WOTC. Dwa ruchy z openera ocenione Caution,
jedna przygotowująca droga Clear. Po wyborze nie wykonujemy
dodatkowej oceny kontaktu.

| Kontrola | Oryginalny opener | Przygotowanie |
| --- | ---: | ---: |
| Aktualna liczba potencjalnych par | 1 | 1 |
| Potencjalne pary po wybranym ruchu | 1 | 0 |
| Zwykła punktacja ruchu | 41 | 33 |
| Wynik porównania | 41 | 46 |
| Status trasy | Caution | Clear |
| Kroki wybranej trasy | 5 | 7 |
| Dodatkowe AssessRoute/BuildPathToTile | 0 | 0 |
| Bilet następnego blue po przygotowaniu | — | 0 |

Wspólne planowanie: 3 oceny, 15 sprawdzonych pól, 106 par,
6 LOS; z 128/1024/512 zostaje 113/918/506. Rzeczywista
konkurencja i finalna bramka odwiedzin. Warianty: odwiedzony
koniec, wcześniejsze przygotowanie, pilna interakcja, deadline,
patrol, istniejący kontakt => oryginalny opener. Zmiana
promienia 4->5 lub range12->2, lifetime0, source niepotwierdzony,
brak legalnego blue/AP, poison escape, stary indeks historii,
niezgodny start drogi, footprint/limity nie pozwalają na zamianę.
Przy odrzuconym native order nie ustawiamy flagi przygotowania.

## Weryfikacja i odbiór

Publiczne CI i pełny aktualny SHA w [PR #157](https://github.com/HeisenbergC29/autoplay-xcom2/pull/157).
SDK ZIP CRC (4171 wpisów) PASS; bezpośrednio sprawdzone deklaracje
IsFriendlyUnit, NumActionPoints, NumActionPointsForMoving, UnitSize,
GetPositionFromTileCoordinates, GetPathCostToTile, GetMobility i stała
konwersji. Nowa klasa dodana do jawnej allowlisty check-compiled-package,
z zachowaniem starszych paczek. Pełny prywatny zestaw, pełny audyt
odwołań SDK, lokalny git diff --check i kompilacja/rozgrywka Windows
NOT RUN przez HELPER. Rewizja runtime v57 (nierozprowadzona).
PR #156 równolegle także zawiera identyczne zmiany markerów v57;
nie zmieniono jego MissionPlanner, zmiana granicy adaptera wspólnego
budżetu jest niezależna. LEAD odpowiada za wspólną rewizję i integrację.

Po integracji i wskazaniu paczki: Windows make 0 błędów/ostrzeżeń,
ta sama Gas Station bez ręcznego ruchu. Przy pierwszej wybranej
Caution sprawdzić aoe_preparation reason w istniejącym chosen,
identyczne AP i native accepted, pary/score przed i po, wybór
następnego ruchu, rzeczywiste otwarcie kontaktu i ew. Poison Spit,
HP i utracone AP. Przy braku alternatywy nie wymuszać opóźnienia.
Próba pilnego celu/aktywnego patrolu nie powinna wykonać tej
zamiany. Zmierzyć rzeczywistą latencję. Raporty wyłącznie do LEAD.
Nie obiecujemy uniknięcia ataku ani lepszego końcowego wyniku.
Rozstawienie po otwarciu, ostatni AP/strzał i #141 pozostają osobne.
