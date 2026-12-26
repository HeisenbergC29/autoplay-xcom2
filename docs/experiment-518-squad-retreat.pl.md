# #518 · Strzał a odwrót w pełnym oddziale

## Co rozstrzygamy

W [S9 Gas Station](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8069072452)
snajper 63480 miał 5 HP. W D15 strzał z karabinu 63481 z (26,13,5) do
63507 przy 61% i obrażeniach 4–6 wygrał z własnym ruchem na (31,14,5)
oraz ruchem innej jednostki. Obaj Faceless mieli po 10 HP. Na otwartej
trasie kontrolnej z [#514](experiment-514-cone-replies.pl.md) obaj
mogą odpowiedzieć także po ruchu. Historyczna próba nie rozstrzyga,
czy dało się bezpiecznie zejść. [#516](experiment-516-cone-terrain.pl.md)
oddziela możliwość uszkodzenia dachu od upadku w H550.

WOTC `X2Ability_WeaponCommon.Add_SniperStandardFire` przewiduje pojedynczy
cel, możliwość Squadsight, zwykły kalkulator trafienia, typowy koszt broni,
zużycie wszystkich punktów, efekt trafienia i oddzielny efekt kolby.
Przy ocenie strzału z miejsca używamy wyłącznie bieżącego legalnego celu.
Dostępność tego strzału po ruchu wymagałaby odrębnego potwierdzenia.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC w Gas Station na Dowódcy zapisać D6
i D13–18 lub ich odpowiedniki. Porównać pole wyjściowe, przebieg trasy,
koszt w AP, stan podłoża, pozostałych napastników i ostateczny rozkaz.
Odtworzyć również bezpieczny strzał, brak drogi, zajętą końcówkę,
odsłonięcie grupy i pilny cel misji. Jeśli pozycje ustawiono ręcznie,
wyłączyć kody przed autoplayem. Wynik rozkazu ocenić osobno od prognozy.
