# Celność strzału z miejsca przy porównaniu z ciosem (#458)

## Punkt odniesienia

Na v132 (`77753601e041d464320e8079a9021a8f07b4d00f`) kontrolowany skan
z [#454](../tests/test_standing_shot_v131.py) przekazał do
[kontrolera](../tests/test_standing_finisher_v132.py) cios 140 za 65 pkt
w cel 50 i strzał 120 za 63 pkt w tego samego wroga. Cel zajmował pierwsze
miejsce na liście ciosu i trzecie na liście strzału. Najlepszy strzał
za 64,75 pkt dotyczył innego wroga. Oba ataki zużywały pozostałe AP i dawały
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

## Porównanie w v133

W [teście skanu i kontrolera](../tests/test_standing_aim_v133.py) przy 99
pozostaje cios. Przy 100, 101, 103 i 110 wygrywa bezpieczniejszy strzał
za 63 pkt w cel 50, z indeksem 2. Kontroler przekazuje jedną akcję.
W układzie #452, gdzie po dobiciu na obu polach nadal grozi 8 obrażeń,
utrzymuje się odwrót. Próby wykorzystują kod moda z podstawionymi ofertami,
ocenami, drogami i tabelami wyników.

[APX_LastSoldier](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_LastSoldier.uc)
przyjmuje wysoką celność strzału tylko w osobnym podglądzie alternatywy
dla ciosu. Zwykłe porównanie strzału z ruchem zachowuje wcześniejszy limit.
Szansa dobicia wynika osobno z obrażeń zwykłych i krytycznych. Draśnięcie
nie wchodzi do tej sumy. Przy 5 HP celu, 3 obrażeniach podstawowych,
premii 2 i 10% trafień krytycznych oszacowanie wynosi 0,10. Gdy broń zadaje
2 obrażenia z tą samą premią, spada do zera.

W `mission-report-v133` znacznik `last_soldier` rozdziela `raw_aim` ciosu
i `standing_raw_aim` strzału. Pole `standing_finish` podaje szansę dobicia
strzałem w zakresie 0–1. Wartość −1 w polach strzału oznacza brak pełnego
podglądu. Analizator wyposażenia nadal przyjmuje rewizje v125–v132.

## Próba zbiorcza

Na Dowódcy w Blast from the Past sprawdzić ostatniego żołnierza, który może
strzelić z wysoką celnością lub dojść do tego samego celu i wykonać cios.
Przy co najmniej dwóch pozostałych napastnikach wręcz porównać obie pozycje,
surową celność, szansę eliminacji, indeks celu, wpis `chosen` i ewentualny
odwrót. Sprawdzić również przypadek, w którym tylko trafienie krytyczne
wystarczy do dobicia.
Kompilacja w Windows WOTC SDK i misje pozostają do wykonania.
