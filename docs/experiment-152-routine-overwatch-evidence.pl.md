# #152 — dowód seryjnego zwykłego Overwatch (etap izolowany)

Status: **DRAFT, nie do scalenia**. Baza v57 `3f581e235664857b9a62e0ab1275e76aa1bdd819`.
Zadanie [#152](https://github.com/HeisenbergC29/autoplay-xcom2/issues/152);
niescalone [#160](https://github.com/HeisenbergC29/autoplay-xcom2/pull/160)
modyfikuje dokładnie wspólny wybór natywnych akcji i ruchu. Ten etap nie edytuje
kontrolera, CombatPlanner, PatrolAmbushPlanner, MissionRecorder ani rewizji.
Nie zmienia zachowania autoplaya.

## Ustalenie o istniejącej konkurencji

W przekazanym przez LEAD przypadku Trainyard v56 T9–T12 było 24 rozkazów OW
bez odnotowanych reakcji, bez wybranego potwierdzonego patrolu. Nie jest to
dowód, że istniał inny legalny konstruktywny ruch. `ScoreOverwatchDefense`
zwraca 2 dla braku lokalnej linii i braku kontaktu oddziału, 5 dla kontaktu
oddziału bez własnej linii i wyższe wartości dla własnej linii. Zwykła
`ScoreOrdinaryRouteCandidate` to 20 + min(60, gain), z podłogą 8 dla
koniecznego miękkiego powrotu. `ApplyConstructiveSoftPenalty` zachowuje
wartość >2 jeśli wyjściowa >2. Kontroler porównuje `Score > BestScore`
oraz natywną bramkę `CanUseMove`; bez kontaktu i przy braku
znaczących działań `<=2` oznacza dotychczasowe NoPlan lub potwierdzony
patrolowy wait. Dlatego samo obniżenie spokojnego OW z 2 do 1 nie
odblokuje legalnej trasy >2, która już by wygrała. Nie osłabiać kryteriów
ruchu ani podnosić arbitralnie punktacji niezweryfikowanej trasy.

## Dowód SDK

- `XComGameStateContext_Ability.ActivateAbility_ReturnContext` zwraca
  kontekst po akceptacji SubmitGameStateContext, a nie gwarancję ukończenia.
- `XComGameStateContext_TacticalGameRule.ContextBuildGameState` dla
  eGameRule_PlayerTurnBegin inkrementuje PlayerTurnCount; PlayerTurnEnd
  zatwierdza własny koniec. `X2TacticalGameRuleset.EndInitiativeTurn`
  rozróżnia przerwania i zmianę inicjatywy od właściwego końca tury.
- `X2Ability_DefaultAbilitySet.AddOverwatchShotAbility`,
  `PistolOverwatchShotHelper`, `X2Ability_SharpshooterAbilitySet.LongWatchShot`
  deklarują koszt odpowiedniego punktu rezerwy. `X2Effect_ReserveOverwatchPoints`
  może pobrać typ punktu z załadowanej broni, więc nieobsługiwany typ
  nie jest traktowany jako udane stockowe uzbrojenie.
- Native PistolOverwatchShot może wydać ReturnFireActionPoint; różnica
  dwóch liczników odróżnia oddzielny Return Fire od wydania punktu OW.
  Nie odczytujemy punktów przeciwnika, RNG ani prywatnych zamiarów.

SDK ZIP odczytany lokalnie (4171 wpisów, CRC bez błędu); źródła i
konfiguracje pozostają prywatne. Nie kopiujemy ich do repozytorium.

## Kontrakt APX_RoutineOverwatchEvidence

Wejście ReadCompletedWindow: żywa historia, zamrożony indeks początku
misji i ID bitwy, ID własnego gracza, numer poprzedniej tury, równoległe
tablice przyjętych zwykłych rozkazów (ID własnej jednostki, ID zdolności,
nazwa stockowego uzbrojenia, indeks historii **przed** wysłaniem).
Przyjęcie rozkazu nie zastępuje natywnego wyniku.

Odczyt wymaga tego samego obiektu historii i bitwy, aktualnego numeru
tury +1, obecności własnych natywnych PlayerTurnEnd i następnego
PlayerTurnBegin, kompletnej historii do tej granicy, dokładnego
ID źródła/zdolności/nazwy w potwierdzonym uzbrojeniu i wzrostu stockowej
rezerwy. Strzał potwierdza spadek właściwej rezerwy o 1, bez pomylenia z
Return Fire. Trafienie i pudło liczą się jednakowo. Brak danych, odrzucony
lub nieskończony kontekst, niestandardowy mechanizm, duplikaty źródła,
nieciągłość historii, zmiana właściciela podczas badanego wyniku lub
przekroczenie budżetu oznaczają Unknown (-1). Właściwy kompletny okres:
0 = brak przypisanego strzału, 1 = co najmniej jedna potwierdzona reakcja.
Zliczanie okna zatrzymuje się na własnym następnym begin, nawet jeśli
historia zawiera późniejszy strzał.

Limity: do 32 przyjętych rozkazów, jeden na źródło, do 2048 klatek historii,
jedno przejście okna, liniowe Find dla najwyżej 32 źródeł. Testy nie mierzą
czasu w grze. Okno z dowolnym niejednoznacznym wynikiem nie kwalifikuje
się do serii bez reakcji. Czytamy tylko historyczne rezerwy własnych
jednostek; własność weryfikowana przed odczytem rezerw.

NextStreak: saturacja 3; 0 po reakcji, Unknown, przerwie, kontakcie lub
prawdziwym stagingu (przekazanym przez przyszłego konsumenta). Brak
przyjętego zwykłego rozkazu nie jest serią. Konsument musi zerować stan
po OFF, zmianie misji/historii i kontakcie, zapamiętać rozkazy dopiero po
natywnej akceptacji, ignorować właściwy patrol #88/#131 i nie przenosić
serii do następnej bitwy. Ten etap nie implementuje tych wywołań.

## Następny etap / warunki odbioru

LEAD: uzgodnić integrację z #160 po przeglądzie wspólnych miejsc
Controller.MakeDecision oraz CombatPlanner. Ustalić rzeczywisty przypadek
konstruktywnej kandydatury odrzuconej na rzecz idle OW, uwzględniając
późniejszy fallback #153 i deferred Reload #151. Jeżeli nie ma takiej
kandydatury, zachować legalny koniec tury/NoPlan, zamiast sztucznie
wytwarzać ruch. Nie zmieniać patrolowej trzyturowej bramki ani reakcji
w walce. Osobne testy przyszłego konsumenta muszą wykonać faktyczny
wybór kontrolera w czterech turach, przy zwykłym legalnym ruchu,
bez legalnej alternatywy, przy kontakcie i przy potwierdzonym patrolu.

Po integracji i Windows make: odtworzyć Trainyard i porównać liczbę
przyjętych zwykłych OW, ukończone okna i rzeczywiste reakcje, wybraną
alternatywę oraz NoPlan. Prawdziwy patrol może nadal legalnie oczekiwać
trzy tury. Brak trafień nie jest sam w sobie nieproduktywnym OW.
Wynik natywny i punkty >0 oraz ręczne interwencje pozostają osobnym
warunkiem odbioru gry.
