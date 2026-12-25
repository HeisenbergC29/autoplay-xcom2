# Punkt 10 · Pierwszy kontakt i gotowość do zasadzki

[Zadanie #492](https://github.com/HeisenbergC29/autoplay-xcom2/issues/492) obejmuje porównanie z [v138](https://github.com/HeisenbergC29/autoplay-xcom2/tree/b5ac348957233c41272f55fbc86e32959a046f93) na kontrolowanych obserwacjach. W v139 kontroler zachowuje jeden rozkaz na decyzję. Wszystkie wartości w tabeli są ocenami kandydatów w planowaniu. Wpływ na wynik misji i częstość odwrotu wymaga sprawdzenia w grze.

## Podejście bez ukrycia

Obaj żołnierze mają po 5 HP i dwa zwykłe AP. Pierwszy kontakt, długości tras i bazowe oceny zostają stałe. Po ruchu zostaje jedno AP. Jednostka 1 zachowuje strzał, jednostka 2 ma karabin wymagający dwóch AP. W punkcie docelowym istnieje geometryczna linia do pierwszego przeciwnika. Z pozycji startowej partner go nie osłania.

| Wariant | Jednostka 1 | Jednostka 2 | Decyzja |
| --- | ---: | ---: | --- |
| v138, sam karabin | 31 | 36,5 | Idzie 2, po ruchu brakuje jej AP na strzał |
| v139, sam karabin | 31 | 27 | Idzie 1, zachowuje możliwość odpowiedzi |
| v139, dostępny pistolet | 31 | 38 | Idzie 2 z prognozowaną odpowiedzią z pistoletu |
| v139, jedyna propozycja to ruch 2 | — | 27 | Idzie 2, zachowujemy możliwość postępu |
| v139, pusty magazynek 1 | 81 za przeładowanie | 27 | Jednostka 1 przeładowuje na miejscu |

Wartość bazowa jednostki 2 to 39. Dotychczasowy koszt 2,5 nie wystarczał do zmiany decyzji. Przy pełnym potwierdzeniu utraty opcji z powodu AP stosujemy większą z dotychczasowej wartości ryzyka i 12, czyli równowartości dwóch niepokrytych zagrożeń w `OpeningDeficitCost`. To lokalna heurystyka. Pozostaje dolna granica konstruktywnego ruchu. Przy braku zasięgu karabinu już sama geometria wyklucza strzał i zostaje 36,5. Osłona tego samego celu przez partnera lub tani strzał wyklucza dodatkowy koszt. Brak danych nie potwierdza linii ani utraty opcji.

1. `OpeningMovePoints` sprawdza aktualny początek, koszty kroków i pulę po niebieskim ruchu. `OpeningShotLanes` używa bieżącego wyposażenia, amunicji, akcji i typów AP. Karabin musi wcześniej kosztować całą pulę co najmniej dwóch AP i mieć linię do pierwszego kontaktu z końca rozważanej trasy. Osobno sprawdzamy wyposażony `PistolStandardShot` z kosztami Quickdraw i amunicji. `AA_NoTargets` może dać prognozę geometryczną. Do natychmiastowego strzału potrzebna jest legalna oferta gry.
2. Przy aktywnej pełnej informacji `ScoreRoutineContact` porównuje zwykłe trasy bez ukrycia. Widzi do czterech zagrożeń, sprawdza do sześciu partnerów wśród 96 wpisów, a na geometrię trasy i odpowiedzi wydaje najwyżej po 32 próby widoczności z dostępnego przydziału. Limit listy wynosi 512 akcji, w tym do 64 kwalifikujących się ofert. Badanie utraconego strzału korzysta z tej samej puli. Tryb z ograniczoną wiedzą, termin, krwawienie i ewakuacja zachowują dotychczasową ścieżkę.
3. Po porównaniu ze staniem i innymi wykonawcami `APX_ContactApproach` sprawdza tylko zwycięską trasę do zapisanego punktu jednego z najwyżej sześciu strzelców z luką. Ratunek, leczenie, gotowy cel, patrol, walka, decyzja o detonacji i wykorzystane przygotowanie wykluczają skrót. Trzy wcześniejsze pola z pierwszej połowy trasy, najwyżej do szóstego kroku, konkurują o jedną rekonstrukcję. Cel misji musi pozostać ten sam. Po uwzględnieniu pamięci ruchu, zysku pozycji i kosztu wymagamy przewagi co najmniej 1 punktu. W próbie skrót ma 33,5 i zastępuje 32,5, ale przegrywa z 32,51.
4. Natywna trasa musi mieć mniej kroków, najwyżej sześć i koszt jednego niebieskiego ruchu. Obowiązują znane pola, wsparcie, zagrożenia, ukrycie, koszt pośredni, powtórzenia, pełna ponowna ocena kontaktu, ekspozycji i wybuchowego otoczenia. Wykorzystujemy pozostałe limity. Skrót z nieznanym wynikiem odpada. Przyjęty skrót zużywa wspólną możliwość przygotowania i nie daje dodatkowego ruchu.

## Zasadzka

Przy trzech tych samych postaciach samo posiadanie AP nie potwierdza osłony. W v138 otwierający i partner z możliwością włączenia Overwatch dawali `ready=2`. Teraz ta sama obserwacja daje `ready=1 reserved=0 armable=1`. Kontroler może zlecić przygotowanie. Dopiero zgodna rezerwa, legalna reakcja na tego wroga i możliwość utraty ukrycia dają `ready=2 reserved=1 armable=0`. Zmiana linii lub zachowanie indywidualnego ukrycia odbiera potwierdzenie reakcji.

`CountRangedOpeningSupport` uwzględnia także bieżący legalny strzał w dokładnie tego wroga. Sprawdza do sześciu partnerów wśród 96 wpisów, kończy po dwóch potwierdzeniach. Kontrola strzału obejmuje do 128 akcji i 64 celów na akcję. Przy ponad 64 efektach indywidualnego ukrycia wynik ujawnienia pozostaje nieznany. Licznik ról w `ambush_readiness` obejmuje też otwierającego i legalne wsparcie. Limity przygotowań i czekania na patrol pozostają bez zmian. Rezerwa nie gwarantuje wyzwolenia strzału.

## Wysłanie i powtórzenie próby

Przed wysłaniem sprawdzamy stan OFF, pauzę, mapę, historię, gracza, właściciela, aktualność listy do 512 akcji i legalność oferty. Dla ruchu obowiązuje `StandardMove` i kontrola powtórzeń. Dla akcji zachowujemy wybrany cel i do 64 dodatkowych celów. Trwała niespójność w tym samym stanie pozwala na jedno ponowne planowanie, po czym kontroler zatrzymuje się przed wysłaniem. Odmowa silnika po wysłaniu pozostaje osobnym zdarzeniem.

- WOTC SDK, `X2Ability_WeaponCommon.uc`, wiersze 299–350 i 395–446, `X2Item_DefaultWeapons.uc`, wiersze 1311, 1366 i 1423, `X2AbilityCost_ActionPoints.GetPointCost`, `X2AbilityCost_QuickdrawActionPoints`, `X2AbilityCost_Ammo.CanAfford` oraz `X2TacticalGameRuleset.GetGameRulesCache_Unit` stanowią podstawę odczytów.
- `PYTHONPATH=tests python -B -m unittest test_contact_choice_v139 test_opening_readiness test_ambush_readiness test_safe_contact_opening` wykonuje fragmenty źródeł i metod z kontrolowanymi odpowiedziami silnika. Testy śledzą wybór, odrębną rekonstrukcję krótkiej trasy i wysłanie ruchu lub przygotowania do granicy wywołania silnika. Pełny przebieg obejmuje też istniejące testy przygotowania, osłony po otwarciu, detonacji i powtórzeń.
- Windows WOTC i misja **NOT RUN**. Po wspólnej integracji w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) odtworzyć z tego samego zapisu kontakt bez ukrycia z karabinem za dwa AP, kolejno bez wsparcia, z partnerem i z pistoletem. Porównać `lost_ap_cost`, `full_ap_gap`, `contact_choice`, `contact_approach=shorter`, faktyczną trasę, dostępne po ruchu akcje oraz ewentualny odwrót. W ukryciu porównać te same postacie przed i po uzyskaniu rezerwy, moment otwarcia oraz faktyczną reakcję. Powtórzyć bez zapisu diagnostyki. Sprawdzić również OFF i pauzę przed wysłaniem.
