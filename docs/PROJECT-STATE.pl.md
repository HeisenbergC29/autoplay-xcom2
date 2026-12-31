# Stan przekazania projektu — 31 grudnia 2026

**v208 do jednej próby zbiorczej.** [Zadanie #668](https://github.com/HeisenbergC29/autoplay-xcom2/issues/668) obejmuje [siedem zmian w źródłach](experiment-668-squad-continuity.pl.md). [Karta próby](trial-v208.pl.md) podaje procedurę kompilacji, obsługi F8 i odbioru. Dokładna rewizja do zbudowania trafia do [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4). Kompilacja w Windows i rozgrywka v208 oczekują na wynik właściciela. Zatrzymanie w trakcie misji nadal oznacza przegraną próby.

## Wynik poprzedniego cyklu v207

**Próba v207 niezaliczona.** W zapisie `mission-report-v207` z próby przypisanej do `07de399` po [#664](https://github.com/HeisenbergC29/autoplay-xcom2/issues/664) gra przyznała zwycięstwo na Gas Station i 4900 pkt po ręcznej pomocy. D68 i D69 dotyczą tej samej historii H1809 w turze 14. Trzy warty bez rozkazu automatu w H1810–1812 były ostatnią taką interwencją. W Cemetery zatrzymanie D58 w H1016 zakończyło próbę w turze 8. Brak końca misji, 4800 pkt jest odczytem częściowym. W obu stanach zapisano `sweep_reserve` z `limit_reason=no_board`. Raport potwierdza uruchomienie v207. Bez nowego logu kompilacji odnotowano zgodnie z umową właściciela 0 błędów i 0 ostrzeżeń. Sam raport nie identyfikuje SHA.

[Zasada prób #666](trial-v207.pl.md) obowiązuje od 30 grudnia. Zatrzymanie Autoplay w trakcie gry oznacza przegraną próby. Tester pozostawia stan bez ręcznej pomocy. Interweniuje tylko przy wyraźnej pętli. Ocena próby jest oddzielna od wyniku gry. Zmiana dotyczy analizy i instrukcji. Nie wymaga nowej kompilacji.

Pierwszy `mod-make.log` dla v207 zawiera jeden błąd i zero ostrzeżeń. Analiza zatrzymała się na `APX_ShotOffers.uc(301)` przy przekazaniu pola elementu tablicy do `EmptyPart`. Wiersz zgadza się z `5ceee5a2eeaf45bf9a653ad58f454cc7b9e2d602`. Sam log nie podaje SHA. Poprawka kopiuje wartość obrażeń Tracer do zmiennej lokalnej. Kontrola SDK wykrywa teraz ten przypadek. Taktyka i format `mission-report-v207` pozostały bez zmian.

W v206 drużyna wygrała Gas Station, Cemetery, Bar i Trainyard. Mimo sumy 97 900 punktów przegrała operację na Police Station po stracie ośmiu cywilów. [Dziewięć poprawek #662](experiment-662-mission-survival.pl.md) obejmuje ratunek, ruch, wybuchy, leczenie, walkę, kontakt grup, wyposażenie i długi zapis. Farm i Dam nadal wymagają próby w tym samym przejściu.

## Poprzedni cykl v206

Próba v205 na Gas Station zakończyła się porażką z wynikiem −13 100. [Osiem zmian #657](experiment-657-squad-survival.pl.md) obejmuje krytyki, bezpieczne wyjścia, przeszukanie, ryzyko kontroli, budżet kontaktu, wspólny ostrzał, ochronę i granaty oraz analizę raportu. Po kompilacji sprawdź wpis `mission-report-v206`. Nadal brakuje potwierdzenia siedmiu zwycięstw i 80 000 punktów w jednej operacji.

## Poprzedni cykl v205

Próba v204 na Gas Station zakończyła się porażką z wynikiem −16 600. W D8 dwa oddzielne kontakty zostały policzone jako jeden front. [Osiem zmian #655](experiment-655-squad-entry.pl.md) obejmuje całą trasę, wsparcie przed kontaktem, etapowanie, rozstawienie, ryzyko upadku i wybuchu, regenerację, przejęcie i przyciągnięcie oraz rozliczenie raportu.

## Co już było w źródłach

- Próba v203 na Gas Station zakończyła się porażką z wynikiem −19 200. [Dziewięć zmian #653](experiment-653-contact-rescue.pl.md) obejmuje przygotowanie pierwszej walki, dojście do uścisku, osłonę i leczenie, ryzyko po ciosie, pewność dobicia, truciznę, amunicję, ostatniego żołnierza i zapis skutków. Central może zostać legalnie ocucony przy dostępnej zdolności. Kara za utratę przytomności pozostaje.

- Po [naprawie kompilacji #649](experiment-649-v202-build.pl.md) próba v202 na Gas Station zakończyła się porażką z wynikiem −19 100. [Zmiany z #651](experiment-651-squad-support.pl.md) weszły do v203.

- [PR #477](https://github.com/HeisenbergC29/autoplay-xcom2/pull/477) uwzględnił rozkłady obrażeń. [#532](experiment-532-bind-shot-chance.pl.md) dotyczył szansy trafienia przy Bind. Zmiany trafiły na main.
- Do [v182](experiment-606-build-v182.pl.md) doszły m.in. porównania odwrotu i osłony, egzekwowanie kontroli gracza, diagnostyka skutków oraz poprawki po kompilacji. Przy ocenie raportu odróżniaj rewizję rejestratora od SHA źródeł.
- W v195 prace [#608](experiment-608-focus-retreat.pl.md)–[#626](experiment-626-legacy-validation.pl.md) objęły zagrożenia, wycenę strzału, odzyskanie kontroli, kolejność zespołową, drugi kontakt, [wspólne podejście patrolu](experiment-622-shared-approach.pl.md) i historię HP. Doszły [ocena pól](experiment-628-tile-contact.pl.md), [ujawnienie całej drużyny](experiment-630-squad-reveal.pl.md) oraz [okna i drzwi](experiment-632-quiet-doors.pl.md).
- [Raport v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164) z bazy `f3ab1c8db3452dc8aa99a6ecc62e22e87917a989` zawiera zwycięstwo Gas Station +200 i porażkę Cemetery −12 000. Suma −11 800. Starsza kopia v182 jest osobną sesją. Interwencje nie przekreślają obserwacji z potwierdzonych odcinków automatycznych. Brakuje potwierdzenia samodzielnego ukończenia siedmiu etapów.

## Wcześniejszy cykl v202

[Plan dziewięciu zadań](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745) obejmuje #634, #636, #638, #640, #642, #644, #646, #647 i #648. W [karcie próby](trial-v202.pl.md) do każdego obszaru dołączono dokument zmian. Przy ograniczonym budżecie Actions końcowe tematy połączono w [PR #645](https://github.com/HeisenbergC29/autoplay-xcom2/pull/645). Używaj dokładnego SHA wskazanego w #4.

- Przy spokojnym podejściu oceniaj udział całej drużyny, możliwe kierunki kilku grup oraz konsekwencje utraty ukrycia. Pod presją sprawdzaj też koszt zwłoki. Warunki mają działać niezależnie od mapy i kolejności grup.
- Rozkazy są ograniczone do legalnych akcji aktualnie kontrolowanych przez gracza. Informacje o innych jednostkach służą wyłącznie do odczytu i oceny. Nie wywołujemy ruchu ani losowania AI.
- Analiza zaktualizowanym narzędziem odtwarza 234 różne wyniki v195 i pozostawia 32 działania ręczne poza rozkazami automatu. W [#647](experiment-647-evidence-window.pl.md) są trzy zmiany HP z niepotwierdzonym źródłem. Dalsza ocena wymaga nowych zapisów, zwłaszcza gdy wystąpi zmiana przy zakończeniu.
- Testy kodu i kontrolowane odpowiedzi silnika nie rozstrzygają rzeczywistej dostępności pól, wykrycia, wyzwolenia reakcji ani punktacji. Oceniaj brak okazji, brak danych i błędną decyzję osobno.

---

# Archiwum przekazania z 22 listopada 2026


To punkt startowy po pierwszym przeglądzie importu pomocnika. Bieżące issue i PR-y mogą zawierać nowsze
ustalenia; po integracji aktualizuj ten dokument, gdy zmienia się baza lub
poziom potwierdzenia działania.

## Baza kodu

- **v67, wspólne źródła do prób Windows.** Rewizja `mission-report-v67` obejmuje
  ponowne włączenie ustabilizowanego żołnierza do walki, porównanie ratunku cywila z atakiem,
  rozpoznawanie zapowiedzianych detonacji i ocenę tras wyjścia, gotowość oddziału do zasadzki,
  ocenę ryzyka dodatkowej grupy i diagnostykę krótkiego ruchu przed kontaktem.
  Raport zapisuje odczyt punktów po limicie szczegółów, ślad Stasis oraz obserwacje obrażeń
  bez ustalonego źródła. Weryfikacja kompilacji WOTC i działania w grze jest częścią wspólnej
  próby na Dowódcy. [Zakres scalonych zmian](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1) ·
  [Paczka i przebieg prób](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

- **v66, wspólne źródła do prób Windows.** Rewizja `mission-report-v66` obejmuje
  limit ekspozycji ciężko rannego podczas lokalnego marszu
  [#251](https://github.com/HeisenbergC29/autoplay-xcom2/pull/251),
  próbę krótkiego ruchu partnera przed kontaktem
  [#252](https://github.com/HeisenbergC29/autoplay-xcom2/pull/252)
  oraz liczność typów przejścia odrzuconej krawędzi w raporcie ruchu
  [#253](https://github.com/HeisenbergC29/autoplay-xcom2/pull/253).
  Przypięte źródła oraz próby Gas Station i Trainyard na Dowódcy są w
  [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

- **v65, wspólne źródła do prób Windows.** Rewizja `mission-report-v65` zapisuje
  źródło wybranego marszu [#244](https://github.com/HeisenbergC29/autoplay-xcom2/pull/244)
  i przyczynę przerwania pomiaru kosztu flanki [#245](https://github.com/HeisenbergC29/autoplay-xcom2/pull/245).
  Test krótkiego rozstawienia sprawdza istniejący wybór ruchu po odrzuceniu dłuższej
  trasy [#243](https://github.com/HeisenbergC29/autoplay-xcom2/pull/243).
  Przypięte źródła i przebiegi prób na Dowódcy znajdują się w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

- **v64, wspólne źródła do prób Windows.** Rewizja `mission-report-v64` obejmuje
  wynik próby zachowania trasy rozstawienia przed kontaktem [#233](https://github.com/HeisenbergC29/autoplay-xcom2/pull/233),
  pomiar kosztu trasy flanki [#234](https://github.com/HeisenbergC29/autoplay-xcom2/pull/234),
  premię detoksu za potwierdzone usunięcie aktywnej trucizny [#235](https://github.com/HeisenbergC29/autoplay-xcom2/pull/235)
  i próg ekspozycji zwykłego marszu przy krwawiącym członku oddziału [#237](https://github.com/HeisenbergC29/autoplay-xcom2/pull/237).
  Przypięty ZIP, wyniki kontroli oraz przebieg prób Gas Station i Trainyard
  na Dowódcy znajdują się w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

- **v50, wspólna próba Windows.** Pakiet obejmuje ocenę Hunker Down z #117, ruch ograniczający wspólne trafienie przez Poison Spit z #119 oraz dodatkową propozycję dojścia do X4 w Blood Killer z #118. Wyniki kompilacji i próby w grze dostarcza użytkownik. [Paczka i próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) · [GasStation](experiment-115-area-spacing-v50.pl.md) · [Blood Killer](experiment-116-bloodkiller-last-ap-v50.pl.md)

- **Po próbie v48.** SabotageCC wygrana po ręcznych ruchach, +2200 częściowo. GasStation przegrana za −16 900 i Blood Killer przegrana za +7100. Przejście po przegranej GasStation i normalne zamknięcie procesu potwierdzone. W 215 ocenach nie wybrano patrolu do zasadzki. Obserwacje stanowią punkt odniesienia dla wspólnej próby v50. [Raport](report-v48-2026-11-22.pl.md) · [Zadania #115](https://github.com/HeisenbergC29/autoplay-xcom2/issues/115) i [#116](https://github.com/HeisenbergC29/autoplay-xcom2/issues/116)
- **v47, diagnostyka po próbie v46.** W 26 ocenach dojścia do X4 wszystkie 603 kandydatury skierowane do kontroli ścieżki odpadły w zbiorczym teście. Nowe liczniki ujawniają pierwszą przyczynę odrzucenia. Analizator osobno zlicza rozkazy Overwatch, uzbrojenia i strzały reakcyjne. Diagnostyka wchodzi do paczki v48. [Praca HELPERA #111](https://github.com/HeisenbergC29/autoplay-xcom2/issues/111)
- **Próba v46.** Pięć misji w jednym procesie i cztery przejścia, normalne zakończenie gry. Jeden potwierdzony sukces projektu w GasStation (+10 200). Cemetery zakończone zwycięstwem i ujemną punktacją misji. W SabotageCC ponowne zatrzymania przy X4. [Pełny raport](report-v46-2026-11-21.pl.md)
- **v46, wspólna zmiana dla #106 i #107.** Rozważenie objazdu do X4 oraz wygaszenie obserwacji HUD po taktyce. Scenariusz Windows obejmuje X4, przejście po zakończeniu taktyki i start następnej misji. [Bieżąca próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4)
- **Dowód v45.** W SabotageCC sześć zatrzymań w turach 19–20 skończyło się ręcznymi ruchami. Gra zaliczyła zwycięstwo w turze 29. Punkty są częściowe. Później gra załadowała Avengera i wróciła do menu. Przyczyna zgłoszonego wyłączenia pozostaje nieustalona. [Raport v45](report-v45-2026-11-21.pl.md)
- **v45, wspólna paczka z #102 i #105.** W SabotageCC oddział może awaryjnie poszukać dojścia do X4. GasStation służy do sprawdzenia wyboru między dostępnym strzałem, ruchem na flankę z zachowaniem AP i Overwatch. Raport zapisuje pochodzenie wybranego ruchu. Ochrona widocznego przejętego sojusznika obejmuje też przygotowanie zasadzki. Próbę v45 opisano powyżej. [Próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) · [Eksperyment strzelców](experiment-104-ranged-shot-flank-overwatch-v45.pl.md) · [Scenariusz X4](e2e-sabotagecc-v44.pl.md)
- **v43 po poprawce kompilacji #99.**
  Pierwszy dostarczony Windows make paczki `119187162a3fe8e663f990839a81a952295b0b56`
  to **FAIL: 1 error / 1 warning**, nie NOT RUN. Błąd `Right type is incompatible
  with '&&'` w MissionPlanner:2596 wynika z nieujętego w nawiasy warunku przed
  operatorem `? :`; poprawiono także dwa analogiczne miejsca i parametr
  `CanWaitWindow` kolidujący z polem `bExpired`. [Dowody i poprawka](fix-99-v43-compiler.pl.md).
  Marker v43 zachowany, predykaty i reguły gry bez zmian; końcowy nowy SHA/ZIP w #4.
  Kontrole poprawionego drzewa: **882 private PASS/0skip**, SDK30/31 PASS;
  końcowy head/CI/ZIP w #99/#4.
  Ponowny Windows make zakończony z wynikiem **0 błędów / 0 ostrzeżeń**. Wszystkie trzy misje v43 zakończyły się porażką. [Wyniki i przykłady decyzji](report-v43-2026-11-15.pl.md).
- V43 przed poprawką kompilacji: PR #98; źródłowy head
  `9771d7cb60d57163e488033e210f2c23871b4ad5`. Native-qualified jeden blue
  do pilnego heal/detox oraz rzeczywisty detoks pełnego HP. LEAD zachował
  veto removed/removed-from-play, priorytet gotowego pilnego native heal
  w całej drużynie i wspólny Controller-owned limit128 endpointów. Przed
  leczeniem nadal konieczne świeże native AA/cache z faktycznej pozycji.
  Checker binarnego instalatora uaktualniony do30 jawnych własnych klas;
  fixture bieżącego pełnego pakietu przechodzi, nieznane klasy pozostają odrzucane.
  **876 private PASS/0skip**, SDK30/31, niezależne source/SDK/packaging review PASS;
  [CI373](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/43658871509)
  876 run = 791 PASS/85 SKIP +6 kroków PowerShell PASS.
  Powyższe kontrole nie wykryły później zgłoszonego błędu kompilacji #99.
  Bieżąca skończona kolejka #86 źródłowo
  odebrana; po końcowej weryfikacji SHA/ZIP w #4 kolej użytkownika na jedną
  kompilację i wspólną próbę. Brak następnego READY claimu HELPERA.
  [Zakres i odbiór v43](integration-2026-11-15-v43.pl.md),
  [leczenie/detoks](experiment-28-medical-approach-v43.pl.md).
- Poprzednia rewizja źródeł: **`mission-report-v42`**, PR #97; źródłowy head
  `b781ce476c6215e6e77f3142db971d0f31e970c9`, na scalonym #96/v41
  `2800a84d1433d0e26992b6dddec06b8eb09edd5e`. Dwa osobno zaakceptowane
  blue moves mają świeży native cache i pełne bieżące kontrole po pierwszym;
  miękka pamięć per unit/goal wygasa i zachowuje konieczny legalny powrót.
  LEAD poprawił zakres emergency revisit oraz source false-NoPlan dla
  revealed/no-cover po karze pamięci. #97 dodaje ograniczony natywny Faceoff
  (primary hostile + additional enemies), bez zmiany native action/ref/AP.
  Walidator sprawdza style/aim/direct damage i podzbiór pistoletów bez extra
  ammo/upgrade/applied bonus effects. Matrix pozostałych AoE/secondary chains
  ma jawne unsupported; nie jest to pełna certyfikacja collateral.
  **858 private PASS/0skip**, SDK29/31 i niezależne review PASS;
  [CI352](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/43637804963)
  858 run = 774 PASS/84 SKIP + 6 kroków PowerShell PASS.
  **Windows make/game v41/v42 NOT RUN, #4 BLOCKED.** Następny i jedyny
  pozostały READY source zakres #86 to HELPER #28, potem review/integracja LEAD.
  [Marsz i pamięć](experiment-89-10-sequential-blue-route-memory-v41.pl.md),
  [Faceoff/macierz AoE](experiment-38b-aoe-family-disposition.pl.md),
  [pozostała kolejka i warunek jednego buildu](PREBUILD-QUEUE.pl.md).
- Poprzednia rewizja źródeł: **`mission-report-v40`**, PR #95; źródłowy head
  `134eac9eb00b504868b58500f992330b56d77952`. Ograniczony staging do bieżącego
  zweryfikowanego patrolu, kilka geometrycznych wariantów, native opener/OW,
  potwierdzone dispatch i limity/reset przygotowania. Prognoza przyszłego
  ruchu/footprint nadal Unknown. LEAD dołączył współdzieloną inspekcję ryzyka
  wybuchowej osłony oraz zastąpił limit wszystkich jednostek skanem własnego
  rosteru max24 (odczyty publicznego XGSquad i ponowna walidacja w historii).
  **834 private PASS/0skip**, SDK27/31 i niezależne review PASS;
  [CI300](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/43628584338)
  834 run = 752 PASS/82 SKIP + 6 kroków PowerShell PASS.
  **Windows make/game v40 NOT RUN, #4 BLOCKED do końca #86.**
  Następny HELPER #89/#10, potem #28/#38; bez osobnego buildu v40.
  [Zakres v40](experiment-88-patrol-ambush-v40.pl.md),
  [pozostała skończona kolejka](PREBUILD-QUEUE.pl.md).
- Poprzednia rewizja źródeł: **`mission-report-v39`**, merge #91
  `fe495616d99d9f2b3062994733a383b30ac048e2`, reviewed head
  `02e75b4464d6628ab3357c33e71a3dc6192d7162`. Jeden snapshot kontaktu i wspólny
  budżet wpływają na bieżącą ocenę zwykłej trasy; waypoint używa zegara AI.
  LEAD poprawił utratę wybuchowego CoverRisk w Contact Caution fallbacku
  i zachował Unknown dla nieobsługiwanego footprint jednostek wielopolowych.
  Horyzont następnej tury nadal Unknown: to etap kontaktu, nie gotowa zasadzka.
  #92 (merge8e2f246) oddziela runtime v3 provenance od offline v2 w analizatorze;
  partial nie daje finalnego wyniku/PASS. #93 (merge7eae65d) zamyka ograniczony
  audyt podpór z precyzyjnym unsupported pełnego forecast zawalenia.
  Wspólne **822 prywatne testy PASS/0skip**, SDK26/31 PASS, niezależne review PASS;
  [CI253](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/43611665635)
  822 run = 742 PASS/80 SKIP i 6 kroków PowerShell PASS.
  **Windows make/game v39 NOT RUN; #4 BLOCKED do końca #86.**
  Następny HELPER #88, potem #89/#10 oraz pozostałe #28/#38, zgodnie z
  [aktualną skończoną kolejką](PREBUILD-QUEUE.pl.md). #79 pełne parity/coverage
  nadal nieudowodnione. [Mechanizm i ograniczenia prognozy patrolu](patrol-selection-algorithm.pl.md).
- Poprzednia rewizja źródeł: **`mission-report-v38`**, merge #85
  `49c73788a95692e588e40fc4a3df071736b91495` (reviewed head
  `9eca03d8164b17e3676b2f8bcbba8757e87dba65`). Replay pierwszego ukończenia
  celu odtwarza archiwalne przejścia ObjectivesList po późnym F8/load.
  LEAD naprawił dopasowanie poprzednika publicznym stock GetObjectiveDisplay,
  zachowując label/pełny poprawny klucz/kolejność i deduplikację nagród.
  Granice 256 historii/odczyt oraz 128 list, wierszy i kluczy; luki pozostają
  partial. Profil v3 nadal nie ma dowodu pełnego native parity/coverage.
  802 prywatne testy PASS/0skip, SDK25/31 PASS, niezależny review PASS;
  [CI229](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/43600538339)
  802 run = 723 PASS/79 SKIP oraz 6 kroków PowerShell PASS.
  **Windows WOTC make i gra v38: NOT RUN.** #4 **BLOCKED** na polecenie
  użytkownika: jeden test dopiero po całej bieżącej kolejce LEAD+HELPER #86.
  [Skończona kolejka i następny HELPER](PREBUILD-QUEUE.pl.md),
  [replay v38](experiment-79-objective-history-replay-v38.pl.md),
  [rozszerzona wiedza o patrolach, wykrycie i tempo](patrol-detection-and-tempo.pl.md).
  Nowe pozwolenie nie jest jeszcze implementacją #87/#88/#89. Typowe stock
  patrole nie zapisują ustalonej wieloturowej trasy; nie brakuje do tego
  kolejnego archiwum SDK. Stare instrukcje kompilacji poniżej są historyczne.
- Poprzednia rewizja źródeł: `mission-report-v37`.
  #83/v36 wdraża osobny licznik observed_v3 z rzeczywistych zainstalowanych
  stawek config(Ladder): enemy/default, pełny klucz objective, pierwsza
  rana/strata i rescue. LEAD poprawił weryfikację prawdziwego tactical start,
  początkowej własności i dodatnich potrąceń. Nie przyznaje ordinary award
  na podstawie niepewnego początku archiwum ani za dawnego własnego żołnierza.
  Native Ladder/Challenge oraz latent guards pozostają pierwsze.
  V3 jest nadal częściowy, v2 pozostaje archiwalnie niezmieniony; znany
  spawned jest oddzielony, ale reinforcement/disabled/restart/bonusy i pełna
  rekonstrukcja eventów po load wymagają dalszego #79.
  #84/v37 po natywnym X4 w Blood Killer rozpoznaje aktualnie widoczne
  źródło aktywnego, odwracalnego po śmierci źródła MindControl. Wybiera je
  jako cel ruchu, a poprawka LEAD dodaje ograniczony bonus rzeczywistego
  postępu w bezpiecznych kandydatach. Bleeding blokuje preferencję,
  ostatni AP i wzrost ryzyka nie dostają bonusu. Pełne native AP/path/
  hazard/support/opportunity guards i ochrona sojuszników zachowane.
  Wspólne źródła przeszły 796 testów z prywatnym SDK/configami bez pominięć;
  audyt referencji 25 klas/31 nazw i niezależne przeglądy PASS.
  **Windows WOTC make i gra v37: NOT RUN.** Dokładny SHA i jedna paczka
  do kompilacji/testu są w #4; pośrednia v36 nie wymaga osobnego builda.
  [Zakres i odbiór v37](integration-2026-11-14-v37.pl.md).
- Poprzednie źródła: `mission-report-v35`.
  Integracja #69 (v34: ograniczony bonus już natywnie gotowego ciosu
  BerserkerMP w turach1–2) i #70 (v35: ocena osiągalnego wyższego
  stanowiska dla zwykłego strzału). Nie zwiększa odległości spekulacyjnej
  szarży, nie obniża relaya w nowym trybie i nie nadaje przyszłej legalności
  ataku. Wysokość korzysta z natywnego progu, a szacowany przyrost Aim
  zachowuje discount i brak podwójnej premii. Native AA/AP/LOS, cała
  ścieżka, hazardy, wsparcie i provider punktów v28 zachowane.
  Naprawa natywnego pola X4 z v33 jest w tej paczce.
  #81 dodaje tylko narzędzie audytu tabel Legacy; LEAD poprawił parser
  przed scaleniem. Obecny observed_v2 nie został zmieniony ani uznany
  za pełną oficjalną punktację. Runtime część #79 pozostaje do wykonania.
  Łączne drzewo przeszło 773 testy z prywatnym SDK/configami, bez pominięć;
  audyt referencji 24 klas/31 nazw PASS. Szczegóły CI są w #4/PR.
  **Windows WOTC make i gra v35: NOT RUN.** Następny użytkownik kompiluje
  jeden końcowy SHA z #4, testuje autonomiczne X4 w SabotageCC,
  otwarcie/relay/Sweep w Blood Killer oraz strzelców w GasStation.
  Nie wymaga to kompilowania pośredniej v34.
  [Zakres i dowody integracji v35](integration-2026-11-14-v35.pl.md).
- Poprzednie źródła: `mission-report-v33`, #77/PR #78.
  Po oczyszczeniu SabotageCC z wrogów i przy braku wykrwawiającego się
  własnego żołnierza planer szuka prawdziwego, osiągalnego natywnego
  punktu X4 zamiast zatrzymywać się przy przybliżonym markerze. Używa
  istniejącej obserwacyjnej inspekcji actor/socket/footprint/path; właściwe
  podłożenie nadal wymaga stock AA_Success i natywnych AP.
  LEAD nadał nową rewizję rejestratorowi i diagnostyce. Windows make v33
  oraz autonomiczna próba SabotageCC: **NOT RUN**. Późniejsze #69/#70
  nie należały do paczki v33; są teraz zintegrowane w v35.
  [Zakres i próba v33](experiment-77-sabotagecc-plant-anchor.pl.md).
- Przetestowana rewizja `mission-report-v32`:
  Integracja osobno przejrzanych #63 (stały panel autoplay, opt-out), #65
  (etap 1 wspólnego widocznego celu strzelców) i #68 (ochrona wyboru celu
  przed wskazaniem początkowo własnych BerserkerMP). LEAD sprawdza własność
  as-of zweryfikowany początek misji zamiast najstarszej wersji archiwum;
  brak pewnego startu/stanu wyłącza miękki fokus dla tego Berserkera.
  Rejestrator zachowuje też wyniki dotyczące własnego źródła/celu przed
  lub po zmianie właściciela. Source_scope i redakcja źródeł pozostają;
  nie zmienia to natywnych akcji ani punktacji. #66 zachowane.
  Pierwsza próba Windows WOTC SDK v32: **FAIL — 1 błąd, 8 ostrzeżeń**.
  Brakowało zamykającego nawiasu if w Controller:1303; LEAD przeoczył go
  podczas review. #71 / PR #72 dodaje jeden nawias i testy delimiterów
  wszystkich źródeł. Log nie zapisuje SHA, lecz błąd odpowiada paczce2239c418.
  Powtórka po poprawce i instalacji pełnego SDK Steam: **PASS — 0 błędów,
  12 ostrzeżeń**, pakiet AutoplayXCom2.u zapisany. Log nie zawiera SHA;
  przypisanie do powtórki v32 wynika z kontekstu. Siedem braków zasobów
  zniknęło, pozostał Day0 i pojawiło się 11 duplikatów TLE/DLC_3.
  Nowe logi po naprawie #73 potwierdzają **base make PASS 0 błędów / 1
  ostrzeżenie i mod make PASS 0 błędów / 1 ostrzeżenie**. Duplikaty TLE
  zniknęły, pakiety bazowe i AutoplayXCom2.u zapisane. Pozostał pusty Day0
  na liście kompilatora SDK; jego opcjonalne pominięcie opisuje #75.
  Kolektor może zebrać aktualne Src i dwa SDK-INI do prywatnego porównania.
  Najnowszy mod-make także PASS 0/1; Day0 nadal na compilelist SDK.
  Prywatna migawka ma 4144 źródła gry identyczne z dawnym SDK oraz 24 UC
  moda identyczne z main a4b0b1cd. Nie wymaga ponownego importu katalogu.
  [Nowy raport v32](report-2026-11-13-v32.pl.md): GasStation WIN/+6200
  oficjalne końcowe i brak manual — PASS tej próby. SabotageCC WIN po
  ręcznym X4 — nieautonomiczne, official score unknown. Cemetery LOSS,
  punkty misji nieznane; Blood Killer LOSS/+7100 oficjalne końcowe.
  Fokus nie wybiera pierwotnie własnych 23–27, lecz Sweep nadal przegrany.
  Trzy udane rozstrzygnięcia PriestPsiMindControl wskazują AdvPriestM3 IDs 37/46;
  pola mind_controlled brak w zredagowanym enemy record, nie jest False.
  [Dowód i zakres poprawki](build-2026-11-13-v32.pl.md).
  Poprzednia paczka testowa b7a79972 pozostaje dowodem v32; następna
  paczka v33 i dokładny SHA będą w #4. Day0 jest osobną kosmetyką SDK.
  Wykonalne
  otwarcie Berserkerów względem timera i przeżycie Sweep pozostają #56;
  synchronizacja OW to dalszy etap #31. Blood Killer i Cemetery
  pozostają niezaliczone; GasStation ma potwierdzenie opisanej próby.
- Sprawdzona rewizja `mission-report-v29`, #56 / PR #61:
  wspólny kontakt grupy dla BerserkerMP w SabotageTransmitter. Krótkie
  otwarcie w turach 1–2 wymaga natywnego timera >=4, odległości <=18
  i co najmniej trzech żywych Berserkerów; potem powrót do X4/relay.
  Po natywnym ukończeniu X4 wspólny cel kieruje Sweep. Premia legalnego
  ataku działa tylko w aktywnej fazie kontaktu/Sweep, przy HP >=55%.
  Skany mają limity także dla odrzuconych stanów jednostek; częściowy
  centroid oznacza powrót do dotychczasowego planera. LEAD poprawił oba
  te kontrakty podczas przeglądu. Nie zmieniono natywnych akcji, AP,
  punktacji, kryterium sukcesu ani bezpiecznego providera v28.
  Kontrole: 710 testów z prywatnymi wejściami PASS, bez pominięć;
  audyt SDK 23 klas / 31 nazw PASS. Kompilacja Windows WOTC SDK użytkownika:
  **PASS — 0 błędów, 9 ostrzeżeń**, pakiet moda zapisany. Log odebrano 13 XI;
  użytkownik potwierdził paczkę LEAD `189aa3d3aba054109f7ca1405770a2c90b0676e9`.
  Sam log nie zawiera SHA ani znacznika rewizji. Jedno ostrzeżenie moda
  dotyczy nieużywanej lokalnej Distance; pozostałe osiem pochodzi z SDK/DLC.
  [Dowód kompilacji](build-2026-11-13-v29.pl.md).
  Na kolejną prośbę użytkownika o nową paczkę LEAD usunął wyłącznie
  nieużywaną deklarację Distance z SelectSquadContact. Algorytm i rewizja
  v29 pozostają; pozostałych ośmiu ostrzeżeń SDK/DLC ta zmiana nie dotyczy.
  Nowy raport potwierdza runtime v29, bez dokładnego lokalnego SHA, więc
  nie przypisujemy go konkretnie poprawce #66. [Raport v29](report-2026-11-13-v29.pl.md):
  GasStation native LOSS / −12900 final; Blood Killer native LOSS / +7100 final.
  Blood ma 55 chosen i 109 result identyczne z backupem v28; 0 faz contact.
  Timer i dystans nigdy nie przeszły obu progów. Wybór celu obejmował
  początkowo własnych Berserkerów. Luka kwalifikacji wyników po przejęciu
  nie pozwala wykluczać udanego MC na podstawie samych zapisanych MISS.
  Cele X4/relay działają; zwycięstwo i mniejsze straty nie są potwierdzone.
  [Zakres i próba v29](experiment-56-berserker-focus-v29.pl.md).
- Poprzednia rewizja `mission-report-v28`, #57 / PR #58:
  bezpieczny odczyt punktacji. Matching EXE i zrzut v27 potwierdziły stos
  HUD.Tick→MissionScore.GetText→GetTotalScore→przebudowa cache historii.
  Provider nie wywołuje już GetTotalScore; bieżące Challenge points czyta
  z natywnych ChallengeScore.AddedPoints z zachowaniem wyłączenia None/TotalScore.
  Oba guardy latent update poprzedzają odczyty historii. HUD zachowuje tekst
  w czasie odroczenia, ale nie zapisuje go jako świeżej obserwacji.
  Legacy baseline, wartości/maximum i taktyka pozostają.
  [Zakres i dowód](experiment-57-safe-score-read.pl.md).
  [Raport v28](report-2026-11-12-v28.pl.md) potwierdza runtime i dojście obu
  misji do native end, bez odnotowanego crashu w tej próbie; dokładny lokalny
  SHA i osobny log kompilacji nie są zapisane. GasStation loss−21200 final,
  Blood Killer loss **+7100 natywne końcowe**. HUD i końcowy native rollup
  zgadzają się w tej próbie. Brak gwarancji wszystkich innych scenariuszy.
  #59 / PR #60 poprawia wyłącznie analizator rozpoznający terminalny rollup;
  runtime/revision v28 bez zmian, bez kolejnej kompilacji Windows.
  Te wyniki stanowią bazę dla fazowego fokusu #56 w v29; odrębne #31
  dotyczy strzelców. Powtórzenie v28 nie weryfikuje nowej taktyki.
- Baza v27: `1575550c495dff2b11406f6b3731ae14a11669b9`, PR #55:
  miękkie ryzyko wybuchowego otoczenia obejmuje także pobliskie melee.
  LEAD poprawił propozycję HELPER o natywne przeliczenie Mobility64/96
  i bufor3 dla stock ScythingClaws. Limity inspekcji i kara<=42 pozostają;
  kwadrat/pułap16/±2Z są estymatą, nie pełną przyszłą trasą ataku.
  [Zakres](experiment-54-melee-explosive-cover.pl.md).
  [Raport v27](report-2026-11-12-v27.pl.md) potwierdza runtime bez dokładnego
  lokalnego SHA/logu kompilacji: GasStation native loss−12900 końcowe,
  Blood Killer X4/relay wykonane, potem **CRASH**, nie HANG, bez native end.
  Bieżące+6900 nie jest końcowym wynikiem. W odróżnieniu od starego v26
  jest MDMP i matching obraz EXE; ścieżka score HUD ustalona binarnie.
- Sprawdzone w grze `mission-report-v26`, dokładny lokalny SHA nieznany:
  [raport z 12 XI 11:24 UTC](report-2026-11-12-v26.pl.md).
  GasStation native loss z−21200 końcowymi punktami. Blood Killer:
  6 przyjętych ciosów w relay, wykonane Interact_PlantBomb i dwa completed
  natywnego UI w turn8; brak terminalnego zwycięstwa/final score. Bieżące
  +7100 pozostaje częściowe. Zgłoszone zatrzymanie po D65 i potwierdzonym
  końcu tury, w fazie Alien/HUD; przyczyna nieustalona, stack/dump brak.
  Heartbeat działa (23 wpisy), nie jest naprawą wątku silnika.
  [Potrzebny zewnętrzny dowód](hang-evidence.pl.md).
- Baza v26 po poprawce kompilacji: `37e4fdeff3c8ac075e621a7b71284afcb01c69fc`.
  Obsługa
  natywnych ofert DevastatingPunchMP przeciw potwierdzonemu przekaźnikowi
  SabotageTransmitter (#46 / PR #51). Zachowuje pełne kontrole ścieżki,
  limituje priorytet poniżej gotowego PlantBomb/pilnej pomocy i kończy
  preferencję po natywnym ukończeniu X4. Profil radialnych zdarzeń pozostaje
  konserwatywną blokadą; nie ma solvera wybuchów wtórnych.
  [Zakres przekaźników](experiment-46-relay-melee.pl.md). #29 dodaje rzeczywiste
  pole interakcji: aktor PlantBomb, natywne punkty, footprint dużej jednostki
  i osiągalna kotwica z ograniczonym wyszukiwaniem. Marker pozostaje jawnie
  niepotwierdzonym fallbackiem, a Sweep wymaga native bCompleted.
  [Zakres podejścia](experiment-29-native-plant-goal.pl.md).
  Pierwsza próba Windows v26: **FAIL**, jeden błąd walidacji DependsOn
  (`Unparsed class 'XComWorldData'` dla APX_MissionPlanner), osiem ostrzeżeń
  SDK/DLC. Log nie zawiera dokładnego SHA lokalnych źródeł. Poprawka
  przywraca poprzednie zależności planera i zostawia PlantGoalResult wewnątrz
  klasy wiedzy; API przekazuje TTile, string i status int bez zmiany taktyki.
  Raport v26 potwierdza uruchomienie tej rewizji w grze, bez osobnego
  logu udanej ponownej kompilacji i bez potwierdzenia dokładnego SHA.
- Baza v25: `eae4db165f679d6cac56d6e207900106c4ed3f55`, obserwacyjny
  heartbeat długiego oczekiwania (#40 / PR #50), rozróżnienie krytycznych
  zdarzeń porażki od checkboxów UI oraz diagnostyka obiektów przekaźników
  (#46 / PR #47) oraz zatwierdzony przez użytkownika odczyt bieżącego
  zapisanego celu patrolu (#48 / PR #49, tylko przy pełnym rozpoznaniu).
  Nie dodaje jeszcze planu zasadzki i nie naprawia zawieszenia/PlantBomb.
  [Heartbeat](experiment-40-wait-heartbeat.pl.md),
  [nieudane cele i przekaźniki](experiment-46-critical-objective-relays.pl.md).
  [Aktualny punkt grupy](experiment-48-patrol-waypoint.pl.md).
  [Raport v25](report-2026-11-12-v25.pl.md) potwierdza grę tej rewizji,
  bez dokładnego SHA/logu kompilacji: GasStation loss z −21200 końcowymi
  punktami; Blood Killer ręczny OFF, dwa nieudane cele UI i brak native end
  lub końcowego score. Telemetria działa i pokazuje postęp historii.
  PR #43 zamknięto bez scalenia. Zgoda na aktualny punkt z 11 XI nie
  obejmuje prywatnej wiedzy IsEngaged/HasAbsoluteKnowledge; te odczyty
  usunięto. Punkt ma nieznane przyszłe użycie i nie jest całą trasą.
- Baza v24: `defdcee43945a0755de6d069d7690cd215c83c63`, kontrola
  ekspozycji wczesnej trasy, miękka kara samotnego otwarcia walki,
  wiedza o zdolnościach w wagach zagrożeń i ograniczona ocena wybuchowych
  osłon (#31 / PR #44), a także rzeczywista geometria chronionych obiektów
  przy pustym obrysie granatu (#38 / PR #45). Zachowuje concealment v23, formację AoE v22,
  politykę PlantBomb, ostatni AP i limity ryzyka v21 oraz pełne rozpoznanie v20.
  PR #43 pozostaje poza integracją: wyjątek ostatniego AP omijał zabezpieczenia.
  [Zakres ruchu i otwarcia](experiment-31-safe-opening.pl.md),
  [geometria granatu](experiment-38-launcher-geometry.pl.md).
  [Raport v24](report-2026-11-11-v24.pl.md) potwierdza uruchomienie rewizji
  w grze, bez dokładnego SHA i osobnego logu kompilacji: SabotageCC native
  win, lecz +6800 HUD / +11800 rekonstrukcji tylko częściowo; GasStation
  loss z −10700 końcowymi punktami; Blood Killer ręczny OFF bez wyniku.
  Późniejszy napis timera nie identyfikuje sam krytycznej porażki celu.
- Baza v23 po porządkowaniu ostrzeżeń: `64c28e76b035bcda92a0ecc902f38ed5c889f88e`.
  [Raport v23 z 11 XI](report-2026-11-11-v23.pl.md): SabotageCC loss
  z częściowymi punktami, GasStation loss z natywnym −10600 finalnym,
  Blood Killer przerwane ręcznie bez wyniku. Kompilacja wcześniejszego v23
  zakończyła się bez błędów i z 10 ostrzeżeniami; nie jest dowodem kompilacji v24.
- Baza v22: `75a83365dc9f862080dc3e8bab22399c1f875a29`. [Nowy raport](report-2026-11-07-v22.pl.md)
  potwierdza v22 i parametry formacji w trzech sesjach: SabotageCC loss,
  GasStation loss z −10600 finalnymi punktami oraz potwierdzone przez
  użytkownika zawieszenie Blood Killer bez końcowego wyniku. Osobny log
  jest identyczny z najnowszym w ZIP-ie; backupów nie doliczać do v22.
- Baza integracji narzędzi v21: `e81ae2969ed122549be3188ef5c7b2cc9149ac24`.
  PR #35 i #36 dodają pewność punktów/diagnostykę analizatora oraz macierz
  misji; nie zmieniają rozgrywki. Baza runtime v21 po poprawce kompilacji:
  `d84a849b13743e5a66718709c2610d14b35a985a`.
- Próba kompilacji v21 ujawniła jeden błąd: zbędne `string(sType)` w
  APX_MissionPlanner.uc. Poprawka #33 usuwa rzutowanie pola, które już ma
  typ string, bez zmiany taktyki i rewizji v21. [Nowszy raport v21](report-2026-11-07-v21.pl.md)
  potwierdza trzy uruchomione, zakończone misje i brak reprodukcji awarii;
  nie zapisuje dokładnego SHA kompilacji.
- Baza v20: `dc0ea3a3eecff3b85169128786bb5a51983ce76e`. [Nowy raport](report-2026-11-06-v20.pl.md)
  potwierdza dwie sesje v20: GasStation loss z natywnym −7600 oraz Blood Killer
  zakończony awarią bez wyniku. Brak nowego folderu crasha/dumpa jest potwierdzony
  przez użytkownika. To nie dowód wyeliminowania wcześniejszych problemów.
- Baza v19: `5e9d9eacbe1bfd9ea3f6c178c697065b0a7cbc0c`. Zachowuje cache
  tekstu HUD z PR #22 i integrację #24.
- Historyczny eksperyment HUD porównywał v18
  `e30bf6a18ac6a35a4644e7b09a91157d85c0f518` z v19
  `5e9d9eacbe1bfd9ea3f6c178c697065b0a7cbc0c`. V20 jest osobnym etapem.
- Baza porównawcza v17: `ba4550a8495c5c7d504eca681a6465b2c433ae37`.
  PR #16 scalono jako `42b36d4`; kolejne gałęzie zaczynaj od aktualnego
  `main`, uwzględniając późniejsze integracje.
- Zachowany bazowy commit v16: `9458b185e6602a07d448010c45bc5aeb74fd8d80`.
- Opublikowany kod v15 do porównania:
  `9832d72d14b75adb110a1d5ac74a32e290306b0e`. Dokładną bazę swojego
  repozytorium pomocnik podaje w inwentaryzacji; nie zakładamy jej bez SHA.
- Przed integracją organizacji `main` pozostawał na `ed74176`; historię
  opublikowanych prac scalono przez PR #5 (`dfd9b27`). Historyczna gałąź
  `codex/legacy-v6-threat-estimates` nie jest osobnym projektem ani nową bazą
  dla kolejnych zmian. Po opublikowaniu organizacji zaczynaj od `main`.
- Przygotowanie współpracy i CI nie zmieniło rewizji v16; v17 identyfikuje
  późniejszą integrację zachowań z PR #7 i #9.

## Co już istnieje

Kontroler legalnych akcji, cele/interakcje i ewakuacja, eksploracja, zasadzka,
podglądy granatów z ochroną sojuszników/celów, ratowanie wykrwawiających się,
zbieranie łupu, HUD punktów i rejestrator misji. Nie wszystkie misje lub
zdolności są obsłużone do końca.

V13–v15 wprowadziły wiedzę o widocznych szablonach/broni, rozpoznane melee,
kontrolę kontry, status Marked, chmury trucizny, ograniczoną prognozę ruchu
przed strzałem oraz Aid Protocol/medyczną czynność przed zachowanym atakiem.
Prognozy pozostają heurystyką, a kontroler ponownie sprawdza stan po akcji.

V16 zachowuje kontrolę granatu przed aktywacją, lecz odrzucony podgląd
powoduje ograniczone ponowne planowanie zamiast globalnego OFF. Koniec tury
potwierdza historią/zmianą gracza, ponieważ stockowe API może zwracać false
także po wysłaniu żądania. Tych poprawek nie należy utracić przy imporcie.
[Szczegóły v16](tactics-v16.pl.md).

V17 dodaje do planera `DevastatingPunch` i `DevastatingPunchMP` Berserkera
sterowanego przez gracza, używając istniejących natywnych kontroli melee.
Chroni również odzyskiwalnego własnego żołnierza z rozpoznanym aktywnym
efektem kontroli umysłu przed atakiem i granatem. Poprawki v16 pozostają.
[Zakres, źródła i próby v17](tactics-v17.pl.md).

V18 dodaje tylko flagi ukrywania nieudanego wyniku wizualizacji obrażeń
w rozpoznanym szablonie `DevastatingPunchMP` oraz startupowe podsumowanie.
Nie zmienia rozgrywki, taktyki, HUD ani punktacji. Przyczyna późniejszej
awarii pozostaje niepotwierdzona.
[Zakres i próba A/B v18](experiment-15-berserker-mp-visualization.pl.md).

V19 buforuje wyłącznie tekst punktów HUD. Status pozostaje odświeżany
co około 0,25 s, a tekst przy zmianie historii i okresowo co około 1 s
przy stabilnej historii, także przy OFF. Końcowy odczyt natywny pozostaje
niezbuforowany. Nie obejmuje nowych zmian taktyki ani punktacji.
[Zakres i porównanie v18/v19](experiment-17-hud-polling.pl.md).

V20 domyślnie włącza `EnableFullIntel=true`: lokalny XCOM może znać teren
i pozycje żywych, aktywnych wrogów poza LOS. To potwierdzona 6 listopada
zmiana zasad. Wiedza o dalekim celu pomaga planować, ale nie nadaje mu
automatycznie priorytetu lokalnej walki ani legalnego celu ataku.
Natywne akcje, AP, RNG i punktacja pozostają rozstrzygające. Odkrycie terenu
przez SDK nie gwarantuje ujawnienia modeli przeciwników.
[Zakres, ograniczenia i próba v20](experiment-25-full-intel.pl.md).

V21 preferuje podejście do PlantBomb tylko dla BerserkerMP w nieukończonej
SabotageTransmitter. Zachowuje native AP/interakcje, legalne trasy, hazardy
i wsparcie. LEAD ograniczył wyjątek ruchu do >=2 AP i domknął wspólny limit
ryzyka prefixu oraz fallbacku. Wybór glint/markera jest heurystyką podejścia;
nie gwarantuje dostępności właściwego punktu interakcji. Awaria pozostaje
osobnym problemem. [Zakres i próba v21](experiment-29-berserker-blood-killer.pl.md).

V22 nakłada dodatkowe, ograniczone koszty wspólnego obszaru: para −6,
trójka −18, czwórka −36, maksymalnie −48. Sprawdza środki między żołnierzami,
uwzględnia żywych nieprzytomnych jako możliwe ofiary, nie używa ich do wsparcia.
Brak twardego zakazu ruchu. Promień 3 jest heurystyką, nie natywną gwarancją
trafienia. [Zakres i próba v22](experiment-20-area-formation.pl.md).

V23 wydziela wspólny obserwacyjny assessor concealment, z natywną detekcją
cywilów/jednostek, widocznymi urządzeniami i wyjątkami Challenge/Infiltration.
LEAD poprawił priorytet podejścia przy ukrytym oddziale, współdzielony
budżet inspekcji przez całą decyzję oraz fallback lokalnych legalnych ruchów.
Kara za ukrycie nie nadaje nowej nielegalności ścieżce. [Zakres v23](experiment-32-concealment-route.pl.md).

Otwarte osobne zadania: przyczyna zawieszenia i próba diagnostyki #40,
#29 prawdziwe pole/obiekt PlantBomb, #28 pilne leczenie,
#31b izolowanie grup i #38 pozostałe ofensywne AoE. V25 nie naprawia
zawieszenia ani nie potwierdza PlantBomb w Blood Killer. Kary osłon i concealment
zachowują konstruktywną legalną trasę awaryjną; sześć inspekcji osłon
jest współdzielone przez całą decyzję. Brak czytania prywatnej wiedzy AI.

Wcześniejszy [raport GasStation v19](report-2026-11-06-v19-gasstation.pl.md):
porażka, 40 przyjętych rozkazów, normalne zamknięcie gry. Ostatni natywny
odczyt −20100 pozostaje częściowy: 18 klatek historii nie zostało zapisanych,
`mission_final=False`. Ta pojedyncza próba Legacy nie weryfikuje wcześniejszego
zawieszenia Challenge, odczytów `GetTotalScore` ani wizualizacji ciosu MP.

Według analizy HELPER w [#21](https://github.com/HeisenbergC29/autoplay-xcom2/issues/21)
v18 zastosowało poprawkę MP i wykonało dwa ciosy bez dawnego redscreen,
ale później nastąpiło zawieszenie. Nie ustalono przyczyny ani nowego
wyjątku ACCESS_VIOLATION. To przekazanie pomocnika, bez niezależnej analizy
nowego surowego logu przez LEAD. #20 (skupienie pod AoE) pozostaje osobnym
tematem; stary PR #11 zamknięto bez scalenia, a pomysł #10 pozostaje do przebudowy.

## Pierwszy przegląd importu

Źródło pomocnika:
[xcom2-autoplay-alternative](https://github.com/HeisenbergC29/xcom2-autoplay-alternative),
`main` na `c63d8d917be368dbee76b66ce3b7911b866f0f5e`.
Historie Git są niezależne; importowany stan początkowy odpowiadał zawartości
v15, co nie oznacza wspólnego przodka commitów.

| Temat | Decyzja prowadzącego |
| --- | --- |
| Ataki Berserkera, PR #7 | scalone; sprawdzony HEAD `5d485ad09616c224a7c7f1a2663c6dd576982bc6` |
| Ochrona kontrolowanego sojusznika, PR #9 | scalone; sprawdzony HEAD `89ebd569d546e3a695927aecab372a4aaa84b31d` |
| Pamięć marszu między turami, PR #11 | wymaga poprawek; nie wchodzi do v17 |
| Ukryta zasadzka, issue #12 | osobny temat do dalszej pracy |

## Potwierdzenie i ograniczenia

V26 po PR #51 wymaga nowej kompilacji
Windows WOTC SDK oraz próby w grze: **NOT RUN**. Dokładny SHA, wyniki
kontroli i decyzje przeglądu zapisuje LEAD w PR i issue #4.

V25: GasStation naliczyło cztery kary DeadSoldier, lecz trzy jednostki
faktycznie zginęły, a jedna pozostała żywa i nieprzytomna. Granaty gracza
mają zapisane tylko wrogie ofiary. Pięć ofert ciosu w relay474 nie dawało
kandydatury z powodu filtra MovingMelee/ProvidesPath, mimo prawidłowej
flagi objective. [Pełny wyciąg](report-2026-11-12-v25.pl.md).

V24 zachowuje potwierdzone zwycięstwo w SabotageCC, lecz częściowe
punkty nie certyfikują zaliczenia projektu. GasStation −10700 jest FAIL;
Blood Killer pozostaje UNKNOWN, bez końcowego wyniku. Przekazanie HELPER-a
o CRITICAL FAIL na podstawie samego napisu timera było zbyt mocne.

Historyczny SHA v23, kontrole i decyzja są zapisane w PR #39.
Kompilację v23 potwierdził osobny log (0 błędów, 10 ostrzeżeń), a późniejszy
raport gry zawiera dwie porażki i ręczne zatrzymanie Blood Killer bez wyniku.
Nie potwierdza wygranej ani naprawy zawieszenia.

Historyczne kontrole v22 są zapisane w PR #37 dotyczącym #20.
Kod v22 zaliczył **566 testów z prywatnymi wejściami, bez pominięć**,
oraz audyt **18 klas / 31 nazw zdolności PASS**. Geometria i zgodność
źródłowa nie zastępują natywnej kompilacji i listy faktycznych trafień.
Nowszy raport potwierdza uruchomienie v22, bez dokładnego SHA kompilacji.
GasStation −10600 pozostaje porażką. SabotageCC ma częściowy HUD około
−12100 i osobną częściową rekonstrukcję −18100; końcowy wynik nieznany.
Blood Killer ma +700 częściowo i HANG potwierdzony przez użytkownika,
bez Crash Detected. Żadna z trzech prób nie jest PASS projektu.
PoisonSpit trafia tylko jedną zapisaną własną jednostkę w v22, lecz po
wcześniejszych zgonach dwóch i utracie przytomności trzeciej; nie stanowi
to dowodu skuteczności rozstawienia. Własny granat w SabotageCC trafia
dwóch wrogów za łączne 6 obrażeń zgodnie z podglądem.

Kod v21 po poprawkach przeglądu LEAD zaliczył **547 testów z prywatnymi
wejściami, bez pominięć**, oraz audyt **18 klas / 31 nazw zdolności PASS**.
Końcowy SHA, publiczne CI i decyzja o scaleniu są zapisane w PR #30.
Pierwsza kompilacja Windows WOTC SDK v21: **FAILED**, jeden błąd
zbędnego rzutowania typu string; poprawka #33. Nowszy raport potwierdza
grę v21, bez logu i dokładnego SHA kompilacji.
Źródła nie stanowią potwierdzonej naprawy awarii ani zwycięstwa.

Po poprawkach przeglądu kod v20 zaliczył **539 testów z prywatnymi wejściami
bez pominięć** oraz audyt **18 klas / 31 nazw zdolności PASS**. Kod:
`e8aa70bef727a6a7672d400156f225896cdec1c6`. Końcowe publiczne CI i decyzja
są zapisane w PR #26 i issue #27. Późniejszy raport potwierdza uruchomienie
v20 w grze, ale nie dokładny SHA kompilacji. Zmiana pełnej wiedzy nie jest potwierdzoną naprawą awarii
ani dowodem, że każdą misję można ukończyć.

Historyczny PR #22 oraz kod integracji v19 zaliczyły **524 testy z prywatnymi
wejściami bez pominięć** i audyt **17 klas / 31 nazw zdolności PASS**.
Publiczne CI PR #22: 464 PASS / 60 SKIP oraz trzy zestawy PowerShell PASS.
Końcowe CI v19 jest śledzone w [PR #24](https://github.com/HeisenbergC29/autoplay-xcom2/pull/24).
Nowy raport potwierdza uruchomienie rewizji v19, ale nie dokładny SHA
kompilacji ani zaliczenie wersji. Samo scalenie nie potwierdza naprawy
zawieszenia; najnowsza porażka nie jest dowodem niemożności GasStation.

Historyczna integracja v18: 518 testów z prywatnymi wejściami bez pominięć,
audyt 17 klas / 31 zdolności; publiczne CI śledzone w PR #19. Raporty
pomocnika potwierdzają uruchomienie rewizji v18, ale nie dokładny SHA
kompilacji ani zaliczenie wersji.

| Dowód | Historyczna baza v17 |
| --- | --- |
| Testy Python z prywatnym SDK i configami | 513 zaliczonych, bez pominięć |
| Audyt referencji | 17 klas moda, 31 skonfigurowanych nazw zdolności |
| Pomocnicy budowania, zbierania SDK i raportów | trzy zestawy PowerShell zaliczone lokalnie w PowerShell 7.6.9 |
| Publiczny zestaw bez prywatnych wejść | 455 zaliczonych, 58 pominiętych; [CI kodu v17](https://github.com/HeisenbergC29/autoplay-xcom2/actions/runs/42021235262) |
| Pomocnicy PowerShell na Windows | trzy zestawy zaliczone w tym samym CI; to nie kompilacja WOTC |
| Kompilacja v17 w Windows WOTC SDK | brak logu kompilacji i dokładnego SHA |
| Próby z rewizją v17 w grze | dwie porażki i awaria, bez odbioru wersji |

Nowy raport v17 opisano w [issue #15](https://github.com/HeisenbergC29/autoplay-xcom2/issues/15).
Rewizja logu potwierdza uruchomienie moda, ale nie dokładny commit
zbudowanych źródeł. Potwierdzone końce tury i przyjęte ciosy są dowodem
tych obserwacji, nie skuteczności całej misji ani usunięcia awarii.

Liczby historycznej bazy v16: 505 testów z prywatnymi wejściami bez pominięć,
17 klas i 29 nazw zdolności; publicznie 450 zaliczonych i 55 pominiętych.
Scalenie źródeł i zielone kontrole nie są potwierdzeniem kompilacji moda
ani zaliczenia misji. [Osobna próba użytkownika #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).

Ostatni [raport v15](report-2026-11-04-v15-stops.pl.md): SabotageCC,
trudność 3, porażka w turze 18, częściowa ocena −17500. Trzy zatrzymania
dotyczyły tego samego podglądu granatu; przyczyna konkretnej niezgodności
nie była rejestrowana wystarczająco dokładnie. V16 dodaje diagnostykę.
Jeden ruch v15 dał przewidziane 47→68%, potwierdzone kolejnym odczytem gry.
Ta próba nie weryfikowała chmur trucizny ani kombinacji medycznej/Aid Protocol.

Historycznie v8 wygrało pierwszą misję Legacy na Dowódcy i jedną próbę
SabotageCC. To pozostaje oficjalnym wynikiem dawnych prób, ale nie potwierdza
nowego kryterium ani wygranej całej drabinki czy wszystkich misji.

## Dane i punktacja

Aktualny katalog zawiera 253 rejestracje szablonów, w tym cywilów, aliasy
i żołnierzy — nie 253 wrogów. Konfiguracja uzupełnia 196 sekcji statystyk,
177 zestawów wyposażenia i 684 odwołania parametrów broni. Dwa symbole
obrażeń proxy Feral MEC M2/M3 pozostają nierozwiązane; nie znaleziono ich
wartości, nie kopiujemy danych M1 i nie żądamy z tego powodu kolejnych archiwów.
[Źródła katalogu DLC](dlc-config-knowledge.pl.md).

Próba jest zaliczona tylko przy zwycięstwie i pewnych punktach misji > 0.
Wynik natywny i porównawczy pozostają rozdzielone; porównanie v2 startuje od
zera i jest oznaczane jako częściowe, gdy brakuje obserwacji.
Użytkownik doprecyzował, że wynik obliczony przez mod według dokładnie
tych samych reguł Legacy uznajemy za oficjalny; zachowujemy źródło obliczenia.
Pełny zakres zdarzeń i końcowość są osobnymi warunkami pewnej sumy.
Obecny observed_v2 nie ma jeszcze parytetu: m.in. zwykły AdvTrooperM1
w turze10 otrzymuje100 zamiast1000 z konfiguracji Legacy, a runtime
nie rozróżnia spawned/reinforcement. Nie zmieniać oficjalności archiwalnych
szacunków ani historycznych profili przez samą zmianę etykiety.
[Zasada i dowody różnic](scoring-policy.pl.md), dalszy zakres w #79.
Ta aktualizacja dokumentacji nie zmienia paczki testowej v33/X4.

Inwentaryzację i dalsze przekazania zapisujemy w
[issue #1](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1), zgodnie z
[procedurą importu](TEAM.pl.md#import-z-osobnego-repozytorium).
