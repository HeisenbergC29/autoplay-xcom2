# Odmowa wyceny kolejności strzałów, #550

## Kontrola na źródłach v159

Po #548 wpis fire_order odróżnia niepełny zestaw wierszy od problemu
po kwalifikacji. W Gas Station (S9, v141) D15, D20 i D22 zatrzymały się
z oznaczeniem incomplete. Poniższe przypadki dotyczą następnego etapu
i pochodzą z kontrolowanych danych testowych.

W FireOrderTests na świeżej parze po prepare((70, 90, 80)) wywołujemy
d.Decide(o.a, action(1), 1, 90). W kontroli trzy wiersze z pierwszego
przeglądu przechodzą ponowny odczyt. Wybór zmienia się z 1/11/22 na
2/12/21. Dla każdej pojedynczej zmiany poniżej pozostaje 1/11/22.
Na v159 wszystkie te zmiany dają entry=complete i gate=unpriced.

| Pojedyncza zmiana | Wywołania GetDamagePreview dla żołnierzy 1 i 2 |
| --- | --- |
| Podgląd 3–6 przy oczekiwanym 3–5 | 2 i 1 |
| Darmowy koszt lub koszt 3 przy dwóch AP, osobno | 0 i 1 |
| Shredder lub DeathFromAbove, osobno | 0 i 1 |
| Broń w plecaku lub przypisana drugiemu żołnierzowi, osobno | 0 i 1 |
| Odporność pierwszego celu | 1 i 0 |
| Niespójna szansa trafienia 150 | 1 i 1 |
| Stan ofert z H6 przy decyzji H7 | 0 i 0 |

Po nieaktualnym odczycie nie zostają żadne oferty drugiego przeglądu.
W pozostałych przypadkach są trzy. Każda próba dotarła raz do atrapy
wysłania rozkazu. Te pomiary nie określają wyniku misji.

## Źródła SDK WOTC

- X2TacticalGameRuleset.GetGameRulesCache_Unit i X2GameRuleset.AvailableAction
  określają właściciela, aktualność i dostępność ofert.
- XComGameState_Ability.GetSourceWeapon, GetShotBreakdown i GetDamagePreview
  wiążą broń i podglądy z konkretną zdolnością oraz celem.
- X2AbilityCost_ActionPoints.CanAfford, GetPointCost i ApplyCost odróżniają
  wymóg odpowiedniej liczby i rodzaju AP od zużycia po wykonaniu akcji.
  Odmowa wyceny strzału kończącego turę nie rozstrzyga, czy gracz może
  wykonać zwykłą akcję.
