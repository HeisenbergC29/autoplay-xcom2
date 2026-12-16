# Porównanie pacjentów Revival Protocol (#414)

## Co wynika z WOTC

`X2Condition_RevivalProtocol` wymaga własnego celu dopuszczającego Revival,
którego nikt nie niesie. Dopuszcza panikę, dezorientację, oszołomienie
(`Dazed`) lub nieprzytomność. Samo `Stunned` nie wystarcza.
`X2Ability_SpecialistAbilitySet.RevivalProtocol` najpierw oczyszcza cel,
następnie przywraca standardowe punkty akcji. Źródłem kosztów jest oferta
rozpoznana według [warunków szablonu](experiment-412-revival-target.pl.md).

`X2Effect_Dazed.OnEffectRemoved` przy `StunnedThisTurn > 0` oddaje jeden
standardowy AP. Potem `X2Effect_RestoreActionPoints.OnEffectAdded` uzupełnia
pulę do `StandardActionsPerTurn`. Przy początkowym zerze i limicie dwóch
punktów otrzymujemy 0 → 1 → 2. Drugi efekt dodaje tutaj tylko jeden punkt.
`XComGameState_Unit.NumActionPoints` z typem `StandardActionPoint` pomija
rezerwy i osobne rodzaje AP.

Usunięcie paniki lub nieprzytomności może odblokować już posiadane AP.
Dezorientacja obniża celność i mobilność przez modyfikatory statystyk
(`X2StatusEffects.CreateDisorientedStatusEffect`). Oddanie tych parametrów
ma wartość również przy pełnej puli AP. Wyliczenie korzyści nie potwierdza
dostępności konkretnego późniejszego ataku.

## Kwalifikacja w v114

Planer czyta wyłącznie aktualną ofertę własnego specjalisty lub innej
własnej jednostki z obsługiwaną zdolnością. Po kontroli właściciela,
historii i kosztów sprawdza wskazanego przez grę pacjenta, jego
`bCanBeRevived` i natywne warunki celu. Zachowuje oryginalny indeks.
Przy samej panice dawny powód `not_unconscious` nie kończy już oceny.

Dla tego samego pacjenta i indeksu historii `ReadRevivalEffects` sprawdza
aktywne efekty. Wymaga zgodności flag gry z odnalezionymi stanami.
Klasa `X2Effect_Panicked` obejmuje też `Obsessed`, `Berserk` i `Shattered`.
Zwykły `Stunned`, oddzielna blokada działania, niesienie, krwawienie
i przejęcie kontroli wykluczają cel. Samo `Dazed` może ustawiać liczniki
ogłuszenia, dlatego sprawdzana jest również klasa efektu i obecność
niezależnego ogłuszenia. Sama trucizna nie kwalifikuje do Revival.

Samo oślepienie również nie kwalifikuje do Revival. Jako dodatkowy efekt
nie blokuje oceny innego stanu, jeśli `X2Effect_Blind` ma dokładnie jeden
zastosowany mnożnik promienia widzenia między 0 a 1, bez dodatkowych
funkcji przy dodaniu, usunięciu lub tyknięciu i bez efektów okresowych.
`X2Effect.ApplyEffect` wykorzystuje `bIsImpairing` do zgłoszenia zdarzenia.
`X2Effect_Blind.CreateBlindEffect` zmienia zasięg wzroku. Z tej flagi
nie wynika utrata wszystkich akcji. Planer nie zakłada, że wzrok powróci,
i nie dolicza za ten efekt AP ani punktów. Pozostałe nierozpoznane efekty
z tą flagą wciąż wstrzymują ocenę.

Każdy z czterech wykrytych stanów musi pasować do `EffectNamesToRemove`
lub, dla obsługiwanej klasy usuwającej po typie, do `DamageTypesToRemove`.
Porównanie korzysta z danych efektu. Planer nie uruchamia delegatów.
Przy ponad 128 aktywnych odwołaniach, niezgodnych długościach list,
brakującym efekcie albo zmianie historii wynik jest odrzucany.
Nieznane, niestandardowe blokady działania mogą wymagać osobnej obsługi.

## Wycena

Niech `B` oznacza posiadane standardowe AP, `T` zwykłą pulę na turę, a `H`
stosunek bieżących HP do maksymalnych, ograniczony do przedziału 0–1.

- `U` to `B` dla pacjenta zablokowanego przez panikę, oszołomienie lub
  nieprzytomność. Przy samej dezorientacji `U = 0`.
- `D` to 1 przy potwierdzonym `Dazed` i dodatnim `StunnedThisTurn`,
  w pozostałych przypadkach 0.
- `F = max(0, T − B − D)` to liczba AP dodanych przez uzupełnienie.
- `A = U + D + F` to łączny przyrost użytecznych AP. Pula liczona jest raz.
- `R` to największa z wartości dla rozpoznanych usuwanych efektów
  zmieniających statystyki. Dla każdej instancji sumujemy osobno zmiany
  addytywne w `StatChanges`. Wartość wynosi `0,6 × utracona celność +
  1,5 × utracona mobilność`. Dodatni bilans danej statystyki daje zero.
  Maksimum ogranicza podwójne naliczanie podobnych kar. Może zaniżyć
  korzyść przy rzeczywiście niezależnych, sumujących się modyfikatorach.

Wynik to `20 × min(A, 3) + min(R, 24) × (0,5 + 0,5 × H) − 8 × koszt AP
− 6 × koszt ładunków`. Powrót z blokady działania daje dodatkowo
`32 + 16 × H` raz na pacjenta. To wagi planera. Nie są punktami Legacy.
Nie ma premii za nazwę, ID, wyposażoną broń ani domniemany przyszły atak.
Wynik niedodatni odpada. Pilna stabilizacja ma 400 punktów i zachowuje
pierwszeństwo. Planer nie zmienia stanu gry, AP ani zasobów.

Dla 6/10 HP, kosztu 1 AP i 1 ładunku oraz limitu 2 AP przykładowe
wyniki wyglądają następująco.

| Stan | AP przed | Odblokowane | Zwrot za Dazed | Uzupełnienie | Użyteczne AP | Wynik |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nieprzytomność, bez kar do statystyk | 1 | 1 | 0 | 1 | 2 | 67,6 |
| Dazed, `StunnedThisTurn = 2` | 0 | 0 | 1 | 1 | 2 | 67,6 |
| Dezorientacja, −20 celności i −6 mobilności | 2 | 0 | 0 | 0 | 0 | 2,8 |
| Ta sama dezorientacja po wydaniu 1 AP | 1 | 0 | 0 | 1 | 1 | 22,8 |

## Raport i sprawdzenie

W `mission-report-v114` znacznik `revival_evaluation` zachowuje ograniczenia
z #412. Dla ukończonej wyceny podaje flagi stanów, `ap_before`,
`ap_unlocked`, `ap_dazed`, `ap_refill`, `usable_ap`, `stat_relief` przed
ograniczeniem, `hp_fraction` i oba koszty. `qualified` z `score` oznacza
udział w porównaniu. `utility_rejected` sygnalizuje odrzucenie wyceny.
`effect_state_mismatch` wskazuje rozbieżność flag i aktywnych efektów,
a `effect_not_removed` oznacza brak pokrycia przez oczyszczanie.
O wyborze i wykonaniu rozstrzygają dalsze zdarzenia. W starych raportach
nie uzupełniamy brakujących pól.

`python -m unittest discover -s tests -p 'test_revival_patients_v114.py' -v`
uruchamia próby na fragmentach rzeczywistego kodu z atrapami gry.
Trzy przypadki wymagają lokalnych źródeł WOTC. Nie zastępują kompilacji.

W ramach łącznej próby Windows WOTC w Blast from the Past, np. na Trainyard,
sprawdź turę z legalną ofertą specjalisty. Porównaj stan i indeks każdego
widocznego pacjenta z przyczyną odrzucenia lub wynikiem. Gdy gra zaoferuje
dwa cele, sprawdź ich punktację oraz konkurujące akcje. Po użyciu porównaj
przewidywane AP ze stanem przed następną akcją pacjenta i sprawdź zużycie
ładunku. W przypadku `Dazed` sprawdź kolejność zwrotu i uzupełnienia, jeśli
ten efekt pojawi się w próbie. Brak danego stanu pozostawia przypadek
niezweryfikowany w grze.
Jeśli obok kwalifikującego stanu wystąpi oślepienie, sprawdź, czy
gra udostępnia cel i jak zmieniły się AP po wykonaniu akcji. Pozostałe
ograniczenie widoczności uwzględnij przy ocenie następnej decyzji.
