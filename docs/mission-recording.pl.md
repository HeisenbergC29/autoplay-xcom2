# Rejestr misji i obrona oddziału

Ta wersja dodaje zapis decyzji do logu gry. To rejestr diagnostyczny, nie film
ani odtwarzalny replay silnika. Ma pokazać, jakie akcje były dostępne, co wybrał
automat i co rzeczywiście wydarzyło się po rozkazach.

[Analiza pierwszego raportu z Gatecrashera i wynikające z niej poprawki](report-2026-11-02.pl.md).
[Analiza drugiej próby i rewizja `mission-report-v3`](report-2026-11-02-second.pl.md).
[Analiza trzeciej próby i rewizja `mission-report-v4`](report-2026-11-02-third.pl.md).
[Czwarta próba: zasadzka działa, granat użyty, misja przegrana](report-2026-11-02-fourth.pl.md).
[Pierwsza misja Legacy Operations: wynik v5 i przygotowanie v6](report-2026-11-02-legacy.pl.md).
[Kolejna próba Legacy: wynik v6 i poprawki v7](report-2026-11-02-legacy-v6.pl.md).
[Trzecia próba Legacy: wynik v7 i dalsze problemy](report-2026-11-02-legacy-v7.pl.md).
[V8: źródła kontroli, punkty AoE i zasięg wręcz](tactics-v8.pl.md).
[Pierwsze zwycięstwo v8 w Legacy i przejście do kolejnej misji](report-2026-11-03-legacy-v8-win.pl.md).
[V9: ratunek, łup i punktacja każdej symulacji](tactics-v9.pl.md).
[Próba v9: stabilizacja potwierdzona, GasStation przegrane](report-2026-11-03-legacy-v9.pl.md).
[V10: licznik punktów bieżącej misji nad przyciskiem](score-display-v10.pl.md).
[V13: wiedza o przeciwnikach, broń i kontrataki](enemy-knowledge-v13.pl.md).
[V14: konfiguracje jednostek i ryzyko oznaczonego żołnierza](config-knowledge-v14.pl.md).
[Raport v12 i napotkane zdolności](report-2026-11-04-v12-enemies.pl.md).
[Raport v14: ruch, trucizna i trzy porażki](report-2026-11-04-v14-poison.pl.md).
[V15: AP, chmury i dodatni wynik misji](tactics-v15.pl.md).
[Raport v15: trzy zatrzymania przed rzutem](report-2026-11-04-v15-stops.pl.md).
[V16: odrzucenie granatu i potwierdzanie końca tury](tactics-v16.pl.md).
[V17: ciosy Berserkera i ochrona przejętego sojusznika](tactics-v17.pl.md).
[V18: izolowana poprawka wizualizacji MP](experiment-15-berserker-mp-visualization.pl.md).
[V19: osobny cache tekstu punktów HUD](experiment-17-hud-polling.pl.md).

Wynik misji, punktację porównawczą i oficjalne punkty gry zapisujemy oddzielnie.
`score` w rekordach `candidate`/`chosen` jest oceną heurystyki, a startowe
`MaxScore` z `XCom_Challenge` to pula maksymalna. Rejestrator od v9 odczytuje
oficjalne `CumulativeScore` dla bieżącego etapu Legacy. Analizator stosuje
także wspólny profil oparty na regułach gry do wszystkich misji, również tych
bez oficjalnej punktacji. Do raportu dopisz oficjalny wynik z ekranu podsumowania,
ewentualny medal, restarty i ręczne działania, jeśli dane są dostępne.

Licznik HUD pokazuje natywny wynik **bieżącej misji**, gdy gra go prowadzi.
W Legacy odejmuje wynik przeniesiony na start etapu; zapis
`game_score.cumulative_score` pozostaje surowym wynikiem drabinki. To różne
wartości w kolejnych etapach. V10 pokazywało „—” w zwykłych misjach.
Od v11 HUD może pokazywać tam częściową ocenę porównawczą `~wartość/—`.
V12 i domyślny analizator używają profilu `wotc_legacy_observed_v2` od zera,
bez błędnej bazy +6000 na żołnierza ze starego v1. Tylda oznacza ocenę
porównawczą, nie wynik gry. Zakres obserwacji HUD-u i logu może się różnić,
szczególnie po wczytaniu zapisu.

## Co się zmieniło w taktyce

- V15 dodaje ograniczoną ocenę ruchu z zachowaniem podstawowego strzału.
  Natywna widoczność z rozważanego pola nie oznacza pełnego podglądu przyszłego
  trafienia; ograniczona projekcja jest jawnie heurystyczna. Po ruchu akcja
  i szansa są sprawdzane ponownie.
- Chmura trucizny jest sprawdzana osobno od statusu `Poisoned`. Bezpieczne
  wyjście może przejść przez początkowe pola własnej chmury, lecz musi skończyć
  na czystym widocznym polu, bez ognia/kwasu i ponownego wejścia po wyjściu.
  Wyjście nie usuwa już nałożonej trucizny.
- Overwatch konkuruje ze słabymi strzałami, zamiast zawsze otrzymywać minimalną
  ocenę. Obsługiwany jest też wariant `LongWatch` snajpera.
- Hunker Down jest oceniany według ran i zagrożenia ostrzałem. Może być
  priorytetem przy podpaleniu, ponieważ standardowa zdolność usuwa Burning.
  Nie jest traktowany jak ochrona przed bliską walką wręcz.
- `AidProtocol` specjalisty może osłaniać zagrożonego sojusznika. Automat
  respektuje dostępność, koszt i warunki gry, w tym już działający efekt.
- Flankowanie wymaga potencjalnej linii widzenia sprawdzonej przez silnik.
  Ruch w walce odrzuca nieodkryte pola na całej trasie; to ogranicza ryzyko
  wejścia w kolejną grupę podczas trwającej walki, ale nie gwarantuje jego braku.
- Podczas marszu do celu i eksploracji brana jest pod uwagę osłona na końcu
  ruchu. Zachowane są ograniczenia AP, wsparcia i niebezpiecznych pól.
- Po utracie widoczności niedawni przeciwnicy są pamiętani przez dwie tury.
  Poszukiwanie ich ostatniej widocznej pozycji odbywa się krótkimi krokami;
  częściowe przeładowanie nie wypiera wtedy overwatch. Ocena spekulacyjnego
  ruchu została ograniczona, aby nie wypierała dobrego strzału.
- Przy ukrytym oddziale atak może zostać poprzedzony przygotowaniem pozycji
  pozostałych żołnierzy i overwatch. Strzelec otwierający zachowuje akcję;
  przygotowanie ma limit sześciu poleceń na turę.
- Tylni żołnierze bez osiągalnej linii ostrzału mogą przed ujawnieniem dogonić
  strzelca otwierającego. Ruch musi materialnie skrócić odległość, zachować AP
  i nie zwiększać ocenianego ryzyka; nadal obowiązują kontrole wykrycia i trasy.
- Bezpieczny granat na pojedynczy cel może konkurować ze słabym strzałem,
  jeśli ma duże obrażenia z szansą zabicia albo sprawdzone dobicie sojusznika.

Przycisk Skyranger oznacza wezwanie ewakuacji, jeśli misja na nią pozwala.
Ewakuacja nie oznacza zwycięstwa w Gatecrasherze. Automat korzysta ze strefy
ewakuacji oraz jej wyznaczania zgodnie z dotychczasowymi regułami misji; nie
przerywa sam Gatecrashera tylko dlatego, że walka idzie źle.

Nie każda zdolność gracza ma automatyczny planer. Obsługiwane są skonfigurowane
ataki, leczenie, stabilizacja, przeładowanie, overwatch, hunker, Aid Protocol,
zwykłe granaty Frag/Alien, natywne `Loot` oraz rozpoznane akcje celu i ewakuacji. Pozostałych
zdolności automat nie uruchamia bez rozpoznania sposobu celowania i skutków.
Rejestr pokazuje także dostępne polecenia bez planera, żeby kolejne zmiany
wynikały z konkretnej misji.

Od v15 analizator oddzielnie zapisuje `attempt_verdict`. Do zaliczenia próby
potrzebne są zwycięstwo oraz pewny wynik bieżącej misji większy od zera.
Wynik zero lub ujemny przy zwycięstwie oznacza nieudaną próbę; brak pewnego
końcowego wyniku nie daje potwierdzenia. Oficjalne `outcome` gry pozostaje
osobnym faktem. [Reguła i przykłady](tactics-v15.pl.md).

## Czytelne podsumowanie każdej misji (analizator, bez zmian moda)

`python tools/analyze-mission-log.py <raport.zip> --json <wyniki.json>`
drukuje teraz przy **każdej** sesji osobną nazwę misji, wynik gry oraz
wartość punktową z oznaczeniem wiarygodności:

- `mission points=+N/-N (confirmed, ...)` — końcowe punkty zgodne z
  wymaganiami rejestratora; samo potwierdzenie liczby nie oznacza
  zwycięstwa (np. porażka z dodatnimi punktami).
- `mission points=+N/-N (provisional, ...)` — ostatni zaobserwowany
  wynik lub częściowe porównanie; nie wolno oznaczać próby jako PASS.
- `mission points=unknown (not recorded)` — brak wiarygodnej wartości.
  Nie wylicza się wyniku z `score_delta` ani z maksymalnej puli gry.

W JSON pojawia się `sessions[].mission_points` z `value`,
`confirmed`, `source` i `status`. Niezmieniony
`attempt_verdict` nadal wymaga `win` oraz pewnych punktów > 0.

W Legacy analizator może odzyskać porażkę po utracie kontekstu zapisu.
Wymaga rozpoczęcia reguł wyzwania oraz zapisu punktacji Legacy, po których
następują błąd celu danej misji, sąsiedni rekord utraty kontekstu,
`EndTacticalGame` tego samego zestawu reguł i `Failed; returning to Entry`.
Dowody muszą pochodzić z jednego pliku i wystąpić przed kolejnym
ładowaniem lub rozpoczęciem bitwy. Pole `outcome_evidence` podaje źródło
`native_legacy_log`, nazwę loga i numery wierszy. Ostatnie zaobserwowane
punkty nadal mają status częściowy, a wynik końcowy pozostaje nieustalony.
[Przypadek Gas Station](https://github.com/HeisenbergC29/autoplay-xcom2/issues/319).

Analizator odróżnia teraz `grenade_preparation.preview_rejections`
i powody odmowy podczas `area_revalidation_rejected` od
`rejected_actions` (rzeczywiste `chosen.accepted=false`).
Takie odrzucenie podglądu **nie jest** wykonanym granatem.

Nowe `end_turn_diagnostics` zlicza żądania, potwierdzenia,
`end_turn_unconfirmed`, potwierdzenia po timeout i źródła dowodu.
Natywne `native_return=False` po którym nastąpiło zgodne
`end_turn_confirmed` traktuje jako **potwierdzone**, nie błąd.
Timeout bez późniejszego dowodu jest nierozstrzygnięty, a nie
równoważny dowiedzionemu odrzuceniu przez silnik.
Powtarzające się rekordy tej samej sesji z backupów ZIP
są deduplikowane po parze `session/seq`.

Ten etap obejmuje jedynie skrypt analityczny i testy Python.
Nie zmienia kodu UnrealScript, AI, punktacji HUD ani
kryteriów akceptacji. Automatyczne testy źródłowe nie są
kompilacją SDK Windows ani próbą w grze.

## Rozkazy, wyniki i dodatkowe obserwacje HP

Po [#386](https://github.com/HeisenbergC29/autoplay-xcom2/issues/386)
każda misja w JSON ma pole `decision_evidence`. W tabeli `decisions` jeden
wiersz odpowiada jednemu numerowi decyzji. Pole `counts` zlicza jej statusy.
Dotychczasowe liczniki przyjętych rozkazów, ruchów, obrażeń i punktów mają
te same definicje. Analizator działa też na starszych raportach.

| Status | Co wiadomo |
| --- | --- |
| `no_recorded_order` | Decyzja bez zapisu wywołania lub odpowiedzi. Sam kandydat nie dowodzi wysłania. |
| `end_turn_requested` | Jest wpis żądania zakończenia tury. Potwierdzenia podaje `end_turn_diagnostics`. |
| `response_unverified` | Widać wywołanie kontrolera, niepełną odpowiedź lub numer decyzji przy utracie kontekstu. Brakuje wiarygodnego wyniku wysłania. |
| `rejected` | W `chosen` zapisano `accepted=False`. |
| `accepted_no_result` | Gra przyjęła rozkaz. Nie znaleziono jednoznacznego wyniku w dostępnej historii. Pole `reason` podaje powód. |
| `matched_result` | Znaleziono zgodny wynik w historii. Może to być również pudło. Wynik ruchu sam w sobie nie potwierdza dotarcia na wybrane pole. |
| `ambiguous` | Konkurencyjne zapisy tej samej decyzji lub sprzeczne informacje o rozkazie. |

Przykładowo w teście ZIP decyzja D1 zawiera rozkaz ruchu z historią 10,
D2 zaczyna się przy 14, a dopiero później pojawiają się wynik z klatki 12
i odpowiedź na D1. Wynik wchodzi do D1, choć przy jego publikacji trwała
już D2. Sprawdzane są sesja, tura, jednostka, akcja, dostępne dane celu
i zakres historii. Przerwania nie potwierdzają wykonania. W starszych
logach zegar decyzji może pochodzić z `phase=decision` lub z pola
`patrol_ambush_state` tej samej decyzji. Jawne `-1` pozostaje niewiadomą.

Lista `unpaired_friendly_result_seqs` wskazuje pozostałe wyniki własnych
jednostek. Mogą to być reakcje lub akcje ręczne. W przypadku Overwatch
`matched_result` dotyczy aktywacji. Rozliczenie strzałów pozostaje w
[overwatch_orders](overwatch-orders.pl.md). Dopiero pełne okno obserwacji
po potwierdzonej aktywacji pozwala zgłosić `no_reaction`. Luka pozostawia
wynik `unconfirmed`, jeśli brakuje dowodu strzału.

### Źródła i ograniczenia

- `controller_traces` zlicza rozpoznane wiersze `Move unit` i `Ability`
  w obrębie zarejestrowanych decyzji. Powiązanie wymaga początku sesji
  w tym samym pliku. Zmiana mapy, nieciągła numeracja albo uszkodzony
  wpis przerywają powiązanie. Ostatnie wywołanie przed urwaniem pliku
  może pozostać bez odpowiedzi. Kopie logu nie powiększają liczników.
- `unexplained_net_hp` zawiera dodatkowe spadki HP wykryte dzięki
  `contact_search_candidate`. Kontroler odczytuje `eStat_HP` podczas
  oceny trasy. Pomiar dotyczy tej jednostki, nawet jeśli wybrano inną
  akcję. Nie wyliczamy HP z oceny ryzyka. Przy nakładającej się zwykłej
  obserwacji straty lub zdarzeniu obrażeń analizator pomija dodatkowe
  zgłoszenie. Leczenie między próbkami może zmniejszyć różnicę netto.
  Przykładowe 7 → 5 oznacza ubytek netto 2 HP z nieustalonego źródła.
  Tej liczby nie należy dodawać do zdarzeń obrażeń.
- `death_notices` wskazuje plik i wiersz komunikatu gry o śmierci osoby
  kontrolowanej przez XCOM. Komunikat nie podaje jej tożsamości ani
  przyczyny. Może opisywać zgon już widoczny w `observed_deaths`.

Próby CLI w `tests/test_mission_evidence_v101.py` korzystają z syntetycznych
logów v98–v101. Obejmują powtórzone kopie, leczenie, opóźnione zdarzenia,
zmianę sesji i przerwaną turę. Zmiana analizatora nie wymaga przebudowy moda.

## Przerwa w odczycie historii od v89

W [#360](https://github.com/HeisenbergC29/autoplay-xcom2/issues/360)
rejestrator zachowuje pierwszą przyczynę przerwy oraz stan w chwili zamykania
sesji. Jeśli gra potwierdzi tę samą bitwę po chwilowym braku danych, szczegóły
trafią do zwykłego `end`. Gdy zamknięcie nastąpi bez potwierdzenia bitwy,
pozostaje `recording_context_lost` z dotychczasowym
`reason=history_or_mission_changed`. Nie powstaje dodatkowe zdarzenie.
Sam limit szczegółów ma nadal własne pole `details_truncated`.

| Wartość `context_first` lub `context_final` | Obserwacja |
|---|---|
| `history_missing` | Brak bieżącego obiektu historii. |
| `recorded_history_missing` | Brak zapamiętanego obiektu historii. |
| `battle_data_missing` | Chwilowo nie można odczytać danych bitwy. |
| `history_changed` | Bieżący obiekt historii jest inny. Rejestrator nie odczytuje z niego danych bitwy. |
| `start_index_changed` | Zmienił się indeks stanu początkowego. |
| `start_frame_changed` | Pod tym samym indeksem początku znajduje się inna klatka. |
| `confirmed_frame_changed` | Zmieniono ostatnią potwierdzoną klatkę. Sesja zostaje trwale odcięta. |
| `frame_unavailable` | Nie udało się potwierdzić referencji do wymaganej klatki. |
| `latent_update` | Odczyt wstrzymano na czas asynchronicznej aktualizacji. |
| `tentative_interrupt` | Ostatnia widoczna klatka to potencjalnie odwracalne przerwanie. |
| `notification_receded` | Widok kończy się przed ostatnim niepotwierdzonym powiadomieniem, przy zachowanej ciągłości. |
| `history_rewound` | Bieżący indeks jest wcześniejszy niż początek nagrania lub ostatnia potwierdzona obserwacja. |
| `recorded_battle_missing` | Przy rozpoczęciu zabrakło prawidłowego identyfikatora bitwy. |
| `battle_id_changed` | Identyfikator bitwy różni się od zapamiętanego. |
| `mission_type_changed` | Zmienił się typ misji. |
| `same_mission` | Przy zamknięciu po przerwie wszystkie warunki zgodności znów były spełnione. |

`context_status=unavailable` oznacza brak danych przy zamknięciu.
`recovered` potwierdza odzyskanie dostępu do tej samej bitwy.
`invalid` oznacza trwałe odrzucenie tożsamości. W tym przypadku analizator
nie przypisze sesji porażki z późniejszych komunikatów silnika, nawet jeśli
nazwa obiektu reguł gry pozostała taka sama. W starszych raportach nadal
obowiązują warunki powiązania niezależnych wpisów natywnych.

| Granica | Przy pierwszym problemie | Przy ostatniej kontroli |
|---|---|---|
| Ostatni potwierdzony indeks tej bitwy | `context_first_valid` | `context_last_valid` |
| Kursor przetworzonych klatek | `context_first_cursor` | `history` |
| Indeks widoczny w bieżącym obiekcie historii | `context_first_observed` | `context_observed` |

Przykładowo kursor 10, ostatnia potwierdzona klatka 32 i bieżący indeks 31
wskazują cofnięcie historii mimo zaległości w odczycie. Po trwałym odrzuceniu
rejestrator zamraża diagnozę. Bieżący indeks może pochodzić z innego świata,
więc nie obliczamy z niego liczby pominiętych klatek. Wartość `-1` oznacza
brak odczytu. W podsumowaniu JSON `recording_context` odpowiada jej `null`.
Pola w tym obiekcie zachowują nazwy z tabeli bez przedrostka `context_`.
Analizator pomija podsumowanie przy niekompletnych lub sprzecznych danych.
Starszy sam wpis o utracie kontekstu nie wystarcza do ustalenia przyczyny.

Weryfikacja w Windows WOTC obejmuje zwykły koniec misji Legacy, powtórne
wczytanie i przejście do innej mapy. Porównaj identyfikatory sesji i jedyny
wpis zamykający każdą z nich, o ile silnik zdążył wywołać zamknięcie.
Wczytanie może zmienić kilka warunków naraz. Diagnoza podaje pierwszą
zaobserwowaną rozbieżność. Samo cofnięcie indeksu nie dowodzi, kto ani co
je wywołało. Ten etap nie odtwarza brakujących obrażeń ani punktów.

## Granica potwierdzonej historii od v99

W [#380](https://github.com/HeisenbergC29/autoplay-xcom2/issues/380) powiadomienie
bez opublikowanych danych i bez przesunięcia kursora zachowuje tylko indeks
pomocniczy. Niezależny odczyt rejestratora albo publikacja danych przez delegata
potwierdza klatkę. Dotyczy to również wpisu z samą zmianą punktów.
Przed wznowieniem muszą zgadzać się obiekt historii, indeks i obiekt początku,
identyfikator bitwy, typ misji i referencja ostatniej potwierdzonej klatki.
Cofnięcie za tę granicę lub kursor kończy zapis także przy różnicy jednej klatki.

Przykład z testu. Rejestrator potwierdził indeks 11, otrzymał puste powiadomienie
12 i ponownie zobaczył 11. Sprawdza tylko dostępne klatki do 11 włącznie.
W pierwszej diagnozie `context_first_notification=12` odróżnia powiadomienie
od `context_first_valid=11` i `context_first_observed=11`. W JSON odpowiada mu
`first_notification`. Brak indeksu to `-1` w logu i `null` w JSON. Starsze
raporty mogą nie mieć tego pola. Po potwierdzeniu tej samej historii można
zapisać kolejne zdarzenia. `recovered` nie potwierdza kompletności strat i punktów.

SDK WOTC w `X2GameRuleset.SubmitGameStateContext_Internal` dopuszcza
usunięcie tymczasowego przerwania po wywołaniu obserwatorów.
`XComGameStateHistory` opisuje drugi widok podczas aktualizacji, a
`X2GameRuleset.Tick` kończy aktualizację przed wyzerowaniem
`BuildingLatentGameState`. Rejestrator pomija odczyt w obu fazach tej pracy
i wstrzymuje publikację przy końcowej klatce `eInterruptionStatus_Interrupt`.
Na końcu misji ponawia próbę co 0,5 s w istniejącym limicie 30 s. Zniszczenie
kontrolera zamyka sesję od razu. SDK potwierdza możliwość takich przejść.
Sam starszy indeks w raporcie nie rozstrzyga przyczyny.

### Sprawdzenie na Windows WOTC

1. Skompiluj wskazany w PR commit i sprawdź rewizję `mission-report-v99`
   na początku nowej sesji. W Legacy Operations uruchom Blast from the Past,
   Gas Station. Włącz F8 przed pierwszą decyzją.
2. Przywołaj ruch z reakcją Overwatch oraz ruch bez reakcji. Doprowadź misję
   do rozstrzygnięcia i poczekaj na podsumowanie. Porównaj z logiem kolejność
   reakcji, późniejszą decyzję, zmianę HP i ostatnią zmianę punktów. Przeanalizuj
   ZIP narzędziem `tools/analyze-mission-log.py`. Sprawdź pojedyncze zamknięcie,
   brak podwójnego wpisu po ponownym użyciu indeksu i brak danych z innej bitwy.
3. Powtórz próbę z ponownym rozpoczęciem misji, a następnie przejdź do kolejnej
   mapy. Sprawdź rozdzielenie sesji. Gdy stary rejestrator zobaczy wymianę
   potwierdzonej klatki, oczekiwane jest `invalid` bez wyniku nowej bitwy.
4. Odnotuj, czy wystąpiło przerwanie lub cofnięcie widoku. Bez takiego śladu
   dana ścieżka pozostaje niezweryfikowana w grze. Testy automatyczne wykonują
   zaadaptowane metody UC z atrapami historii i rzeczywisty analizator ZIP.
   Nie odwzorowują czasu pracy wątków silnika. Osobne zadanie sprawdzi odzyskanie
   wszystkich pominiętych strat i zmian punktów.

## Uzgadnianie strat i zmian punktów od v100

W [#382](https://github.com/HeisenbergC29/autoplay-xcom2/issues/382)
rejestrator odczytuje pominięte zmiany w kolejności klatek, zanim zapisze
bieżące HP oddziału. Robi to po potwierdzeniu tej samej bitwy przy następnym
powiadomieniu, obserwacji okresowej albo ostatniej bezpiecznej obserwacji
wywołanej przez `Finish`. Odczyt HP 4 → 3 → 2 daje dwie straty po 1 HP.
Późniejszy odczyt stanu 2 HP nie powiększa tej sumy. Wcześniejsza strata
odczytana dzięki pustemu powiadomieniu potwierdza tylko klatkę ze stratą.
Puste powiadomienie może zostać wycofane zgodnie z ochroną z v99.

- `ReconciledHistory` oddziela odczyt zmian HP i punktów od kosztowniejszej
  analizy szczegółów trafień. Przy długiej przerwie rejestrator sprawdza
  najwyżej `MaxHistoryFramesPerObserve` najnowszych klatek (domyślnie 128,
  zakres 16–2048). Odczyt szczegółów nadal przesuwa `HistoryCursor` od
  najstarszej zaległej klatki w osobnym oknie o tym samym limicie.
  Ostatni pomiar HP może więc być nowszy niż kursor końcowy.
- `damage_history_gap` z `reason=loss_frame_budget` wskazuje pominięty
  zakres od `history` do `last` włącznie. `loss_frame_missing` wskazuje
  pierwszą niedostępną klatkę w zaakceptowanym zakresie. Podsumowanie
  pozostaje częściowe. Brak sąsiedniej klatki wyklucza potwierdzenie pary HP.
- SDK WOTC udostępnia zmienione obiekty przez `GetGameStateFromHistory`.
  Zmiany punktów mogą pojawić się po zgłoszeniu akcji przez reguły gry.
  Wpis `score_delta` ma klucz złożony z indeksu i identyfikatora obiektu.
  Wcześniejszy odczyt i późniejsze przejście kursora zachowują go raz.
  Kolejna rewizja tego samego obiektu jest osobną obserwacją. Nie wolno
  sumować rewizji ani zgadywać punktów lub sprawcy na podstawie HP.
- Limit wpisów nadal rezerwuje zamknięcie. Utrata świata, wczytanie innej
  bitwy lub brak bezpiecznego odczytu do końca oczekiwania mogą pozostawić
  brakujące dane. Nie wolno wypełniać ich stanem kolejnej misji.

### Próba łączenia zapisów w Windows WOTC

1. Po integracji skompiluj wskazany przez LEAD commit. W Legacy Operations
   uruchom Blast from the Past, Gas Station. Włącz F8 i zapisz wersję
   `mission-report` z początku nowej sesji.
2. Przy wystąpieniu obrażeń okresowych zanotuj HP przed i po działaniu
   efektu oraz widoczną zmianę punktów. Powtórz porównanie dla dwóch osób
   objętych jedną akcją i przy ostatniej stracie przed zakończeniem misji.
   Odnotuj, których sytuacji nie udało się zaobserwować.
3. Zaczekaj na podsumowanie, następnie rozpocznij nową próbę. W ZIP sprawdź
   pojedynczy wpis `unit_loss` na jednostkę i klatkę, niezależne zmiany
   `score_delta`, dane `damage_result` oraz pojedyncze zamknięcie sesji.
   Porównaj HP i ostateczny wynik z ekranem gry. Zgłoś osobno nierozpoznane
   źródła obrażeń i luki w odczycie. Sprawdź, czy kolejna próba ma własne
   identyfikatory i czy jej wynik nie trafił do poprzedniego zapisu.

Testy w `tests/test_mission_reconciliation_v100.py` wykonują zaadaptowane
metody UC i fragmenty `Observe` z kontrolowaną historią oraz rzeczywistą
analizę syntetycznego ZIP. Nie potwierdzają kolejności pracy wątków silnika,
kompilacji WOTC ani wystąpienia danej sytuacji w grze.

## Rozkaz ruchu i odpowiedź gry od v101

W [#384](https://github.com/HeisenbergC29/autoplay-xcom2/issues/384)
wpis `decision` zawiera numer tury gracza (`turn`) i indeks historii
(`history`). Wartość `-1` oznacza brak potwierdzonego odczytu. Decyzja
może zakończyć się przed wysłaniem rozkazu, np. przy braku wizualizatora
ruchu. W takim przypadku nie ma odpowiedzi gry.

Dla wybranego ruchu rejestrator zapamiętuje jednostkę, punkty akcji
(`ap_before`), cel, długość trasy, ocenę, turę i `history_before` przed
wywołaniem `GameStateMoveUnitSingle`. Ten sam zapis obowiązuje dla ruchu
z oceną kontaktu i bez niej. W `chosen` pole `move_response=native_return`
wskazuje, że `accepted` pochodzi z wartości zwróconej przez funkcję gry.
W SDK funkcja grupowa zwraca `true` po wywołaniu `SubmitGameStateContext`.
Potwierdzenie dotarcia na pole wymaga osobnego dowodu z historii.

Jeżeli historia jest chwilowo niedostępna po powrocie funkcji, rejestrator
przechowuje jedną odpowiedź i przy kolejnym potwierdzeniu tej samej bitwy
zapisuje ją z `response_deferred=true`. Pole `seq` podaje kolejność zapisu.
Odpowiedź zachowuje pierwotne `decision` i turę, nawet gdy w międzyczasie
rozpoczęła się następna decyzja. Odczyt nie wysyła ponownie rozkazu.
Opcjonalne podglądy zagrożeń zostawiają jedno miejsce na odpowiedź.
Obowiązuje wspólny limit szczegółów.

Gdy przed wysłaniem nie uda się potwierdzić stanu, rejestrator nie odtwarza
go z późniejszych danych. Jeżeli po wysłaniu zabraknie potwierdzenia bitwy
aż do utraty kontekstu, `recording_context_lost` zachowa numer oczekującej
decyzji w `unverified_move_decision`. Żadna z tych luk nie dowodzi odrzucenia.

### Próba w WOTC na Windows po integracji

1. W Legacy Operations, Blast from the Past, Gas Station włącz autoplay
   klawiszem F8. Zanotuj turę, jednostkę, AP i cel przed ruchem. Uwzględnij
   ruch z oceną kontaktu i bez niej oraz ostatni ruch w turze.
2. W analizie ZIP porównaj te wartości z `decision` i `chosen` w tej samej
   sesji. Sprawdź pojedynczą odpowiedź, a wykonanie zweryfikuj oddzielnie
   w historii. Sprawdź, czy po zmianie tury wciąż widać wcześniejsze AP.
3. Po ponownym rozpoczęciu misji sprawdź rozdzielenie sesji. Odnotuj,
   czy wystąpiło odroczenie odpowiedzi lub utrata kontekstu. Brak takiego
   przypadku pozostawia tę ścieżkę do potwierdzenia w grze.

Testy w `tests/test_move_receipt_v101.py` wykonują fragment kontrolera
i metody rejestratora z kontrolowaną odpowiedzią oraz analizę syntetycznego
ZIP. Symulowane `false` sprawdza obsługę odmowy. Częstotliwość występowania
takiej odpowiedzi w grze pozostaje nieznana.

## Cele środowiskowe od v102

Wpis `environment_target` opisuje obiekt widoczny na liście celów konkretnej
akcji podczas podejmowania decyzji. O wykonaniu rozkazu nadal świadczy `chosen`
i późniejszy wynik w historii. W tej rewizji rozpoznanie obiektu nie dodaje mu
punktów ani nie zmienia celu. Zwykła ścieżka dla celów misji pozostaje osobna.

* `history`, `unit`, `ability_id`, liczony od zera `target_index` i `object_id`
  identyfikują pierwotną ofertę gry. Odczyt wymaga aktualnej listy akcji gracza.
  Dane zostają utrwalone przed rozkazem, a wpis może pojawić się po nim.
  Zmiana pozycji na liście nie uprawnia do podmiany celu. Gdy nie potwierdzono
  publicznej tożsamości, `object_id=0`. Przy braku obiektu na liście skan nie
  tworzy wpisu. Kontrola konkretnej pozycji rozróżnia `missing_slot`
  i `changed_slot`.
* `eligible` oznacza, że sprawdzono właściciela, dostępność akcji, widoczność,
  możliwość wskazania oraz zgodność stanu obiektu z jego reprezentacją na mapie.
  `reason` wyjaśnia odrzucenie lub podstawę prognozy. Cel misji otrzymuje
  `mission_objective`. Zniszczonego obiektu nie można zaliczyć ponownie.
* `hit_chance` pochodzi z bieżącej oferty gry. `damage_min` i `damage_max`
  dotyczą zwykłego trafienia w sam obiekt. SDK w `NormalDamagePreview` może
  podmienić te wartości na obrażenia po zniszczeniu obiektu. Dlatego odczyt
  korzysta bezpośrednio z efektu trafienia. Wartość −1 oznacza brak pomiaru.
* `hp` jest progiem zniszczenia. Dla nieuszkodzonego obiektu próg przejścia
  do stanu uszkodzenia to `damage_threshold`. Wynika z pozostałych HP i 75%
  `total_hp` zgodnie z `XComDestructibleActor`. Dla obiektu kruchego wystarczy
  jeden punkt. Przykładowo przy 8 z 8 HP wynik 1 nie wystarczy, 2–7 uruchamia
  przejście do uszkodzenia, a 8 lub więcej od razu prowadzi do zniszczenia.
  `branch` wskazuje rozpatrywaną listę zdarzeń. Przy zniszczeniu nienaruszonego
  obiektu pierwszeństwo ma istniejąca lista `AnnihilatedEvents`.
* `timing=immediate` oznacza efekt obszarowy przy danym przejściu po trafieniu.
  `delayed` wymaga nowego licznika `DamageOverTime` oraz skutku przy późniejszym
  zniszczeniu. `delay_turns` pochodzi z `NumTurns`, które SDK przekazuje do
  `X2Effect_DelayedDestruction` z aktualizacją na początku tury gracza.
  `event_time` opisuje czas zdarzenia w sekundach, `event_turns` jego odrębne
  pole tur. Niezerowe `event_turns` wymaga dodatkowego potwierdzenia.
* `none` oznacza brak nowego rozpoznanego efektu obszarowego dla jednostek.
  Trafienie już uszkodzonego obiektu bez zniszczenia nie otrzymuje zasługi
  za trwające odliczanie. `uncertain` obejmuje m.in. zakres przecinający próg,
  dodatkowe wyniki trafienia, warunkowe lub wielokrotne efekty i niepełne dane.
  Przykładowo 7–9 przy 8 HP oznacza `partial_destruction`. Sama szansa
  trafienia nie daje wtedy prawdopodobieństwa zniszczenia.
* `x/y/z` określają pole obiektu. `radius_tiles`, `unit_damage`, `shred`
  i granice `min_*` oraz `max_*` opisują znaleziony efekt. Granice pomagają
  wyszukać potencjalne cele. Trafienie konkretnej jednostki, jej ochrona
  i kolejne skutki wymagają osobnego sprawdzenia.

Skan obejmuje do 256 pozycji celów na żołnierza (`slot_limit` przy przekroczeniu)
i 16 wpisów na decyzję. Odczyt ma limit 32 efektów trafienia i 64 zdarzeń
na listę. Priorytet zachowują rozkazy i zakończenie tury. Ostatnie zwykłe
miejsce w rejestrze pozostaje wolne od tych wpisów. Zmiana historii w trakcie
odczytu lub przerwanie rejestracji może spowodować odrzucenie obserwacji.
Brak wpisu nie przesądza o braku możliwości w grze.

### Próba w WOTC na Windows po integracji

1. W Legacy Operations, Blast from the Past, np. na Gas Station, przy wyłączonym
   automacie znaleźć akcję z obiektem otoczenia i trzema wrogami na liście celów.
   Zanotować akcję, HP obiektu, kolejność i podgląd obszaru.
2. Bez zmiany sytuacji włączyć automat. Porównać `environment_target` z ofertą
   tej samej jednostki i akcją z `chosen`. Zweryfikować osobno przypadek celu
   misji i taki, w którym obiektu brak na liście.
3. Przy rzeczywistym trafieniu porównać zmianę HP, przejście stanu, pola objęte
   skutkiem i ewentualny licznik z historią. Sprawdzić również obiekt już
   uszkodzony. Gdy nie doszło do trafienia, pozostawić skutek niepotwierdzony.

`tests/test_environment_target_v102.py` sprawdza metody odczytu, wybór na
syntetycznej liście, zapis i analizę ZIP oraz założenia wynikające z lokalnego
SDK. Weryfikacja natywnej oferty gry pozostaje częścią próby Windows.

## Wybór obiektu otoczenia od v103

Przy widocznych przeciwnikach jednostka poza ukryciem może wybrać obiekt
dostępny w `AvailableTargets` obsługiwanej akcji bojowej. Planner porównuje
tę samą listę z atakami na jednostki. Zachowuje pierwotne indeksy i odrębne
reguły celów misji. Odczyt działa też po wyłączeniu rejestracji, przy pełnym
logu i przy wyłączonym planerze granatów.

### Skąd bierze się ocena

1. Warunkiem jest prognoza `immediate` po zwykłym trafieniu. Odliczanie
   uruchamiane przez uszkodzenie, trwający licznik, częściowe przekroczenie
   progu lub niepewny wynik nie otrzymują punktów. Przyszłe pozycje jednostek
   przy opóźnionym skutku pozostają nieznane.
2. Obserwator wywołuje `GetUnitsInBlastRadius` dla wskazanego zdarzenia.
   SDK deklaruje tę funkcję jako natywną. Jej implementacja jest poza źródłami
   UnrealScript. Mod pomija `PreActivate`, które zapisuje odczyt do stanu gry.
   Sama obecność w granicach `GetBlastExtents` nigdy nie podnosi oceny.
3. Dla każdej unikalnej widocznej jednostki wroga liczą się odporność,
   obrażenia po pancerzu, HP, tarcza, zagrożenie i wartość eliminacji.
   Szansa trafienia dotyczy jednej akcji. Redukcja pancerza po trafieniu
   nie zwiększa obrażeń tego samego trafienia. Model jest oszacowaniem
   i pomija wariant z włączonym `ExplosiveFalloff`.
4. Bazowe 5 punktów z `ScoreDamage` liczy się raz. Koszt ocenia się na kopii
   punktów akcji. Heurystyka daje 12 punktów za akcję darmową, odejmuje 4
   za każdy zużyty punkt akcji powyżej jednego i 8 za każdą dodatkową
   jednostkę amunicji. To wagi planera niezależne od punktacji Legacy.
   Nieznany koszt, m.in. dodatkowe ładunki, wyklucza wybór obiektu.

### Ochrona i ponowne sprawdzenie

Niezależna kontrola chroni jednostki własne, sojuszników, cywilów, cele
misji i łupy na ziemi, w obiektach i przy jednostkach. Uwzględnia obrys
w poziomie, również na innych piętrach, oraz bufor co najmniej jednego pola.
Powiązane obiekty, dalszy efekt obszarowy, zdalne zdarzenie, trwały efekt
pola lub niepewna geometria mogą wykluczyć akcję. Flaga
`bDestroysSurroundingArea` jest domyślnie włączona w SDK. Sama nie dowodzi
kolejnego wybuchu. Skan sprawdza zdarzenia sąsiadów i powiązania aktorów.

Na decyzję przypada do 16 ofert niezależnie od limitu diagnostyki.
Dla jednej oferty granice to 64 wpisy jednostek, 256 stanów efektów,
256 stanów sprawdzanych pod kątem ochrony, 1024 pola i 2048 odczytów
aktorów. Niepełna kontrola wyklucza wybór. Przed wysłaniem rozkazu
kontroler ponownie odczytuje ofertę gry, tożsamość obiektu, jego stan,
koszt, zasięg, jednostki i bezpieczeństwo. Po odrzuceniu wraca do
planowania w kolejnym cyklu. W tym samym stanie historii nie ponawia
próby wyboru obiektu.

`environment_choice` podaje przyczynę przy sprawdzaniu końcowej akcji.
`selected` oznacza zgodę na próbę wykonania. Wynik przyjęcia rozkazu
znajduje się w `chosen.accepted`. `other_action` oznacza inną wybraną
akcję, a np. `protected_or_loot`, `uncertain_chain` i `changed_slot`
wyjaśniają powód rezygnacji. Przy wielu odrzuconych obiektach jest to
ostatni odczytany powód. Dane chronionych jednostek nie trafiają do wpisu.
Gdy dostępne jest porównanie `chosen`, pola `target_score`, `alt_score`,
`alt_kind` i `alt_type` pozwalają zestawić dwie ocenione pozycje tej akcji.

### Próba w WOTC na Windows po integracji

W Blast from the Past, np. na Gas Station, porównać dla tego samego stanu
ręczny podgląd obiektu i trzech wrogów z listą celów, wynikiem porównania
i rzeczywistymi zmianami HP. Powtórzyć dla wyraźnie lepszego bezpośredniego
ataku oraz osobno przy sojuszniku, cywilu, celu misji, łupie i drugim obiekcie
w obszarze. Sprawdzić również uszkodzony obiekt z odliczaniem oraz zachowanie
po zmianie oferty przed rozkazem. Nie zakładać, że za każdym razem wszystkie
trzy jednostki są na liście natywnej. Porównać wybór przy włączonym
i wyłączonym zapisie. Przypadki bez odpowiedniej sytuacji oznaczyć jako
niezaobserwowane.

`tests/test_environment_choice_v103.py` wykonuje metody planera, fragmenty
kontrolera i rejestratora z syntetycznymi odpowiedziami gry. Sprawdza też
lokalne deklaracje SDK. Natywne zachowanie wymaga próby na Windows.

## Ostatnia akcja i skutki w historii od v90

W [#362](https://github.com/HeisenbergC29/autoplay-xcom2/issues/362) rejestrator
po F8 nasłuchuje `OnNewGameStateDelegate` w historii bieżącej bitwy.
W SDK `X2GameRuleset.SubmitGameStateInternal` dodaje stan do historii przed
`OnGameStateSubmitted`. Procedury `XComGameState_LadderProgress` mogą
później zgłosić osobne stany z punktami za ranę lub stratę żołnierza.
Od v99 rejestrator sprawdza, czy powiadomienie pozwala odczytać trwałą zmianę.
W tym miejscu mod nie uruchamia kolejnej decyzji ani odczytu punktacji końcowej.

Rejestrator sprawdza zgodność z v89, referencję stanu początkowego oraz
tożsamość bieżącej klatki w historii. Inny obiekt pod tym samym indeksem
początku powoduje trwałe `start_frame_changed`. Powtórzenie powiadomienia,
obca klatka i stan sprzed F8 nie dodają szczegółów. Odczyt stanu bez
poprzedniej klatki nie potwierdza zmiany HP.

- `unit_loss` zapisuje dwie wartości HP i tarczy własnej jednostki,
  identyfikator, turę i indeks historii. Zgon wymaga wcześniejszego
  `IsAlive()`, a następnie `IsDead()` i braku `IsAlive()`. Samo 0 HP,
  utrata przytomności lub wpis punktowy nie wystarczają.
- Po stracie, nowym trafieniu lub akcji przeciwnika wymierzonej w oddział
  rejestrator wcześniej przetwarza wyniki tym samym kursorem co przy odczycie
  okresowym. Robi to też po zmianie danych bitwy z ustalonym zwycięzcą.
  Nadal obowiązują limity klatek i szczegółów oraz reguły widoczności źródła.
  Samo powiadomienie nie zamyka sesji.
- `score_delta` zachowuje każdą parę `history` i `score_id` raz, także gdy
  punkty pojawiły się później. Odczyt samych punktów nie przesuwa kursora
  wyników. Rewizje jednego obiektu mogą zastępować wcześniejsze wartości.
  Pozostają w `game_scoring.official.score_events`. Reguły klasyfikacji
  wyniku i końcowej punktacji Legacy pozostają bez zmian.
- W JSON `committed_unit_losses` zawiera zgodne obserwacje. Pola
  `observed_hp_loss` i `observed_deaths` obejmują też zwykłe odczyty
  oddziału. Trafienie za 5 przy ostatnim 1 HP daje ubytek 1 HP. Kilka
  trafień w tej samej klatce może mieć tylko jedną wspólną parę pomiarów.
  Brak dowodu na źródło pozostaje w `unattributed_damage`. Poprzedni
  atak ani widoczność wykonawcy innej akcji nie wyjaśniają tej straty.

Próba w Windows WOTC po integracji kolejki powinna objąć następujące kroki.

1. Skompiluj mod i sprawdź w logu znacznik bieżącej wersji. Włącz F8
   w misji Legacy i zachowaj raport także po przegranej.
2. Przy utracie kolejnego żołnierza porównaj HP i zgon na ekranie z
   `unit_loss`, `damage_result` i `result` według jednostki oraz historii.
   Sprawdź również chybienie, wspólne trafienie kilku celów i ponowny odczyt
   drużyny. Porównaj punkty z rzeczywistym rozliczeniem.
3. Po wczytaniu lub przejściu na inną mapę sprawdź granice zapisane przez v89
   oraz brak wpisów z późniejszej bitwy w poprzedniej sesji. Przy limicie
   wpisów zachowaj informację o brakach. Gdy silnik nie dostarczył klatki
   w obserwowanej historii, tego zdarzenia nie można odtworzyć z samego HP.

## Wybuch obiektu i zdarzenie inicjujące od v91

[#364](https://github.com/HeisenbergC29/autoplay-xcom2/issues/364) rozdziela
trzy pytania. Który wpis opisuje obrażenia żołnierza? Co wybuchło? Która
akcja zniszczyła obiekt? Każdy krok wymaga osobnego dowodu.

1. `DamageResult.Context` wskazuje klatkę trafienia. Rejestrator sprawdza
   do 64 zdarzeń w tej klatce. Wśród zdarzeń radialnych z `bDamagesUnits`
   wybiera po referencji do zdarzenia (`event_ref`) lub do obiektu
   (`object_ref`). Słabsze powiązanie `target_ref` wymaga pojedynczego
   zgodnego zdarzenia, jednego trafienia w tę jednostkę, właściwego celu,
   zgodnego typu obrażeń i braku sprzeczności źródła.
2. W SDK `XComGameState_EnvironmentDamage` rozróżnia bezpośrednie źródło
   `DamageSource` i przyczynę `DamageCause`. Gdy identyfikator obiektu
   jest znany, ale jego stan zniknął z chwili trafienia, można odczytać go
   z potwierdzonej zmiany w stanie nadrzędnym. Nadal trzeba potwierdzić
   widoczność obiektu w chwili wybuchu lub w poprzedniej klatce.
3. `X2GameRuleset.SubmitGameStateInternal` może ustawić `ParentGameState`
   przy zagnieżdżonym zatwierdzeniu. Rejestrator sprawdza wyłącznie tę
   bezpośrednią referencję. Lokalny limit wynosi osiem indeksów historii.
   Wszystkie klatki od stanu przed zniszczeniem muszą być dostępne w tej samej
   bitwie, a samo zniszczenie musi nastąpić po F8. Wymagane są zgodność
   identyfikatora obiektu i jego `ActorId`, przejście wytrzymałości
   z wartości dodatniej do zera oraz jedno zdarzenie wskazujące ten obiekt.
   Sprawdzenie korzysta z `DamageTarget` lub natywnego
   `IsAffectedDestructibleActor` i obejmuje do 64 zdarzeń nadrzędnych.
4. Wykonawca i referencja zdolności muszą pochodzić z rozstrzygniętej
   akcji zgodnej ze zdarzeniem zniszczenia. Przykładowo efekt obrażeń
   stożkowych może uszkodzić otoczenie, ale sama nazwa zdolności, bliskość
   lub kolejność wpisów nie wystarczą. Odczyt akcji wymaga uprawnienia
   do obserwacji wykonawcy zarówno przy akcji, jak i przy wybuchu.
   Sprzeczne przyczyny pozostają nieustalone.

W `unattributed_damage.environmental_damage` identyfikator wybuchu
`environment_event` jest oddzielony od `environment_trigger_event`
w klatce `environment_trigger_history`. Przy potwierdzeniu akcji dochodzą
`environment_trigger_ability` i `environment_trigger_ability_id`.
Samodzielny publiczny `DamageCause` może potwierdzić jednostkę bez wskazania
akcji. Przy znanym obiekcie i braku wykonawcy podsumowanie tekstowe
osobno podaje liczbę wybuchów z nieustalonym inicjatorem.
Nadal obowiązuje pojedynczy klucz trafienia i jeden pomiar HP na cel
w klatce zgodnie z #362.

| Wartość `environment_link` | Czego zabrakło |
|---|---|
| `no_radial_event` | W stanie trafienia zabrakło zdarzenia radialnego. |
| `no_unit_event` | Żadne zdarzenie radialne nie miało flagi obrażeń jednostek. |
| `object_missing` | Nie udało się potwierdzić stanu obiektu będącego źródłem. |
| `reference_mismatch` | Referencje zdarzenia, źródła lub celu są sprzeczne. |
| `ambiguous` | Pozostało kilka możliwości. |
| `candidate` | Obiekt jest możliwy, ale brak dostatecznego powiązania z trafieniem. |
| `hidden_object` | Nie potwierdzono widoczności obiektu. |
| `entry_budget` | Przekroczono limit zdarzeń w klatce wybuchu. |
| `unmatched` | Brak wiarygodnego kontekstu lub starszy zapis bez dokładniejszej diagnozy. |

### Wybuch bez flagi obrażeń jednostek (#460)

Do v133 wpis `environment_link=no_unit_event` pomijał szczegóły wszystkich
zdarzeń radialnych bez `bDamagesUnits`. Taki zapis nie wyklucza wybuchu.
W Gas Station v125 dwa wyniki `Explosion` z historii 210 i 351 pozostają
bez ustalonego obiektu i wykonawcy. Oba wskazywały po 6 punktów obrażeń
nominalnych, a obserwowane zmiany HP wyniosły 3 → 0 i 2 → 1.

W SDK `XComGameState_Unit.TakeDamage` zapisuje w wyniku dane efektu
i kontekst stanu gry. Zdarzenie środowiskowe ma osobne pola celu
(`DamageTarget`), bezpośredniego źródła (`DamageSource`) i inicjatora
(`DamageCause`). Flagi `bRadialDamage` i `bDamagesUnits` są odrębne.
Kod UnrealScript nie pokazuje, kiedy natywne `NativePreActivateResponse`
ustawia flagi. Pierwsze źródło wybrane do wizualizacji w
`XComGameStateContext_AreaDamage` ani sąsiednia akcja nie dowodzą,
kto spowodował utratę HP.

Od `mission-report-v134` przy `environment_link=no_unit_event` dodatkowe
pole `radial_trace` opisuje dane z zatwierdzonej klatki wyniku. Wszystkie
pola trafiają do tego samego `damage_result`. Nadal występuje jeden
`damage_key` na wynik. Analizator zachowuje dotychczasową kategorię braku
ustalonego źródła. Ślad można odczytać w surowym wpisie raportu oraz
w podsumowaniu obrażeń środowiskowych.

| `radial_trace` | Co ustalił rejestrator |
|---|---|
| `event_ref` | Źródło efektu wskazuje dokładnie zdarzenie radialne. |
| `object_ref` | Źródło efektu wskazuje obiekt z pola `DamageSource` jednego zdarzenia. |
| `target_type` | Brak źródła efektu. Zgadzają się jawny cel zdarzenia i typ obrażeń. |
| `same_frame` | Brak źródła efektu i jawnego celu zdarzenia. Zgadza się typ obrażeń w tej samej klatce. |
| `ambiguous` | Kilka zdarzeń pasuje do wskazania albo brak pojedynczego, kompletnego wyniku dla celu. |
| `reference_mismatch` | Dane źródła, celu, identyfikatorów lub typu są sprzeczne. |
| `history_gap` | Brakuje wiarygodnej poprzedniej klatki lub własnej jednostki w tej klatce. |
| `incomplete` | Brakuje identyfikatora zdarzenia, jego źródła lub danych typu obrażeń. |
| `object_missing` | Nie potwierdzono tożsamości i nazwy zniszczalnego obiektu w historii. |
| `hidden_object` | Nie potwierdzono widoczności obiektu przez własną jednostkę. |

Tylko pierwsze cztery warianty zawierają `radial_event`, `radial_object`
i `radial_object_name`. Wymagają pojedynczego wyniku, zgodnego typu
i widoczności obiektu w klatce trafienia albo bezpośrednio przed nią.
Jeśli źródło efektu jest zerowe, każde dodatkowe zdarzenie radialne
powoduje niejednoznaczność, nawet gdy drugi obiekt był niewidoczny.
Po przekroczeniu 64 zdarzeń środowiskowych pozostaje samo
`environment_link=entry_budget`. Zdarzenia z `bDamagesUnits` nadal
podlegają dotychczasowym regułom. Nowy ślad nie potwierdza przyczyny
utraty HP, inicjatora ani zdolności i nie wpływa na wybór akcji.

### Możliwy związek z obiektem w raporcie (#462, #464)

W JSON każdy wynik w `unattributed_damage.environmental_damage` pochodzi
z uzgodnionego wpisu dla jednego `damage_key`. Przy `no_unit_event`
analizator pozostawia przyczynę `no_unit_affecting_blast` i nadal liczy
źródło jako nieustalone. Pola `environment_object`, `environment_event`,
`environment_cause`, `source` i `ability` pozostają puste. Sąsiedni atak,
również chybiony, nie wskazuje wykonawcy wybuchu.

* `radial_trace` podaje rodzaj dowodu z tabeli albo przyczynę braku
  ustalenia. W starym wpisie bez śladu analizator pomija to pole.
* `possible_environment` może wystąpić tylko przy pierwszych czterech
  wariantach z tabeli. Zawiera `event`, `object` i `object_name`.
  Cel, zdarzenie i obiekt muszą mieć różne dodatnie identyfikatory
  całkowite. Wymagane są nazwa, pojedynczy wynik i spójne dane źródła.
  Przy `source=0` obie referencje wymagają pary `unseen_other` i `masked`,
  a pozostałe dwa warianty pary `unattributed` i `missing`.
* `conflicting_copies` oznacza spór o ślad w kopiach jednego wyniku
  o różnych numerach `seq`. Analizator zachowuje zgodny pomiar raz.
  `invalid` oznacza nieznany status lub niespójny dowód. W obu przypadkach
  pomija `possible_environment`. Surowe wpisy w `records` pozostają bez zmian.
  Dwie wersje tego samego `seq` z różnymi typami identyfikatora, np. `51`
  i `51.0`, trafiają do `malformed_records` jako konflikt. Analizator
  wyłącza ten numer z rozliczenia obrażeń niezależnie od kolejności plików.
  Jeśli pod innym numerem w tej samej sesji pozostał poprawny wpis
  z tym samym `damage_key`, sprzeczny ślad z odrzuconych kopii nadal
  blokuje wskazanie obiektu. Wynik zachowuje `conflicting_copies`
  i pomiar HP z poprawnego wpisu. Same odrzucone kopie nie tworzą wyniku
  ani nie wpływają na inne trafienia lub sesje.

W tekście wiersz `Environmental damage` odróżnia możliwy obiekt
(`possible object`) od potwierdzonego (`object`). Przy obu rodzajach
wybuchu obok wartości nominalnej `native_hp_damage` można odczytać
zmierzony ubytek `hp_loss` jako `measured HP loss`. Przy braku pomiaru
JSON zwraca `null`, a wiersz tekstowy pomija ubytek. Zmierzona zmiana
z 3 do 3 HP daje zero. Późniejsze wykrwawienie jest osobnym zdarzeniem.

### Próba w Windows WOTC po integracji

1. Po kompilacji sprawdź wersję rejestratora i włącz F8 w misji Legacy.
   Zachowaj raport, jeśli obserwowana akcja uszkodzi równocześnie jednostkę
   i obiekt, który następnie wybuchnie.
2. Porównaj zmianę HP po ataku i po wybuchu z `damage_key`, `unit_loss`
   oraz obiema klatkami. Sprawdź, czy ubytek policzono raz i czy obiekt
   i wykonawca zgadzają się z obserwacją.
3. Przy sąsiadujących eksplozjach, utracie widoczności lub wczytaniu
   sprawdź brak przypisania na podstawie samego czasu. Jeżeli gra pominęła
   referencję, zachowaj dokładną przyczynę braku ustalenia.
4. W Blast from the Past na Dowódcy sprawdź wybuch obiektu obok żołnierza,
   również po chybionym ataku. Przy braku flagi odczytaj `radial_trace`
   przy tym samym `damage_key` w JSON i porównaj z opisem `radial evidence`
   w tekście. Porównaj widoczność obiektu i zmianę HP z klatką trafienia.
   Sprawdź, czy atak i wybuch nie dublują straty
   oraz czy sama kolejność akcji nie przypisała wykonawcy wybuchu.

`XComDestructibleActor_Action_RadialDamage` wykonuje część pracy natywnie.
SDK nie gwarantuje obecności kompletu referencji dla każdego wybuchu.
Testy syntetyczne sprawdzają rozpoznawanie dostępnych danych.
Ocena ryzyka wejścia na pole jest osobnym zadaniem.

## Zbudowanie i pierwsza próba

1. Pobierz zatwierdzone źródła v20, rozpakuj je i zbuduj jak poprzednio na zachowanym
   SDK WOTC. Bez `-BuildBase`, jeśli pakiety bazowe są już przygotowane.
2. Zainstaluj nowy `dist\AutoplayXCom2.zip` i uruchom grę ponownie. Stara paczka
   z `release` nie zawiera rejestratora.
3. Wczytaj osobny zapis Gatecrashera na Commanderze albo Legendzie. Włącz
   autoplay. Rejestr rozpoczyna się przy pierwszym włączeniu i obejmuje też tury
   przeciwnika oraz późniejsze ręczne działania po zatrzymaniu autoplaya.
4. Po wyniku misji zbierz raport **przed ponownym uruchomieniem gry**, ponieważ
   następne uruchomienie zmienia pliki logów.

## Jak zebrać raport po misji

Możesz wcześniej usunąć pobrane źródła — skrypt jest instalowany razem z modem.
Otwórz w Eksploratorze folder:

```text
<SteamLibrary>\steamapps\common\XCOM 2\XCom2-WarOfTheChosen\XComGame\Mods\AutoplayXCom2\Diagnostics
```

Wpisz `powershell` w pasku adresu i naciśnij Enter. W otwartym oknie uruchom:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\Collect-MissionRecording.ps1'
```

Skrypt poda ścieżkę do nowego ZIP-a w:

```text
<Dokumenty>\AutoplayXCom2-Reports\
```

Załącz ten ZIP do rozmowy i dopisz poziom trudności, wynik, straty oraz czy
wydawałeś rozkazy ręcznie. Skrypt kopiuje `Launch.log` i do trzech najnowszych
kopii logu; nie zmienia ich i niczego nie wysyła samodzielnie.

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

Jeśli zachowałeś źródła, odpowiednikiem jest uruchomienie z ich katalogu:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\tools\collect-mission-recording.ps1'
```

Możesz opcjonalnie dołączyć konkretny zapis taktyczny sprzed złej decyzji:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\Collect-MissionRecording.ps1' -SavePath 'D:\Zapisy\PrzedDecyzja.XComSave'
```

Zapis jest dołączany wyłącznie po podaniu `-SavePath`. Skrypt nie zbiera gry
ani SDK. W przypadku innej lokalizacji Dokumentów można podać `-LogDirectory`.

## Zawartość i ograniczenia rejestru

Wpisy `APXREC` zawierają identyfikator sesji, turę i zespół wykonujący ruch,
pozycje i stan własnego oddziału, kontakty widoczne dla gracza, dostępność
zdolności, najlepsze kandydatury z każdego planera, wybraną akcję i ocenę,
podgląd trafienia i surowych obrażeń oraz rzeczywiste wyniki akcji z historii.
Śledzone są także pauzy, odrzucenie rozkazu i koniec obserwacji.
Rewizja `mission-report-v4` dodaje znaczniki `ambush_setup` i `ambush_opening`.
Podsumowania `grenade_scan` rozróżniają dopuszczone i odrzucone okazje na
pojedynczy cel (`single_opportunities`, `single_rejected`) oraz ostatnie minimalne
i maksymalne obrażenia, HP celu i ocenę dostępnego zwykłego strzału. Liczniki
dotyczą sprawdzanych punktów w kolejnych decyzjach, a nie liczby rzuconych granatów.

Rewizja `mission-report-v5` dodaje `area_target_preview` dla wybranego granatu:
identyfikatory znanych celów, HP/tarcze i przewidywane obrażenia surowe oraz po
pancerzu. Główny cel granatu ma prawidłowo ID 0; opis trafionych jednostek znajduje
się w tych osobnych wpisach. `chosen` zapisuje także punkt celowania i lądowania.
Podgląd poprzedza aktywację, a faktyczne przyjęcie i obrażenia potwierdzają dopiero
`chosen.accepted` i późniejsze `result_target`. Pola `last_single_*` opisują ostatni
sprawdzany punkt skanu, który może być inny od wybranego.

Dla wybranego ruchu `move_threat_preview` pokazuje geometryczną osłonę
obecnej/docelowej pozycji względem każdego widocznego wroga oraz LOS. Pola
`current_default_view` i `destination_default_view` opisują widoczność z domyślnej
pozycji strzelca, bez wychylania. Używane zapytanie o LOS nie wypełnia natywnego
`TargetCover`; osłona jest liczona osobnym `GetCoverTypeForTarget`. Listy podglądów
mają limit 64 wpisów na akcję i nie są emitowane dla każdej propozycji ruchu.
Dane nie obejmują ukrytych kontaktów ani przyszłego ruchu przeciwnika.

Od `mission-report-v6` `move_threat_preview` zawiera też `enemy_template`,
`melee_only`, `current_distance`, `destination_distance`, `current_threat_risk`
i `destination_threat_risk`. Ryzyko jest wkładem pojedynczego widocznego wroga
z tej samej funkcji, której używa planer, przed łączeniem zagrożeń i mnożnikiem
zdrowia. Wartości nie są procentem trafienia ani prognozą obrażeń. Przeciwnik
wręcz może mieć wkład zero przez obecną granicę dystansu 12 pól; sam wpis osłony
nie oznacza, że chroni ona przed jego atakiem. Wycenę Aid Protocol, hunker
i overwatch ujednolicono z ruchem w zakresie przeszkód zasłaniających ostrzał.

Od `mission-report-v7` kandydaci i wybrane ruchy zawierają `best_attack_now`,
`best_attack_after_move_ap` oraz `potential_attack_loss`. To najlepsze oceny
obecnie legalnych, bezpiecznych ataków dystansowych przed ruchem i przy AP
pozostałych po niebieskim ruchu. Porównanie używa bieżących celów i pozycji,
bez przewidywania nowej widoczności, zasięgu lub trafienia. Dodatnia różnica
obniża ocenę zwykłego ruchu bojowego; zachowano wyjątek awaryjnego odwrotu
rannego żołnierza. Pole `potential_attack_loss` opisuje potencjalną utratę,
więc także przy ewakuacji i ruchu poza walką nie oznacza automatycznie kary
zastosowanej do końcowego wyniku ruchu. Szarże muszą ponadto przejść te same
kontrole znanego terenu, wsparcia, wysokości i bezpiecznej trasy co zwykły ruch.

Od `mission-report-v8` ataki zapisują `known_released_allies` i
`known_linked_enemies`: znane widoczne jednostki powiązane aktywnym efektem
z celem ataku. Liczniki opisują możliwe skutki jego śmierci, nie gwarantowany
wynik, natychmiastowy strzał odzyskanej jednostki ani zastosowaną premię
w każdej zdolności wielocelowej.

`move_threat_preview.melee_threat_reach` podaje rozpoznany możliwy zasięg
ruchu i ataku wręcz w polach. `-1` oznacza model nieobsługiwany. Wewnątrz
rozpoznanego obszaru ryzyko pozostaje wysokie; jest to oszacowanie bez
przyszłej trasy, ścian i decyzji wroga. Zasięgi są wyliczane raz na widoczny
kontakt w danym przeszukiwaniu ruchu, bez globalnej pamięci między decyzjami.

W `grenade_scan` dodano `pair_offset_centers` oraz
`blast_blocker_kind/id/class/geometry`, `blast_blocker_radial/children/surrounding`
i `blast_safe_radius_units`. Rozdziela to rzeczywistą bliskość chronionego
obiektu od braku interfejsu/pustej geometrii oraz różne rodzaje propagacji
zniszczeń. Dane szczegółowe dotyczą ostatniej blokady bezpieczeństwa w skanie,
a niekoniecznie wybranego punktu. Tożsamość i właściwości niewidocznych obiektów
pozostają zredagowane. [Interpretacja i granice v8](tactics-v8.pl.md).

Od `mission-report-v9` wpisy `rescue_candidate` i `loot_candidate` wskazują,
że propozycja ruchu ratunkowego lub po łup została w danej chwili najlepszym
planem. Nie są jeszcze potwierdzeniem wykonania: ostateczny wybór opisuje
`chosen`, a wynik zwykłe rekordy historii. `ability.handler=loot` rozpoznaje
obsługiwane natywne zbieranie przedmiotów.

Własne jednostki mają dodatkowo `bleeding_turns_remaining`, `score_eligible`,
`highest_hp`, `lowest_hp`, `unconscious` i `ladder_killed_scored`. Te pola
pozwalają odróżnić pierwszą ranę od kolejnych trafień i wyłączenie od śmierci.
`result` oraz `result_target` zapisują turę właściwej klatki historii oraz stan
celu po zdarzeniu, w tym `target_alive_after`, `target_incapacitated_after`
i `target_bleeding_out_after`. Samo HP równe zero nie dowodzi zabicia przeciwnika.

Zdarzenia punktacji:

- `hud_score` (od v11) — dokładny tekst wyświetlony nad przyciskiem, np.
  `~5200/—` albo `1200/—`. Zapis powstaje przy zmianie wartości, tylko podczas
  istniejącej rejestracji. Nie jest zdarzeniem przyznania punktów; tylda
  nadal oznacza częściową ocenę porównawczą.
- `game_score` — oficjalny odczyt `cumulative_score` z `legacy_runtime`,
  identyfikator drabinki i etapu, klatka historii oraz faza `start`, `observe`
  lub `finish`. Odczyt powstaje tylko wtedy, gdy stan drabinki nadal odpowiada
  rejestrowanej misji.
- `score_delta` — zaobserwowana rewizja natywnego `XComGameState_ChallengeScore`.
  `added_points`, `ladder_bonus` i `scoring_type` zachowują informację gry;
  analizator nie sumuje ich jako zamiennika oficjalnego wyniku.
- `score_rule` — parametry odczytane przez natywne gettery punktacji w Legacy:
  `kind=enemy`, `objective`, `soldier` lub `time`. Reguła przeciwnika pochodzi
  z widocznego podglądu, a reguła celu z jawnego zaliczenia. Powtarzające się
  identyczne reguły nie są ponownie emitowane. Analizator zachowuje je wraz
  ze startowymi tabelami gry w `native_rules_observed`.
- `scoring_coverage` — zakres obserwacji; obecnie `complete=false`, ponieważ
  uruchomienie F8 nie dowodzi rejestracji od początku misji.
- `objective_completed` — jawne zdarzenie zaliczenia pozycji listy celów,
  stabilny identyfikator i tura. Zwycięstwo nie zastępuje zdarzeń celów pobocznych.
- `civilian_rescued` — jawne zdarzenie ratunku przez własnego żołnierza.
  Tożsamość niewidocznego cywila pozostaje zredagowana.

Analiza dodaje `game_scoring` do każdej sesji. `official` zawiera rzeczywisty
odczyt gry, gdy był dostępny; `recording_delta` to różnica z okresu rejestracji
od F8, a nie dowód punktów za całą misję. `comparison` stosuje stały profil
`wotc_legacy_observed_v2`, opisany wraz z pochodzeniem parametrów w
`tools/legacy-score-rules.json`. V1 pozostaje w `tools/legacy-score-rules-v1.json`;
wyników różnych profili nie porównujemy wprost. Przy brakach zwraca `status=partial`,
`observed_subtotal` i listę `missing_components`; `total` pozostaje nieznany.
Składniki natywne pozostawione poza zakresem wspólnego profilu opisuje osobna
lista `excluded_native_components`. Nie uzupełniamy brakujących celów,
pochodzenia wrogów lub końcowych premii domysłami. Starsze raporty v8 także
otrzymują analizę, lecz nie zyskują przez to danych, których nie rejestrowały.
[Reguły i ograniczenia punktacji](tactics-v9.pl.md).

Użytkownik uznaje wynik naliczony przez mod za oficjalny, jeśli naliczanie
jest zgodne z Legacy. To wymaga sprawdzenia reguł, a pewna suma końcowa
także kompletności zdarzeń; samo pochodzenie z moda nie dyskwalifikuje wyniku.
Obecny schemat `official` opisuje odczyty natywne, a `comparison` nadal
używa profilu v2 z udokumentowanymi różnicami. `complete_for_comparison_convention`
nie jest dowodem pełnego parytetu z Legacy. Nie reinterpretujemy przez to
starych JSON-ów ani nie zdejmujemy `partial` z istniejących szacunków.
[Aktualna zasada oficjalności i zakres brakującej zgodności](scoring-policy.pl.md).

Podgląd nie przewiduje ukrytego losowania. Zniknięcie przeciwnika z pola widzenia
nie jest uznawane za zabicie. Brak końcowego wpisu albo osiągnięcie limitu
oznacza niepełne dane, a nie domyślnie wygraną lub przegraną. Rejestr nie
wykorzystuje ukrytych pozycji do wybierania akcji.

Do lokalnego podsumowania na komputerze z Pythonem służy:

```powershell
python .\tools\analyze-mission-log.py 'D:\Raporty\AutoplayXCom2-raport.zip' --json 'D:\Raporty\analiza.json'
```

Domyślnie analizator czyta wszystkie logi z ZIP-a. Opcja `--launch-only`
wybiera bieżący `Logs/Launch.log`, a `--log-entry` pozwala wskazać konkretną
kopię po pełnej ścieżce z archiwum. Obie opcje zachowują wszystkie sesje
z wybranego pliku. Podaj tylko jedną z nich i nową nazwę wyniku.

```powershell
python .\tools\analyze-mission-log.py raport.zip --launch-only --json biezacy.json
python .\tools\analyze-mission-log.py raport.zip --log-entry 'Logs/Launch-backup-a.log' --json kopia.json
python .\tools\analyze-mission-log.py 'D:\Raporty\Launch-backup-a.log' --json osobny.json
```

Jeżeli łącznie jest za dużo rekordów APXREC, wybierz log mieszczący się
w limicie. Jeżeli przekroczony jest **rozmiar ZIP-a po rozpakowaniu**,
każda opcja ZIP sprawdza tę samą sumę. Użyj trzeciego polecenia z oryginalnym
logiem lub samą kopią zapisaną osobno. Zachowaj też pozostałe pliki,
bo mogą zawierać inne misje. [Limity, zakres wyniku i przykład](experiment-500-log-selection.pl.md).

Ustawienia w `Config\XComAutoplayXCom2.ini`:

```ini
[AutoplayXCom2.APX_Controller]
EnableMissionRecording=true
RecordCandidateScores=true
RecordingInterval=1.0
ContactMemoryTurns=2
ContactSearchDistance=4.0
CoordinateConcealedAmbush=true

[AutoplayXCom2.APX_SquadPlanner]
MaxCandidateTiles=64
MaxPreparationActionsPerTurn=6

[AutoplayXCom2.APX_MissionRecorder]
MaxRecords=20000
MaxHistoryFramesPerObserve=128
```

Zmiany wprowadzaj przy zamkniętej grze. Raport pozwala analizować decyzje,
ale nie potwierdza, że nowa wersja wygrywa misję. Kompilacja Windows i rzeczywisty
Gatecrasher nadal wymagają sprawdzenia w grze.

Od `mission-report-v11` znany natywny wynik i nieznane maksimum dają
`aktualne/—`. W misji bez natywnej punktacji licznik porównawczy daje
`~wartość/—`. Pojedyncze „—” oznacza brak dostępnego odczytu w trybie gry
prowadzącej punktację, np. bez pewnego stanu początkowego Legacy.
[Wyjaśnienie na raporcie SabotageCC](report-2026-11-03-v10-sabotage.pl.md).

Od `mission-report-v12` ocena porównawcza zaczyna od zera. Kara za pierwszą
ranę i potwierdzoną stratę jest odejmowana od tej bazy; nie ma początkowej
premii 6000 ani zakładanych premii końcowych. Stare `hud_score` z v11 zachowuje
oryginalny tekst v1, podczas gdy nowa analiza może obliczyć osobny wynik v2.
[Raport potwierdzający źródło przesunięcia](report-2026-11-03-v11-score.pl.md).

Od v12 wpis `hud_score` z oceną porównawczą zawiera też
`comparison_profile=wotc_legacy_observed_v2`. Historyczne odczyty v11
pochodzą z profilu v1; nie należy porównywać ich liczbowo z v2 bez
ponownego przeliczenia tych samych zdarzeń.

Od `mission-report-v13` wpis `enemy_knowledge` opisuje rozpoznane dane
widocznego kontaktu użyte przez nowy model. `move_threat_preview` pozwala
zestawić zastosowaną wagę z osłoną, LOS i rozpoznanym zasięgiem melee.
Dane opisują potencjał broni i zdolności, nie gotowość ataku ani decyzję AI.
Wagi są heurystyką planera; nie są trafieniem, obrażeniami z losowania ani
punktacją misji. [Zakres i ograniczenia](enemy-knowledge-v13.pl.md).

Od `mission-report-v13` `enemy_knowledge` zapisuje wyłącznie aktualnie
widocznych przeciwników: `primary_weapon`, `weapon_mean_damage`, bieżące
`aim`, `mobility`, `armor`, bazowe pola `base_*` załadowanego szablonu,
`robotic`, `tech_vulnerable`, `immune_types`, `threat_weight`, `target_threat`,
`capabilities` i `melee_counter_possible`. Maska zdolności: kontrola 1,
obszar 2, wsparcie 4. Są to parametry i potencjalne zdolności, bez odczytu
bieżących AP, amunicji, cooldownu i zamiaru AI. `move_threat_preview` zapisuje
wagę używaną dla obu ocenianych pozycji. [Interpretacja v13](enemy-knowledge-v13.pl.md).

Od `mission-report-v14` `move_threat_preview` dodaje `marked_aim_bonus`
i `target_status_weight`. Opisują aktywny, jawny efekt Marked na własnym
żołnierzu oraz jego ograniczoną wagę w ocenie otrzymywanego zagrożenia.
Przy przekazanej konfiguracji wartości wynoszą 10 i 1,1; bez oznaczenia 0 i 1.
Ta sama waga dotyczy pozycji bieżącej i docelowej oraz ocen obrony korzystających
ze wspólnego ryzyka. Nie jest natywną szansą trafienia ani dodatkową karą punktową.
Katalog poza grą zawiera osobne `config_values` i `configuration_audit`;
nie rozszerza to logu o niewidocznych przeciwników.
[Źródła, zakres i ograniczenia v14](config-knowledge-v14.pl.md).


Od `mission-report-v15` wpisy własnych jednostek dodają `poisoned`,
`poison_cloud` i `poison_cloud_harmful`. Rozdzielają status żołnierza od
publicznej chmury na jego polu; istniejący status nie jest odpornością.
Podgląd ruchu dodaje `current_poison_cloud`, `destination_poison_cloud`
i `needs_poison_escape`.

Ruch z prognozą podstawowego strzału zapisuje `offensive_forecast`,
`forecast_target`, `native_chance_now`, `projected_chance`,
`projected_attack_value` i `forecast_model=bounded_geometry`.
`native_chance_now` jest bieżącym odczytem gry, a `projected_chance`
ograniczoną prognozą geometryczną. Dotychczasowe `best_attack_after_move_ap`
nadal oznacza wyłącznie filtr kosztu AP, bez przewidywania nowej szansy.

V15 `game_score` dodaje `mission_points_known`, `mission_points` oraz
`mission_final`. Końcowy znacznik wymaga zatwierdzonego wyniku i nadrobionej
historii. Wynik Legacy odejmuje bazę rzeczywistego startu etapu, zamiast
utożsamiać całą sumę drabinki lub deltę od F8 z punktami jednej misji.
Znacznik nie obiecuje przyszłych nagród po ekranie końca. Starszy lub
niepełny odczyt HUD-u pozostaje informacją wstępną.

Od 30 grudnia 2026 [zasada właściciela](trial-v207.pl.md) obejmuje także
ciągłość gry. Analizator stosuje `autoplay_victory_and_positive_mission_score_v2`
do analizowanej sesji, również przy ponownym odczycie starszej paczki.
W `attempt_verdict.score_verdict` zachowuje wynik i powód według
`victory_and_positive_mission_score_v1`. Punkty i wynik gry pozostają oddzielne.

Rozpoznany komunikat `StopWithStatus` przed końcem misji oznacza przegraną
próby, nawet po wznowieniu lub przy braku końcowego wpisu. Pole
`attempt_verdict.interruption` wskazuje pierwszą taką przerwę. Zamknięcie HUD
i zwykły koniec gry nie dowodzą odmowy. Sam wpis `manual`, ręczne wyłączenie
lub nieznana przyczyna wymagają sprawdzenia przed uznaniem samodzielnej
wygranej. Nie dowodzą zapętlenia. Przy sprzecznych danych wynik jest
nieustalony. Brak zapisu końca bez śladu zatrzymania nie dowodzi porażki.

Podglądy czynności przygotowawczych dodają `ap_combo_available`,
`ap_combo_followup_ability_id`, `ap_combo_followup_target` oraz
`ap_combo_retained_attack_value`. Model
`ap_combo_model=current_legal_attack_after_stationary_preparation` opisuje
atak obecnie legalny i mieszczący się w projektowanych pozostałych AP
po Aid Protocol lub czynności medycznej. Nie kolejkuje tego ataku;
po rzeczywistej akcji kontroler ponownie ocenia cały oddział.


Od `mission-report-v16` `area_revalidation_rejected` opisuje granat odrzucony
przy końcowej kontroli, zanim powstał rozkaz dla silnika. Szczegóły zawierają
`unit`, `ability_id`, `history` oraz `reason`, `available_code`,
`evaluation_stage`, `evaluation_reason`, `impact_delta_sq`,
`location_delta_sq`, `expected_targets` i `fresh_targets`. Liczby świeżych
celów pozostają −1 do przejścia pełnej kontroli bezpieczeństwa. Taki wpis
może poprzedzać kolejną decyzję
i inną akcję bez `autoplay_stop`. Zero odrzuconych rozkazów nie oznacza braku
odrzuconych podglądów. W v15 ogólny komunikat nie wystarcza do wskazania,
który konkretny warunek nie został spełniony.

Potwierdzenie końca tury w v16 zapisują znaczniki `end_turn_requested`,
`end_turn_confirmed` i `end_turn_unconfirmed`. Potwierdzenie korzysta
z nowego kontekstu `SkipTurn` (`evidence=skip_turn_history`) lub zmiany
gracza/tury (`evidence=player_or_turn_transition`). Pole `native_return`
przy żądaniu jest diagnostyką; sam wynik `PerformEndTurn()` nie dowodzi
przyjęcia ani odrzucenia. Żądanie, potwierdzenie i brak potwierdzenia trzeba
oceniać razem z historią oraz zakresem misji. Po limicie oczekiwania
zapamiętane niejasne żądanie nadal blokuje jego duplikat po OFF/ON.
[Interpretacja zatrzymań i scenariusze](tactics-v16.pl.md).

Rewizja `mission-report-v17` oznacza integrację obsługi `DevastatingPunch`
i `DevastatingPunchMP` oraz ochrony własnego żołnierza pod rozpoznaną
odwracalną kontrolą umysłu przed wyborem ataku i granatu. Zachowuje pola
diagnostyczne v16; nie dodaje potwierdzenia kompilacji, przebiegu misji ani
nowej punktacji. Pole rewizji identyfikuje uruchomiony kod. Nie dowodzi,
że w danej misji wystąpił Berserker, efekt kontroli lub okazja do sprawdzenia
tych zachowań. [Scenariusze v17](tactics-v17.pl.md).

Rewizja `mission-report-v18` identyfikuje poprawkę wizualizacji
`DevastatingPunchMP` z PR #16. Startupowy wpis `MP visualization patch`
zawiera `revision=mission-report-v18`, `templates`, `matched` i `skipped`.
`matched` liczy szablony zgodne z oczekiwaną strukturą, mające po kontroli
obie flagi wizualizacji; obejmuje również już poprawnie ustawione flagi.
Nie jest liczbą nowo dodanych wpisów. `status=manager_unavailable` oznacza,
że nie wykonano kontroli szablonów. Zero `matched` lub brak wpisu nie
potwierdza zastosowania poprawki. Do rozstrzygającej próby wymagane są
`templates > 0`, `matched > 0` i `skipped=0`: przy pominiętych szablonach
nie wiadomo, czy wybrana trudność otrzymała poprawkę. Wpis powstaje przy tworzeniu szablonów,
przed rozpoczęciem rejestratora przez F8; zachowaj log od startu gry.
F8 OFF nie cofa poprawki, która dotyczy też ręcznie wykonywanych ciosów.
Potwierdzenie szablonu i brak redscreen nie dowodzą usunięcia późniejszej
awarii. [Porównanie dwóch kompilacji](experiment-15-berserker-mp-visualization.pl.md).

Rewizja `mission-report-v19` oznacza osobny cache tekstu HUD z PR #22.
Startupowy wpis `HUD score polling|revision=mission-report-v19` zawiera
`stable_interval_seconds=1.0`, `status_interval_seconds=0.25` i
`history_invalidation=true`. Odczyt przy stabilnej historii jest okresowy;
zmiana obiektu/indeksu historii odświeża tekst na następnym odświeżeniu UI.
Przy częstej zmianie historii odczyty mogą pozostać przy około 4 Hz.
`RecordDisplayedScore` nadal zapisuje dokładnie wyświetlany tekst, a
końcowy odczyt natywny nie korzysta z cache HUD.

W v19 wpis `MP visualization patch` również podaje rewizję v19; mechanizm
poprawki MP pozostaje taki jak w bazie v18. Samo F8 OFF nie wyłącza
cache ani innych odczytów moda. Porównując częstość natywnego odczytu,
licz podsumowania `GetTotalScore - TotalScore:`: pojedyncze wywołanie
może dopisywać wiele wierszy ScoreType, więc ogólna liczba linii i stałe
parowanie nie są miarą liczby wywołań.
[Osobne porównanie v18/v19](experiment-17-hud-polling.pl.md).

Rewizja `mission-report-v20` wprowadza pełną wiedzę o terenie i pozycjach
aktywnych przeciwników dla lokalnego XCOM. Wpis `event=start` dodaje
`full_intel_enabled`, dzięki czemu ustawienie można odróżnić od samej
rewizji. Startupowe `Full intel|...enabled=True|map_revealed=True` potwierdza
wywołanie metod odkrycia terenu; widoczność modeli pozostaje osobnym
mechanizmem silnika. Nie jest to potwierdzenie legalności każdego ataku
ani wygranej. Cele i AP nadal sprawdza gra.
[Ustawienie i próba v20](experiment-25-full-intel.pl.md).

Najnowszy [raport v19](report-2026-11-06-v19-gasstation.pl.md) zakończył
GasStation porażką z `history_pending=18` i `mission_final=False`.
−20100 to ostatni znany natywny odczyt, nie pewny wynik końcowy. Normalne
zamknięcie logu nie uzupełnia brakujących wyników ostatnich klatek.

## Terminalny wynik Challenge — analizator po raporcie v28

Oprócz jawnego game_score/mission_final analizator rozpoznaje natywne
score_delta/source=game_runtime/scoring_type=CMPT_TotalScore. To gotowy
rollup gry, nie kolejna nagroda do sumowania z AddedPoints lub LadderBonus.
Warunki potwierdzenia: ta sama sesja, poprawny start, historia i seq między
startem a end/reason=tactical_game_ended, znany native outcome i history_pending=0.
Legacy zachowuje pierwszeństwo własnej bazy/natywnych mission_points.
Różne końcowe total lub konflikt rekordów nie dają etykiety confirmed;
ręczny OFF i niepełna historia także nie wystarczają.
Nagroda/kara w późniejszym zatwierdzonym stanie unieważnia wcześniejszy
rollup; kolejność wpisów w tym samym atomowym stanie nie zmienia jego wartości.

Raport v28 Blood Killer ma rollup +7100 przed opróżnionym końcem misji,
zgodny z późniejszym native postgame save. To **oficjalny wynik końcowy**,
choć mission outcome=loss nadal oznacza FAIL projektu. Model porównawczy
−7900 nie jest z nim równoważny; nie zmieniamy etykiety modelu na oficjalną.
Sama stabilna/dodatnia liczba na HUD pozostaje obserwacją bieżącą.

Ta poprawka dotyczy narzędzia Python, bez nowego markera runtime i bez
kompilacji Windows. Od v28 HUD nie wywołuje GetTotalScore; stare uwagi
o mierzeniu częstości tego wywołania dotyczą historycznego v19.
