# Ostatni żołnierz w Gas Station · #406

## Co daje się odtworzyć z v98

Central miał 1 HP i pusty magazynek. W turze 7 odwrót wygrał z atakiem wręcz na sektoida. Wcześniejszy stan HP celu pochodził sprzed innego ataku. Bez aktualnego stanu celu nie można przesądzać, że Central zakończyłby walkę z tym przeciwnikiem. W turze 8 pojawił się atak na Bezimiennego z podglądem 5–7 i surową celnością 103. Wygrał ruch z oceną 62 wobec 57. Dystans wzrósł z 1 do około 5,39 pola. Oba dystanse mieściły się w szacowanym zasięgu 13,24. Następna decyzja wybrała przeładowanie. Zasięg jest prognozą. Nie znamy przyszłego wyboru przeciwnika.

`APX_MissionPlanner.GetMoveAttackOptions` celowo analizuje możliwość oddania strzału po ruchu. Zero w tej projekcji nie wyklucza legalnego ataku z własną drogą. W rankingu kontrolera `IsShotCandidate` potrafił zachować taką akcję. Przy ponownym porównaniu `ReadShot` wymagał jednak kształtu zwykłego strzału, w tym `BindSingleHitEffect`. Atak z własną drogą nie dochodził do porównania pozycji. Brak wpisu w archiwalnym raporcie nie pozwala ustalić wszystkich wcześniejszych warunków wejścia.

## Zasady v111

* Porównanie dotyczy jednej zachowanej akcji i jednego krótkiego ruchu tego samego ostatniego żołnierza. Nadal obowiązują priorytety misji, pilna pomoc, kontrola drogi i natywna dostępność celu. Nie rozszerzamy prognozy strzału po ruchu na ataki z własną drogą.
* Dla standardowego pojedynczego uderzenia kończącego akcje żołnierza sprawdzamy właściciela, aktualny wpis i indeks celu, koszt oraz drogę wybraną przez SDK. Atak na sąsiednie pole może nie wymagać kroku. Sprawdzamy zagrożenia na obu drogach, szczyt ekspozycji oraz obydwa pola końcowe, w tym rozpoznane miejsca oczekującej eksplozji.
* Szansa eliminacji wynika z bieżących HP, osłony energetycznej, pancerza, przebicia i przedziału obrażeń. Rozdzielamy trafienia zwykłe i krytyczne. Przy surowej celności 103 udział pełnych trafień nie przekracza 100%. Draśnięcie nie dostaje obrażeń pełnego trafienia. Model przedziału jest przybliżony. Nie zakładamy dodatkowych efektów losowych.
* Ryzyko po ataku jest średnią ważoną ryzyka z celem i bez niego. Waga wariantu bez celu to szansa eliminacji. Pozostali przeciwnicy nadal są liczeni. W zasięgu odpowiedzi zdolnej odebrać pozostałe HP ruch może stracić pierwszeństwo, jeśli uderzenie z szansą eliminacji co najmniej 50% usuwa więcej takich odpowiedzi, droga nie zwiększa szczytowego ryzyka, a oczekiwane ryzyko końcowe nie rośnie. Przy równych prognozach odpowiedzi pomaga rozpoznane zerwanie kontroli lub powiązania. Granicą różnicy ocen jest 12 pomnożone przez szansę eliminacji. Koszty drogi i dodatkowej grupy oraz korzyść za kontrolę pozostają w pierwotnej ocenie.
* Odwrót może wyprzedzić atak o szansie eliminacji poniżej 50% przy różnicy do 12 punktów, gdy usuwa przewidywane śmiertelne odpowiedzi, obniża ryzyko przynajmniej o 8, ma korzystniejszy koniec, nie zwiększa ryzyka w drodze i potwierdzono koszt przynajmniej jednej kolejności ruchu i przeładowania. Progi są heurystyką planisty. Nie zmieniają punktacji Legacy.
* Na oddzielnych kopiach własnych punktów akcji (AP) sprawdzamy oba porządki. Przy dwóch wykonalnych porządkach pierwszeństwo ma ucieczka, chyba że przeładowanie jest potwierdzone jako darmowe. Przy nieznanym koszcie nie przyznajemy korzyści z połączenia akcji. Kontroler zleca najwyżej jedną czynność. Zmiana historii lub przebudowa świata podczas porównania przerywa bieżącą próbę. Kolejna decyzja wymaga nowego stanu.

## Źródła i ograniczenia

| Źródło lokalne | Ustalenie |
|---|---|
| TLE, `XComClassData.ini`, `XComGameData.ini`, `X2Item_TLE_Weapons.CreateTLE1Sword`, `DefaultGameData_WeaponData.ini` | Central korzysta ze zdolności z drugiego slotu. Podgląd obrażeń przyjmujemy z aktualnego wyposażenia i celu, bez stałej dla postaci. |
| `X2Ability_RangerAbilitySet.AddSwordSliceAbility` i `XComGameStateContext_Ability.ActivateAbility_Internal` | Standardowy atak ma pojedynczy efekt, ruchomy cel i koszt zużywający pozostałe AP. Przy braku podanej drogi silnik buduje drogę do pierwszego wybranego pola ataku. |
| `X2AbilityToHitCalc.FinalizeHitChance`, `XComGameState_Ability.NormalDamagePreview` oraz `X2Effect_ApplyWeaponDamage.GetDamagePreview` | Wartość przed ograniczeniem celności i końcowy podział wyników mają różne znaczenie. Podgląd przekazuje zakres i informację o osłonie. |
| `X2TacticalGameRuleset.GetGameRulesCache_Unit`, `X2AbilityCost_ActionPoints.ApplyCost` i `X2Ability_DefaultAbilitySet.ReloadAbility_BuildGameState` | Sprawdzamy wiek wpisu i rodzaje AP. Nie wywołujemy funkcji ulepszenia sprawdzającej bezpłatne przeładowanie. |

`tests/test_last_melee_v111.py` wykonuje fragmenty rzeczywistych metod kontrolera i planistów w adapterze Pythona. Obiekty silnika, geometria i odpowiedzi SDK są kontrolowane w teście. Dwa testy bazowe przed zmianą zwracały odwrotne decyzje. Osobne testy kontraktów odczytują prywatne źródła. Nie sprawdzają wykonania rozkazu w silniku. Obsługa nie obejmuje dowolnych niestandardowych kalkulatorów, wielu celów, dodatkowych tur ani dokładnej gotowości wroga.

## Próba Windows WOTC

1. Po wyznaczeniu wspólnej paczki przez LEAD skompilować wskazane źródła. W Legacy Operations → Blast from the Past → Gas Station użyć zapisu z ostatnim aktywnym żołnierzem, pustą bronią główną, legalnym atakiem wręcz oraz krótkim ruchem. Sprawdzić wersję w raporcie.
2. Przy przeciwniku na sąsiednim polu porównać sytuację, w której odwrót pozostaje w zasięgu, z możliwością rzeczywistej ucieczki przy wysokich HP celu. W miarę dostępności powtórzyć przy drugim przeciwniku i przy zagrożonej drodze. Zachować brak porównywalnego wariantu jako brak obserwacji.
3. W `last_soldier` dla `attack_kind=melee` sprawdzić `reason`, `raw_aim`, `full_hit`, `finish_estimate`, `strike_tiles`, `strike_peak`, `strike_expected`, `risk_after`, `move_replies` i `strike_replies_estimate`. Wartość −1 w prognozie odpowiedzi oznacza brak pełnych danych. `shot_ap_ok` i `lane` dotyczą wyłącznie projekcji strzału dystansowego po ruchu.
4. Zestawić `refill`, `reload_ap`, `move_then_reload`, `reload_then_move` i `reload_first` z następnym wpisem wybranej akcji i zmianą AP. Potwierdzić pojedyncze zlecenie i ponowną ocenę przed kolejną czynnością. Osobno sprawdzić wyłączenie autoplay i działanie zwykłego strzału. Zarejestrować faktyczny wynik, obrażenia i ich źródło. Kompilacja WOTC i gra pozostają do sprawdzenia.
