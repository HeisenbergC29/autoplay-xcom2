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

## Krytyk przeciwko pancerzowi

W [pierwszej implementacji v133](https://github.com/HeisenbergC29/autoplay-xcom2/pull/459#issuecomment-7963921335)
premia krytyczna powiększała obrażenia już ograniczone od dołu do 1.
Przy 4 obrażeniach, premii 2 i 4 pancerza podgląd dawał 3 obrażenia.
W SDK WOTC `X2Effect_ApplyWeaponDamage.CalculateDamageAmount` ustala
rozrzut, dodaje premię krytyczną i dopiero potem odejmuje pancerz
pozostały po przebiciu. W tym przykładzie krytyk zadaje 2 obrażenia.

Oba ataki korzystają z własnego, pojedynczego podglądu. Do obliczenia
szansy dobicia powyżej 1 HP pozostają oddzielne wyniki rozrzutu,
nawet gdy kilka z nich po redukcji zadaje po 1 obrażeniu. Przy 1 HP
każde pełne trafienie z dodatnimi obrażeniami wystarcza. Próg uwzględnia
tarczę, jeśli dany atak jej nie omija. To oszacowanie przy równomiernym
rozrzucie bez dodatkowych efektów warunkowych.

[Próba kontrolera](../tests/test_standing_aim_v133.py) obejmuje cel 50
z 3 HP i 4 punktami pancerza, bez przebicia i tarczy. Oba ataki zyskują
2 obrażenia za krytyk. Surowa celność ciosu wynosi 103, strzału 100 lub 110.
Procent w opisie ataku to udział krytyków. Pozostałe wyniki są zwykłymi
trafieniami. Porównano rozkazy z propozycją ruchu i bez niej.

| Cios | Strzał | Szansa dobicia ciosem | Szansa dobicia strzałem | Wybór po korekcie |
| --- | --- | --- | --- | --- |
| 7, 10% | 4, 100% | 100% | 0% | Cios |
| 6–8, 10% | 3–5, 75% | 70% | 25% | Cios |
| 4, 100% | 5, 75% | 0% | 75% | Strzał |
| 7, 10% | 7, 10% | 100% | 100% | Strzał |

W drugim wierszu tylko jeden z trzech wyników krytyka strzału dobija cel.
W pierwszych trzech wierszach zmienił się rozkaz. W ostatnim pozostał
strzał z bezpieczniejszego pola.

## Próba zbiorcza

Na Dowódcy w Blast from the Past sprawdzić ostatniego żołnierza, który może
strzelić z wysoką celnością lub dojść do tego samego celu i wykonać cios.
Przy co najmniej dwóch pozostałych napastnikach wręcz porównać obie pozycje,
surową celność, szansę eliminacji, indeks celu, wpis `chosen` i ewentualny
odwrót. Sprawdzić również przypadek, w którym tylko trafienie krytyczne
wystarczy do dobicia. Dla opancerzonego wroga porównać też sytuację,
w której nawet krytyk z broni o wysokiej celności nie dobija celu.
Sprawdzić `finish_estimate` ciosu i `standing_finish` strzału względem
HP, tarczy, pancerza oraz przebicia każdej broni.

Kompilacja w Windows WOTC SDK i misje pozostają do wykonania.
