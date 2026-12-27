# Dlaczego zabrakło strzału w porównaniu kolejności, #548

## Gas Station w v141

W sesji S9 jest 13 wpisów fire_order. Dziesięć ma oznaczenie scope.
W D4 i D5 gra dopuściła do przeglądu odpowiednio czterech i trzech
żołnierzy z AP. Porównanie dotyczy pary i późniejszej odpowiedzi partnera.
Pozostałe trzy wpisy mają oznaczenie incomplete.

| Decyzja | Oferty i wybór | Co zachował wpis fire_order |
| --- | --- | --- |
| D15, H515 | Q1679 strzał 63468 do 63506, 78%, 3–5. Q1685 strzał snajpera 63480 do 63507, 61%, 4–6, wybrany w Q1692. | Q1694 tylko 63468/63979/63506 za 33,08. |
| D20, H660 | Q2049 czuwanie 63468. Q2054 przeładowanie 63486 za 35, wybrane w Q2059. | Q2060 zero strzałów. |
| D22, H760 | Q2255 przeładowanie 63468 za 35. Q2258 StandardShot 63486/64144 do 63507, 87%, 4–6, za 105,109, wybrany w Q2264. | Q2267 zero strzałów. |

Te dane nie pozwalają odtworzyć wszystkich celów ani kolejności odrzuceń.
W D22 strzał potwierdza osobny zapis wyboru. W D20 sam brak wiersza
nie pozwala ustalić, czy któryś żołnierz miał możliwość strzału.

## Kontrola na źródłach v158

W FireOrderTests z test_fire_order_v138 na świeżej parze po
prepare((70, 90, 80)) wywołujemy d.Decide(o.a, action(1), 1, 90).
Przy trzech wierszach zwycięża drugi żołnierz z ofertą 2/12/21.
Gdy podstawimy pierwszej zdolności nazwę Reload, APX_FireOrder.Capture
przerywa kwalifikację. Wiersze są puste, także dla drugiego żołnierza.
Tak samo wygląda wynik po wyczerpaniu powtórzeń 1/11/21 lub przy wycenie
pierwszego strzału równej 2. Z nazwą SniperStandardFire dla 12 pozostają
oba wiersze pierwszej jednostki. Są to kontrolowane zmiany danych testowych.
Nie można przypisać tych przyczyn wstecz do D15, D20 i D22.

## Granice odczytu SDK WOTC

X2GameRuleset.AvailableAction opisuje referencję zdolności, dostępność,
rodzaj aktywacji i tablicę celów. AvailableTarget odróżnia cel główny od
dodatkowych. X2TacticalGameRuleset.GetGameRulesCache_Unit przygotowuje
dane dla wskazanej jednostki. Slot ma znaczenie w obrębie tej oferty
i tej decyzji. APX_Controller.CanUseAction odrębnie sprawdza właściciela
i liczbę użyć dla danej jednostki, zdolności i celu. Odczyt danych
diagnostycznych nie może dopisać strzału do porównania ani ponowić rozkazu.
