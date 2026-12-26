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

## Zasada w v145

Po wyborze oddziału kontroler rozważa najwyżej jeden zwycięski zwykły
strzał i jedną wcześniej zakwalifikowaną trasę tej samej jednostki.
Uwzględnia `StandardShot`, `SniperStandardFire` i `PistolStandardShot`
kończące akcje. Chroni pilne zadania, sekwencje uzgodnionego ostrzału,
uwolnienie sojusznika, rezerwy i osobny wybór ostatniego żołnierza.
Brak własnej oferty ruchu nie dowodzi, że droga nie istnieje.

1. Dla 2–8 widocznych kontaktów #514 musi potwierdzić co najmniej dwa
   różne źródła. Dolna granica **zwykłych trafień**, po tarczy i pancerzu,
   musi sięgać HP. To warunek dla sytuacji, w której wszystkie te ciosy
   trafią. Nie znamy wyborów ani rzutów wroga.
2. Odczytujemy aktualne szanse wyniku strzału, w tym trafienia krytyczne,
   draśnięcia i śmiertelne pudło dzięki kolbie. Jeśli cel może zginąć,
   ponownie wyliczamy obrażenia od pozostałych napastników. Gdy choć
   jeden osiągalny wynik usuwa próg śmiertelności, pozostaje strzał.
   Obrażenia na żywym celu nie odbierają mu ataku. Kolejny wybór korzysta
   z nowego stanu HP, bez wykonywania przyszłego leczenia.
3. Ruch wymaga zgodności całej trasy (2–32 pola z początkiem) z pamięcią
   dostępnych pól, kosztami i AP. Sprawdzamy każde pole, zajętość, wybuchy,
   nowe kontakty i ekspozycję na ostrzał. Trasa i oba odczyty #516 korzystają
   ze wspólnych limitów. Niewyjaśnione podłoże lub możliwy wybuch u celu,
   zagrożenie zniszczeniem podłogi albo osłony przy ostrzale blokują zmianę.
4. Po ruchu górna granica zwykłych ciosów musi być poniżej HP. Nie może
   dojść nowy napastnik. Sama różnica wysokości nie uzasadnia poprawy.
   Dla rozpoznanego ataku z pierwotnego poziomu wystarczy odległość w XY
   większa niż pełny zasięg z podejściem. Przed rozkazem kontroler ponownie
   sprawdza właściciela, ofertę, historię i stan mapy. Ruch nie zleca strzału.

## Jak czytać raport

Opcjonalny znacznik `cone_retreat` zawiera powód, broń, cel, HP, oba
pola, koszt i oceny ofert. Analizator łączy go z rozkazem tylko przy
zgodnej decyzji, historii, żołnierzu i celu lub końcu trasy. W JSON
`decision_evidence.decisions[].cone_retreat.forecast` zachowuje wartości
znacznika jako tekst. Przy limicie nagrania może zabraknąć szczegółów.

* `kill` jest ułamkiem. `miss_kill_pct` to zawarty w nim udział śmiertelnych
  pudeł w punktach procentowych. Ujemna wartość oznacza brak wyceny.
* `on_survival` dotyczy także nieśmiertelnego pudła. `after_move` dotyczy
  końca trasy. Po przedziale utraty HP występują pary `ID.pozycja`.
  0 oznacza poza zasięgiem, 1 cios z miejsca, 2 cios po podejściu.
  `on_kill` pokazuje warunkowy przedział bez celu nawet przy szansie 0.
* `terrain_here` i `terrain_away` podają kolejno rodzaj podłoża, ID podpory,
  niższy poziom, zagrożenie podłogi i osłony, gotowy wybuch, ID możliwej
  detonacji oraz maksymalne uszkodzenie otoczenia po trafieniu i pudle.
  To osobne obserwacje. Nie przypisujemy im upadku ani utraty HP.
* `retreat` oznacza wybór propozycji. Dopiero `chosen` oraz zdarzenia po
  rozkazie pozwalają ocenić przyjęcie i wynik. `unknown` oznacza brak danych.

Testy `test_cone_retreat.py` wykonują fragmenty kontrolera i metody UC
z zastępczymi odczytami silnika. Na kontrolnej otwartej trasie od (26,13,5)
do (26,27,5) koszt wynosi 14 i 2 AP, a przedział zmienia się z 5–5 na 0–0.
Na (31,14,5) pozostaje 5–5 także po wyłączeniu ryzyka kruchego podłoża.
Nie jest to rekonstrukcja dostępności pól w S9.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC w Gas Station na Dowódcy zapisać D6
i D13–18 lub ich odpowiedniki. Porównać pole wyjściowe, przebieg trasy,
koszt w AP, stan podłoża, pozostałych napastników i ostateczny rozkaz.
Odtworzyć również bezpieczny strzał, brak drogi, zajętą końcówkę,
odsłonięcie grupy i pilny cel misji. Jeśli pozycje ustawiono ręcznie,
wyłączyć kody przed autoplayem. Wynik rozkazu ocenić osobno od prognozy.
