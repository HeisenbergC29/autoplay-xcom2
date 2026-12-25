# Punkt 13 · Strzał na granicy tur

[Zadanie #498](https://github.com/HeisenbergC29/autoplay-xcom2/issues/498) dotyczy przypisania reakcji do rozkazu i okna patrolu w analizatorze. W próbie użyto kontrolowanych wpisów v141. Nie jest to pomiar skuteczności w misji.

## Odtworzenie na bazie

Na [wersji po #497](https://github.com/HeisenbergC29/autoplay-xcom2/tree/814613e6a3b6d198c55b7b56170ba39178df4ea6) żołnierz 7 rozpoczyna rozkaz w klatce 10 tury 1 i uzbraja Overwatch w klatce 11. W klatce 15 figuruje w rezerwie na patrol 22. W klatce 19 pudłuje w cel z tego patrolu, zużywając rezerwę. Pierwsza decyzja w turze 2 widzi stan z klatki 22.

Gdy strzał ma numer tury 1, publikacja wiersza po decyzji w turze 2 nie przeszkadza w poprawnym przypisaniu. Gdy już klatka 17 ma numer tury 2 i strzał również ma numer tury 2, bazowy raport zwraca `no_reaction` i `no_patrol_shot_observed`, a strzał pozostaje w `unmatched`. W wersji bazowej nawet odczyt samego wyniku innej jednostki w nowej turze potrafi zamknąć okno bez potwierdzenia kompletności.

## Co wiadomo z SDK i rejestratora

- `XComGameStateContext_TacticalGameRule.uc` (182–193) zwiększa `PlayerTurnCount` przy rozpoczęciu tury gracza. `X2TacticalGameRuleset.uc` (4322–4356, 4487–4521) osobno rozpoczyna turę grupy inicjatywy. Dopiero wtedy zwykłe `SetupActionsForBeginTurn` wywołuje `GiveStandardActionPoints`, które usuwa pozostałą rezerwę (`XComGameState_Unit.uc`, 6380–6387 i 6414–6422). Obrażenia również mogą ją usunąć (5856–5860). Samo zniknięcie rezerwy nie potwierdza strzału.
- `X2Ability_DefaultAbilitySet.uc` (638–641, 732–736) i `X2Ability_SharpshooterAbilitySet.uc` (196–199) ustalają koszt jednego punktu. Karabin i Long Watch używają tej samej rezerwy. Pistolet dopuszcza także Return Fire. `X2AbilityCost_ReserveActionPoints.uc` (49–58) sprawdza typy od końca listy. Dlatego sama nazwa PistolOverwatchShot nie wystarcza.
- `APX_MissionRecorder.TurnAtHistory` odczytuje licznik właściciela z danej klatki. `BeginDecision` zapisuje ostatni potwierdzony stan sprzed wyboru, nawet bez wydanego rozkazu. `RecordResults` może opisać wcześniejszą klatkę później. `PatrolReactionFields` i `ShotReserveSpent` porównują odpowiedni typ rezerwy własnego żołnierza w sąsiednich klatkach. Brak dowodu pozostaje brakiem dowodu również przy wyłączonym pełnym wywiadzie.

## Porównanie 13 kontrolowanych przebiegów

W każdym wariancie rozkaz i uzbrojenie pozostają bez zmian. Dla czytelności okno patrolu obejmuje jednego żołnierza. Jeżeli nie wskazano inaczej, pierwsza decyzja i pełny odczyt historii kończą się w klatce 22. Warianty przejścia zaczynają się od fazy z odczytem do klatki 17. „Brak” oznacza rozkaz bez reakcji i brak zaobserwowanego strzału do patrolu. „Reakcja” oznacza przypisane pudło i pełną salwę jednoosobowej rezerwy. „Nieustalone” oznacza `unconfirmed` i `unknown`.

| Zdarzenie | Baza | Po zmianie | Strzały bez rozkazu po zmianie |
| --- | --- | --- | ---: |
| Tura 1, klatka 19 | Reakcja | Reakcja | 0 |
| Jak wyżej, publikacja po decyzji | Reakcja | Reakcja | 0 |
| Tura 2, klatka 19 | Brak | Reakcja | 0 |
| Jak wyżej, publikacja po decyzji | Brak | Reakcja | 0 |
| Tura 2, klatka 22 | Brak | Reakcja | 0 |
| Tura 2, klatka 23 | Brak | Brak | 1 |
| Nieznane zużycie rezerwy w klatce 19 | Brak | Nieustalone | 1 |
| Strzał w klatce 19 bez pierwszej decyzji | Brak | Nieustalone | 1 |
| OFF w klatce 18 przed strzałem | Brak | Nieustalone | 1 |
| Luka w klatce 18 przed strzałem | Brak | Nieustalone | 1 |
| Tylko wynik innego żołnierza, bez odczytu i decyzji | Brak | Nieustalone | 0 |
| Decyzja w klatce 22, odczyt tylko do 17, bez strzału | Brak | Nieustalone | 0 |
| OFF w klatce 20 po strzale | Brak | Reakcja | 0 |

## Reguły odczytu

- `APX_MissionRecorder.IsRecordingMission` (704–729) potwierdza bieżący stan historii. `BeginDecision` (1192–1202) zapisuje ten stan przed `Observe("decision")` i wyborem akcji w kontrolerze. Zatem wynik obecny w tej samej klatce już istnieje. Nie trzeba czekać na rozkaz tego samego żołnierza. Późniejsza decyzja nie zastąpi uszkodzonej pierwszej.
- Faza opisuje zmianę trybu, a wynik jedną klatkę. `history_drained` fazy, `patrol_drain` lub końcowy odczyt bez zaległości potwierdzają postęp czytnika. Sama pierwsza decyzja wystarcza do wyznaczenia granicy, lecz do stwierdzenia braku reakcji potrzebne jest jeszcze pokrycie historii. Gdy brak osobnej decyzji, pozostaje starsza reguła potwierdzonego odczytu następnej tury lub końca misji. Nie przenosi ona strzałów między turami.
- Analizator indeksuje wyniki według historii i wykonawcy. Oba raporty rezerwy korzystają z tej samej granicy. Każdy wynik ma tylko jedną turę przypisania. Zachowuje własny numer tury w danych. Indeksy są sortowane raz, a zakresy i ostatnie znane uzbrojenie wyszukiwane binarnie. Nie ma ponownego przeglądania całej sesji dla każdego rozkazu.
- Do rozkazu potrzebne jest zgodne, udane przygotowanie. Karabin i Long Watch pozostają oddzielone od pistoletu. Return Fire i koszt `other` nie zużywają ocenianej rezerwy. Salwa ma własny dowód uzbrojenia w postaci pełnej listy. Sprzeczne przygotowanie nie potwierdzi strzału. Przerwa kontrolera lub luka odcina późniejsze wyniki. Limit i utrata kontekstu kończą odczyt. Wcześniejszy potwierdzony strzał pozostaje widoczny.
- Testy w `tests/test_overwatch_orders.py` i `tests/test_patrol_volley_v48.py` obejmują też wielu strzelców, kilkukrotne reakcje, kolejny rozkaz i ponowne przygotowanie. Próba CLI łączy UTF-16 i kopię zapasową, sprawdza duplikaty, tekst, JSON, przypisanie decyzji oraz niepełną salwę. Limit wyjątku wynosi nadal trzy potwierdzone tury oczekiwania na ten sam patrol.

## Weryfikacja w grze

Windows WOTC i misja **NOT RUN**. Bez zmian w rejestratorze v141, taktyce i punktacji. Po wspólnej integracji z [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) odtworzyć oczekiwanie na patrol z co najmniej dwoma żołnierzami w rezerwie. Zebrać ZIP po kolejnej decyzji gracza. Porównać w historii przygotowanie, typ rezerwy, numer tury i klatkę strzału, pierwszą decyzję, odczyt historii oraz ewentualne przejęcie kontroli z wynikiem `python tools/analyze-mission-log.py raport.zip --json wynik.json`. Jeżeli nie było strzału na przejściu, odnotować brak obserwacji.
