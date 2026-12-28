# #580 · Stan aktywnych efektów

W Cemetery S5 zaobserwowano zmiany strony, a w S7 zmieniały się mobilność i celność jednostek. W bieżącej misji po Mindspin część akcji miała kod dezorientacji. Same zmiany wartości nie identyfikują efektu.

WOTC SDK XComGameState_Effect.uc (16–43) przechowuje referencje przy zastosowaniu, liczniki i dynamiczne StatChanges. Typ StatChange w X2TacticalGameRulesetDataStructures.uc (490–501) zachowuje wartość, działanie i regułę. X2Effect_PersistentStatChange.uc (32–36) pokazuje przykład modyfikacji po zastosowaniu. Szablon i instancja mogą się różnić.

## Zapis v171

`effect_roster` opisuje potwierdzone referencje z listy AffectedByEffects. `effect_observation` pokazuje zmiany instancji, jej klasę, identyfikatory źródła, zdolności i przedmiotu przy zastosowaniu, licznik, regułę, flagę nieskończonego czasu i stosy. Referencja o wartości zero oznacza brak wskazanego obiektu. Nie jest to dowód, że dany efekt spowodował późniejszy atak, zmianę właściciela lub całą zmianę celności. Pozostałe tiki zależą od reguły i nie oznaczają wprost liczby tur żołnierza.

Włączenie wymaga pełnej informacji i bieżącej, stabilnej historii w zwykłej pętli własnych lub widocznych jednostek. Do 64 referencji na jednostkę, do 12 modyfikatorów i 360 znaków ich opisu na instancję. Zmiana strony wymusza ponowne przedstawienie listy. Zapis korzysta ze zwykłego limitu. Brak wywoływania efektów, modyfikacji historii, zmiany oceny albo rozkazów. Próbki nie obejmują efektów powstałych i znikających między obserwacjami.

W JSON pod `equipment_evidence.effect_samples` pole changes podaje StatChanges z działaniem i regułą. Pusta lista oznacza znany brak zmian statystyk, null oznacza brak pełnego odczytu. Efekt może działać także przez inne mechanizmy. Lista no_longer_listed wymaga dwóch pełnych porównywalnych odczytów. Pokazuje brak referencji w kolejnym odczycie, bez dokładnego czasu i przyczyny. Tekst wyświetla do 16 szczegółowych wpisów.

## Kontrole

Testy w tests/test_effect_instances.py obejmują dynamiczną zmianę, utratę kontaktu z instancją, zmianę strony, brak zgody na pełną informację, luki, SDK oraz ZIP do tekstu i JSON. Niezależnie sprawdzono 2048 kombinacji list, ich kompletności i zmian strony. Starsze 9 sesji i 676 decyzji po odtworzeniu bez zmian względem #579.

**Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Sprawdzić stan przed i po trafieniu Mindspin, czas i działanie dezorientacji, premie tymczasowe, zmianę strony i odczyt po wygaśnięciu. Zestawić z czterema źródłami statystyk w #574.
