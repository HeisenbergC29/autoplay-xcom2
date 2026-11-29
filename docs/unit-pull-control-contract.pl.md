# #155 — odczyt deklarowanego przyciągnięcia i kontroli jednostki

Baza `3f581e235664857b9a62e0ab1275e76aa1bdd819`, v57.
[Przydział LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/issues/155). W przekazanym
przypadku Gas Station v56 T2 GetOverHere trafił bez ubytku HP,
nastąpił Bind (5→3 HP), w T3 BindSustained (3→1 HP). Trainyard
odnotował 14→11 po przyciągnięciu i pierwszym Bind. Nie czytano
surowych raportów. To etap odczytu, bez konsumenta taktycznego.
Doprecyzowanie [#162](https://github.com/HeisenbergC29/autoplay-xcom2/issues/162) na bazie
`0931a9ad912b968156ce265a648584770ff192a8` (v58): jednoznaczność
deklaracji związania i interpretacja flag, bez zmiany API.

## Dowód SDK i konfiguracji

Dostarczony WOTC SDK:
- X2Ability_Viper.CreateGetOverHereAbility: primary target
  X2Effect_GetOverHere (przemieszczenie do sąsiada źródła) i
  X2Effect_ImmediateAbilityActivation z AbilityName wskazującym
  deklarowaną wtórną zdolność. Shooter ma osobny
  X2Condition_UnblockedNeighborTile. UnitProperty określa min/max
  i wykluczenia (martwy, robotyczny, alien, friendly; także stock
  defaults cosmetic i stasis). UnitEffects wyklucza BoundName,
  CarryUnitEffectName i PersistentVoidConduit.EffectName.
  X2Ability_CarryUnit dodaje CarryUnitEffectName (`CarryUnit`)
  jako shooter effect noszącego; BeingCarriedEffectName
  (`BeingCarried`) jest osobnym target effect niesionego.
  Visibility wymaga gameplay visible; komentarz o wysokiej osłonie
  nie jest ustawieniem tej flagi. Nie utożsamiamy komentarza z kodem.
- X2Effect_GetOverHere.OnEffectAdded: najpierw preferowany dostępny
  sąsiad z native geometry visibility bez peek i bez high cover,
  jeśli nie ma takiego i RequireVisibleTile=false, dowolny dostępny
  sąsiad. RequireVisibleTile jest deklaracją, nie istnieniem pola.
- X2Condition_UnblockedNeighborTile.RequireVisible: jawny warunek
  dostępności sąsiada źródła i opcjonalnie bindable neighbor. Nie
  wywołujemy tych warunków ani wyszukiwania pola.
- X2Effect_ImmediateAbilityActivation: AbilityName, EffectTargetOnly,
  ActivateAbilityOnTarget i EffectAddedFn; domyślnie aktywuje
  zdolność źródła na tym samym celu. XComGameState_Effect.
  OnFireImmediateAbility rozwiązuje native FindAbility i legalne
  akcje; nie wywołujemy go ani nie czytamy UnitCache. SDK
  XComGameState_Unit.FindAbility komentuje natywne dopasowanie
  GetMyTemplateName i opcjonalną rekursję komponentów. Odczyt
  ograniczony do bezpośrednio zainstalowanych zdolności ownera;
  nie rozwiązuje komponentów.
- X2Ability_Viper.CreateBindAbility: dokładna klasa
  X2Effect_ViperBindSustained i target bound status z
  X2StatusEffects.CreateBoundStatusEffect, którego EffectName to
  natywny BoundName. StatChange dotyczy mobility,
  MODOP_PostMultiplication; EffectAddedFn jest zainstalowana.
  X2Effect_Sustained.SustainedAbilityName i EffectsToRemoveFromTarget
  wiążą mechanizm sustain z dzieckiem bound. Nie odczytujemy
  bieżącego effect state ani następnych ticków, nie certyfikujemy
  istnienia lub dostępności kolejnej sustained ability. Target
  Bind: native range, property/effect exclusions, gameplay visible,
  cannot peek i brak CT_Standing. X2AbilityTarget_Single deklaruje
  OnlyIncludeTargetsInsideWeaponRange; nie wywołujemy GetHitRange.
- X2AbilityTemplate.AbilityTargetConditions, AbilityShooterConditions,
  AbilityTargetEffects i AbilityTargetStyle oraz publiczne
  X2Condition_UnitProperty, Visibility, UnitEffects, Single.
  X2Effect.bApplyOnHit i publiczny Persistent.EffectAddedFn
  (SDK ma analogiczne zewnętrzne porównania delegatów z none).
  Nie wykonujemy żadnych delegatów.

Dostarczone Config game/DefaultGameData_SoldierSkills.ini oraz
SDK DefaultGameData_SoldierSkills.ini i XComGameData_SoldierSkills.ini:
GET_OVER_HERE_MIN_RANGE=288, GET_OVER_HERE_MAX_RANGE=1152,
BIND_RANGE=96 (world units, WORLD_StepSize=96 i 1/64 m/unit).
Dostarczone GameCore: BOUND_MOBILITY_ADJUST=0. Nominalne 3–12 pól
(4.5–18 m) i 1 pole (1.5 m); realne native range/LOS i legalność
mogą być inne. Nie ma hardcodowanych stockowych zakresów w readerze.

## API

APX_UnitStats.ReadUnitPullFacts(History, HistoryIndex, ObserverID,
SubjectID, out AbilityIDs, FollowupNames, FollowupIDs, Values, Status).
Używa dotychczasowego ReadUnitAbilities (#122), tej samej autoryzacji
i aktualnego indeksu. Ponowne rozwiązanie obecności, właściciela,
załadowanego szablonu i zapisanego GetMyTemplateName. Nazwy służą
wyłącznie dopasowaniu natywnej referencji AbilityName do
zainstalowanego szablonu, nie klasyfikacji po nazwie. Nie ma
wnioskowania z AdditionalAbilities. Zmiana historii czyści wszystkie
wyjścia i zwraca false. True oznacza odczyt autoryzowany/aktualny,
nie kompletność, gotowość ani istnienie legalnego celu.

AbilityIDs, FollowupNames i FollowupIDs mają po jednym elemencie na
wiersz istniejącego indeksu. Name to dokładna zadeklarowana referencja
jednego rozpoznanego immediate, również przy nieobsługiwanym trybie.
ID=0 bez jednoznacznego bezpośrednio zainstalowanego linku.
Values i Status: PullFactCount=17 pól na wiersz, index=row*17+fact.
Status 0 unknown, 1 known/present, 2 absent supported declaration.
Unknown/absent wartości numeryczne pozostają 0; nie odczytuj bez statusu.

| Index | Fact | Znaczenie |
|---:|---|---|
| 0 | PullEffect | jedna dokładna primary-target klasa GetOverHere |
| 1 | PullVisibleLanding | bool RequireVisibleTile |
| 2 | PullImmediate | jedna dokładna deklaracja immediate source-to-same-target z callback |
| 3 | PullInstalledFollowup | jednoznaczna bezpośrednia instalacja z tego ownera |
| 4 | PullChainedControl | powiązany szablon potwierdzonego wspieranego związania |
| 5 | PullDirectBind | potwierdzona deklaracja bound+sustained na tym wierszu |
| 6 | PullMinRange | nominalny minimum UnitProperty w world units |
| 7 | PullMaxRange | nominalny maksimum UnitProperty w world units |
| 8 | PullTargetFlags | maska obserwowanych pozytywnych wybranych restrykcji |
| 9 | PullVisibilityFlags | maska obserwowanych flag widoczności, w tym trybów rozszerzających dostępność celu |
| 10 | PullNeighbor | exact shooter-side UnblockedNeighborTile |
| 11 | PullNeighborVisible | bool RequireVisible |
| 12 | PullSingleTarget | exact stock Single |
| 13 | PullWeaponRangeGate | bool OnlyIncludeTargetsInsideWeaponRange |
| 14 | PullTargetUnmodeled | liczba nieobsługiwanych/null/oversized wpisów w całej przejrzanej liście do 32; ponad limit Unknown |
| 15 | PullOnHit | bool bApplyOnHit exact pull |
| 16 | PullImmediateOnHit | bool bApplyOnHit exact immediate |

Masks: target 1 dead, 2 robotic, 4 alien, 8 friendly, 16 large,
32 civilian, 64 impaired, 128 bound, 256 **carrier effect** (jednostka
niosąca, CarryUnitEffectName, nie jednostka niesiona),
512 VoidConduit, 1024 cosmetic, 2048 stasis. BeingCarriedEffectName
nie ma tu osobnego bitu; jego wykluczenie nie ustawia bitu 256.
Visibility: 1 gameplay, 2 LOS, 4 basic, 8 cannot peek,
16 not-match CT_Standing, 32 allow/act-as squadsight. Bit 32 jest
flagą trybu widoczności, nie dodatkowym ograniczeniem: stock
bAllowSquadsight może rozszerzać dostępność celu z LOS i widocznością
przez sojusznika, jeśli źródło ma Squadsight; bActAsSquadsight
pozwala na tę ścieżkę bez wymagania posiadania Squadsight.
Obie flagi mogą zastąpić wymaganie gameplay visibility; maska
nie rozstrzyga natywnej kombinacji warunków ani aktualnego LOS.
Mask known=1 oznacza obserwowane flagi, nie że nieustawiony bit
dowodzi braku wszystkich ograniczeń.
Nie rozpoznajemy pełnych predykatów, innych flag klas, custom
condition delegates, list wymaganych efektów ani wszystkich
wykluczeń. Unmodeled count dotyczy wpisów klas, nie wszystkich
właściwości wewnątrz znanej klasy. Przy <=32 target conditions
licznik obejmuje przejrzane wpisy null, nieobsługiwane klasy oraz
nieobsługiwane zagnieżdżone listy (np. ExcludeEffects >32); znane
zakresy i maski pozostają niezależne, licznik nie dowodzi pełnej
semantyki. Gdy **cała** AbilityTargetConditions przekracza 32,
nie skanujemy pierwszych 32 ani nie zapisujemy liczby 0 jako known:
MinRange, MaxRange, TargetFlags, VisibilityFlags i TargetUnmodeled
wszystkie pozostają Unknown (0,0). Nominalne min/max przecinamy
z kilku dokładnych UnitProperty, nieprawidłowy/NaN/sprzeczny
zakres unknown; brak wspieranej deklaracji to absent, nie unlimited.
Unknown subtype UnitProperty nie jest wykonywany. Wiersze
followup udostępniają własne warunki/range niezależnie od openera.

Potwierdzenie PullChainedControl wymaga exact primary pull,
jednego exact immediate, callback != none, właściwego kierunku
i tego samego targetu, obu efektów bApplyOnHit i exact Single
openera. Jednoznaczna zainstalowana referencja nie do samego siebie,
linked target exact Single, exact PersistentStatChange z native
BoundName, on-hit, callback obecny i deklarowany mobility
postmultiplier >=0 i <1, exact ViperBindSustained z on-hit,
niepustym SustainedAbilityName i powiązaniem cleanup z BoundName.
Po #162 wymagamy dokładnie jednej deklaracji persistent o tożsamości
BoundName i jednej deklaracji typu ViperBindSustained w primary
target effects. Druga deklaracja tego samego statusu lub mechanizmu,
choćby także poprawna, oznacza Unknown dla DirectBind i zależnego
ChainedControl. Dotyczy też poprawnej i sprzecznej pary w dowolnej
kolejności, pochodnego typu o tej samej tożsamości oraz podmienionej
klasy persistent z tym samym BoundName. Nie rozszerzamy rozpoznawania
na pochodne implementacje. Niezależne potwierdzone pull, immediate,
installed followup, range i maski pozostają. Brak dowodu nie jest
dowodem nieistnienia. Nieznany inny efekt może nadal zmienić status
nieobecności pull na Unknown, ale nie unieważnia sam w sobie
jednoznacznej poprawnej pary bound+sustained. Stock CreateBindAbility
ma osobne target/shooter BoundEffect, więc drugi w shooter scope
nie jest duplikatem primary target. Nie potwierdzamy tożsamości callback, prawdopodobieństwa efektu,
jego warunków, natywnej kolejności/aktywacji, odporności, liczby
utraconych AP, faktycznego immobilize ani obrażeń. To deklarowana
kontrola, nie prognoza lub gwarantowany bind.

Brak mechanizmu (2) oznacza brak wspieranej deklaracji w
obsługiwanym primary scope, nie brak wszelkiego wymuszonego
przemieszczenia lub kontroli. KnownOtherPullEffect ma dokładną
małą listę stockowych typów (damage, grant, persistent stat,
sustain, knockback, poison-world), nie uznaje dowolnej klasy za
niegroźną. Unknown custom/null/derived/duplikat exact pozostają
jawne. Pozytywna exact deklaracja może współistnieć z innym
nieznanym efektem; nie dowodzi kompletności. Multi-target-only
i shooter-only nie udają primary pull; niepotwierdzony multi
pozostaje unknown. Brak immediate przy znanej liście to pull-only,
brak zainstalowanego bezpośredniego linku to absent w tym zakresie;
duplikat nazwy, nierozwiązany wiersz, inny owner, niespójny stored
name, self-link lub nieobsługiwany tryb nie certyfikują łańcucha.
Sustained późniejszy efekt nie jest rozwijany rekurencyjnie.
Wszystkie 128 zainstalowanych wierszy z istniejącego indeksu;
do 128 ponownych odczytów ability i najwyżej 128*128 porównań
nazw, bounded 32 wpisów na skan listy (również stat/cleanup).
Nie ma nowego globalnego skanu jednostek, natywnego targeting,
geometry/path search, akcji, cache, enemy AP/ammo/cooldown,
readiness/intent ani mutacji. Latencja w grze niezmierzona.

## Testy i odbiór

test_pull_control_facts.py: 15 testów po #162 normalnego wejścia i metod
pomocniczych, rzeczywiste funkcje UC w ograniczonym adapterze
#122/#125, native history, loaded class/fields to doubles.
Stock-style GetOverHere -> Bind oraz RenamedPull -> RenamedControl
dają identyczne 17 pól i statusy, różne rzeczywiste ID/referencje.
Zastąpienie Bind damage-only pod tą samą nazwą daje ChainedControl
absent, nieznany custom effect daje unknown. Pull bez chain
pozostaje present, nawet AdditionalAbilities=Bind nie tworzy
chain. Same-name swap pull na damage/unknown różni wynik.
Testy: exact/subclass/unknown/duplicate/null effect, zakres
288–1152 i 96 plus intersection, maski i unknown, actual
mobility modifier/callback/sustain cleanup, mode/missing callback,
hit flags, unsupported target style, primary vs shooter/multi,
limit 32, brak instalacji/foreign owner/duplicate template/
stored identity/missing row, current epoch/visibility/duplicate
IDs i czyszczenie wyników. Read-only contract bez konsumenta.
Jedyny dopuszczony GetMyTemplateName w całej klasie to weryfikacja
natywnej tożsamości Ability w CurrentPullTemplate (test).
Adapter zachowuje actual if/else if/else i exact class identity.
#162: testy bezpośrednie i publicznego odczytu dla obu duplikatów,
zgodnej i sprzecznej pary, odwróconej kolejności, różnych nazw
sustained, pochodnych implementacji i persistent z tym samym
BoundName. Oba warianty stock-style i renamed wracają do Known
po przywróceniu jednoznacznej deklaracji. Testy rozróżniają
CarryUnit/BeingCarried, oba tryby Squadsight i granicę 32/33
całej listy warunków. Nie ma zmiany konsumenta taktycznego.

SDK ZIP CRC 4171 wpisów PASS; sprawdzone powyższe deklaracje,
warunki i wartości config game/SDK. Prywatnych wejść nie
publikujemy. Pełny prywatny zestaw, pełny audyt SDK, lokalny
git diff --check i kompilacja Windows/game NOT RUN przez HELPER.
Wyniki publiczne i dokładny SHA: pierwotny [PR #159](https://github.com/HeisenbergC29/autoplay-xcom2/pull/159),
doprecyzowanie [PR #165](https://github.com/HeisenbergC29/autoplay-xcom2/pull/165).
W #162 ponownie sprawdzono CRC 4171 wpisów SDK ZIP oraz deklaracje
X2Ability_Viper, X2Ability_CarryUnit, X2AbilityTemplateManager,
X2Condition_Visibility i X2Effect_ViperBindSustained. Nie powtarzano
pełnej kontroli configów ani audytu prywatnego.
Brak konsumenta/zmiany taktyki lub dodatkowego zapisu raportu;
rewizja v58 bez zmiany w #162 (pierwotny #155 v57). Po przeglądzie LEAD ustala późniejszy
consumer oraz weryfikację rzeczywistego odczytu w grze. Przed
integracją Windows make 0 błędów/ostrzeżeń na wskazanej paczce;
nie obiecujemy zmiany wyniku Gas Station w etapie odczytu.
