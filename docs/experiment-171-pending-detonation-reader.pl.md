# #171 — aktywny środek pola opóźnionej detonacji

Baza `b94c618527afc9ebc69d8c534ce2687a05058033` (v58).
[Zadanie #171](https://github.com/HeisenbergC29/autoplay-xcom2/issues/171) ·
[PR #178](https://github.com/HeisenbergC29/autoplay-xcom2/pull/178) ·
[Próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

## Podstawa i ograniczenie zakresu

Obserwacja rozładowania broni i późniejszego AoE pasuje do stock
Psi Bomb. Nie ma dowodu wykonania tej zdolności w Gas Station v58.
W tym etapie nie poprawiamy ruchu, wyboru celu, punktacji, AP ani
Reload. Nie czytamy amunicji przeciwnika, jego AP, gotowości,
cooldownu, przyszłego celu czy planu AI. Zwracamy dowód aktualnego
oczekującego środka lub Unknown. Geometria obrażeń osobno Unknown.

SDK WOTC, bezpośrednio sprawdzone definicje:
- X2Ability_Cyberus.CreatePsiBombStage1Ability: Cursor + Radius;
  jeden shooter MarkValidActivationTiles (OnlyUseTargetLocation
  true, AbilityToMark zgodny z TwoTurnAttackAbility i
  AdditionalAbilities), następnie DelayedAbilityActivation.
  BuildPersistentEffect(1,false,false,,eGameRule_PlayerTurnBegin).
  Na multi-targetach stock DisableWeapon. Nie rozpoznajemy
  mechaniki po nazwie jednostki ani po poziomie amunicji.
- X2Ability.TypicalAbility_BuildGameState stosuje shooter effects
  na samym źródle. ApplyEffectsToTarget kopiuje rzeczywisty
  AbilityInputContext, Source/Target/Ability refs, EffectRef
  (template, lookup typu TELT_AbilityShooterEffects i indeks).
  X2Effect_MarkValidActivationTiles.OnEffectAdded bierze
  InputContext.TargetLocations[0], konwertuje na natywny TTile,
  zeruje ValidActivationTiles w drugim etapie i dodaje tylko
  ten środek, nie obrys. XComGameState_Effect przechowuje aktywny
  efekt i iTurnsRemaining; PostCreateInit rejestruje tick.
- X2Effect_DelayedAbilityActivation.TriggerAssociatedEvent
  wywołuje zdarzenie na źródle w callbacku usunięcia. Stock
  XComGameState_Effect.RemoveEffect wyrejestrowuje efekt i usuwa
  powiązania AppliedEffects/AffectedByEffects. Przy stage 2
  ValidActivationTiles nie jest czyszczone przez
  AbilityTriggerEventListener_ValidAbilityLocation. Sam marker
  nie odróżnia oczekiwania od zakończonej detonacji.
- CreatePsiBombStage2Ability: Self, DeadEye, jeden dokładny
  Radius (bIgnoreBlockingCover=true), jeden EventListener
  (właściwy event, ELD_OnStateSubmitted, eFilter_Unit) i jeden
  ApplyWeaponDamage ignorujący pancerz. MultiTargetConditions:
  żywa jednostka, bez wykluczenia wrogów/sojuszników. SDK
  X2AbilityTrigger_EventListener.RegisterListener rejestruje
  callback dla AbilityState. FixupRegisterListener używa
  X2EventManager.IsRegistered, który jest odczytem rejestracji,
  nie uruchomieniem zdolności.
- Fabryczne wartości z dostarczonych Config game oraz Config sdk:
  DefaultGameData_SoldierSkills.ini, sekcja X2Ability_Cyberus,
  PSI_BOMB_RADIUS_METERS=6, PSI_BOMB_RANGE_METERS=30.
  SDK XComGameData_SoldierSkills.ini również 6 i 30.
  Odczyt wszystkich INI z 5 archiwów oficjalnych DLC/TLE nie
  znalazł nadpisania tych parametrów. Użyto libarchive bez
  publikowania prywatnych wejść. Runtime czyta faktyczny
  fTargetRadius i fTargetCoveragePercentage etapu 2, nie te stałe.

## Czy natywny obrys jest geometrią trafienia?

Listener AbilityTriggerEventListener_ValidAbilityLocation po
usunięciu efektu bierze ValidActivationTiles[0], konwertuje
`XWORLD.GetPositionFromTileCoordinates(ValidTile)` i wywołuje
`GatherAdditionalAbilityTargetsForLocation`, a dopiero później
natywną aktywację. GatherAdditionalAbilityTargetsForLocation
wywołuje **GetMultiTargetsForLocation** z aktualnej AbilityState
i filtruje wyniki przez CheckMultiTargetConditions.
To jest rzeczywiste kryterium listy jednostek przy detonacji.

Radius.GetValidTilesForLocation jest osobnym natywnym
interfejsem. TypicalAbility_BuildGameState może nim wypełniać
ResultContext.RelevantEffectTiles, gdy bRecordValidTiles
jest ustawione; stage 2 nie ustawia tej flagi. Kod
X2Effect_ApplyWeaponDamage używa tej listy dla liniowych
zdarzeń środowiskowych, a nie jako testu trafienia jednostki
przez Psi Bomb. W SDK Radius ma także osobne natywne
GetTilesToCheckForLocation, GetTargetRadius,
GetActiveTargetRadiusScalar, GetTargetCoverage,
GetTargetedStateObjects i GetMultiTargetsForLocation.
Brak implementacji C++ tych funkcji (w dostarczonym ZIP
wyłącznie deklaracje/script). Nie ma dowodu, że obecność
TTile na liście valid tiles jest równoważna trafieniu
jednostki stojącej na tym polu, zwłaszcza dla innych Z,
wielopolowej podstawy jednostki lub coverage.

Zatem **nie uznajemy nominalnego promienia, sfery, cylindra,
odległości XY ani listy obrysu za potwierdzoną geometrię
obrażeń**. Nie wykonujemy żadnego z tych natywnych zapytań
w nowym runtime, nie odczytujemy hipotetycznej listy celów.
Zachowujemy dokładną natywną współrzędną Z środka, porównujemy
pełne TTile z zapisanym kontekstem. GeometryStatus=-1 zawsze,
również przy potwierdzonym oczekującym środku. Użytkownik może
później porównać natywny podgląd/obszar z rzeczywistą listą
trafionych jednostek. Do odbioru geometrii potrzebny jest
osobny kontrolowany dowód natywny, a nie fixture.

## Kontrakt odczytu

APX_HazardKnowledge.ReadPendingDetonation(PlayerID, Source, Field):
- true oznacza **wyłącznie aktualny, publicznie potwierdzony
  środek**; Field zawiera SourceID, EffectID, Stage2ID, Center
  (X/Y/Z), NominalRadiusMeters i CoveragePercentage z bieżącej
  deklaracji, GeometryStatus=-1. false zawsze czyści wyjście
  (GeometryStatus nadal -1), nie oznacza bezpiecznego pola.
- Aktualny XCOM local player, natywne CanSquadSeeTarget
  przed odczytem stanu źródła, bieżąca referencja historyczna,
  żywe obecne niekosmetyczne niecywilne źródło spoza XCOM.
  Natywne CanSquadSeeLocation dla wybranego środka i kontrola
  aktualnego indeksu historii/świata przed zwrotem.
  Po utracie widoczności nie przechowujemy centrum z poprzedniej
  decyzji. Widoczny efekt z niewidocznym źródłem, śmierć źródła,
  zmiana właściciela, niepełna lub sprzeczna historia mogą
  pozostawić Unknown. Nie oznacza to wygaśnięcia pola.
- ReadActiveDelay: max64 AffectedByEffects oraz max64
  AppliedEffects, jeden obecny, dokładny Delay z iTurnsRemaining=1
  i source/target równymi SourceID, dokładnie jedno odpowiadające
  powiązanie AppliedEffects. Brak efektu, usunięcie, duplikat,
  nieczytelny ref lub wygaśnięcie => Unknown bez odczytu markera.
- ReadDelayMark: aktualna zdolność źródła, zapisany ref i
  nazwa template z wykonanej akcji, dokładny EffectRef
  oraz dwa shooter effects: mark i odpowiadający mu delay.
  Dodatkowe zdolności i link w aktualnym template muszą pasować;
  dokładny jeden DisableWeapon. Callback usunięcia musi istnieć,
  stock dokładna klasa definiuje TriggerAssociatedEvent.
  Nie uwierzytelniamy dowolnego moda, który zmienia prywatny
  callback tej samej klasy w miejscu; zakres stock WOTC.
- ReadDetonationRadius: obecna zdolność tego samego źródła
  wskazana przez Mark.AbilityToMark i natywne FindAbility,
  istnieje w aktualnej liście Source.Abilities, nie jest
  zdolnością etapu 1. Wspieramy dokładne deklaracje stock
  Self/DeadEye/Radius, jeden listener z właściwą nazwą
  eventu, filtr i deferral, dokładne deklaracje damage i
  warunku żywej jednostki. Bez dodatkowych mechanizmów
  weapon radius, dynamicznych AbilityBonusRadii, granatów,
  innego target-style, custom listener/coverage poza zakresem.
  Wartości nominalne: 0 < radius <=1000, 0 <= coverage <=100.
  Nie wywołujemy GetActiveTargetRadiusScalar ani GetTargetRadius,
  nie interpretujemy promienia jako efektywnego zasięgu obrażeń.
- ReadObservedDetonationCenter: dokładnie jeden zachowany
  TargetLocations i jeden ValidActivationTiles, pełna równość
  natywnego TTile, poprawny zakres świata i widoczność.
  HasNativeDetonationListener: odczyt IsRegistered dla tego
  Stage2, dynamicznej nazwy eventu, ELD_OnStateSubmitted oraz
  właściwego stock callbacku, nie wywołanie callbacku. Sam
  aktualny efekt i marker bez rejestracji => Unknown.
- Budżet jednego czytnika: maksymalnie 64 odczyty efektów,
  64 porównania linków applied, 128 ref zdolności dla
  dwóch membership lookup i jednego FindAbility, dwie
  rozdzielone historyczne referencje ability, dwie krótkie
  tablice efektów/linków <=32 (shooter dokładnie2),
  dokładnie ograniczone listy etapu2, jedna source visibility,
  jedna center visibility, jedna natywna IsRegistered,
  jeden odczyt środka, zero zapytań o geometrię/ścieżki.
  Dla obserwacji rejestratora max32 widocznych źródeł na
  Observe; późniejsze snapshoty dostają unknown_budget.
  Nie ma skanu całej historii, ukrytej listy wrogich celów
  ani dodatkowego typu rekordu. Native world/visibility
  mogą mieć własną złożoność wewnętrzną, której nie zmieniamy.

Existing unit snapshot for visible hostile:
`pending_detonation=active_center|detonation_geometry=unknown|detonation_effect=...|detonation_stage2=...|detonation_x=...|detonation_y=...|detonation_z=...|detonation_nominal_radius_m=...|detonation_coverage=...`.
ID źródła w istniejącym id rekordu. Na utratę dowodu
`pending_detonation=unknown`, przy limicie
`pending_detonation=unknown_budget`. Zmiana tekstu może
spowodować istniejący unit snapshot; identyczny snapshot
nadal deduplikowany. Existing Emit cap unchanged. Brak
modyfikacji HasBlockingHazard, NeedsPoisonEscape, kontrolera,
ruchu, ataku, AP, wyniku i markerów wersji.

## Testy i akceptacja w grze

test_pending_detonation.py wykonuje rzeczywiste nowe metody,
w tym helpery i zwykłą ścieżkę widocznego źródła
Observe -> DescribePendingDetonation -> RecordUnit -> Emit.
Stock-like kontrolowane doubles native history, class refs,
template, event registration, visibility i konwersja TTile.
Przypadki: zmienione nazwy i nominalny promień etapu2 różny
od etapu1; aktywny i wygasły/wyczyszczony efekt z pozostającym
markerem; błędna referencja, duplikat, brak live listenera,
zły callback, zła konfiguracja, niepełna i zmieniona historia,
brak widoczności, X/Y/Z niezgodne i wiele markerów.
Pole nie jest uznawane za znane na podstawie samego XY.
Wynik wyjściowy nie przechowuje wcześniejszej geometrii po
odmowie. Istniejący rekord aktywny -> unknown, deduplikacja
i limit Emit, 32 źródła. Testy blokują wywołanie aktywacji,
odczytu ammo/AP, native footprint i native target prediction.
To nie kompilacja ani gra.

Po integracji, w stock WOTC:
1. Doprowadzić do naturalnego wykonania Psi Bomb przez
   widocznego przeciwnika. Zatrzymać się po pierwszym etapie
   i przed detonacją. Odczytać istniejący snapshot unit:
   active_center, effect/stage2 i X/Y/Z. Porównać środek
   oraz nominalne 6 m z natywnym ostrzeżeniem pola w grze.
   Nie wymuszać użycia zdolności i nie przesuwać stanu
   programowo. Można użyć testu z żołnierzami na dwóch
   poziomach i na granicy widocznego obszaru.
2. Przy naturalnej detonacji porównać faktyczne native
   result_target i zdrowie/stan jednostek, szczególnie tę
   samą XY na innym Z oraz skrajny kafelek. Zmiana HP sama
   nie dowodzi membership (tarcza/immunitet itd.). Na
   widocznym źródle kolejny snapshot po usunięciu efektu
   powinien zwrócić unknown, nawet gdy marker trwa.
   Po utracie widoczności nie interpretować braku snapshotu
   jako końca zagrożenia. Sprawdzić również OFF.
3. Dla dowodu przyszłego planera ucieczki potrzebny jest
   kontrolowany native test porównujący
   Radius.GetValidTilesForLocation(Stage2, nativeCenter)
   z GetMultiTargetsForLocation i istniejącymi warunkami
   jednostek przy rzeczywistym wykonaniu etapu2, także
   przy Z i wielopolowej podstawie. Sam wygląd FX i radius
   nie wystarczą. Tego zapytania/eksperymentu nie uruchomiono
   w tym PR; bez dowodu nie twierdzimy, że pole poza obrysem
   jest bezpieczne. Następny zakres zależy od decyzji LEAD.

SDK ZIP CRC 4171/4171 bez błędu; sprawdzone powyższe
deklaracje i dwa główne RAR Config oraz pięć RAR DLC.
Pełny prywatny zestaw, SDK reference audit, Windows WOTC make
i próba w grze NOT RUN przez HELPER. CI i SHA w PR.
Bez scalenia i wydania.
