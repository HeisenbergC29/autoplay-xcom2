# #166 — pierwszy zwykły blue przed płatnym częściowym Reload

Baza `e3ef8f1372d022d5fc0d19a2bd7bac27523d757b` (v58).
[Zadanie #166](https://github.com/HeisenbergC29/autoplay-xcom2/issues/166),
[próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4),
[pierwotny kontrakt #151](experiment-151-reload-reserve-v58.pl.md).
PR [#174](https://github.com/HeisenbergC29/autoplay-xcom2/pull/174).

## Dowód i granice zmiany

Według zanonimizowanego ustalenia LEAD Gas Station v58 (misja 1
Blast From the Past, Commander) zakończyła się porażką -11100.
Pierwsza różnica kolejności w turze 6: płatne Reload81 przy 1/4 oraz
0/4, po każdym pozostaje 1 AP bez biletu pierwszego blue.
Poprzednia próba v56 wykonywała ruch przed Reload. Sama różnica nie
dowodzi przyczyny całej porażki. #166 obejmuje **tylko częściowy**
magazynek, nie politykę pustej broni. Surowe dane pozostają u LEAD.

## Kontrakt

- ScoreReloadReserve bez zmiany formuły. IsConditionalPaidPartialReload
  wymaga Ammo>0, potwierdzonego kosztu 1, dokładnie 2 standardowych AP
  i rzeczywistej dodatniej premii z dotychczasowego scorera.
  Scorer już wymaga niskiego zapasu i pozostającego standard AP.
  Koszt 0, pusty magazynek, brak potwierdzenia kosztu lub inny stan
  zachowują dotychczasową wartość. Żaden callback kosztu nie jest wykonywany.
- Jeden ChooseAction, ten sam natywny cache i pełna kolejność kandydatur.
  Oprócz oryginalnego zwycięzcy KeepOrdinaryAction zachowuje drugiego
  zwycięzcę obliczonego z historyczną oceną częściowego Reload12
  zamiast premii81. Obejmuje wszystkie pięć gałęzi (Faceoff,
  atak, medyczne, support, self), ten sam strict > i warunki
  kwalifikacji. Jeśli oryginalny zwycięzca nie zależy od warunkowej
  premii, nie ma powodu zmieniać go ani odkładać porównania.
  Status wyjściowy jest int 0/1 zgodnie z ograniczeniem UnrealScript
  (bez out bool). Alternatywa zachowuje rzeczywistą AvailableAction.
- Tylko gdy oryginalny zwycięzca jest płatnym częściowym Reload z
  warunkową premią, kontroler zachowuje obie wersje do miejsca po
  istniejącym ChooseMove. Nie wykonuje drugiego skanu akcji ani drogi.
  HasQualifiedReloadBlue wymaga tej samej jednostki z 2 standard AP,
  rzeczywiście zwróconej propozycji zwykłej misji, bez emergency revisit,
  rutynowego wyniku >2, oraz istniejącego CanUseMove. Obejmuje także
  wcześniej zachowany kwalifikowany DeferredBudgetPrefix >2, kiedy
  główny ruch nie spełnia warunku. Jest to lokalna kontrola końca
  już istniejącej ścieżki, niezależna od BestScore; nie pobiera
  kolejnej geometrii, nie tworzy nowej drogi ani biletu.
  Może ponowić ograniczoną kontrolę odwiedzonych punktów dla
  kandydatury, która później podlega zwykłemu porównaniu.
  Nie wymagamy flagi Clear jako warunku każdej kwalifikowanej
  pierwszej nogi; bilet nadal powstaje wyłącznie w istniejącej
  ścieżce zaakceptowanego Clear. Miękki powrót8 może nadal przegrać
  z Reload12. Twardy powrót jest odrzucony. Ryzykowny nierutynowy
  fallback bez kwalifikacji nie uruchamia zmiany premii.
- Po potwierdzeniu własnego ruchu używamy pełnego zwycięzcy drugiego
  rankingu, nie tylko obniżonej oceny już wybranego Reload.
  Bez potwierdzenia pozostaje pierwotny zwycięzca. Zastosowana jest
  zwykła UnsupportedOpeningPenaltyForAction, TraceCandidateAction,
  CanUseAction i porównanie drużyny. WinsDelayedCombatComparison
  zachowuje pierwszeństwo pierwotnego skanu przy remisie z późniejszą
  kandydaturą tej samej jednostki, nie odbiera remisu wcześniejszemu
  zwycięzcy drużyny. Inne planiści są wykonywani w dotychczasowej
  kolejności i nadal konkurują; ich tymczasowe current_best i kolejność
  zapisów kandydatur mogą się zmienić w tym warunkowym przypadku.
- Weto trucizny/ratunku dla drużyny, patrol, kontakt, deadlines,
  pilne leczenie, bramki ruchu, retry, Overwatch i RouteTempo bez zmian.
  Następna decyzja korzysta ze świeżej natywnej historii i cache.
  Nie rezerwujemy Reload po ruchu, nie wymuszamy dwóch poleceń,
  nie zmieniamy ręcznie AP, celu ani oceny akcji innych niż ten Reload.

## Testy i ograniczenia

Rozszerzony test_reload_reserve_v58 wykonuje rzeczywiste fragmenty
ChooseAction (self i medyczny), odczyt kosztu, pełne wejście ChooseMove,
dotychczasowe fragmenty kwalifikacji/rankingu oraz porównanie kontrolera.
Geometria, natywny cache, skutki ruchu i niektóre odczyty medyczne są
jawnie kontrolowanymi fixture; to nie wykonanie całej MakeDecision
ani natywnej misji. Dwie jednostki 1/4, 2 AP, ruch80: w obu kolejnościach
skanu oba pierwsze ruchy wygrywają. Po każdym fixture zmienia AP i pozycję,
zapisuje prawdziwą metodą RecordAccepted kwalifikowany bilet; w następnym
snapshot bez dalszej legalnej drogi Reload12 konkuruje i wygrywa, przy
czym istniejąca projekcja kosztu uzupełnia oba magazynki i wydaje ostatni AP.
Jeśli legalny drugi blue jest dostępny i ma wyższą ocenę, nadal wygrywa.
Mieszany 1/4 i 0/4: pusty Reload81 zostaje; częściowa jednostka może
ruszyć po odświeżeniu. Ruch25 innej jednostki nie musi być globalnym
zwycięzcą, żeby jej własna premia została zniesiona; test z ruchem80
pierwszego żołnierza, oba porządki. Gotowe leczenie32 może wygrać
z ruchem25 po zniesieniu premii, a nie znikać za wybranym Reload81.
Oba porządki cache i natywna niedostępność leczenia sprawdzone.
Brak drogi, visited endpoint, brak legalnego ruchu, niepewny koszt,
darmowy/pusty reload, próg niskiego zapasu, retry i weta #163 sprawdzone.
Starsze przypadki kwalifikowanego drugiego blue, ratunku, trucizny
oraz #152 pozostają w zestawie.

Weryfikacja prywatna: CRC ZIP SDK 4171/4171; stock
NumActionPoints i ReloadAbility_BuildGameState znajdują się w SDK.
Nie dodano żadnych nowych natywnych API. Pełny prywatny zestaw, SDK
reference audit, Windows WOTC make, pomiar czasu i gra NOT RUN
przez HELPER. Wyniki CI oraz dokładny SHA w PR.

Po integracji sprawdzić w kolejnej próbie Gas Station zwykłe 1/4 z
dwoma AP i legalną drogą. Sprawdzić kolejność, natywną legalność
oraz rzeczywiście zaakceptowany Reload (jeśli wygra następną decyzję).
Pusty magazynek pozostaje kontrolą. Wynik misji i brak ręcznych
interwencji pozostają osobnymi kryteriami. Nie zmieniano markera
v58 ani nie pakowano wydania.
