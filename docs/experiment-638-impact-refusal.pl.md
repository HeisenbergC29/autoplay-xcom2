# Rozpoznaj przyczyny odmowy oceny ciosów i niebezpieczną trasę

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#638](https://github.com/HeisenbergC29/autoplay-xcom2/issues/638).

Ujawnić przyczynę i obiekt odmowy, dopuścić poparte SDK efekty obronne. Rozróżnić zasięg innych ataków, utratę HP, pancerz i pominięte zagrożenie. Sprawdzić cofnięcie wyboru ostatniego żołnierza przy koszcie pierwszego kroku.

## Próba zbiorcza

C D159–167 i D171–174, para pazurów, jednostka z apteczką i Aid, Muton i zejście z ekspozycji. Porównać opis decyzji z faktycznym rozkazem.

## Zakres zmian

Ocena trafionych pazurów rozpoznaje Aid Protocol oraz DamageImmunity po stronie obrońcy. XComGameState_Unit.IsImmuneToDamage nadal wyklucza faktyczną odporność na Melee. Pozostają dotychczasowe progi pancerza, tarczy, wysokości i wyłączenia z walki. Pierwsza odmowa zachowuje pole, obiekt, aktora, etap i częściowe liczby ciosów. Nieobsługiwany atak innej rodziny nie dostaje udawanych obrażeń pazurów. Gdy porównanie ostatniego żołnierza wykryje wzrost ekspozycji na konkretne źródło, przywraca sprawdzony strzał, jeśli dodatkowe ryzyko pokrywa różnicę ocen, do 18 punktów. Nie przypisujemy kosztu za brak danych ani odrębnej liczby punktów Legacy za hipotetyczną ranę.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
