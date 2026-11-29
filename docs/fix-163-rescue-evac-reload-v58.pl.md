# #163 — priorytet drogi ratunkowej przed Reload (v58)

Baza: `0931a9ad912b968156ce265a648584770ff192a8`, po odbiorze
[#160](https://github.com/HeisenbergC29/autoplay-xcom2/pull/160). Zakres
[#163](https://github.com/HeisenbergC29/autoplay-xcom2/issues/163). Jest to regresja odtworzona
w kodzie, nie zaobserwowany wynik v58 w grze.

## Przyczyna i rozwiązanie

W spokojnej fazie zdrowy żołnierz A może mieć niski zapas (1/6) i 2 AP.
Premia Reload81 wyprzedza kwalifikowaną drogę do strefy jednostki B
(25 przy zerowej różnicy spójności), mimo istniejącego wyjątku ratunkowego
i otwartego Sweep. Dotychczasowy Reload12 takiej drogi nie wyprzedzał.
Lokalne ShouldEvacuate(A) nie rozpoznaje potrzeby ratunku innej jednostki.

HasSquadReloadPriorityVeto zastępuje wcześniejszą nazwę
HasSquadPoisonEscapeNeed w Controller. Ten sam przegląd (maks. 256
stanów jednostek, własny gracz/XCOM, żywy, zdolny do działania,
niekosmetyczny szablon) sprawdza istniejącą potrzebę wyjścia z trucizny
oraz kontekst ewakuacji ratunkowej. Na wejściu raz pobiera
XComGameState_EvacZone.GetEvacZone(eTeam_XCom), dokładnie jak
istniejący FindGoal. Przy obecnej strefie używa niezmienionego
APX_MissionPlanner.IsRescueEvacuation: kontrolowany cywil albo
aktualny efekt CarryUnit z pasującym źródłem BeingCarried i
komponentem ObjectiveInfo niesionej jednostki. Zwykła niesiona
ofiara nie spełnia wyjątku. Brak strefy nie wyłącza premii przez
samą obecność cywila lub nosiciela. Trucizna i niepełny skan nadal
wyłączają nową premię jak w #160.

Nie tworzymy dodatkowej pętli po całej drużynie ani skanu ścieżek.
Istniejąca funkcja IsRescueEvacuation ma własny odczyt listy jednostek
tylko dla aktualnego nosiciela; jego koszt pozostaje kosztem
istniejącej identyfikacji ratunku, nie nowej geometrii. Jest to
konserwatywne veto premii w potwierdzonym kontekście (także gdy jednostka
jest już w strefie lub nie ma bezpiecznej drogi), nie potwierdzenie
konkretnej drogi, natywnej akcji Evac lub przyszłego wykonania. Nie
zmieniamy AP, amunicji, punktacji innych akcji, bramek ewakuacji,
wymaganego Sweep, ruchu, zasadzki ani kosztów. Premia zostaje
dopuszczalna poza tym kontekstem. Zwykły Reload pozostaje kandydaturą.

## Testy

Rozszerzenie test_reload_reserve_v58.py używa istniejącego adaptera
test_required_sweep_evac_v51.py do uruchomienia produkcyjnej
identyfikacji ratunku, polityki Sweep i gałęzi celu ewakuacji.
Następnie pełne wejście ChooseMove (w tym rzeczywiste HasLegalMove
i EmergencyRouteRevisitAllowed), rzeczywista kwalifikacja
ChooseRoutePrefix z kontrolowanym A* i native cache, ocena prefiksu
oraz normalny wybór kontrolera z CanUseMove/CanUseAction.
Komponent ObjectiveInfo, natywne efekty, ekspozycja, ścieżki i
legalność cache są jawnie kontrolowanymi danymi testowymi.
Nie uruchamiamy bytecode WOTC ani pełnej natywnej misji.

- Strefa + cywil albo nosiciel celu: droga25 wygrywa z Reload12
  w obu kolejnościach porównania drużyny.
- Brak strefy, zwykły niesiony ranny, niepasujący nosiciel lub
  brak efektu: premia nie jest blokowana przez ten wyjątek.
- Potwierdzony kontekst bez legalnej ścieżki: Reload12 nadal
  konkuruje; nie tworzymy zastępczej drogi.
- Stare veto trucizny: testy #151 pozostają, w tym 77,5 > 12.
- Nieprzypisany gracz lub niedziałająca jednostka nie kwalifikują
  nowej ochrony. Odczyt strefy raz na porównanie.
- Wymagany Sweep: zwykły żołnierz i nosiciel zwykłego rannego
  nadal nie przechodzą gałęzi ewakuacji i CanUseAction nawet
  z cache AA_Success. Istniejący wyjątek celu zachowany; brak
  AA_Success nie jest obchodzony.

## Próba po odbiorze

Windows WOTC make: oczekiwane 0 błędów/ostrzeżeń. Przy wspólnej
paczce sprawdzić aktywną strefę, otwarty wymagany cel, własnego
cywila lub nosiciela celu poza strefą i niską amunicję innej
jednostki. Potwierdzić rzeczywiście legalny ruch ratunkowy
oraz zachowanie zakazu zwykłego Evac; sprawdzić decyzję, gdy
bezpieczna droga nie istnieje. Nie wymuszać stanu misji w grze.
Powtórzyć zwykły przypadek niskiego zapasu i wyjścia z trucizny.
Natywny wynik misji i znane punkty >0 pozostają kryterium projektu.
Raporty z gry wyłącznie do LEAD.

Pełny prywatny zestaw, SDK reference audit, Windows make i gra
pozostają NOT RUN przez HELPER w tej rundzie. Nie dodano nowych
natywnych API. Wyniki CI z dokładnym SHA zostaną podane w PR.
Marker v58 pozostaje, bo to poprawka przed wspólną paczką.
