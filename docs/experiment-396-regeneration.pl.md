# Ostatni punkt akcji a regeneracja celu · #396

## Próba porównawcza

Jednostka ma jeden standardowy punkt akcji. Dwa cele mają po 10/10 HP. Przy tej samej szansie zwykłego trafienia (85%) podgląd pokazuje odpowiednio 3 i 2 obrażenia po pancerzu. Bez regeneracji wygrywa pierwszy. W rewizji `94a107a` wygrywał też po dodaniu do niego aktywnego efektu odnawiającego 2 HP. Po poprawce wygrywa drugi. Usunięcie efektu przywraca poprzedni wybór.

## Podstawa w WOTC

- `X2Ability_Faceless.CreateFacelessInitAbility` nakłada na użytkownika `X2Effect_Regeneration` na początku tury gracza. Wartość z konfiguracji tej próby wynosi 2 HP. Planista czyta `HealAmount` z bieżącego efektu. Nazwa jednostki, zdolności i efektu nie decyduje o wycenie.
- `XComGameState_Effect.PostCreateInit` rejestruje zdarzenie początku tury. `X2Effect_Persistent.FullTurnComplete` i `OnEffectTicked` wiążą je z graczem źródłowym i wywołaniem właściwej funkcji. Wymagamy zgodnego źródła, celu, właściciela, aktywnego czasu trwania i pojedynczego standardowego efektu na przeciwniku.
- `X2Effect_Regeneration.RegenerationTicked` może ograniczyć kwotę pozostałym limitem. Gdy jednocześnie istnieją nazwa licznika i dodatni limit, zachowujemy dotychczasową ocenę (`tracked_limit`). Nie odczytujemy ukrytych liczników. Tak samo postępujemy przy niepewnym czasie, własnym kodzie efektu, kilku źródłach lub niepełnych odwołaniach.
- Zakładamy górną granicę `GetMaxStat(eStat_HP)`. Natywna zmiana statystyki, przyszłe przerwania i inne akcje przed początkiem kolejnej tury pozostają do sprawdzenia w grze.

## Jak obliczamy różnicę

Dla każdego z dwóch końców przedziału podglądu odejmujemy od obrażeń część przyjętą przez tarczę. Przy eliminacji celu korekta wynosi zero. Jeśli cel przeżywa, liczymy, ile może odzyskać po trafieniu i ile odzyskałby bez niego. Tylko różnica wpływa na ocenę.

| HP przed decyzją | Leczenie bez trafienia | Leczenie po trafieniu za 3 HP | Dodatkowe leczenie | Wartość strzału po korekcie |
|---|---:|---:|---:|---:|
| 10/10 | 0 | 2 | 2 | 15,20 |
| 9/10 | 1 | 2 | 1 | 22,68 |
| 8/10 | 2 | 2 | 0 | 30,16 |

Przy 10/10 HP wycena `ScoreDamage` spada z 28,80 o 1,70 oczekiwanego HP × 8 punktów. Stosujemy taką samą wagę obu końców jak w `ScoreDamage` i wyłącznie udział zwykłych trafień z `eHit_Success`. Nie zmieniamy wyceny pudła, draśnięcia, trafienia krytycznego ani premii za eliminację. Jest to oszacowanie jednego cyklu. Nie prognozujemy kolejnych ataków sojuszników ani wyniku losowania.

Korekta dotyczy zwykłego strzału do jednego celu za ostatni standardowy AP danego żołnierza. Obowiązuje także przy ocenie kosztu rezygnacji ze strzału na rzecz ruchu. Zachowujemy istniejące wymagania legalności, opłacalności i bezpieczeństwa ruchu. Pilny termin, ewakuacja albo wykrwawianie sojusznika wyłączają korektę. Bezpośrednia ocena ataku pomija ją również przy aktywnym marginesie cywilów.

W kontrolowanych próbach ze stałym ryzykiem Aid Protocol (22,72) i osobno Hunker Down (20,07) wygrywają z wynikiem 15,20. Gdy dostępna jest bezpieczniejsza pozycja, porównujemy jej wartość po uwzględnieniu utraconego strzału. Dla trafienia za 2 HP przy 10/10 HP w próbie ruch uzyskuje 17,60 wobec 8,40 za strzał. Niedozwolone pole lub zbyt mały spadek ryzyka pozostawia strzał. Ochrona i ruch nie dostają nowej premii.

## Dlaczego pominięto regenerację · #470 · v137

W Gas Station v125 na Dowódcy dwie oceny tego samego celu pozostały bez zmian
(33,44 i 41,064). Po trzech trafieniach kolejne obserwacje pokazały wzrosty
7 → 9, 5 → 7 i 1 → 3 HP. Zgadza się to z wartością 2 HP z konfiguracji tej
próby. Sam wzrost HP nie identyfikuje funkcji ani chwili leczenia.
Starsze wpisy z `gate=custom_tick` nie pozwalają odtworzyć powodu odmowy.

Od v137 przy `custom_tick` ten sam wpis `regeneration_choice` zawiera komplet
pięciu pomiarów. Kilka warunków może jednocześnie wykluczać wycenę.

| Pole | Znaczenie | Warunek zwykłego leczenia |
|---|---|---|
| `tick_fn` | Porównanie delegata z metodą bieżącej instancji | `match`. `missing` oznacza brak funkcji, `mismatch` oznacza nierówne delegaty |
| `tick_apply` | Liczba dodatkowych efektów w `ApplyOnTick` | 0 |
| `tick_triggers` | Liczba wpisów w `TickTriggers` | 0 |
| `tick_event` | Obecność zdarzenia po leczeniu | 0 |
| `tick_heal` | Zadeklarowane HP na cykl przed ograniczeniami | Wartość dodatnia |

W SDK WOTC `X2Ability_Faceless.uc` (38–64) tworzy efekt na właścicielu
i ustawia moment oraz kwotę leczenia. `XComGameState_Effect.uc` (41–53, 314)
wiąże początek tury z odczytem szablonu. `X2Effect_Persistent.uc`
(127–140, 159–225) sprawdza właściciela, stosuje dodatkowe efekty i wywołuje
obecny delegat. `X2Effect_Regeneration.uc` (13–61, 84–87) deklaruje domyślną
metodę, limit łączny, zmianę HP i opcjonalne zdarzenie. Sprawdzenie pustej
listy `TickTriggers` pozostaje ostrożnym warunkiem planisty.

W [teście](../tests/test_regeneration_choice_v106.py) sprawdzamy trzy stany
delegata i 16 kombinacji pozostałych danych na jednym przygotowanym efekcie.
Tylko zgodna funkcja bez dodatkowych zachowań i z dodatnią kwotą przechodzi
do kontroli limitu. Dodatkowe pola nie zmieniają wyniku strzału ani decyzji
przy wyłączonym nagrywaniu. Test podstawia delegaty. Jeśli w grze wystąpi
wyłącznie `mismatch`, trzeba sprawdzić powiązanie funkcji z obiektem w silniku.
Sama deklaracja domyślnej metody w SDK tego nie rozstrzyga.

## Dwa strzały przed jednym leczeniem · #472

`EstimateShotPair` szacuje dla jednego celu szansę eliminacji oraz łączną utratę
tarczy i HP po odjęciu dodatkowego leczenia. Każdy strzał ma stałą szansę
zwykłego trafienia i stałe obrażenia po pancerzu. Pudło nie zadaje obrażeń.
Po eliminacji pierwszym strzałem drugi nie zwiększa straty. Dla jednego
strzału druga para liczb wynosi (0, 0). Ujemna wartość oznacza brak danych
i wyklucza oszacowanie. Leczenie równe zero wymaga potwierdzenia.

Przykład zakłada 10/10 HP, brak tarczy i regenerację 2 HP. Pierwszy żołnierz
zadaje 5 obrażeń z szansą 80%, drugi 3 z szansą 60%. Szanse są niezależne.

| Trafienia | Prawdopodobieństwo | Strata przy wspólnym celu | Suma strat przy dwóch takich celach |
|---|---:|---:|---:|
| Żadne | 8% | 0 | 0 |
| Tylko pierwsze | 32% | 3 | 3 |
| Tylko drugie | 12% | 1 | 1 |
| Oba | 48% | 6 | 4 |
| **Średnia strata** | | **3,96** | **3,00** |

Przy obu trafieniach jeden cel odzyskuje 2 HP, a dwa cele po 2 HP każdy.
Gdy wspólny cel ma 8/8 HP, oba trafienia go eliminują. Wtedy szansa
eliminacji wynosi 48%, a średnia strata 4,92 HP. To dane przykładowe.
W Gas Station v125 brakuje szansy trafienia odrzuconego celu.

## Rozrzut, dodatkowy punkt i pancerz · #476

`EstimateSpreadPair` przyjmuje dla każdego strzału jeden potwierdzony składnik.
Zgodnie z `X2Effect_ApplyWeaponDamage.CalculateDamageAmount` i `PlusOneDamage`
wszystkie liczby całkowite od `Damage − Spread` do `Damage + Spread` mają równą
szansę. Parametr `PlusOne` określa procentową szansę na dodatkowy punkt. Następnie
`PreviewDamageAfterArmor` uwzględnia stały pancerz i przebicie danego strzału.
Sumujemy wagi jednakowych wyników. Dla każdej pary tylko `EstimateShotPair`
rozlicza trafienia, tarczę i jedno leczenie.

W obu przykładach cel ma 10/10 HP, brak tarczy i pancerza oraz leczenie 2 HP.
Szanse trafienia wynoszą kolejno 80% i 60%.

| Pierwszy strzał | Drugi strzał | Szansa eliminacji | Średnia strata HP |
|---|---|---:|---:|
| 4 ± 1 | 5 ± 1 | 16% | 4,626667 |
| 4 ± 1 i 25% na +1 | 5 | 20% | 4,92 |

W drugim przykładzie pierwszy strzał po trafieniu zadaje 3, 4, 5 lub 6 obrażeń
z wagami 75, 100, 100 i 25. Premia 75% dałaby ten sam zakres 3–6, ale wagi
25, 100, 100 i 75. Same granice podglądu nie pozwalają odtworzyć rozkładu.

Przy `Spread` do 3 mamy najwyżej 8 wartości na strzał i 64 pary przed redukcją.
Większy rozrzut lub nieznane dane wykluczają wycenę. Kilka niezależnych
premii +1 wymaga osobnego modelu.

## Wybór celu po pierwszym strzale · #478

W `EstimateFollowUpChoice` B strzela do X. Dla każdego wyniku B, w tym pudła,
najpierw uśredniamy wszystkie możliwe wyniki A → X. Dopiero wtedy porównujemy
skupienie ognia z przeniesieniem go na Y. Zakładamy niezależne cele i niezmienione
możliwości A. Dla Y wystarcza wynik jednego strzału z `EstimateSpreadPair`.
Dla X oba warianty liczymy od stanu początkowego z jednym leczeniem po strzałach.

Sumujemy dla obu celów `8 × średnia strata + 65 × FClamp(zagrożenie, 0.6, 1.5) × P(eliminacji)`.
Remis wygrywa żywy X. Po jego śmierci zostaje Y. Wyniki ważymy szansami wyników B.
W przykładach zagrożenia wynoszą 1, bez tarczy i pancerza.

| Stan i strzały | A wybiera Y po | P(eliminacji X) | P(eliminacji Y) | Średnia łączna strata |
|---|---|---:|---:|---:|
| Oba cele po 4 HP, bez leczenia. Trafienie za 4. B → X 90%, A → X 95%, A → Y 85% | trafieniu B | 99,5% | 76,5% | 7,04 |
| Oba cele po 10 HP, tylko X odzyskuje 2. B → X 4 ± 1 (75%), A → X 5 ± 1 (60%), A → Y 4 (80%) | pudle B lub trafieniu za 3 | 15% | 0% | 4,85 |

W pierwszej próbie oczekiwana liczba eliminacji to 0,995 + 0,765 = 1,76.
W drugiej A kontynuuje ostrzał X po 4 lub 5 obrażeniach. Stałe skupienie
ognia daje średnią stratę 4,45 HP, a stały podział 4,70 HP.

## Kiedy można użyć szansy zwykłego trafienia · #480

`OrdinaryHitChance` sprawdza pobraną już tabelę `ShotBreakdown` i surowy wynik
`GetShotBreakdown` przed ograniczeniem do 0–100. Obie poniższe tabele pokazują
80% w podglądzie. W drugiej `X2AbilityToHitCalc.FinalizeHitChance` uwzględnia
10% szansy na krytyk oraz 20% na draśnięcie (25% z 80).

| Zwykłe trafienie | Krytyk | Draśnięcie | Pudło | Wynik kontroli |
|---:|---:|---:|---:|---|
| 80% | 0% | 0% | 20% | 80 |
| 50% | 10% | 20% | 20% | −1 (brak wyceny) |

Wynik 0 oznacza 100% pudeł w tabeli. Ukryty, wielostrzałowy, specjalny lub
niespójny podgląd oraz każdy inny wynik w tabeli wykluczają wycenę.
Przed użyciem 9C trzeba osobno potwierdzić legalność strzału, składnik obrażeń,
brak obrażeń po pudle (np. z ulepszenia broni) i brak późniejszych zmian wyniku
przez efekty strzelca lub celu. Sam brak rozpoznanego efektu tego nie dowodzi.

## Szanse A zależne od wyniku B · #482

`EstimateConditionalFollowUp` dostaje dwa zestawy danych dla A. Każdy zawiera
procent trafienia X i wynik `EstimateSpreadPair` dla Y. Trafienie za zero korzysta
z tego samego zestawu co pozostałe trafienia. Po zabiciu X przez B zostaje Y
z tego zestawu. Oba zestawy są wymagane. Wariant 9C podaje dwukrotnie te same
dane. Rozkład obrażeń A na X budujemy raz dla maksymalnie 64 par trafień
i 8 odpowiedzi po pudle.

Oba cele mają po 4 HP, bez tarczy, pancerza i leczenia. Zagrożenia wynoszą 1.
B trafia X z szansą 80%, każde trafienie zadaje 4. Po trafieniu B szanse A
wynoszą 80% na X i 85% na Y. Zmieniamy wyłącznie wariant po pudle B.

| Szanse A na X i Y po pudle B | Wybór po pudle | P(eliminacji X) | P(eliminacji Y) | Średnia łączna strata |
|---|---|---:|---:|---:|
| 80% i 85% (stałe) | Y | 80% | 85% | 6,60 |
| 95% i 95% | X (remis) | 99% | 68% | 6,68 |
| 90% i 95% | Y | 80% | 87% | 6,68 |

## Korekta szans według trudności i serii pudeł · #484

`ReadFollowUpChances` sprawdza trzy podglądy z tej samej wersji historii
przez `OrdinaryHitChance`. Wymaga dwóch różnych żywych strzelców lokalnego
gracza XCOM. Korzysta z `SupportsForecast` dla zwykłego strzału lub strzału
z pistoletu, a następnie sprawdza ofensywny charakter ataku i parametry
kalkulatora. Brak potwierdzenia efektów, niepełne dane lub zmiana stanu
podczas odczytu dają `false` i pięć zer. Przy `true` zero jest ważną szansą.

W `X2AbilityToHitCalc_StandardAim` gra mnoży procent bazowy przez współczynnik
trudności i odrzuca część ułamkową. Gdy **bazowy** procent osiąga próg,
dolicza premię za serię pudeł i niedobór składu. Liczy wszystkie żywe jednostki
XCOM poza kosmetycznymi i usuniętymi z rozgrywki. Dla XCOM korekta może zmienić
pudło w trafienie przy tym samym losowaniu. Dlatego limit 95% na Dowódcy
zachowuje np. bazowe 98%. Prognoza nie wywołuje losowania.

`XComGameStateContext_Ability.AbilityPostActivationUpdates` aktualizuje serię
gracza po ataku ofensywnym. Prognoza wylicza lokalnie dwa warianty. Trafienie
zeruje serię, pudło od progu zwiększa ją o jeden, a poniżej progu ją zachowuje.
Przykłady z ustawieniami Dowódcy w dostarczonym `DefaultGameCore.ini` przy
progu 50% i premii 15 punktów procentowych za pudło dają następujące wyniki.

| Początkowa seria | Podgląd B → X, A → X, A → Y | B po korekcie | A po trafieniu B (X, Y) | A po pudle B (X, Y) |
|---:|---|---:|---|---|
| 0 | 80%, 80%, 85% | 80% | 80%, 85% | 95%, 95% |
| 1 | 49%, 50%, 49% | 49% | 50%, 49% | 65%, 49% |
| 1 | 50%, 50%, 49% | 65% | 50%, 49% | 80%, 49% |

Pierwszy wiersz po przekazaniu przez 9B do 9E daje 99%, 68% i 6,68 z przykładu
wyżej. Testy wykonują przetłumaczony kod UC. Natywne skalowanie parametrów
trudności, odczyt historii oraz klasyfikację trafienia przez silnik trzeba
potwierdzić w WOTC. W testach podajemy poziom trudności i rodzaj wyniku.

## Dostępne strzały dwóch żołnierzy · #486

`APX_ShotOffers.Scan` pobiera po jednej liście akcji A i B dla bieżącego gracza.
Sprawdza właścicieli, kompletność list, dostępność akcji, widoczność i warunki
celu. Obowiązują limity 128 widocznych wrogów, 128 zdolności na żołnierza
i 16 bezpośrednich ofert łącznie. Przekroczenie limitu unieważnia cały skan.
Tak samo działa zmiana gracza, historii, jej indeksu lub obiektu stanu.
Pełny wywiad nie rozszerza listy celów. Skan dotyczy bezpośrednich ataków
na pojedynczy cel, bez ruchu do walki wręcz i bez swobodnego celowania.

| Wynik `OfferStatus` dla B → Y | Znaczenie |
|---|---|
| `missing` | Kompletny skan potwierdza brak takiego strzału. Tylko ten wynik przy dostępnym A → Y pozwala uznać Y za wyłączny cel A. |
| `ready` | Jest jedna oferta z wyceną. |
| `unpriced` | Istnieje oferta poza zakresem modelu lub kilka zdolności prowadzi do tego samego celu. |
| `unknown` | Brakuje wiarygodnego skanu lub podano nieprawidłowe identyfikatory. |

`ListTargets` zachowuje także cele bez wyceny. `EstimateChoice` rozpatruje
B → X, a po jego wyniku A → X lub A → Y z tej samej zdolności A.
Przy braku wymaganych danych lub niewycenionym B → Y zwraca fałsz i trzy
zera. Powtórzenie wyceny korzysta z zapisanych podglądów. 9F ponownie
sprawdza stan, gracza, serię pudeł i warunki korekty. Po realnym strzale
potrzebny jest nowy skan.

Wycena wymaga płatnego `StandardShot` lub `PistolStandardShot`, po którym
na kopii punktów nie zostają AP. Sprawdzamy składnik obrażeń wyposażonej
broni, rozrzut, szansę +1, oba końce podglądu i część podlegającą tarczy.
Przebicie strzelca dodajemy raz. Cel musi mieć znane HP, tarczę i pancerz
oraz potwierdzony brak regeneracji albo jedno obsługiwane leczenie.
Przed przekazaniem `bEffectsConfirmed` odrzucamy m.in. mieszane wyniki,
aktywne oznaczanie celu, niszczenie pancerza, dodatkowe źródła obrażeń,
nieznane efekty i ulepszenia dające dodatkową akcję. Sam efekt pudła
w szablonie broni nie dowodzi obrażeń po pudle. W danych TLE karabin
pierwszego poziomu ma ulepszenie celności, a działko ma ulepszenie zadające
obrażenia po pudle. W drugim przypadku skan zachowuje cel bez wyceny.

W próbie z dwoma karabinami 3–5 i celami po 3 HP każde zwykłe trafienie
zabija. Dla pierwszego wiersza tabeli Dowódcy trafienie B zostawia A strzał
do Y z szansą 85%. Po pudle B obie szanse wynoszą 95% i remis wygrywa X.
Stąd 0,80 + 0,20 × 0,95 = 0,99 dla X oraz 0,80 × 0,85 = 0,68 dla Y.
Razem to 1,67 oczekiwanej eliminacji i 5,01 HP. Model przyjmuje niezmienione
pozycje i osłony. Nie symuluje zniszczeń terenu ani zdarzeń pobocznych.

W częściach 9A–9H funkcje działają tylko w testach. Wybór akcji i zapis v137 pozostają
bez zmian. Po podłączeniu do planisty w zbiorczej próbie Blast from the Past
na Dowódcy sprawdzić wspólny cel i drugi dostępny tylko jednemu żołnierzowi.
Oddzielić podgląd od możliwej korekty szans i faktycznego wyniku strzału B.
Porównać dostępne cele po wyniku z nową decyzją. Odnotować serię pudeł gracza,
HP i tarczę przed strzałami, po nich i na początku tury
przeciwnika.

## Kolejność strzałów i ryzyko odpowiedzi · #488

Przy dwóch żołnierzach i dokładnie dwóch bezpośrednich celach porównujemy
trzy otwarcia, jeśli Y jest wyłącznie celem A, albo cztery, jeśli obaj
mogą strzelać do X i Y. Każde otwarcie rozpatrujemy w trzech wariantach.

- **Skupienie** pozwala drugiemu żołnierzowi jedynie dobić pierwszy cel.
  Po jego eliminacji drugi strzał przepada.
- **Podział** kieruje drugi strzał na innego przeciwnika, niezależnie od
  wyniku pierwszego strzału. Szansa nadal zależy od serii pudeł.
- **Wybór po wyniku** porównuje dostępne odpowiedzi dla każdego możliwego
  wyniku pierwszego strzału. Najpierw uśredniamy wszystkie wyniki drugiego
  strzału. Przy jednej możliwości wariant ten przejmuje jej wycenę.

W próbie 9G bez różnic w zagrożeniu otwarcie A → X daje 0,99 oczekiwanej
eliminacji. Dla B → X z wyborem po wyniku jest to 1,67. Otwarcie A → Y
daje 0,85 dla Y oraz 0,85 × 0,80 + 0,15 × 0,95 = 0,8225 dla X, łącznie
1,6725. To przykład z korektą celności na Dowódcy. Wybór kolejności
na podstawie samej liczby dostępnych celów mógłby przeoczyć tę różnicę.

### Wycena odpowiedzi wroga

Po jednym skanie 9G wywołujemy `ComparePair(X, Y)`. Skan musi obejmować
dokładnie te dwa cele. Każda para żołnierz–cel wymaga jednej wycenionej
oferty albo potwierdzonego braku strzału. Brak danych, dodatkowy cel,
niejednoznaczność lub zmiana historii wykluczają rekomendację. Dla każdej
kolejności korzystamy z tych samych podglądów. 9F wylicza korektę raz na
otwarcie. Łącznie wykonujemy do 4 odczytów ekspozycji i 12 wycen z 9E.

1. Dla każdego z dwóch przeciwników pobieramy raz `TargetThreat` na podstawie
   broni i publicznych zdolności. Obowiązują zasady `APX_EnemyKnowledge`,
   w tym neutralna waga broni przy braku parametrów. Przy ponad 128
   zdolnościach odrzucamy porównanie. Dla wroga walczącego tylko wręcz
   wymagamy znanego zasięgu z `GetMeleeThreatReach`.
2. `ThreatRiskAtTile` uwzględnia położenie, kierunek osłony, widoczność,
   odległość, stan żołnierza i wagę przeciwnika. `Exposure` zwraca osobne
   wartości dla A i B. Jako ekspozycję E przyjmujemy większą z nich.
   Zakładamy jedną możliwą odpowiedź na wroga. Nie przewidujemy wyboru AI,
   wielokrotnego ataku ani łącznych obrażeń obszarowych.
3. Przeliczamy E na wagę 9E według `W = FClamp(0.6 + 0.4 × E / 30, 0.6, 1.5)`.
   Przy E = 30 (otwarty kierunek, zwykła broń i brak modyfikatorów)
   otrzymujemy W = 1. Podstawowa wartość eliminacji to 65 × 0,6 = 39.
   Koszt odpowiedzi ocalałego to `R = 65 × (W − 0.6)`. Są to umowne punkty
   planisty. Nie zmieniają celności ani wyniku misji.
4. Dla prawdopodobieństw eliminacji pX i pY oraz łącznej trwałej straty L
   liczymy `ryzyko = (1 − pX) × RX + (1 − pY) × RY` i
   `ocena = 8 × L + 39 × (pX + pY) − ryzyko`. To ocena z 9E pomniejszona
   o stałą RX + RY wspólną dla wszystkich otwarć. Każdego ocalałego liczymy
   raz. L uwzględnia tarczę i jeden cykl leczenia po obu strzałach.

| Osłona A i B od strony X oraz Y w próbie 9G | Ekspozycja od X (A, B) | Ekspozycja od Y (A, B) | Wskazanie | Przewaga w punktach planisty |
|---|---|---|---|---:|
| Oba kierunki otwarte | 30, 30 | 30, 30 | A → Y | 0,2225 |
| Od X tylko B ma półosłonę, od Y obaj mają pełną osłonę | 30, 10 | 3, 3 | B → X | 3,7555 |

W drugiej próbie po B → X i wyborze A ryzyko wynosi
0,01 × 26 + 0,32 × 2,6 = 1,092. Ten sam rozkład eliminacji daje w pierwszej
próbie ryzyko 8,58. W osobnej próbie X ma 9 HP i leczy 2 HP, Y ma 3 HP.
Oba strzały do X są pewne i zadają 3–5, a A ma 40% na Y. Po 3 obrażeniach
B korzystniej strzelać do Y, po 4 lub 5 do X. Wybór po wyniku daje szanse
eliminacji 1/3 dla X i 0,4/3 dla Y, wyprzedzając stałe skupienie o 1,2 punktu.

`ReadPlan` udostępnia warianty `focus`, `split` i `flexible` dla danej
pierwszej oferty. Zwraca pX, pY w kolejności z `ComparePair`, L, ryzyko
i ocenę. Niedostępny wariant zwraca fałsz i zera. W ramach jednego otwarcia
remis odpowiedzi wygrywa dobicie żywego pierwszego celu według 9E.
`Recommend` porównuje dwa najlepsze otwarcia z wyborem po wyniku.
Różnicę do 0,001 punktu włącznie uznajemy za remis ze względu na
zaokrąglenia. Przy remisie brak rekomendacji. W pozostałych przypadkach
zwracamy identyfikatory żołnierza, zdolności i pierwszego celu oraz przewagę.

## Decyzja kontrolera po porównaniu · #490

Od `mission-report-v138` kontroler może zmienić zwycięski zwykły strzał.
Najpierw rozstrzyga całą dotychczasową konkurencję akcji. Ruch, działania
obszarowe, obrona, pomoc lub zadanie misji zachowują pierwszeństwo, jeśli
wygrały. Porównanie dwóch strzałów działa tylko w następujących warunkach.

1. Drużyna widzi dokładnie dwóch wrogów. Wśród żywych własnych jednostek
   po pominięciu kosmetycznych dokładnie dwie mogą działać i mają AP.
   Trzecia z AP wyłącza porównanie nawet wtedy, gdy sama nie może strzelić.
   Żołnierze bez AP nadal liczą się przy ustalaniu liczebności dla celności.
2. U każdego strzelca w zwykłym wyborze bojowym wygrywa bezpośredni
   `StandardShot` lub `PistolStandardShot`. Każdy cel tej zdolności
   musi przejść rzeczywiste filtry `ChooseAction` i `CanUseAction`,
   mieć ocenę powyżej 2 i nie wymagać ruchu. Zbieramy do czterech takich
   wpisów z już obliczonym wynikiem, również przy wyłączonym nagrywaniu.
   Skan 9G musi potwierdzić dokładnie te same trzy lub cztery powiązania.
   Dodatkowa, niejednoznaczna lub niewyceniona oferta wyklucza zmianę.
3. Zachowujemy priorytet pilnej pomocy, cywilów, wykrwawiania, uwolnienia
   z Bind, powiązanych ofiar, celu misji, terminu, ewakuacji, zasadzki
   i zagrożeń na pozycji. Nie zmieniamy strzału z aktywnego celu skupienia
   na inny cel. Ukrycie i koszty pozostawiające AP wykluczają prognozę.
4. Wartość wariantu elastycznego porównujemy z tym samym wariantem
   dla zwycięskiego strzału. Poza wymogiem jednoznacznego lidera z 9H
   wymagana jest przewaga co najmniej **1 punktu** nad tym odniesieniem.
   To przyjęty próg ostrożności równy wartości 1/8 HP w tym modelu.
   W pierwszym wierszu tabeli pozostaje więc B → X, jeśli taki był wybór
   zwykły. W drugim można zastąpić A → Y przez B → X. Zachowujemy
   pierwotną ocenę pojedynczej wybranej akcji bez ponownego dodawania premii.

Do jednego skanu 9G dochodzi jeden odczyt bieżącej listy akcji wybranego
strzelca (do 128 wpisów) bez nowych podglądów. Szukamy właściwej zdolności
i celu po identyfikatorach. Dopuszczamy zmianę kolejności na liście.
Ponownie sprawdzamy właściciela, gracza, historię, koszt, dostępność,
warunki celu, limit powtórzeń, OFF i pauzę. Przy niespójnej ofercie
kontroler wraca do zwykłego planowania bez ponawiania porównania w tej
samej klatce historii. Dopiero odmowa silnika po wysłaniu oznacza
odrzucenie rzeczywistej akcji.

### Co dzieje się po pierwszym strzale

Kontroler wysyła jedną akcję. Zachowuje jej przyjęty kontekst, indeks
sprzed strzału i identyfikator partnera do następnej decyzji w tej turze.
OFF i zmiana tury kasują ślad. Potrzebny jest późniejszy, zatwierdzony
stan z tym samym kontekstem. Po śmierci lub utracie celu, bez drugiego
strzału albo przy innym zwycięzcy działa zwykły planista.

Jeśli obaj przeciwnicy nadal są widoczni i jedyny aktywny partner ma
dwa zakwalifikowane cele, porównujemy jego dwa obecne strzały. Odczytujemy
od nowa serię pudeł, celność, podglądy obrażeń, HP, tarczę, pancerz,
regenerację i ekspozycję obu żołnierzy. Nie przechowujemy wyniku symulacji
ani rezerwacji strzału. Dla X z 9 HP z powyższej próby po utracie 3 HP
wygrywa Y, a po utracie 4 HP wygrywa X. Przy 5 HP i dodatkowym punkcie
tarczy ponownie wygrywa Y. To przykłady z testów na kontrolowanych danych.

### Odczyt nagrania

Opcjonalny znacznik `fire_order` korzysta z istniejącego limitu nagrania.
`history`, `source=opening` lub `source=fresh_reply` oraz `after` (indeks
sprzed otwarcia) rozdzielają obie decyzje. `x` i `y` oznaczają cele bieżącej
oceny. Do czterech wpisów `shot` zawiera kolejno ID żołnierza, zdolności,
celu i ocenę pojedynczej akcji. `base` i `proposal` wskazują wpisy od zera,
a −1 oznacza brak dopasowania. `focus`, `split` i `flexible` podają ocenę
netto i ryzyko rozdzielone ukośnikiem. Kreska oznacza brak wariantu.
Po strzale pozostaje tylko `flexible` dla każdego aktualnego celu.
`gain` to przewaga nad bazą, `lead` nad drugim wynikiem porównania.
`gate=change` oznacza zmianę, `already_best`, `tie`, `small_gain` lub
`focus_priority` pozostawiają wybór. `scope`, `incomplete`, `priority`
i `unpriced` wyjaśniają brak porównania. `recheck` oznacza ponowne planowanie.
Przy braku dwóch widocznych wrogów ten znacznik nie powstaje.
Sprawdź też `regeneration_choice` dla zwycięzcy i osobny zapis `chosen`
z rzeczywistym przyjęciem lub odrzuceniem. Samo wskazanie celu nie
potwierdza wysłania, trafienia ani eliminacji.

## Odtworzenie i kontrola w grze

1. Uruchom `PYTHONPATH=tests python3 -m unittest test_regeneration_choice_v106 test_shot_offers test_fire_order_v138`. Próby wykonują przetłumaczone metody i fragmenty kontrolera z kontrolowanym stanem silnika. Testy źródeł SDK i konfiguracji korzystają z lokalnych ścieżek `APX_SDK_SOURCE_ROOT`, `APX_GAME_CONFIG_ROOT` oraz `APX_GAME_DLC_ROOT`.
2. Przy kolejnej zbiorczej próbie skompiluj mod dla WOTC. W Legacy Operations, Blast from the Past, w walce bez presji czasu porównaj decyzje żołnierza z jednym AP przy widocznym celu z regeneracją. Sprawdź najpierw cel z pełnym HP, potem ranny, możliwy do wyeliminowania i wariant bez legalnej obrony. Sprawdź pozostałych przy życiu sojuszników.
3. Przy aktywnym nagrywaniu znajdź `regeneration_choice` w raporcie (od `mission-report-v106`). Dla wybranej jednostki zapis dotyczy jednego rozpatrywanego strzału z najwyższą oceną bazową wśród prób z informacją o efekcie. `base` i `adjusted` są sprzed późniejszych premii. `gate` podaje podstawę lub ograniczenie. `expected_recovered_hp` to oczekiwane dodatkowe leczenie, a `winner_score` i `selected` opisują końcowy wybór. Przy `other_action` sprawdź identyfikatory zdolności i celu.
4. Porównaj z zapisem faktycznie przyjętej akcji i stanem celu na początku jego tury. Sam znacznik poprzedza wysłanie akcji. Brak znacznika nie przesądza o braku efektu. Zmiana historii w trakcie odczytu unieważnia wyliczenie. Wyłączenie nagrywania ma zachować ten sam wybór.
5. Na Dowódcy w Blast from the Past sprawdź dwóch żołnierzy ze wspólnym celem X i celem Y dostępnym tylko dla A. Porównaj obie kolejności, kierunki osłony, serię, podglądy i korekty. Po trafieniu, pudle i eliminacji X sprawdź dostępne cele, następny wybór, tarczę i HP do początku tury wroga oraz faktyczną odpowiedź. Ulepszenie działka z obrażeniami po pudle ma wykluczyć prognozę. Kompilacja Windows WOTC i ta próba pozostają do wykonania po integracji w #4.
