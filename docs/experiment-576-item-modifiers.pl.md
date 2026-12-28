# #576 · Modyfikatory wyposażenia

S9 potwierdza 21 przedmiotów. Sama konfiguracja TLE nie wystarcza do ustalenia zamontowanych części. W S6–8 wystąpiła m.in. amunicja Bluescreen, AP, Talon i Tracer. Ataki i przejścia między misjami są osobnymi dowodami.

WOTC SDK XComGameState_Item.GetMyWeaponUpgradeTemplateNames od wiersza 647 zwraca nazwy bez uzupełniania pamięci podręcznej. X2WeaponUpgradeTemplate deklaruje premie oraz opcjonalne delegaty. X2AmmoTemplate rozróżnia modyfikatory obrażeń i warunki celu. X2Item_DefaultAmmo.BluescreenRounds ma osobne deklaracje dla celów organicznych i robotycznych. XComGameState_Item.StatBoosts przechowuje przydziały PCS. XComGameState_Unit od wiersza 7286 uwzględnia późniejsze premie i modyfikator Beta Strike.

## Zapis v169

Po weryfikacji aktywnego wyposażenia rejestrator zbiera `item_details` dla potwierdzonych przedmiotów własnego żołnierza XCOM. Odrzuca usunięte, scalone i cudze obiekty. Zmiana historii w trakcie odczytu unieważnia partię. Do zapisu trafiają zmiany, z limitem 48 przedmiotów, długości wiersza i zwykłej puli. Nie ma zmiany wyceny lub rozkazów. Sam zapis części nie dowodzi uruchomienia premii.

- Broń zawiera podstawę obrażeń, rozrzut, prawdopodobieństwo +1, krytyk, przebicie, shred, rupture, celność, modyfikator szansy krytyka, pojemność bazową, bieżącą amunicję i referencję załadowanego przedmiotu. Osobno są nazwy części, nominalne AimBonus, CritBonus, ClipSizeBonus, FreeFireChance, NumFreeReloads, FreeKillChance, znacznik i składniki BonusDamage. Wartość NumFreeReloads jest surowym polem deklaracji. Bez odpowiedniego delegata nie świadczy o możliwości darmowego przeładowania.
- Amunicja zachowuje przydzielane zdolności, wartości wyświetlane przez szablon, deklaracje obrażeń i osobne warunki. Flagi pokazują wykluczenia celu organicznego lub robota, uwzględnianie jednostek podatnych na technologię i wymóg jednostki. Nie odpowiadają pełnemu sprawdzeniu warunków i odporności dla konkretnego strzału. Efektów i delegatów nie uruchamiamy.
- PCS zawiera wartości wylosowane dla danej instancji. Aktualne statystyki odczytujemy niezależnie w #574.

W JSON pod `equipment_evidence.items[].declarations` historia należy do pary żołnierz i przedmiot. Pusta lista oznacza potwierdzony brak elementów, null oznacza brak pełnego odczytu. Rodzaj unavailable wskazuje przekroczenie limitu szczegółów pojedynczej deklaracji. Tekst pokazuje do 16 ostatnio zaobserwowanych deklaracji, po jednej dla każdego pokazanego przedmiotu. Niepełna obserwacja nie wyklucza działania innych modyfikatorów.

## Kontrole

Testy w tests/test_item_modifiers.py przechodzą od metod produkcyjnych na atrapach przez ZIP do obu formatów raportu. Oddzielny audyt potwierdził 64 kombinacje flag warunków i dodatnich, zerowych lub ujemnych modyfikatorów. Ponowne odczytanie 9 archiwalnych sesji i 676 decyzji nie zmieniło JSON ani tekstu względem #575.

**Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Sprawdzić zamontowane dodatki TLE, dwa przedmioty o tej samej nazwie, zmianę stanu amunicji po strzale i przeładowaniu, dwa warunki Bluescreen i przydziały PCS w zestawieniu z bieżącymi statystykami.
