# Końcowe rozliczenie etapu Legacy (#295)

Na Gas Station w v67 natywny wynik końcowy zwrócił `unsafe`, choć
rejestrator odczytał wszystkie klatki działań. To samo wystąpiło na
Trainyard, gdzie limit zapisu pozostawił 85 zaległych klatek.
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051)

Po wspólnej kompilacji Windows przejść Gas Station do podsumowania i
rozegrać Trainyard także w próbie, która dojdzie do limitu zapisów.
Porównać wynik etapu, numer i łączną punktację z rozliczeniem gry.
Osobno sprawdzić restart oraz przejście do następnego etapu.
