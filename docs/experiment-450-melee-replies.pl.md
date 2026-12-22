# Łączne obrażenia od widocznych napastników wręcz (#450)

## Przykład kontrolny

Ostatni żołnierz ma 7 HP. Obaj pozostali przeciwnicy mogą dosięgnąć
go po jego ciosie. Po odwrocie żaden nie ma takiej możliwości.
W v128 przy dwóch trafieniach po 4 oba liczniki indywidualnie
śmiertelnych odpowiedzi wynoszą zero. Każdy cios osobno jest słabszy
od bieżącego zdrowia.

| Obrażenia jednego ciosu po pancerzu | Po odwrocie | Po ataku | Skutek dla 7 HP przy dwóch zwykłych trafieniach |
|---|---:|---:|---|
| 4 | 0 | 8 | Oba trafienia razem wystarczą do zabicia |
| 3–4 | 0 | 6–8 | Wynik zależy od obrażeń |
| 3 | 0 | 6 | Pozostanie 1 HP |

To scenariusze syntetyczne. Prognoza opisuje skutki możliwych zwykłych
trafień. Nie przewiduje wyboru przeciwnika, trafienia ani wyniku losowania.
Ta zmiana dostarcza dane do kolejnego etapu porównania. Zachowuje
dotychczasową decyzję o ruchu lub ataku.

## Jak czytać raport v129

W obrębie tej samej decyzji po `last_soldier` należy odszukać opcjonalny
wpis `last_soldier_melee`. Dotychczasowe liczniki i wybór akcji pozostają
bez zmian. Brak dodatkowego wpisu może oznaczać, że porównanie nie doszło
do etapu odpowiedzi, dane się zdezaktualizowały lub zabrakło miejsca
w kolejce raportu. Sam brak wpisu nie pozwala ocenić bezpieczeństwa pola.

| Pole | Znaczenie |
|---|---|
| `unit`, `target`, `history`, `health` | Żołnierz, wybrany przeciwnik, indeks historii, bieżące HP z tarczą |
| `move` | Wszyscy widoczni napastnicy wręcz na końcu odwrotu |
| `strike` | Odpowiedź po ciosie, gdy wybrany przeciwnik przeżyje |
| `after_kill` | To samo pole po wyłączeniu wybranego przeciwnika z sumy |
| `target_only` | Sam wybrany przeciwnik na polu po ciosie |
| `enemy_readiness=unknown` | Deklarowane koszty w standardowej turze. Faktyczna gotowość pozostaje nieznana |

Każdy z czterech wariantów ma pięć liczb. Kolejno są to minimum,
maksimum, liczba różnych napastników z potwierdzoną możliwością ciosu,
liczba napastników z luką w danych i ocena względem zdrowia z tarczą.
Ten sam wróg może figurować w obu licznikach, gdy udało się potwierdzić
jeden cios, a innego nie udało się ocenić.

* `0` oznacza maksimum poniżej progu.
* `1` oznacza osiągnięcie progu tylko w części zakresu.
* `2` oznacza osiągnięcie progu już na dolnej granicy.
* `-1` oznacza niepełną ocenę. Zakres obejmuje tylko potwierdzone możliwości.

Przy 7 HP i dwóch pozostałych napastnikach `after_kill=6,8,2,0,1`
oznacza ryzyko śmierci, jeśli oba ciosy trafią. Zapis `0,0,0,1,-1`
wskazuje nierozstrzygnięte zagrożenie. Tylko `0,0,0,0,0` potwierdza
brak rozpoznanej odpowiedzi w granicach modelu.

## Granice prognozy

* Jedna ocena obejmuje do ośmiu widocznych wrogów. Dla każdej jednostki
  o rozmiarze jednego pola sprawdzamy do 64 wpisów zdolności i do ośmiu
  różnych ataków wręcz. Dwa wykluczające się ciosy jednego przeciwnika
  wyznaczają skrajne wartości jednego trafienia. Suma zakłada niezależne
  dojścia. Nie rozstrzyga, kto pierwszy zajmie wspólne pole. Po eliminacji
  celu nie przeliczamy drożności mapy.
* Oddzielne podejście wymaga zwykłego ruchu i zachowania kosztu ciosu.
  Atak z wbudowanym ruchem korzysta z własnej korekty zasięgu i testu
  `IsValidAttackTile`. Sprawdzamy linię widzenia na tym samym poziomie,
  zasięg broni lub oś stożka, zajętość, koszt i przebieg drogi. Dla dojścia
  korzystamy z istniejącej pamięci tras przy pełnej wiedzy o mapie.
  Po sprawdzeniu pozycji wroga badamy punkt na linii podejścia i sąsiednie
  pola. Obowiązuje limit czterech prób zbudowania drogi na wroga i wariant
  położenia. Nierozstrzygnięte dojście wewnątrz zasięgu daje lukę w danych.
* Obrażenia obejmują podstawę powiązanej broni i zwykły efekt trafienia,
  rozrzut, `PlusOne`, przebicie oraz bieżący pancerz naliczany na każdy
  cios. Wspólny efekt na liście celu głównego i dodatkowych liczy się raz.
  Nie modelujemy krytyków, draśnięć, statusów, odporności, zmian pancerza
  pomiędzy ciosami, premii ulepszeń i amunicji, wybuchów otoczenia ani
  nietypowych warunków aktywacji. Nie odczytujemy bieżących AP, zapasów,
  odnowienia, zamiaru ani przyszłych losowań wroga.
* Podstawą kontroli SDK są klasy w `XComGame/Classes`. Źródło i obliczenia
  opisują `XComGameState_Item.GetBaseWeaponDamageValue` oraz
  `X2Effect_ApplyWeaponDamage.CalculateDamageAmount`. Powiązanie wspólnego
  efektu pokazuje `X2Ability_Faceless.CreateScythingClawsAbility`. Wartość
  samego efektu w dostarczonym `DefaultGameData_WeaponData.ini` wynosi
  3–4. Sposoby ruchu pokazują `X2Ability_WeaponCommon` oraz
  `X2AbilityTarget_MovingMelee`.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past na Dowódcy, przy ostatnim
zdolnym do walki żołnierzu sprawdzić porównanie dostępnego ciosu
i odwrotu w obecności kilku widocznych napastników wręcz. Zanotować
HP i tarczę, przeszkody oraz pozycję celu. Porównać obie prognozy,
wariant po eliminacji celu, decyzję kontrolera i rzeczywiste działania
w następnej turze. Gdy sytuacja nie wystąpi, próba pozostaje otwarta.
