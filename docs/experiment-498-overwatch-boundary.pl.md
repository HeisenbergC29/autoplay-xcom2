# Punkt 13 · Strzał na granicy tur

[Zadanie #498](https://github.com/HeisenbergC29/autoplay-xcom2/issues/498) dotyczy przypisania reakcji do rozkazu i okna patrolu w analizatorze. W próbie użyto kontrolowanych wpisów v141. Nie jest to pomiar skuteczności w misji.

## Odtworzenie na bazie

Na [wersji po #497](https://github.com/HeisenbergC29/autoplay-xcom2/tree/814613e6a3b6d198c55b7b56170ba39178df4ea6) żołnierz 7 rozpoczyna rozkaz w klatce 10 tury 1 i uzbraja Overwatch w klatce 11. W klatce 15 figuruje w rezerwie na patrol 22. W klatce 19 pudłuje w cel z tego patrolu, zużywając rezerwę. Pierwsza decyzja w turze 2 widzi stan z klatki 22.

Gdy strzał ma numer tury 1, publikacja wiersza po decyzji w turze 2 nie przeszkadza w poprawnym przypisaniu. Gdy już klatka 17 ma numer tury 2 i strzał również ma numer tury 2, bazowy raport zwraca `no_reaction` i `no_patrol_shot_observed`, a strzał pozostaje w `unmatched`. W wersji bazowej nawet odczyt samego wyniku innej jednostki w nowej turze potrafi zamknąć okno bez potwierdzenia kompletności.

## Co wiadomo z SDK i rejestratora

- `XComGameStateContext_TacticalGameRule.uc` (182–193) zwiększa `PlayerTurnCount` przy rozpoczęciu tury gracza. `X2TacticalGameRuleset.uc` (4322–4356, 4487–4521) osobno rozpoczyna turę grupy inicjatywy. Dopiero wtedy zwykłe `SetupActionsForBeginTurn` wywołuje `GiveStandardActionPoints`, które usuwa pozostałą rezerwę (`XComGameState_Unit.uc`, 6380–6387 i 6414–6422). Obrażenia również mogą ją usunąć (5856–5860). Samo zniknięcie rezerwy nie potwierdza strzału.
- `X2Ability_DefaultAbilitySet.uc` (638–641, 732–736) i `X2Ability_SharpshooterAbilitySet.uc` (196–199) ustalają koszt jednego punktu. Karabin i Long Watch używają tej samej rezerwy. Pistolet dopuszcza także Return Fire. `X2AbilityCost_ReserveActionPoints.uc` (49–58) sprawdza typy od końca listy. Dlatego sama nazwa PistolOverwatchShot nie wystarcza.
- `APX_MissionRecorder.TurnAtHistory` odczytuje licznik właściciela z danej klatki. `BeginDecision` zapisuje ostatni potwierdzony stan sprzed wyboru, nawet bez wydanego rozkazu. `RecordResults` może opisać wcześniejszą klatkę później. `PatrolReactionFields` i `ShotReserveSpent` porównują odpowiedni typ rezerwy własnego żołnierza w sąsiednich klatkach. Brak dowodu pozostaje brakiem dowodu również przy wyłączonym pełnym wywiadzie.
