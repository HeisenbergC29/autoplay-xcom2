# #576 · Modyfikatory wyposażenia

S9 potwierdza 21 przedmiotów. Sama konfiguracja TLE nie wystarcza do ustalenia zamontowanych części. W S6–8 wystąpiła m.in. amunicja Bluescreen, AP, Talon i Tracer. Ataki i przejścia między misjami są osobnymi dowodami.

WOTC SDK XComGameState_Item.GetMyWeaponUpgradeTemplateNames od wiersza 647 zwraca nazwy bez uzupełniania pamięci podręcznej. X2WeaponUpgradeTemplate deklaruje premie oraz opcjonalne delegaty. X2AmmoTemplate rozróżnia modyfikatory obrażeń i warunki celu. X2Item_DefaultAmmo.BluescreenRounds ma osobne deklaracje dla celów organicznych i robotycznych. XComGameState_Item.StatBoosts przechowuje przydziały PCS. XComGameState_Unit od wiersza 7286 uwzględnia późniejsze premie i modyfikator Beta Strike.
