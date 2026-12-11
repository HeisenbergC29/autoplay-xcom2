# Blast from the Past — indeks pokrycia

Cel operacji na poziomie Dowódca to siedem zwycięstw i co najmniej 80 000
punktów łącznie w tej samej próbie. Raport osobno stosuje kryterium
zwycięstwa z potwierdzonym dodatnim wynikiem do każdej misji. Ten indeks
prowadzi od konfiguracji etapu do źródeł statystyk, uzbrojenia i efektów.
Obserwacje pochodzą z próby v67. [Zadanie #297](https://github.com/HeisenbergC29/autoplay-xcom2/issues/297) ·
[Program pokrycia #120](https://github.com/HeisenbergC29/autoplay-xcom2/issues/120) ·
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051).

## Etapy i źródła

**Sweep** oznacza eliminację obcych. **Rescue** obejmuje eliminację obcych
i ochronę cywilów. Przy rozliczeniu potrzeba co najmniej sześciu cywilów
uratowanych albo pozostających przy życiu po oczyszczeniu mapy. Ręczne ratowanie
jest jednym ze sposobów utrzymania tego minimum. [Natywne cele i presja cywilna](experiment-154-native-civilian-rescue-pressure.pl.md).

| Etap i klucz misji | Cel | Skład TQL | Grupy w wariantach Easy i Hard | Ulepszenia po etapie | Obserwacja v67 i następne sprawdzenie |
| --- | --- | --- | --- | --- | --- |
| 1. Gas Station · `ChallengeAbductionGasStation` | Sweep | `TLE_BlastFromPast_Mission1`, 4 żołnierzy | `GasStationDiner_{GasPumps,ConvenienceStore,Diner}` | `UtilityItems` / `BasicPCSes` | Zwycięstwo, końcowa punktacja niepotwierdzona. Zarejestrowano m.in. Vipera i `PoisonSpit`. Sprawdzić chmurę, okresowy ubytek HP oraz legalne strzały snajpera przed i po ruchu. |
| 2. Cemetery · `ChallengeAbductionCemetery` | Sweep | `TLE_BlastFromPast_Mission2`, 5 żołnierzy | `Cemetery_Encounter1`–`Cemetery_Encounter4` | `ExperimentalAmmo` / `ExperimentalGrenades` | Zwycięstwo, +15 500. Zarejestrowano m.in. Mutona, Sectoid, `PsiZombieCivilian` i `PoisonSpit`. Sprawdzić wybór miejsca i czasu użycia Mimic Beacon, jeśli znajdzie się w wyposażeniu. |
| 3. Terror Bar · `ChallengeTerrorBar` | Rescue | `TLE_BlastFromPast_Mission3`, 5 żołnierzy | `BarAdventAssault_{ACVs,PoolTables,Kitchen,Roof}`, dodatkowo `TERx1_Faceless` i `TERx1_CivilianGroup` | `ExperimentalVests` / `AdvancedPCSes` | Zwycięstwo, +25 900. Zarejestrowano `AdvMEC_M1` i `MicroMissiles`. Sprawdzić efekt pocisków, szkody środowiskowe oraz wybór między eliminacją agresora, ochroną cywili i leczeniem. |
| 4. Trainyard · `ChallengeAbductionTrainyard` | Sweep | `TLE_BlastFromPast_Mission4`, 6 żołnierzy | `Trainyard_{ArchonPod,BerserkerPod,ViperPod}` | `ExperimentalPlatedArmor` / `AdvancedExplosives` | Porażka, końcowa punktacja niepotwierdzona. Zarejestrowano m.in. Archona, `Cyberus` i trzy oznaczenia Psi Bomb. Stasis wystąpił w odczycie dostępności. Sprawdzić wyjście z oznaczeń, natywne skutki Stasis i zamknięcie zapisu historii. |
| 5. Police Station · `ChallengeTerrorPoliceStation` | Rescue | `TLE_BlastFromPast_Mission5`, 6 żołnierzy | `PoliceStation_{Captain,MEC,ShieldBearer,Upstairs,ParkingLot}`, dodatkowo `TERx1_Faceless` i `TERx1_CivilianGroup` | `ExperimentalPoweredArmor` / `SuperiorPCSes` | Brak nagrania v67. Faktyczny skład, grupy, zdolności, wynik i wybór są nieustalone. Na pierwszej próbie zapisać zastosowanie wyboru z Trainyard, liczby cywilów i zdolności faktycznie użyte przez MEC i Shield Bearera, jeśli wystąpią. |
| 6. Farm · `ChallengeAbductionFarm` | Sweep | `TLE_BlastFromPast_Mission6`, 6 żołnierzy | `Farm_{Barn,Farmhouse,Roaming1,Roaming2}` | `ChosenSwordRanger` / `ChosenShotgunRanger` | Brak nagrania v67. Faktyczny skład, grupy, zdolności, wynik i wybór są nieustalone. Zapisać wyposażenie po Police Station, legalne opcje po ruchu oraz kolejność napotkania grup. |
| 7. Dam · `ChallengeAbductionDam` | Sweep | `TLE_BlastFromPast_Mission7`, 6 żołnierzy | `Dam_{GatekeeperPod,AndromedonPod,SectoPod,AvatarPod,Spectre1}` | Brak, ostatni etap | Brak nagrania v67. Faktyczny skład, grupy, zdolności i wynik są nieustalone. Sprawdzić zmianę uzbrojenia Rangera po Farm, zdolności kontroli i efekty użyte przez napotkane grupy oraz końcową sumę operacji. |

Porządek, klucze i pary można odtworzyć z lokalnej instalacji:

1. W `Config/DefaultLadder.ini` odszukaj `NarrativeLadderConfig` dla
   `LadderIndex=1`. Zestaw kolejność `LoadingAkEvents` ze
   `SquadProgression` oraz tablicami `Choices1` i `Choices2`.
   Opisy wariantów pochodzą z sekcji
   `[<identyfikator> X2LadderUpgradeTemplate]`. Ręczny wybór gracza
   i wyposażenie w następnym etapie mają osobne obserwacje raportu.
   [Kontrakt przejścia](experiment-296-legacy-upgrades.pl.md).
2. W `DLC/TLE/Config/XComTQL.ini` znajdź `Squads` według klucza z tabeli.
   Każde `SoldierIDs` prowadzi do odpowiedniego wpisu `Soldiers`. Klucze
   `TQLMapPresets` w tej samej kolejności to `TLE_BFTP1_GasStation`,
   `TLE_BFTP2_Cemetery`, `TLE_BFTP3_Bar`, `TLE_BFTP4_TrainYard`,
   `TLE_BFTP5_PoliceStation`, `TLE_BFTP6_Farm` i `TLE_BFTP7_Dam`.
3. Odszukaj klucz misji w `DLC/TLE/Config/XComMissionDefs.ini`, a w nim
   cele i identyfikatory harmonogramów. Dopisz `Easy` lub `Hard` do klucza
   misji, aby znaleźć `ScheduleID` w `DLC/TLE/Config/XComSchedules.ini`.
   Rozwiń nawiasy klamrowe w tabeli i dodaj odpowiednio końcówkę `_Easy`
   lub `_Hard` do nazw grup. Klucze `TERx1_*` odczytaj bez końcówki z bazowej
   konfiguracji. Każde `EncounterID` wyszukaj w `XComEncounters.ini` TLE lub
   w konfiguracji bazowej. `ForceSpawnTemplateNames` wskazuje zadeklarowane
   jednostki grupy. Pozostałe warunki doboru należy odczytać z załadowanej
   konfiguracji. Nazwy wariantów i deklaracje grup opisują konfigurację.
   Faktycznie uruchomiony wariant i napotkane grupy wymagają stanu lub
   zapisu gry. [Źródła konfiguracji DLC](dlc-config-knowledge.pl.md).
4. Własne uzbrojenie, pancerz i użyteczność wyprowadź z pól wyposażenia
   wpisu `Soldiers`, w tym `UtilityItem1Template` i
   `UtilityItem2Template`. `EarnedClassAbilities` prowadzi do zdolności
   wyuczonych. Uwzględnij też zdolności i pasywy przyznane przez klasę,
   szablon postaci, wyposażenie i inne zdolności. Dla wroga znajdź wpis
   w `X2Character_DefaultCharacters.uc` lub fabryce właściwego DLC, jego
   `DefaultLoadout` w konfiguracji `GameData` oraz szablony przedmiotów
   w SDK. Prześledź `Abilities` i `AdditionalAbilities` do szablonów
   zdolności oraz list efektów na wykonawcy, celu i wielu celach. Odczytaj
   statystyki, parametry broni, koszty, efekty, czas i wyzwalacze. Te właściwości
   są podstawą oceny zagrożenia i wartości dostępnych akcji.
   Porównaj je z załadowanym stanem po ulepszeniach i historią legalności.
   [Statystyki](unit-stats-contract.pl.md) · [Wyposażenie](unit-equipment-contract.pl.md) ·
   [Zdolności](unit-abilities-contract.pl.md) · [Katalog danych](../data/unit-catalog.json).

## Cztery ścieżki od źródła do decyzji

| Rodzina | Odtwarzalna ścieżka w konfiguracji i SDK | Istniejące pokrycie i najbliższa próba |
| --- | --- | --- |
| Stasis | Trainyard → `TLE_BlastFromPast_Mission4` → `BlastFromThePast_PsiOperative_Mission4` → `Stasis` w `EarnedClassAbilities` → `X2Ability_PsiOperativeAbilitySet.uc`. Ten wpis wskazuje `TLE_AssaultRifle_MG`, `PsiAmp_CV`, `AlienGrenade` i m.in. pasywne `SoulSteal`. | `APX_CombatPlanner.StasisTemplateGate` i `ScoreStasisTarget` pokrywają rozpoznaną kontrolę i obsługiwany wariant usunięcia więzów. W v67 odnotowano odczyt dostępności. Sprawdzić natywną legalność, zastosowanie kontroli, uwolnienie ofiary i przypadek odrzucony przez bramkę. [Ograniczenia i próba](experiment-292-stasis-cleanup-field.pl.md). |
| MicroMissiles | Terror Bar → `BarAdventAssault_PoolTables_Easy` lub `BarAdventAssault_PoolTables_Hard` → `AdvMEC_M1` → `AdvMEC_M1_Loadout` w `Config/DefaultGameData.ini` → `AdvMEC_M1_Shoulder_WPN` → `MicroMissiles` i `MicroMissileFuse` w `X2Ability_AdventMEC.uc`. Szablon broni w `X2Item_DefaultWeapons.uc` wskazuje bazowe obrażenia. | Użycie widoczne w v67. Ogólne rozpoznanie zdolności obszarowych i natywne rozliczenie obrażeń dają punkty zaczepienia. Przewidywanie zagrożenia od tej kombinacji pocisków korzysta z pokrycia ogólnego. Do oceny pozostają prawdopodobne użycie i straty uboczne. Porównać koszt akcji, liczbę ładunków, zasięg, obszar, obrażenia i szkody w otoczeniu z konkretną aktywacją w Terror Bar. [Zdolności](unit-abilities-contract.pl.md) · [Natywne obrażenia](experiment-300-native-damage.pl.md) · [Otoczenie](experiment-301-environment-damage.pl.md). |
| Psi Bomb | Trainyard → `Trainyard_ViperPod_Easy` lub `Trainyard_ViperPod_Hard` → `Cyberus` → `X2Ability_Cyberus.uc`. Efekt opóźniający i drugi etap ponownie zbierają cele wokół oznaczonego pola. | Zapis v67 zawiera trzy oznaczenia. Rozpoznana trasa wyjścia i nowy raport łączą oznaczenie, położenie przed detonacją i skutek, gdy historia daje jednoznaczne powiązanie. Sprawdzić wyjście, pozostanie, ponowne wejście i nakładanie obrysów. [Ruch](experiment-291-retained-psi-exit.pl.md) · [Wynik detonacji](experiment-302-psi-bomb-results.pl.md). |
| Blazing Pinions | Trainyard → `Trainyard_ArchonPod_Easy` lub `Trainyard_ArchonPod_Hard` → `Archon` → `BlazingPinionsStage1` i drugi etap z `X2Ability_Archon.uc`. Pierwszy zapisuje cele w świecie, drugi reaguje na zdarzenie po opóźnieniu. | `APX_PinionsKnowledge` śledzi rozpoznane oznaczenia, `APX_HazardKnowledge` uwzględnia je przy wyborze wyjścia, a raport zapisuje `pinions_field`. W v67 zarejestrowano obecność Archona. Aktywacja tej zdolności i wynik pozostają do potwierdzenia. Zachować zapis aktywacji, ruchu i skutku, także po śmierci wykonawcy, o ile zdarzy się przed rozliczeniem. [Obserwacja #270](https://github.com/HeisenbergC29/autoplay-xcom2/issues/270) · [Wyjście #271](https://github.com/HeisenbergC29/autoplay-xcom2/issues/271). |

## Braki wspólne i kolejność ich domykania

- Najpierw potwierdzić zamknięcie historii oraz natywny wynik każdej misji.
  Odczyt w trakcie misji i oficjalna punktacja końcowa mają odrębne źródła.
  Za brak sukcesu uznać także utratę warunku cywilów przy zbyt późnej
  reakcji na presję. [Rozliczenie](experiment-295-legacy-settlement.pl.md).
- Przy znanych aktywacjach sprawdzić, czy raport wiąże szkodę z użyciem
  zdolności, skutkiem okresowym albo zdarzeniem środowiskowym. Ubytek HP
  bez potwierdzonego źródła pozostaje do wyjaśnienia dla danej misji.
  [Obrażenia okresowe](experiment-298-periodic-damage.pl.md) ·
  [Natywne obrażenia](experiment-300-native-damage.pl.md) ·
  [Otoczenie](experiment-301-environment-damage.pl.md).
- Dla nowo osiągniętych etapów zestawić faktycznie załadowane wyposażenie,
  pasywy, statystyki i zdolności ze źródłami powyżej. Każdą lukę wyceny
  opisać kosztem AP, zasięgiem, wpływem na stan, czasem trwania i zależnościami
  od innych efektów. Następnie ustalić małe, osobne zadania dla brakujących
  mechanik. [Program #120](https://github.com/HeisenbergC29/autoplay-xcom2/issues/120).
