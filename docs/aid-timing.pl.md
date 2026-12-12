# Aid Protocol a ruch odbiorcy ochrony

[Zadanie #346](https://github.com/HeisenbergC29/autoplay-xcom2/issues/346)

## Przyciągnięcie i kontrola od mission-report-v94

[Zadanie #370](https://github.com/HeisenbergC29/autoplay-xcom2/issues/370) rozszerza [wariant v83](#jak-działa-porównanie-w-mission-report-v83). W pierwszej ocenie liczy się obecne położenie każdego legalnego celu Aid Protocol, w tym specjalisty, jeśli gra oferuje ochronę własną. Po wyborze drużyny można porównać adresatów tej samej akcji również wtedy, gdy brakuje trasy pierwotnego adresata. Koszt samej ochrony sprawdzamy oddzielnie od możliwości wykonania ruchu i ochrony przez tę samą osobę.

Najpierw porównujemy samą wartość ochrony wszystkich celów. Dopiero dla zwycięzcy liczymy wartość zachowanego ataku specjalisty. W teście oceny 42 i 43,2 przy zachowanym ataku wartym 41 dawały wcześniej ten sam wynik 61, bo wkład przygotowania w kombinacji ma limit 20. Teraz wygrywa cel z oceną 43,2 niezależnie od kolejności listy, a wynik kombinacji nadal wynosi 61. Przy równych ocenach ochrony rozstrzyga mniejszy identyfikator obiektu.

### Co wynika z SDK i konfiguracji

Wszystkie klasy znajdują się w `XComGame/Classes` SDK WOTC.

- `X2Ability_SpecialistAbilitySet.AidProtocol` używa `SingleTargetWithSelf`, wymaga jednego AP i nie kończy automatycznie tury. `AidProtocolEffect` nakłada efekt do początku następnej tury. `X2Effect_AidProtocol.OnEffectAdded` podnosi `eStat_Defense` o wartość bazową i premię z szablonu GREMLIN-a.
- `X2Ability_Viper.CreateGetOverHereAbility` deklaruje bezpośredni `StandardAim`, zakres odległości, warunki celu, wolne sąsiednie pole, efekt przemieszczenia, próbę natychmiastowej aktywacji i specjalny punkt na związanie. `X2AbilityToHitCalc_StandardAim` przy zwykłym teście odejmuje obronę celu. W `DefaultGameData_SoldierSkills.ini` dostarczona baza obrony wynosi 20, odległość przyciągnięcia 288–1152 jednostek świata, a związania 96. W czasie gry odczytujemy załadowane dane.
- `X2Effect_GetOverHere.OnEffectAdded` preferuje wolne pole umożliwiające związanie. Zależnie od ustawień może wybrać inne sąsiednie pole. `X2Effect_ImmediateAbilityActivation` zgłasza zdarzenie po zatwierdzeniu stanu. `X2Ability_Viper.CreateBindAbility` ma oddzielne warunki i test `DeadEye`. Premia obrony może pomóc przy wcześniejszym przyciągnięciu. Nie przypisujemy jej drugiej korzyści za uniknięcie samego Bind.
- `X2StatusEffects.BoundEffectAdded` unieruchamia jednostkę. `X2AbilityTemplate.GetShooterEffectExclusions` domyślnie wyklucza związanych wykonawców dla akcji korzystających z tych warunków. `X2Effect_ViperBindSustained` wiąże skutek z efektem podtrzymywanym. Utrata możliwości działania zależy m.in. od momentu uwolnienia i wyłączeń konkretnej akcji.

### Jak czytać ocenę

`APX_AidExposure` korzysta z `APX_UnitStats.ReadUnitPullFacts` dla widocznych kontaktów z rozpoznanym przemieszczeniem po trafieniu. Sprawdza rzeczywiste powiązanie ze zdolnością zainstalowaną u tego samego przeciwnika, zakres, wykluczenia celu oraz przybliżoną linię widzenia między polami. Poza zakresem odpada premia za przyciągnięcie. Jeżeli ten sam przeciwnik dysponuje również innym atakiem celowanym, zachowujemy zwykłe ryzyko od niego.

Przy rozpoznanym zagrożeniu stosujemy minimalną ekspozycję 6, czyli próg rozpatrzenia Aid. Do zwykłej oceny po ograniczeniu wpływu ekspozycji dochodzi jeden największy składnik za przemieszczenie. Jego wzór to `min(obrona z Aid, 40) / 100 × (12 + 24 przy możliwej kontroli)`. Dla 20 obrony daje to 2,4 za samo przemieszczenie lub 7,2 łącznie z możliwą kontrolą. Wagi i limit są eksperymentalne. Nie mierzą procentowej szansy trafienia, liczby utraconych AP ani punktów Legacy.

Sama droga do osłony nie usuwa już rozpoznanego zagrożenia przyciągnięciem. Gdy najbardziej zagrożony żołnierz ma legalną i wystarczająco dobrą drogę, może najpierw wykonać ruch. Dopóki stoi na miejscu, przekierowanie ochrony z niego wymaga przewagi innego celu także nad wartością obecną. Obserwacja uzbrojenia Overwatch z linią na trasę nadal chroni podróżującego. Po wykonaniu ruchu ponownie liczymy zagrożenie z bieżącej pozycji.

W `aid_timing` odczytaj `route_estimate`, `origin_pull`, `origin_bind`, `origin_control_value`, `end_control_value` i analogiczne `other_pull`, `other_bind`, `other_control_value`. Identyfikatory odnoszą się do zdolności. `reaction=no_move_order` oznacza porównanie bez planu ruchu. Wtedy zerowa wartość końcowa nie potwierdza bezpiecznego miejsca. `other_basis=current_pull_exposure` wskazuje bieżące zagrożenie mimo potencjalnej drogi. Sprawdź oddzielnie `chosen`, wynik akcji, położenie w kolejnej decyzji i faktyczne zdarzenia walki.

Ograniczenia obejmują 16 kontaktów i 16 celów, po 128 wpisów zdolności przeciwnika, do 32 rozpoznanych wariantów przemieszczenia na odczyt oraz limity tras v83. Przy niekompletnych danych pozostaje zwykła ocena. Bez odczytu gotowości i zamiaru przeciwnika, rozstrzygania testów trafienia i próbnego przesuwania jednostek. Linia między polami nie potwierdza pełnej widoczności w grze, wolnego miejsca lądowania, powodzenia późniejszej akcji ani czasu trwania kontroli. Threat Assessment zachowuje dotychczasowe reguły ze względu na dodatkowy efekt.

### Próba łączna Windows

Baza v93 to `f5a5f9c9055596f712ba2a4efd41e6199760d569`. Zapisz SHA badanego wariantu z [PR #371](https://github.com/HeisenbergC29/autoplay-xcom2/pull/371) lub wspólnej paczki [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) i znacznik raportu. Kompilacja WOTC i próba w grze pozostają **NOT RUN**.

1. Na Commander w Legacy Operations → Blast from the Past → Gas Station użyj porównywalnego stanu po ujawnieniu z widocznym Viperem. Specjalista ma dostępny Aid na siebie i co najmniej jednego innego żołnierza. Jeden cel jest w nominalnym zakresie przyciągnięcia, drugi poza nim.
2. Porównaj zmianę pozycji z dostępną, lecz niewykonaną drogą oraz brak AP ruchu u drugiego odbiorcy. Sprawdź osobno przypadek z jednym AP specjalisty. Nie wymagaj wybrania ochrony, jeśli wygrywa silniejsza legalna akcja.
3. Powtórz z widocznym uzbrojeniem Overwatch na trasie i bez takiej obserwacji. Zestaw ocenę przed ruchem, faktyczną pozycję i następną decyzję. Odróżnij próbę przyciągnięcia, faktyczne przemieszczenie i związanie. Zanotuj brak pokrycia wariantu, jeśli w misji nie wystąpił.

Testy w `tests/test_aid_exposure_v94.py` i `tests/test_aid_timing.py` wykonują odczyt deklaracji, fragment skanowania celów, porównanie i zmianę rozkazu na kontrolowanych danych. Prywatne testy kontraktów odczytują SDK i konfigurację. Te warstwy nie wykonują silnika WOTC.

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
