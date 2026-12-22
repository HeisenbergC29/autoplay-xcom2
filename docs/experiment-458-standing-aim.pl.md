# Celność strzału z miejsca przy porównaniu z ciosem (#458)

## Punkt odniesienia

Na v132 (`77753601e041d464320e8079a9021a8f07b4d00f`) kontrolowany skan
z [#454](../tests/test_standing_shot_v131.py) przekazał do
[kontrolera](../tests/test_standing_finisher_v132.py) cios 140 za 65 pkt
w cel 50 i strzał 120 za 63 pkt w tego samego wroga. Cel zajmował pierwsze
miejsce na liście ciosu i trzecie na liście strzału. Najlepszy strzał
za 64,75 pkt dotyczył innego wroga. Oba ataki kończyły AP i dawały
5–7 obrażeń przeciw 5 HP. Po dobiciu na końcu dojścia groziło 8 obrażeń
przy 5 HP i 2 tarczy. Na starcie pozostali wrogowie nie sięgali żołnierza.

| Surowa celność | Zwykłe trafienia i krytyki na 100 | Wynik v132 |
| --- | --- | --- |
| 99 | 89 i 10 | Cios, szansa dobicia strzałem 0,99 |
| 100 | 90 i 10 | Strzał, szansa dobicia 1 |
| 101, 103, 110 | 90 i 10 | Cios, podgląd odrzucony przed oceną obrażeń |

Każdy wynik powtórzył się z propozycją ruchu i bez niej. W WOTC
`XComGameState_Ability.GetShotBreakdown` przekazuje podgląd do kalkulatora.
`X2AbilityToHitCalc.FinalizeHitChance` zachowuje surową wartość przed
ograniczeniem liczby trafień do 100 i wydzieleniem krytyków.
`X2AbilityToHitCalc_StandardAim.GetHitChance` zwraca tę surową wartość.
Może ona przekraczać 100. W Gas Station v125 zarejestrowano ją na poziomie
101 dla wykonanego strzału w decyzji 12. W decyzji 21 celność niewybranego
strzału pozostaje nieznana.

## Próba zbiorcza

Na Dowódcy w Blast from the Past sprawdzić ostatniego żołnierza, który może
strzelić z wysoką celnością lub dojść do tego samego celu i wykonać cios.
Przy co najmniej dwóch pozostałych napastnikach wręcz porównać obie pozycje,
szansę eliminacji, indeks celu, wydany rozkaz i ewentualny odwrót.
Kompilacja w Windows WOTC SDK i misje pozostają do wykonania.
