# Instalacja Autoplay XCOM 2

Ta instrukcja dotyczy paczki **zawierającej `Script\AutoplayXCom2.u`**. Archiwum źródeł pobrane przez GitHub „Download ZIP” wymaga kompilacji opisanej w README repozytorium.

W opublikowanej paczce `0.1.0-alpha` wykryto błąd: zwykły HUD blokuje wydawanie rozkazów ze statusem „PAUSED: SCREEN / MENU”. Poprawka jest w nowszych źródłach i wymaga ponownej kompilacji. Stary ZIP nie zawiera poprawki. Instrukcja aktualizacji: `docs/ui-blocking-fix.pl.md` w repozytorium.

Nowsze źródła zawierają również zmiany taktyki po zgłoszonych przegranych
Gatecrashera. Wymagają własnej nowej kompilacji i próby na Dowódcy/Legendzie.
Instrukcja `docs/tactics-update.pl.md` opisuje budowanie z zachowanym SDK.
Rewizja `mission-report-v4` przygotowuje pozostałych żołnierzy do zasadzki przed
strzałem z ukrycia i poprawia ocenę granatu na pojedynczy cel.
Raport z `mission-report-v4` potwierdził wykonanie zasadzki i granatu, ale misja
została przegrana. Źródła `mission-report-v5` poprawiają doganianie oddziału
przed ujawnieniem oraz szczegółowość podglądów osłon i granatów w raporcie.
Próba pierwszej misji Legacy Operations na v5 zakończyła się porażką.
`mission-report-v6` ujednolica ocenę zagrożeń za przeszkodami przy
ruchu i obronie oraz dodaje wkład ryzyka każdego widocznego przeciwnika.
Próba v6 również zakończyła się porażką. `mission-report-v7` ogranicza
szarże oddalające jednostkę od wsparcia i uwzględnia utratę legalnego ataku
przez zużycie AP na ruch; próba v7 także zakończyła się porażką.
Wersja `mission-report-v8` dodała priorytet dobicia źródła kontroli,
alternatywne punkty granatu dla pary wrogów i rozpoznany zasięg zagrożenia
wręcz. Użytkownik potwierdził zwycięstwo v8 w pierwszej misji Legacy.
Wersja `mission-report-v9` dodała podejście do wykrwawiającego się sojusznika,
zbieranie łupu oraz telemetrię punktacji. Raport potwierdza podejście i stabilizację,
lecz najnowsza próba GasStation zakończyła się porażką.
Pole nad przyciskiem pokazuje punkty bieżącej misji
oraz maksimum. Czcionka ma wielkość tekstu przycisku; licznik pozostaje widoczny
przy wyłączonym autoplay. Natywne punkty są odczytywane z gry. Znany wynik bez
maksimum pozostaje widoczny, np. `1200/—`.

W niepunktowanej misji ocena porównawcza zaczyna od `~0/—`. V12 usuwa błędną
bazę 6000 punktów na żołnierza z v11. Pierwsza rana odejmuje 1000, potwierdzona
strata 5000; każda kara jest naliczana najwyżej raz na jednostkę. Zabicia,
jawne cele i ratunek cywilów zachowują reguły wspólnego profilu v2. Tylda
oznacza ocenę częściową, a maksimum pozostaje nieznane.

Wersja `mission-report-v14` dodaje do katalogu dane z konfiguracji gry i SDK:
statystyki według trudności, wyposażenie, parametry broni i odwołania do AI.
Wspólna ocena ryzyka uwzględnia aktywne oznaczenie własnego żołnierza
przez kapitana. W przekazanej konfiguracji Marked daje +10 celności przeciw
oznaczonemu celowi, bez dodatkowej premii do krytyka. Jest to podstawa
ograniczonej wagi planera; trafienia nadal oblicza gra.
Pozostają mechaniki v13: rozróżnianie broni, priorytet znanych zdolności,
ochrona przed kontrą melee, zasięg zombie i limit ekspozycji przy zasadzce.
Brakujące sekcje konfiguracji pozostają jawne; katalog nie zastępuje danych
załadowanych w bieżącej grze. Opis: `docs/config-knowledge-v14.pl.md`.

Wersja `mission-report-v15` dodaje kontrolę jawnych chmur trucizny,
bezpieczne wyjście na czyste pole oraz ograniczony wariant ruchu przed
podstawowym strzałem z zachowaniem AP. Ocenia też Aid Protocol lub leczenie
przed zachowanym legalnym atakiem, według rzeczywistych typów i kosztów AP.
Wyjście z chmury nie leczy już
nałożonego zatrucia. Przyszłe trafienie jest szacowane ostrożnie; po ruchu
legalność i rzeczywistą szansę ponownie sprawdza gra.

Od tej serii prób sukces wymaga zwycięstwa oraz wyniku misji większego od
zera. Zwycięstwo z wynikiem zero lub ujemnym nie zalicza próby, a niepełna
punktacja nie potwierdza sukcesu. Oficjalny rezultat gry pozostaje osobno.
Opis mechanik v15: `docs/tactics-v15.pl.md`.

Wersja `mission-report-v16` poprawia dwa źródła samoczynnego zatrzymania.
Odrzucony podgląd granatu powoduje wybór innej akcji z ograniczonym
ponawianiem, przy zachowaniu kontroli bezpieczeństwa. Koniec tury jest
potwierdzany przez historię lub zmianę gracza/tury, zamiast samego wyniku
bool funkcji silnika. Opis: `docs/tactics-v16.pl.md` oraz
`docs/report-2026-11-04-v15-stops.pl.md`.

Rewizja `mission-report-v17` zachowuje te mechanizmy i dodaje natywne ciosy
Berserkera pod kontrolą gracza oraz ochronę własnych żołnierzy przejętych
rozpoznaną odwracalną kontrolą umysłu przed atakiem i granatem. Opis i próby:
`docs/tactics-v17.pl.md`. Filtr ostatnio odwiedzanych pól z PR #11 nie jest
częścią v17. Późniejszy raport v17 obejmuje dwie porażki i awarię;
nie potwierdza dokładnego SHA kompilacji ani odbioru wersji.

Rewizja `mission-report-v18` dodaje wyłącznie poprawkę wizualizacji
`DevastatingPunchMP` i diagnostykę jej zastosowania przy starcie.
Nie jest potwierdzoną naprawą awarii. Próba porównawcza:
`docs/experiment-15-berserker-mp-visualization.pl.md`.
Rewizja `mission-report-v19` dodaje cache samego tekstu punktów HUD.
Status nadal odświeża się co około 0,25 s, wynik przy zmianie historii na
następnym odświeżeniu, a przy stabilnej historii co około 1 s. Odczyt
końcowy nie korzysta z tego cache. Działa również przy F8 OFF.
Instrukcja osobnego porównania: `docs/experiment-17-hud-polling.pl.md`.
Bieżące `mission-report-v20` domyślnie włącza pełną wiedzę o terenie i
pozycjach aktywnych wrogów dla lokalnego XCOM, zgodnie z decyzją użytkownika.
Akcje nadal wymagają natywnej legalności, celów i AP. Odkrycie FOW nie
gwarantuje wyświetlenia modeli ukrytych jednostek. Ustawienie
`[AutoplayXCom2.APX_FullIntel] EnableFullIntel=false` zachowuje zwykłą wiedzę
opartą na widoczności; porównuj je od nowego uruchomienia misji, bo już
ujawniony teren może pozostać odkryty. Opis: `docs/experiment-25-full-intel.pl.md`.
Kompilacja Windows i gra v20: **NIEURUCHOMIONE**. Źródła nie są nową paczką
binarną ani potwierdzoną naprawą zawieszenia.

Zbuduj i zainstaluj nową wersję; sama podmiana konfiguracji nie wystarczy.
Instrukcja próby to `docs/legacy-test.pl.md`, a opis licznika to
`docs/score-display-v10.pl.md` w źródłach.

## Wymagania

- Docelowo: aktualna wersja **XCOM 2 Collection ze Steam na Windows**, uruchamiana jako **War of the Chosen**, z oficjalnymi dodatkami z kolekcji.
- Autoplay jest jedynym modem. Nie wymaga Community Highlandera, Mod Config Menu ani innych dodatków z Workshop.
- Włącz mod w launcherze obsługującym WOTC lub przez natywny plik konfiguracji opisany poniżej. Alternative Mod Launcher jest opcjonalnym launcherem, nie zależnością moda.
- SDK jest potrzebne wyłącznie do budowania; do instalacji gotowej paczki z `.u` nie jest wymagane.

## Instalacja paczki po kompilacji

1. Zamknij grę i launcher.
2. Rozpakuj nowo zbudowany `dist\AutoplayXCom2.zip` do:

```text
<SteamLibrary>\steamapps\common\XCOM 2\XCom2-WarOfTheChosen\XComGame\Mods\
```

Po rozpakowaniu układ musi wyglądać tak:

```text
Mods\AutoplayXCom2\AutoplayXCom2.XComMod
Mods\AutoplayXCom2\Script\AutoplayXCom2.u
Mods\AutoplayXCom2\Config\XComEngine.ini
Mods\AutoplayXCom2\Config\XComGame.ini
Mods\AutoplayXCom2\Config\XComAutoplayXCom2.ini
Mods\AutoplayXCom2\Localization\AutoplayXCom2.pol
Mods\AutoplayXCom2\Localization\AutoplayXCom2.int
```

Nie twórz podwójnego katalogu `AutoplayXCom2\AutoplayXCom2`. Jeśli aktualizujesz ręcznie, zachowaj własne zmiany konfiguracji i zastąp katalog poprzedniej wersji, aby nie pozostawić starego `.u`.

3. Uruchom launcher dla **War of the Chosen**, zaznacz **Autoplay XCOM 2** i uruchom WOTC. Collection to zestaw produktów; przy uruchomieniu należy wybrać dodatek War of the Chosen. Konsola deweloperska nie jest potrzebna.
4. Jeżeli używasz AML, odśwież listę modów; jeśli lokalny mod nie jest wykrywany, dodaj powyższy folder `XComGame\Mods` do katalogów modów w ustawieniach AML. Nie instaluj żadnego drugiego moda jako zależności.
5. Wczytaj misję. Automat zaczyna wyłączony. Na pierwszą próbę użyj osobnego zapisu testowego i wykonaj próby opisane w `docs/TESTING.pl.md` repozytorium.

Po instalacji możesz usunąć pobrany katalog źródeł. Wcześniej zachowaj wynikowy
ZIP i log kompilacji poza nim, jeśli chcesz mieć kopię. Samo SDK i jego bazowe
pakiety pozostaw do kolejnych aktualizacji; mod w katalogu gry działa niezależnie
od pobranego repozytorium.

## Włączenie przez konfigurację gry

Jeśli nie masz w launcherze listy modów, oryginalny WOTC obsługuje tablicę `ActiveMods` w klasie `Engine.XComModOptions`.

1. Uruchom raz War of the Chosen i zamknij grę.
2. Otwórz plik poniżej (w razie potrzeby utwórz go jako plik `.ini`, bez końcówki `.txt`):

```text
<Dokumenty>\My Games\XCOM2 War of the Chosen\XComGame\Config\XComModOptions.ini
```

3. W sekcji `[Engine.XComModOptions]` dodaj poniższy wpis. Dla konfiguracji z jednym modem powinna istnieć jedna aktywna pozycja `ActiveMods`:

```ini
[Engine.XComModOptions]
ActiveMods="AutoplayXCom2"
```

4. Uruchom War of the Chosen przez Steam. Jeśli launcher nadpisze tę listę, użyj jego wyboru modów albo opcjonalnego AML. To natywna ścieżka konfiguracji potwierdzona w SDK; zachowanie konkretnego launchera wymaga sprawdzenia na Twojej instalacji.

## Użycie

- Najedź na subtelny znacznik przy środku prawej krawędzi ekranu, aby odsłonić przycisk.
- Kliknij „WŁĄCZ AUTOPLAY”; ponowne kliknięcie zatrzymuje automat.
- **F8** przełącza automat, również gdy gra ukrywa HUD podczas tury przeciwnika. Sekwencja przechwytująca wejście może opóźnić obsługę klawisza.
- **Escape** zatrzymuje automat i zachowuje zwykłe działanie pauzy.
- Zatrzymanie blokuje następny rozkaz. Trwający strzał, ruch lub inna akcja kończy się zgodnie z silnikiem gry.
- Po wczytaniu zapisu lub zmianie misji automat pozostaje wyłączony. Nie zamyka samodzielnie nieznanych dialogów fabularnych.
- Podczas ręcznego celowania automat czeka. Zakończ lub anuluj celowanie, aby mógł kontynuować; rozpoczęcie własnego ruchu przez automat usuwa stare punkty ręcznej trasy.

## Ustawienia

Domyślne ustawienia znajdują się w `Config\XComAutoplayXCom2.ini` w katalogu moda. Własne nadpisania gry mogą znajdować się w:

```text
<Dokumenty>\My Games\XCOM2 War of the Chosen\XComGame\Config\XComAutoplayXCom2.ini
```

Najważniejsze opcje:

```ini
[AutoplayXCom2.APX_Controller]
ToggleKey=F8
DecisionInterval=0.75
AutoEndTurn=true
AutoCompleteOwnedHacks=true
ExploreUnseenMap=true
AutoPlaceEvac=true
UseExplosiveGrenades=true
CoordinateConcealedAmbush=true

[AutoplayXCom2.APX_SquadPlanner]
MaxCandidateTiles=64
MaxPreparationActionsPerTurn=6

[AutoplayXCom2.APX_UITacticalControl]
OffsetX=-220.0
OffsetY=-27.0
CollapseDelaySeconds=2.0
IndicatorAlpha=35.0
```

Położenie jest liczone od środka prawej krawędzi. Bardziej ujemne `OffsetX` przesuwa panel w lewo; dodatnie `OffsetY` w dół. Pozwala to usunąć kolizję z innymi modami HUD. Zmiany wprowadzaj przy zamkniętej grze.

## Diagnoza

Nowa kompilacja automatycznie rejestruje decyzje po pierwszym włączeniu autoplaya.
Po misji, przed ponownym uruchomieniem gry, otwórz PowerShell w folderze
`Mods\AutoplayXCom2\Diagnostics` i uruchom:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\Collect-MissionRecording.ps1'
```

Po **zamknięciu gry**, przed kolejnym uruchomieniem, możesz zebrać raport
i usunąć bieżący `Launch.log` jedną komendą z folderu `Diagnostics` na Windows.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\Collect-MissionRecording.ps1' -RemoveLaunchLog
```

Ten wariant domyślnie pomija `Launch-backup*.log`. Obejmuje wszystkie bitwy
oraz komunikaty diagnostyczne z bieżącego logu. Zachowaj ZIP, bo po operacji
może być jedyną kopią. Skrypt ponownie otwiera ZIP, sprawdza manifest, rozmiary
i sumy SHA-256, po czym porównuje zablokowany na wyłączność plik z kopią.
Przy błędzie, zmianie pliku lub działającej grze pozostawia log i zgłasza
przyczynę. Kopie historyczne, zapisy gry i wcześniejsze raporty pozostają
na dysku. Gdy ponownie uruchomiłeś grę przed zebraniem raportu, użyj zwykłej
komendy bez przełącznika, żeby objąć również poprzednie uruchomienia.

Raport ZIP pojawi się w `<Dokumenty>\AutoplayXCom2-Reports`. Skrypt działa także
po usunięciu pobranego folderu źródeł. Załącz raport do zgłoszenia wraz z poziomem
trudności, wynikiem misji i stratami. Szczegóły: `docs/mission-recording.pl.md`
w repozytorium. To zapis diagnostyczny, nie film ani replay.
W nowym raporcie wpis `revision=mission-report-v20` identyfikuje tę wersję;
`full_intel_enabled` zapisuje ustawienie pełnej wiedzy. Sprawdź również
`Full intel|...enabled=True|map_revealed=True` oraz faktyczne odkrycie mapy.
Startupowy `HUD score polling` podaje rewizję, interwały 1,0/0,25 s
i aktywną invalidację przy zmianie historii. F8 OFF nie wyłącza cache HUD.
Przy starcie sprawdź również `MP visualization patch`: `templates > 0`,
`matched > 0` i `skipped=0`. Pominięte warianty trudności wymagają przeglądu
podsumowania; samo dodatnie `matched` nie potwierdza wybranego wariantu.
Znaczniki `ambush_setup` pokazują przygotowania, a `grenade_scan` zawiera również
liczby ocenionych okazji do granatu na pojedynczy cel i ostatni podgląd obrażeń.
`area_target_preview` opisuje cele wybranego granatu; `move_threat_preview`
pozwala sprawdzić osłony wybranych ruchów, odległość, klasyfikację wręcz i wkład
ryzyka każdego widocznego wroga. Podglądy nie są gwarancją wyniku akcji.
V9 zapisuje także `rescue_candidate`, `loot_candidate` i odczyty oficjalnego
wyniku Legacy (`game_score`), gdy należą do bieżącego etapu. Analizator źródeł
wylicza wspólną punktację porównawczą dla wszystkich misji; oznacza braki danych
i nie zastępuje nią oficjalnego wyniku gry. V11 udostępnia tę samą skalę
porównawczą także na HUD-zie misji niepunktowanych, zawsze z tyldą i bez
znanego maksimum. Zakres obserwacji HUD-u i raportu może się różnić.
Do raportu warto nadal dopisać wynik
z ekranu podsumowania oraz wszelkie ręczne działania i restarty.

- Stałe „PAUSED: SCREEN / MENU” na zwykłym HUD-zie w wersji `0.1.0-alpha`: pobierz aktualne źródła, ponownie zbuduj i zastąp cały folder moda; sama zmiana INI nie wystarczy. Po aktualizacji uruchom grę ponownie.
- Jeśli aktualna kompilacja nadal czeka, prześlij `Launch.log` z `<Dokumenty>\My Games\XCOM2 War of the Chosen\XComGame\Logs`. Wpisy `AutoplayXCom2: Waiting:` oraz `UI stack:` wskazują rozpoznaną przyczynę; powtarzane są tylko po zmianie przyczyny.
- Brak przycisku: sprawdź, czy uruchomiono WOTC, mod jest zaznaczony, istnieje plik `.u` i nie ma podwójnego katalogu.
- Status „STOP”: automat oddał sterowanie z powodu braku planu, odrzuconej akcji lub limitu. Przyczyna jest zapisywana pod znacznikiem `AutoplayXCom2` w `Launch.log`.
- Log gry: `<Dokumenty>\My Games\XCOM2 War of the Chosen\XComGame\Logs\Launch.log`. Do zgłoszenia dołącz typ misji, etap i listę pozostałych modów.
- Wyłączenie moda: odznacz go w launcherze. Bieżące włączenie autoplaya nie jest zapisywane w kampanii.

Wcześniejszą kompilację i zależności binarne sprawdzono. Raporty potwierdzają
zwycięstwa v8 i działanie ratunku v9; wcześniejszy raport v12 z `SabotageCC`
kończy się porażką. Potwierdza start punktacji porównawczej od zera.
Najnowszy raport v15 potwierdza jedną poprawę celowania po ruchu 47→68%,
lecz SabotageCC kończy się porażką w turze 18. Trzy zatrzymania przed rzutem
granatu są opisane osobno od odrzuconych rozkazów silnika. Bieżące źródła v20
wymagają nowej kompilacji i próby.
Nie potwierdzono
pełnej obsługi każdej skryptowanej misji DLC
ani konkretnego najnowszego numeru builda Steam. Stan weryfikacji opisuje README.
