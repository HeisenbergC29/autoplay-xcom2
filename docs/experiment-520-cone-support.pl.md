# #520 · Kiedy partner powinien strzelić pierwszy

## Dane i granice porównania

W [S9 Gas Station](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8069072452)
przed D15 snajper 63480 miał 5 HP. Stał pomiędzy 63506 i 63507 z 10 HP
każdy. Strzał 61% do 63507 za nominalne 4–6 wygrał z własnym ruchem
i ruchem specjalisty 63468. Na otwartym dachu z próby kontrolnej [#518](experiment-518-squad-retreat.pl.md)
ruch do (31,14,5) nadal dopuszcza dwa podejścia.

Przed ruchem specjalista widział 63506 przy 78%, po ruchu 63507 przy
74%. Ten drugi strzał w D17 zadał 3. Na początku tury wroga wróciły 2.
W D18 Central miał 7 HP, a jego cel 9 HP. Możliwość wspólnego dobicia
trzeba sprawdzić w każdej decyzji od nowa. Późniejsze trafienie i H550
nie przesądzają o dostępności ratunku w D15.

## Kiedy zmienić pierwszy rozkaz

Planista pozostawia priorytety misji, ratunki, ostatniego żołnierza,
gotowy plan `fire_order` oraz sprawdzony odwrót z #518. Wystrzał zużywa
pozostałą akcję strzelca. Jeżeli własny strzał może już usunąć próg
śmiertelny, porównanie wsparcia nie zmienia tej decyzji.

Do porównania potrzeba dokładnie dwóch widocznych napastników walczących
wręcz, potwierdzonych podejść lub pozycji do ciosu, rozpoznanego terenu
i co najmniej tylu obrażeń co HP żołnierza nawet na dolnej granicy
zwykłych ciosów. Nadal nie wiadomo, w kogo uderzą przeciwnicy, czy trafią
i czy dojdzie do zawalenia podłogi. Obliczenie opisuje warunkowe zagrożenie.

W każdej gałęzi po eliminacji źródła liczymy od nowa górną granicę
utraty HP od pozostałych ciosów z uwzględnieniem tarczy i pancerza.
Najpierw minimalizujemy udział wyników, dla których ta granica sięga HP
żołnierza. Następnie minimalizujemy średnią tej granicy po ograniczeniu
do bieżących HP. Większa trwała szkoda przy remisie pomaga wybrać
odpowiedź, ale sama nie wystarcza do zmiany pierwotnego rozkazu.
Po wydaniu jednego rozkazu cały wybór odbywa się od początku.

## Podstawa w SDK WOTC

- `X2AbilityToHitCalc_StandardAim` i `XComGameStateContext_Ability`
  wyznaczają rozłączne udziały trafienia, krytyka, draśnięcia i pudła.
  Trafienie zeruje serię pudeł. Pudło zwiększa ją od skonfigurowanego
  progu włącznie, także gdy kolba zadała obrażenia.
- `X2Effect_ApplyWeaponDamage` i `XComGameState_Unit` uzasadniają
  rozkład bazowy, szansę +1, mnożnik draśnięcia, przebicie, kolejność
  utraty tarczy i HP oraz osobne flagi obrażeń przy pudle. Drugi
  strzał do tego samego celu widzi jego pozostałą tarczę i HP.
- `X2Effect_Regeneration` oraz `X2Effect_Persistent` określają moment
  leczenia. Dla potwierdzonego efektu uwzględniamy jeden przyrost
  leczenia względem wcześniejszych ran, po obu strzałach i wyłącznie
  dla żywego celu. W Q1780 z D17 zapis `tick_fn=mismatch` nie potwierdza
  funkcji. Przy potwierdzonym początku tury wroga i braku dodatkowych
  wyzwalaczy można porównać eliminacje przed turą. Wszystkie warianty
  tracą wtedy kryterium trwałej szkody (`-1` w zapisie, `null` w analizie).
  Nieznany moment efektu wyklucza porównanie. Żaden podgląd go nie uruchamia.

## Próba kontrolna z dodatkową linią ognia

To wariant obliczeniowy. W S9 brakuje potwierdzenia takich wspólnych
ofert. Przyjmujemy cel X z 10 HP, Y z 4 HP i brak zmiany celności po
pudle. Specjalista może strzelić tylko do X z szansą 78% za 3–5.
Snajper ma 61% do X i 25% do Y za 4–6. Każdy z trzech wyników obrażeń
jest równie prawdopodobny. Po jednej eliminacji drugi napastnik może
odebrać najwyżej 4 z 5 HP żołnierza.

1. Snajper do X jako pierwszy daje szansę usunięcia zagrożenia
   `0,61 × 0,78 / 3 = 15,86%`.
2. Specjalista zada dokładnie 5 w 26% prób. Tylko wtedy snajper
   korzystniej dobija X (`0,61 × 2/3`). W pozostałych przypadkach
   lepiej strzela do Y. Przed pierwszym rzutem wynik to
   `0,26 × 0,61 × 2/3 + 0,74 × 0,25 ≈ 29,07%`.

Wybór odpowiedzi uwzględnia średnią z jej przyszłych wyników.
Osobna kontrola z rozłącznymi liniami nie daje podstaw do zmiany.

## Koszt i zapis v146

Podczas istniejącego przeglądu oddziału zachowujemy po jednej wygranej
akcji strzeleckiej na osobę. Dopuszczamy `StandardShot`, `SniperStandardFire`
i `PistolStandardShot` bez ruchu, z legalnymi celami i potwierdzonym końcem
akcji. Limit to czterech strzelców i po dwa cele. Piąty strzelec wyłącza
porównanie. Podgląd zwycięzcy i liczba żywych pochodzą z #518. Pozostaje
najwyżej siedem dodatkowych podglądów i jedno dodatkowe przeliczenie
pozostałych ciosów. Bez drugiego przeglądu oddziału ani budowania tras.

Dla trzech partnerów liczymy najwyżej 12 otwarć z przypisanym partnerem.
Przy rozrzucie do trzech każdy strzał daje do 25 ważonych wyników
(8 wartości × 3 rodzaje trafienia i pudło). Daje to najwyżej
`12 × 25 × 2 × 25 = 15 000` składników odpowiedzi przed pominięciem
zerowych udziałów i martwych celów.

Znacznik `cone_support` łączy historię, zagrożonego, powód odrzucenia
trasy i rozkaz. Oferty podają strzelca, umiejętność, przedmiot, cel
i szansę. Warianty `baseline`, `partner_first` i `best` zawierają ID strzelca,
celu i partnera, udział śmiertelnej ekspozycji, średnią górną granicę
straty HP i trwałą szkodę. Brak wariantu oznaczamy `-`. Po zmianie stanu
pojedynczy strzelec może zmienić cel (`fresh_target`). Analizator wiąże
prognozę z właściwym rozkazem, a wynik pozostawia osobnym dowodem.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC odtworzyć D15–18 lub odpowiednik
na Dowódcy. Wyłączyć kody przed autoplayem. Zapisać oferty obu strzelców
z ID jednostek, broni i celów, pozycje, HP, możliwość odwrotu, pierwszy
rozkaz oraz nową decyzję po jego wyniku. Osobno sprawdzić trafienie,
pudło, utratę linii, niedostępnego partnera i potwierdzony odwrót.
Nie uznawać samego przyjęcia rozkazu za dowód ocalenia jednostki.
