# Końcowe rozliczenie etapu Legacy (#295)

Na Gas Station w v67 natywny wynik końcowy zwrócił `unsafe`, choć
rejestrator odczytał wszystkie klatki działań. To samo wystąpiło na
Trainyard, gdzie limit zapisu pozostawił 85 zaległych klatek.
W tym samym logu gra weszła w `EndTacticalGame` odpowiednio po 17,37 s
i 15,19 s od wpisu kończącego rejestrację.
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051)

## Kontrakt odczytu

- Natywne `HasTacticalGameEnded` rozpoznaje zatwierdzoną klatkę
  `TacticalGameEndIndex` jeszcze przed fazą rozliczenia. Reguły
  `EndTacticalGame` prowadzą do podsumowania lub ekranu porażki.
  Przejście Legacy do następnego etapu następuje po tym oknie.
- Rejestrator po sygnale końca czeka najwyżej 30 s czasu ticka
  kontrolera. Kolejne próby następują co 0,5 s. Zapis punktów wymaga
  tych samych reguł, tej samej historii i oryginalnego obiektu klatki
  rozpoczęcia. Sprawdza klatkę końcową i zwycięzcę, a potem potwierdza
  identyfikator drabinki, operację i etap. Podczas usunięcia kontrolera
  może wykonać jedną ostatnią próbę w tym samym oknie. Gdy wiarygodny
  odczyt jest niedostępny, wynik pozostaje nieznany.
- Punktacja etapu to natywna suma narastająca z rozliczenia pomniejszona
  o natywną sumę z początku tego samego etapu. Wynik może być zerowy
  lub ujemny. Para sąsiadujących wpisów `game_score` i `end`
  wiąże go z tożsamością rozliczenia. Kursor i pozostałe klatki w
  `end` nadal opisują osobno pokrycie działań. Starsze raporty
  bez tej pary zachowują poprzednie wymagania potwierdzenia wyniku.
- Źródła SDK obejmują `X2TacticalGameRuleset.HasTacticalGameEnded`,
  stan `EndTacticalGame`, `XComGameStateContext_TacticalGameRule.BuildTacticalGameEndGameState`
  oraz `X2GameRuleset.Tick`, który kończy aktualizację latentną historii.

## Próba Windows WOTC

Po wspólnej kompilacji Windows przejść Gas Station do podsumowania i
rozegrać Trainyard także w próbie, która dojdzie do limitu zapisów.
Porównać wynik etapu, numer i łączną punktację z rozliczeniem gry.
Porównać pola `settlement_end_history`, `settlement_read_history` i
`history_pending` z przebiegiem. Osobno sprawdzić restart oraz przejście
do następnego etapu. Przy zamknięciu przed bezpiecznym odczytem oczekiwać
nieznanej punktacji.
