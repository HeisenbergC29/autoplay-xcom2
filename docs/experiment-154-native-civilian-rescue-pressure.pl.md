# #154 — odczyt natywnej presji ratowania cywilów

Baza `f7a30ac517f44ec0dd2a79f3730314c3b333b79d`, mission-report-v56.
[Przydział LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/issues/154).
LEAD przekazał ustalenia v56: Police Station, natywna porażka celu
uratowania minimum sześciu cywilów w T8; trzy zatrzymania z
mission_object w T5/T6. Nie znamy obiektu ani dostępnej drogi.
Bar zaliczył analogiczny cel. Nie czytano surowego raportu.

## Źródła natywne i zakres potwierdzony

- Dostarczony TLE Config/XComMissionDefs.ini: ChallengeTerrorBar,
  ChallengeTerrorPoliceStation i ChallengeTerrorCoastalRadio mają
  MissionFamily=ChallengeTerror, CiviliansAreAlienTargets=true,
  Sweep (tactical, nie strategy) oraz Rescue (strategy i triad,
  nie tactical). Wspólny Obj_ChallengeTerror. Własność wymagania
  wynika z bIsStrategyObjective, nie z etykiety interfejsu.
- XComGame/Classes/XGGameData.uc, MissionDefinition i
  MissionObjectiveDefinition: rodzina, identyfikator typu,
  flaga zagrożonych cywilów i lista celów z bCompleted.
  XComGameState_BattleData.uc: wykonanie celu aktualizuje bCompleted;
  bMissionAborted sygnalizuje przerwanie. Brak osobnego pola minimum
  cywilów w MissionObjectiveDefinition.
- XComGame/Classes/SeqAct_DisplayMissionCounter.uc: natywna akcja
  sekwencji pobiera Current, Target, Available, Lost i zapisuje je
  w aktualnej XComGameState_ObjectivesList jako CounterHaveAmount,
  CounterHaveMin, CounterAvailableAmount, CounterLostAmount. Wpis
  ma klucz typu aktualnej misji i stały CounterDisplayLabel.
  Nie jest potrzebny Scaleform ani aktywny UITimer.
- XComGameState_ObjectivesList.uc: ObjectiveDisplayInfos jest
  stanem historii; Get/Set/HideObjectiveDisplay działają według
  klucza. X2StrategyGameRulesetDataStructures.uc: stock
  ObjectiveDisplayInfo, domyślne wartości liczników -1.
  UIUtilities_Image.uc: trzy stałe ikon rescued/available/dead,
  odróżniające licznik cywilów od licznika skrzyń/dowodów.
  UIObjectiveList.uc i UIObjectiveListItem.uc przekazują stan
  do wyświetlenia; debugowe dane w UI nie są naszym źródłem.
- Bazowe Config/DefaultMissionDefs.ini i Config SDK/XComMissionDefs.ini
  potwierdzają inne wymagane nazwy: Terror/Rescue_T1 z opcjonalnymi
  Rescue_T2/T3, ChosenRetaliation/SaveCivilians. Nie ustalono, czy
  ich aktualny licznik Target zawsze odpowiada obowiązkowemu progowi.
  Te rodziny pozostają UNKNOWN; nie rozszerzamy zachowania na VIP,
  inne kategorie Rescue lub hipotetyczne mechanizmy modów.

To dowód kontraktu zapisanego licznika, nie inspekcja grafu Kismet
konkretnej mapy. Nie ustalono z samych źródeł SDK, jaki próg i licznik
będą faktycznie zapisane w każdej fazie próby Police Station. Nie
zakładamy minimum 6 ani nie rekonstruujemy wartości z nazw misji,
lokalizowanego tekstu, widocznych lub ukrytych jednostek.

## API i interpretacja

APX_CivilianRescueKnowledge.ReadRescuePressure(History, HistoryIndex,
out ObjectivePhase, Required, Rescued, Available, Lost, Remaining,
Reason) zwraca int; wszystkie outputy liczbowe są ustawiane także
przy błędzie. Nie ma cache, zdolności, mutacji ani konsumenta
taktycznego. Aktualna globalna historia i aktualny indeks wymagane.
Iteracja wyłącznie po BattleData i ObjectivesList, odrzucenie
duplikatu stanu, limit 64 definicji celów i 128 wpisów listy.
Jednoznaczny wymagany Rescue w ChallengeTerror, natywna flaga
CiviliansAreAlienTargets; bCompleted niezależne od ShowCompleted.
Nieprawidłowa rodzina/konflikt/niepełna historia => UNKNOWN.

| pressure | objective phase | znaczenie |
| --- | --- | --- |
| 1 | 1 | potwierdzony otwarty Rescue i dodatnie brakujące minimum |
| 0 | 1 | licznik osiągnął minimum, natywny cel nadal pending |
| 0 | 2 | natywny Rescue ukończony, nie wymaga odczytu licznika |
| 0 | 0 | brak przesłanek wspieranego celu cywilnego w zwykłej misji |
| -1 | 1 | natywny Rescue pending, licznik niepotwierdzony |
| -1 | -1 | nieustalony stan celu/historii, nieobsługiwana rodzina |

Brak przesłanek (0/0) nie jest dowodem bezpieczeństwa każdego
niewspieranego celu moda. Rodziny z CiviliansAreAlienTargets albo
znanymi nieobsługiwanymi nazwami Rescue/Rescue_T1/SaveCivilians
dają UNKNOWN, a nie 0. Przerwanie misji daje UNKNOWN.
Odczyt licznika wymaga dokładnego klucza misji, CounterLabel,
trzech ikon cywilów, braku HideInTactical/GPObjective/bIsDarkEvent,
jednego pasującego wpisu i poprawnego minimum >0, rescued >=0.
Sprzeczne display flags lub zdublowany licznik => UNKNOWN;
ShowFailed nie jest dowodem natywnej porażki. Licznik z innej
misji nie kwalifikuje się. Remaining=max(0,Required-Rescued).
Available/Lost są niezależnymi surowymi wielkościami licznika,
brak oznaczamy -1. Nie używamy ich sumy do stwierdzenia, że
ratunek jest możliwy/niemożliwy; nie przewidujemy przyszłej śmierci.
Przy ukończeniu/nieobecności i niepoprawnym liczniku liczby
pozostają -1; osiągnięcie quota nie nadaje bCompleted.
Zmiana historii w trakcie odczytu czyści potwierdzone pola.

## Diagnostyka

DescribeRescuePressure wykorzystuje ten sam publiczny reader.
Recorder Observe dołącza pola wyłącznie do już emitowanego
rekordu phase (nie do klucza LastPhase), z jednym wspólnym
PhaseHistoryIndex. Nie zwiększamy liczby zdarzeń ani nie zmieniamy
częstotliwości. Nie jest to zapis każdej zmiany licznika w środku
fazy; na potrzeby przyszłego konsumenta API odczytuje aktualny stan
na żądanie. Przykład syntetyczny:

```text
|rescue_pressure=1|rescue_phase=1|rescue_required=6|rescue_have=2|rescue_available=8|rescue_lost=3|rescue_remaining=4|rescue_reason=quota_unmet_native_pending
```

Powody jawnie rozróżniają m.in. objective_unknown,
counter_unavailable, counter_ambiguous, counter_list_ambiguous,
counter_conflicting_display, counter_invalid_counts,
quota_met_native_pending, native_completed i history_changed.
Liczby powyżej to fixture, nie nowy wynik misji.

## Regresja i odbiór

test_civilian_rescue_pressure.py wykonuje 6 rzeczywistych metod
UC oraz rzeczywisty fragment emisji phase w Observe. Kontrolowane
doubles historii i stock struktur; nie uruchamia gry ani Kismet.
10 testów: natywne fazy, tożsamość licznika, wymagane i osiągnięte
wartości (również próg inny niż sześć), brak/duplikaty/stare dane,
nieznane ilości opcjonalne, kilka rodzin i zmieniona nazwa misji,
ukończony cel bez licznika, osiągnięcie quota przy pending,
zwykły timer, ponowny odczyt zmienionej historii, stale/foreign
history, history change, dokładna diagnostyka i brak nowego
zdarzenia w tej samej fazie. Brak konsumenta taktycznego i
zabronionych odczytów/mutacji sprawdzony kontraktem źródła.

SDK ZIP: CRC 4171 wpisów PASS. Bezpośrednio sprawdzone powyższe
deklaracje oraz native GetCurrentHistoryIndex i IterateByClassType.
Surowych SDK i INI nie dodano do repo. Nowa klasa jest w jawnej
allowliście check-compiled-package (kompatybilność starszych paczek).
Pełny prywatny zestaw, pełny audyt SDK i lokalny git diff --check
NOT RUN przez HELPER; Windows/game NOT RUN. Publiczne wyniki i
SHA w [PR #158](https://github.com/HeisenbergC29/autoplay-xcom2/pull/158).

Po scaleniu i wskazaniu przez LEAD wspólnej paczki: Windows make
0 błędów/ostrzeżeń. Police Station oraz Bar, obserwować phase
przed ratunkiem, po zmianach ilości, po osiągnięciu quota i po
natywnym completion lub porażce; porównać required/have/remaining
z faktycznym licznikiem gry bez modyfikowania rozgrywki. W zwykłej
misji z aktywnym UITimer oczekujemy braku wspieranego celu cywilnego.
Jeśli źródłowy licznik nie pojawi się lub ikony/klucz się różnią,
oczekujemy UNKNOWN i powodu, nie wymuszać tempa. LEAD otrzymuje
raport i ustala dalszy consumer; żadnej zmiany HasActiveMissionDeadline,
planowania, ruchu, punktacji ani zegara na tym etapie.

Rewizja na gałęzi pozostaje v56: tylko read-only API i rozszerzenie
istniejącego rekordu. Równoległe #156/#157 zawierają zmiany v57;
LEAD ustala wspólną rewizję. Recorder Observe i allowlista są
edytowane w innych miejscach niż te PR. Bez scalania/wydań przez HELPER.
