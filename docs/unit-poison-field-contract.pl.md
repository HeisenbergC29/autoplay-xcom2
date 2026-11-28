# #145 — nominalne dane zainstalowanego cylindrycznego pola trucizny

Baza `109e43e248d1bd268696b76782333b72dd8f5d02` (v55).
Zakres: odczyt, testy i kontrakt. Nie ma jeszcze konsumenta, zmiany
rankingu, rezerwacji AP ani zmiany znacznika wersji. #146 i #141
pozostają osobnymi zadaniami.

## API i autoryzacja

`APX_UnitStats.ReadUnitPoisonFields(History, HistoryIndex, ObserverID,
SubjectID, AbilityIDs, SourceItemIDs, Values, Status)`.

Pierwszy przebieg używa dokładnie publicznego, autoryzowanego indeksu
ReadUnitAbilities z #122. Zachowuje kolejność i ID wszystkich wierszy,
potwierdzony SourceWeapon (SourceItemIDs) i jego stan w PoisonSource.
Drugi przebieg sprawdza aktualny indeks historii i odczytuje wyłącznie
właściciela, załadowany szablon i już potwierdzony przedmiot. Nie
zgaduje slotu, nie czyta SourceAmmo, nie tworzy zdolności. Źródło
może być potwierdzonym przedmiotem bez szablonu broni; nie oznacza to
znanego zasięgu. Brak szablonu zdolności nie usuwa potwierdzonego
źródła ani jego nominalnych pól broni. Zmiana historii odrzuca i czyści
wszystkie cztery tablice, bez cache. True oznacza odczyt bieżący i
autoryzowany, a nie pełne rozpoznanie lub gotowość.

Limit 128 zainstalowanych referencji, duplikaty odrzucone, maksymalnie
64 referencje inventory podczas potwierdzania źródła, listy target/multi
maksymalnie 32 efekty każda. Dodatkowy przebieg sprawdza maksymalnie
128 referencji zdolności i 128 potwierdzonych przedmiotów. Dwie
niezależne inspekcje target/multi (typ świata i status bezpośredni)
odwiedzają co najwyżej 128 × 2 × 2 × 32 = 16384 wpisy, poza pracą #122.
Bez nieograniczonego rekursywnego skanowania efektów. Brak wywołania w
głównej pętli decyzji w tym etapie.

## Dane wiersza

Values i Status mają po PoisonFactCount = 13 elementów na AbilityID.
Status 0 = nieznane, 1 = znane, 2 = brak wspieranej deklaracji (tylko
pola typów, statusu bezpośredniego i źródła). Zero z kodem 1 jest
prawidłową wartością. Nieznane i brak mają wartość 0, chyba że podano
inaczej; konsument musi sprawdzać Status.

| Indeks i stała | Znaczenie i jednostka | Źródło |
| --- | --- | --- |
| 0 PoisonWorldEffect | 1 gdy dokładny wspierany efekt świata | target/multi, dokładna klasa X2Effect_ApplyPoisonToWorld |
| 1 PoisonCylinder | 1 gdy dokładny wspierany cylinder | AbilityMultiTargetStyle, X2AbilityMultiTarget_Cylinder |
| 2 PoisonThrowMeters | nominalny zasięg kursora w metrach | X2AbilityTarget_Cursor i potwierdzony X2WeaponTemplate.iRange albo FixedAbilityRange |
| 3 PoisonRadiusMeters | nominalny bazowy promień cylindra w metrach | fTargetRadius oraz iRadius gdy bUseWeaponRadius |
| 4 PoisonHeightMeters | nominalna wysokość w metrach | fTargetHeight |
| 5 PoisonFieldTurns | nominalny czas życia pola w turach | załadowane default.Duration dokładnej klasy efektu świata |
| 6 PoisonStatusTurns | nominalny czas bezpośredniego statusu w turach | iNumTurns z zainstalowanego X2Effect_PersistentStatChange o PoisonedName i DamageTypes Poison |
| 7 PoisonGroundOnly | 0/1 | bUseOnlyGroundTiles |
| 8 PoisonDeclaredRadiusMeters | deklarowany składnik w metrach: promień albo dodatek | fTargetRadius, ujemny dopuszczalny tylko jako dodatek |
| 9 PoisonUsesWeaponRadius | 0/1 | bUseWeaponRadius |
| 10 PoisonWeaponRangeTiles | surowe iRange w polach, -1 to znany znacznik zasięgu wzroku, 0 to melee | potwierdzony szablon broni |
| 11 PoisonWeaponRadiusMeters | surowe nieujemne iRadius w metrach | potwierdzony szablon broni |
| 12 PoisonSource | status źródła #122, wartość 1 przy potwierdzonym przedmiocie | SourceWeapon i zgodny inventory |

Pozytywny dowód dokładnej klasy świata nie jest kasowany przez brak
innego efektu. Brak wpisu, nieobsłużona pochodna tej klasy albo limit
skanu może dać unknown. Dym, jednorazowe AoE i ogólny X2Effect_World
nie są dowodem pola trucizny. Status 2 oznacza brak rozpoznanego
wspieranego mechanizmu, nie gwarancję nieszkodliwości. Nie rozpoznajemy
pochodnych z możliwością nadpisania logiki świata jako dokładnej
stockowej implementacji. Dla statusu bezpośredniego kompletne
listy bez kanonicznego efektu dają 2; brakujący wpis, rozbieżne
iNumTurns, nieskończoność lub niepotwierdzony typ dają 0.
Nazwa zdolności, jednostki i wyposażenia nie uczestniczy w klasyfikacji.

Dane geometrii są niezależne od pozytywnego dowodu trucizny, więc
np. sam cylinder dymu może mieć znane wymiary, ale konsument nie może
traktować go jako trucizny. Dla trwałego cylindrycznego pola trzeba
potwierdzić PoisonWorldEffect i PoisonCylinder oraz dodatni znany
PoisonFieldTurns. Brak broni zeruje tylko status wartości zależnych
od jej szablonu; deklarowany składnik i wysokość pozostają odczytane.

## Dowód jednostek i stockowego przypadku

SDK, względnie do XComGame/Classes:

- X2Ability_Viper.CreatePoisonSpitAbility: kursor ograniczony zasięgiem
  broni, cylinder z bUseWeaponRadius, wysokość z konfiguracji,
  bUseOnlyGroundTiles; osobne bezpośrednie zatrucie i efekt świata.
- X2Item_DefaultGrenades.CreatePoisonSpitGlob: iRange=12, iRadius=4.
  X2WeaponTemplate opisuje iRadius w metrach; iRange=0 jest melee,
  -1 zależy od wzroku.
- X2AbilityTarget_Cursor.GetCursorRangeMeters przelicza pola na jednostki
  Unreal, potem na metry; XComWorldData.WORLD_StepSize=96 jednostek,
  WORLD_UNITS_TO_METERS_MULTIPLIER=1/64. Jedno pole poziome to 1,5 m.
  Zasięg 12 pól to 18 m, NIE 18 pól. Dla 0 stockowy kursor używa
  WORLD_Melee_Range_Meters=2,375 m. FixedAbilityRange jest zwracane
  bez dodatkowej konwersji, jeśli bRestrictToWeaponRange=false.
  IncreaseWeaponRange dotyczy gałęzi broni i nie unieważnia stałej
  deklaracji, także przy braku SourceWeapon. W gałęzi broni niezerowy
  IncreaseWeaponRange pozostaje unknown; ograniczenie squadsight
  pozostaje unknown w obu gałęziach. Nie obliczamy efektywnego zasięgu.
- X2AbilityMultiTarget_Radius: fTargetRadius jest w metrach i jest
  dodatkiem przy bUseWeaponRadius=true; bez tej flagi stanowi promień.
  Nominalna suma to iRadius + fTargetRadius; nie wywołujemy natywnego
  GetTargetRadius, GetActiveTargetRadiusScalar, bonusów zdolności
  ani GetItemRadius. Wysokość fTargetHeight w X2AbilityMultiTarget_Cylinder
  jest w metrach. Nie obiecujemy faktycznego zbioru objętych pól.
- X2Effect_ApplyPoisonToWorld.AddEffectToTiles przypisuje NumTurns
  z GetTileDataNumTurns, którego dokładna stockowa implementacja
  zwraca załadowane default.Duration. To NIE pole Duration konkretnej
  instancji ani iNumTurns statusu.
- X2StatusEffects.CreatePoisonedStatusEffect ustawia kanoniczne
  PoisonedName, Poison DamageTypes, nominalne iNumTurns przez
  BuildPersistentEffect. Rzeczywista liczba ticków może się zmienić
  z powodu wygaśnięcia zdolności, SITREP, innych efektów i konwersji
  na akcje. Nie wywołujemy tej fabryki, efektów ani getterów prognoz.
  Status nakładany przy wejściu w pole nie jest odczytywany z
  GetTileEnteredEffects; bez osobnej bezpośredniej deklaracji
  PoisonStatusTurns nie jest zgadywany.

Dostarczona konfiguracja gry: Config/DefaultGameData.ini
(X2Effect_ApplyPoisonToWorld: 2 tury), Config/DefaultGameCore.ini
(X2StatusEffects: 5 nominalnych tur zatrucia), oraz
Config/DefaultGameData_SoldierSkills.ini (X2Ability_Viper: wysokość 3 m).
Zatem stockowy przykład to 18 m (12 pól) zasięgu, promień 4 m
(ok. 2,67 pola poziomego), wysokość 3 m, 2 tury pola, 5 nominalnych
tur bezpośredniego statusu. Odczyt używa wartości załadowanych obiektów,
nie tych stałych stockowych jako fallbacku. Dane prywatne nie są
publikowane; podano tylko pochodzenie i wartości pochodne.
W szczególności nie zmieniono dotychczasowych heurystyk 18/4 pól.

## Korekta po przeglądzie #147

[LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/pull/147#issuecomment-7246448691)
potwierdził gałąź FixedAbilityRange w GetCursorRangeMeters.
Regresja publicznego ReadUnitPoisonFields porównuje dwa identyczne
kursory bez SourceWeapon (FixedAbilityRange=9, bRestrictToWeaponRange=false)
przy IncreaseWeaponRange=0 i 2: oba zwracają 9 m / known i identyczne
pozostałe pola. Przy potwierdzonej broni i IncreaseWeaponRange=2
zasięg pozostaje unknown, podczas gdy nominalny promień, surowe iRange
oraz inne dane nadal są znane. Squadsight pozostaje unknown również
dla stałego kursora. Test obejmuje też bezpośrednio NominalPoisonThrow.
Nie zmieniono formatu 13 pól, wag ani konsumentów.

Natywne tworzenie pola wymaga dodatkowych danych, m.in. odpowiedniego
przedmiotu w kontekście aplikacji efektu. Znana geometria, klasa i
czas życia są wyłącznie deklaracjami nominalnymi, nie dowodem, że
pole zostanie utworzone. Brak SourceWeapon nie unieważnia samej
deklaracji stałego zasięgu.

## Testy i granice odbioru

Publiczne testy wykonują rzeczywiste metody UC przez ograniczony
adapter języka i kontrolowane obiekty natywne. Testują stock, zmianę
nazw i wartości bez zmiany nazwy, dym/jednorazowe AoE, rozbieżne czasy,
null i limity, brak/nieprawidłowe źródło, niezależne wymiary, zmianę
historii oraz brak niedozwolonych wywołań. Prywatny test deklaracji SDK
jest pomijany bez APX_SDK_SOURCE_ROOT. Na kodzie/testach
`9f8913328fa40383eb3335f1e63c4ef7a43580b2` CI 1095 testów,
996 PASS / 99 SKIP, PowerShell PASS:
[run 46192996886](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/46192996886).
Lokalnie sprawdzono 17 asercji deklaracji/metod i CRC dostarczonego
ZIP SDK oraz odczyt odpowiednich pól z konfiguracji gry. Nie jest to
pełny prywatny zestaw, audyt wszystkich odwołań ani kompilacja.
Końcowe CI dokładnego SHA w PR.

Po integracji: Windows WOTC make na paczce LEAD, następnie w odrębnym
etapie konsumenta porównać stockowy i zmodyfikowany załadowany szablon
z tym samym SourceWeapon/inną nazwą; sprawdzić w debuggerze lub
diagnostyce konsumenta 13 wartości i ich statusy, a po zmianie
wyposażenia/historii potwierdzić nowy odczyt. Obecny etap nie wywołuje
API w wyborze akcji i nie emituje nowej diagnostyki z gry.
Windows/game NOT RUN. Nie przewidujemy pozycji celu, trafionych
jednostek, gotowości wroga, AP, amunicji, cooldownów ani LOS chmury.
