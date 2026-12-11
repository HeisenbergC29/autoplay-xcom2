# #321 — para zagrożona jedną chmurą przed kontaktem

[Zadanie #321](https://github.com/HeisenbergC29/autoplay-xcom2/issues/321) ·
[Raport v71](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7628060310).

W obu próbach Gas Station w v71 pierwszy ruch wykonał specjalista. Snajper
i grenadier pozostali na sąsiednich polach, a pierwszy Poison Spit dosięgnął
obu. W D1 zapisano `shared_pair_not_observed`, `budget_unknown` oraz pięć
pól pozostałego budżetu. Raport nie ustala pozycji Vipera w D1 ani ścieżki,
która byłaby wtedy dostępna dla grenadiera.

`FindShortPreparationPartner` szuka pary w całej drużynie i sprawdza, czy
wspólne pole nadal obejmowałoby parę po zwykłym otwarciu. Jeśli w nominalnym
zasięgu z aktualnej pozycji wroga nie ma takiej pary, do zasięgu rzutu może
doliczyć jedną jednostkę ruchu z aktualnej statystyki Mobilność. Wymaga
potwierdzonego zainstalowanego efektu oraz deklarowanego kosztu AP, który
mieści się po jednym standardowym ruchu. Podstawę stanowią
`X2Ability_Viper.CreatePoisonSpitAbility`, `XGUnit.GetMaxPathDistance`
i `MoveStandardIfFirstAbility-PoisonSpit` z `Config/DefaultAI.ini`.
`short_partner_scope=caster_move_estimate` oznacza oszacowanie górnej granicy
dystansu. Gotowość wroga, droga, linia ataku i faktyczne pokrycie pozostają
nieustalone. Dalsza ocena korzysta z tego samego zasięgu.

Jeśli żaden z członków pary nie jest wykonawcą zwykłego otwarcia, porównanie
wymaga zmniejszenia liczby par w bieżącym szyku oraz po nałożeniu obu
hipotetycznych końców ruchu. `pairs_after_both` pokazuje drugi wynik. Dzięki
temu osobna poprawa ma znaczenie także wtedy, gdy zwykły ruch już rozdziela
inne pary. Kontroler zleca wyłącznie pierwszy ruch i ocenia następną decyzję
na nowo. Krótki ruch partnera nadal konkuruje wynikiem z otwarciem i wymaga
legalnego niebieskiego ruchu, zachowania opcji broni, sprawdzenia całej
ścieżki i potwierdzenia `Clear` z pozostałego wspólnego budżetu.

Test E2E używa syntetycznej geometrii czterech żołnierzy, pięciu dostępnych
pól i jednej próbki drogi, która rozdziela parę. Przypadki obejmują strzał,
Long Watch, brak próbki rozdzielającej parę, zagrożenie po drodze, brak
linii broni na końcu i zwykłe otwarcie o wyższej ocenie. W próbie Windows
warto porównać w D1 `short_partner_gate`, `short_partner_scope`, liczniki
par i rozstawienie po faktycznym ruchu oraz sprawdzić wynik pierwszego
Poison Spit. Kompilację WOTC i próbę w grze rozliczamy z raportu paczki.
