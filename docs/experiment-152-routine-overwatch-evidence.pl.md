# #152 — dowód seryjnego zwykłego Overwatch i integracja kontrolera

Baza aktualna v58 `f50e9d321d5add034fe89b070ab9d22a6467946b`,
po #164 i #165. Pierwotny szkic v57 `96f0d4d2816da1be879b1227b1ac381cae04433d`,
zsynchronizowany na tej samej gałęzi (merge `c8e4ef8f2c17952697dbadfbdb22a74c9b52ff48`).
Zadanie [#152](https://github.com/HeisenbergC29/autoplay-xcom2/issues/152),
[PR #161](https://github.com/HeisenbergC29/autoplay-xcom2/pull/161).
Wdrożenie to obserwacja wyniku i istniejącej konkurencji,
nie zmiana rankingu, AP ani natywnych bramek. Rewizja v58 bez zmiany.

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
prawdziwym stagingu. Brak przyjętego zwykłego rozkazu nie jest serią.

## Integracja kontrolera

Obiekt runtime-only APX_RoutineOverwatchEvidence jest własnością istniejącego
APX_Controller. RefreshRoutineOverwatch po weryfikacji własnego aktualnego
gracza, przed resetem LastTurn, wywołuje AdvanceWindow raz na decyzję.
Weryfikuje tożsamość historii, start-state, battle ID, player ID, numer
tury i cofnięcie indeksu. Jeżeli licznik nie zmienił się, nie skanuje okna.
Przy kolejnym numerze tury rozlicza poprzednie okno raz, a native reader
wymaga własnych End i Begin. Brak potwierdzenia => Unknown; nie ponawia
odczytu w tej samej turze. Skok liczników, brak danych lub brak przyjętego
rozkazu nie zwiększają serii. Rozliczenie przy pierwszej obserwacji nowej
własnej tury, nie przy żądaniu SkipTurn ani przy zegarze UI. Wynik może
być Unknown, jeśli natywny begin nie jest dostępny w historii.

IsRoutineOverwatchContext wyłącza obserwację przy aktualnym lub pamiętanym
kontakcie, aktywnym zweryfikowanym patrolu, stagingu, rzeczywistym
ambush preparation lub braku squad OW safety. Kontakt rozpoznany już
podczas skanu drużyny i wybrane przygotowanie unieważniają turę
konserwatywnie przed wysłaniem; odrzucona akcja zachowuje stop.
InvalidateTurn usuwa pending i streak; późniejszy spokojny wybór w tej
samej turze nie może przywrócić ciągłości. OFF/StopAutoplay oraz zmiana
epoki/cofnięcie historii zerują obserwatora. Zwykły ruch, Reload i inne
spokojne akcje nie resetują serii. Nie deklarujemy obserwacji kontaktu,
który pojawił się i zniknął pomiędzy dostępnymi snapshotami.

W rzeczywistej gałęzi ActivateAbility_ReturnContext zamrażamy źródło,
ID zdolności, nazwę, numer własnej tury i historię bezpośrednio przed
wysłaniem (tylko spokojny, ostatecznie wybrany Overwatch <=2 z istniejącej
listy OW, nie akcja obszarowa). NoteAccepted następuje dopiero po
SubmittedContext != none; odmowa unieważnia turę i pozostaje istniejący
StopWithStatus. Akceptacja nie jest commit. Własny stan historyczny
i przyrost punktów rezerwy potwierdzają uzbrojenie. Późniejsze wydanie
punktu przez obsługiwany strzał jest reakcją również przy pudle. Duplikat
źródła/nieobsługiwany typ/limit32 nie dają obciętej pewnej serii.
Brak nowego dispatcher, odczytów wroga ani natywnej aktywacji w readerze.

## Raport

- routine_overwatch_window: turn poprzedniego okna, orders liczba wejść
  dostarczonych do odczytu, evidence=-2 brak kwalifikowanych rozkazów,
  -1 unknown/unieważnione, 0 zweryfikowane bez reakcji, 1 reakcja;
  streak 0..3 po rozliczeniu. Zmiana kontekstu kolejnej decyzji może
  później zerować serię. Marker kolejkowany raz na obserwowaną nową turę,
  emitowany tylko przy wolnym budżecie po zakończeniu bieżącej decyzji.
- routine_overwatch_decision: bieżąca tura, streak, evidence poprzedniego
  okna, best_score, meaningful, reason=constructive_selected,
  existing_low_score_fallback, no_plan, existing_end_turn lub
  auto_end_disabled. To stan **wyboru**, nie potwierdzenie wysłania.
  Rejestrujemy spokojny low score lub wybór po co najmniej jednym
  zweryfikowanym oknie; istniejący event chosen z polem accepted potwierdza przyjęcie.
- routine_overwatch_move_scan: istniejące ograniczone MoveStopDiagnostics
  (do 16 na decyzję, omitted), kolejkowane przy spokojnym braku alternatywy
  >2 po wcześniejszym postępie. Przy NoPlan przed postępem pozostaje tylko
  istniejący no_plan_move_scan, nie drugi komplet tych samych szczegółów. outcome=not_proposed/selected/outscored/controller_rejected oraz
  przyczyna z faktycznie wywołanego planera. Outscored nie dowodzi
  wykonania CanUseMove, controller_rejected wskazuje rzeczywisty wynik
  tej bramki po wyższej ocenie. Inni planiści mogą nie mieć kandydatury;
  nie jest to dowód niemożliwości całej misji. Odczyt i ranking są
  niezależne od MissionRecorder; marker podlega jego limitowi rekordów.

### Poprawka po review 5c0bed1a

LEAD odtworzył utratę autoplay_stop z history/turn przy MaxRecords=100,
Sequence=99. Nowe markery wyczerpywały ostatnie miejsce przed istniejącą
ścieżką NoPlan. Wszystkie trzy nowe rodzaje markerów są teraz opcjonalne:
QueueRoutineOverwatchMarker zamraża treść bez Emit, do 18 pozycji (okno,
podsumowanie, 16 szczegółów). Tick wywołuje FlushRoutineOverwatchMarkers
bezpośrednio po powrocie MakeDecision, także po wczesnym return. Zatem
istniejące rekordy decyzji, autoplay_stop, no_plan_move_scan, chosen
z accepted i end_turn_requested (oraz natychmiastowe potwierdzenie, jeśli
wystąpi) są emitowane przed nowymi. Przy odroczonym potwierdzeniu kolejka
pozostawia co najmniej jedno zwykłe miejsce na następny istniejący rekord.
Nie jest to rezerwacja dla dowolnej przyszłej granicy: inne dotychczasowe
rekordy nadal mogą zużyć to miejsce. Clamp 100..100000 i Emit, limit oraz
terminalne wyjątki nie zmieniają się. Kolejka odrzuca nadmiar bez własnego
limitu, sprawdza istniejącą epokę nagrania i opróżnia się w całości przy
każdym flush, również przy nieważnej epoce lub zamkniętym raporcie.
Nie przesuwamy stanu natywnej decyzji ani nie ponawiamy skanu trasy.
Numer decyzji nowych markerów odpowiada decyzji, po której zapisano
zamrożone pola (w tym turn poprzedniego okna). Możliwy brak wpisu przy
limicie nie oznacza braku natywnej reakcji.

Nie odtworzono zwykłego legalnego konstruktywnego ruchu >2, który
przegrywałby z idle OW2 w istniejącym porównaniu. Nie zmieniono
ScoreOverwatchDefense, strict >, route gates, Reload veto ani granicy
NoPlan. Gdy w spokojnej turze było już znaczące działanie, stare
low-score fallback może nadal zostać wysłane. Bez konstruktywnego
działania nadal NoPlan (lub prawdziwe patrolowe oczekiwanie); przy
braku planu po postępie pozostaje istniejący AutoEndTurn. Nie ma
drugiego skanu ruchu ani sztucznego biletu. PatrolAmbushPlanner nie
zmieniony; trzy natywnie potwierdzane waits są osobnym budżetem.

## Testy

Wykorzystano rzeczywiste funkcje readera, lifecycle, rzeczywiste
ChooseAction z istniejącym self cache fixture, pełną bramkę wejścia
ChooseMove i istniejące fragmenty oceny trasy/CanUseMove/CanUseAction
z test_reload_reserve_v58. Test kontrolera wykonuje rzeczywisty
fragment końcowej bramki (NoPlan/wait/skip), markerów, zamrożenia
i przyjęcia oraz aktualizację licznika postępu po przyjęciu. Jedna
ciągła historia czterech tur: ruch80 > OW2, po zaakceptowanym
ruchu zwykły fallback OW2 przy braku innego planu; trzy kompletne
okna bez reakcji, czwarty wybór legalnego ruchu nadal wygrywa,
reakcja w czwartym oknie resetuje serię. Oddzielny przypadek
odmowy, akceptacja bez commitu, kontakt, OFF, rewind, battle/start,
brak begin i duplikat. Rzeczywista bramka odwiedzonego endpointu
odrzuca trasę i zapisuje controller_rejected. Pusty cache i brak
trasy po znaczącym postępie zachowują AutoEndTurn lub stop przy OFF
tej opcji. Trzy waits prawdziwego
patrolu: realne NoteSubmitted, CanWaitForContact, NoteWaitRequested
i NoteWaitConfirmed na kontrolowanym natywnym handoff, bez czwartego
oczekiwania. Test nie jest pełnym uruchomieniem MakeDecision ani
bytecode WOTC: native history, AP, geometry/cache, wybór kontekstu,
submission/stop i native end-turn są jawne fixtures. Nie wymusza
ruchu w grze, nie odtwarza ukrytej AI. Zaktualizowano granicę
ekstrakcji poprzedniego testu przygotowania AoE, bez zmiany jego
porównania.

Regresja limitu: rzeczywiste Queue/Flush, Marker, Emit, IsRecordingMission,
TurnAtHistory, fragment Tick i zwykłe ścieżki decyzji na kontrolowanej
historii. Nowe okno z potwierdzonym brakiem reakcji jest gotowe przed
konkurencją. Przy Sequence=99/MaxRecords=100 zapis stop z natywnymi
history/turn ma pierwszeństwo, istniejący no_plan_move_scan uruchamia
normalny limit. Analogicznie wybrana akcja (przyjęta/odrzucona) i wniosek
końca tury zachowują swoje miejsce. Przy dwóch wolnych miejscach odrzucony
chosen i stop lub wniosek oraz późniejsze potwierdzenie końca tury pozostają
widoczne. Przy większym budżecie pozostaje użyteczne okno i powód decyzji,
bez duplikatu szczegółów NoPlan. Osobno ograniczenie 18 wpisów, rezerwa
jednego miejsca, czyszczenie kolejki, zmiana epoki/cofnięcie/zamknięcie.
Kontrolowane wywołania natywnego dispatch/poll nie są wykonaniem w WOTC.

Po integracji i Windows make: odtworzyć Trainyard i porównać liczbę
przyjętych zwykłych OW, ukończone okna i rzeczywiste reakcje, wybraną
alternatywę oraz NoPlan. Prawdziwy patrol może nadal legalnie oczekiwać
trzy tury. Brak trafień nie jest sam w sobie nieproduktywnym OW.
Wynik natywny i punkty >0 oraz ręczne interwencje pozostają osobnym
warunkiem odbioru gry.

W bieżącym etapie CRC ZIP 4171/4171 bez błędu; sprawdzone stockowe
API historii, turn rules, rezerwy i ActivateAbility_ReturnContext.
Pełny prywatny zestaw, SDK reference audit, Windows make i gra NOT RUN
przez HELPER. Wyniki CI i dokładny SHA w PR #161.
