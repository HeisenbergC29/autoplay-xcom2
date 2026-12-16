# Porównanie pacjentów Revival Protocol (#414)

## Co wynika z WOTC

`X2Condition_RevivalProtocol` wymaga własnego celu dopuszczającego Revival,
którego nikt nie niesie. Dopuszcza panikę, dezorientację, oszołomienie
(`Dazed`) lub nieprzytomność. Samo `Stunned` nie wystarcza.
`X2Ability_SpecialistAbilitySet.RevivalProtocol` najpierw oczyszcza cel,
następnie przywraca standardowe punkty akcji. Źródłem kosztów jest oferta
rozpoznana według [warunków szablonu](experiment-412-revival-target.pl.md).

`X2Effect_Dazed.OnEffectRemoved` przy `StunnedThisTurn > 0` oddaje jeden
standardowy AP. Potem `X2Effect_RestoreActionPoints.OnEffectAdded` uzupełnia
pulę do `StandardActionsPerTurn`. Przy początkowym zerze i limicie dwóch
punktów otrzymujemy 0 → 1 → 2. Drugi efekt dodaje tutaj tylko jeden punkt.
`XComGameState_Unit.NumActionPoints` z typem `StandardActionPoint` pomija
rezerwy i osobne rodzaje AP.

Usunięcie paniki lub nieprzytomności może odblokować już posiadane AP.
Dezorientacja obniża celność i mobilność przez modyfikatory statystyk
(`X2StatusEffects.CreateDisorientedStatusEffect`). Oddanie tych parametrów
ma wartość również przy pełnej puli AP. Wyliczenie korzyści nie potwierdza
dostępności konkretnego późniejszego ataku.
