# #590 · RunAndGun

S3, przy D0, D12 i D22 dostępne wejście 64435 dla 63531 na siebie, bez broni i amunicji. Przy D8 ten sam identyfikator miał AA_CannotAfford_ActionPoints. Samo wystąpienie w raporcie nie potwierdza zysku.

X2Ability_RangerAbilitySet.RunAndGunAbility ma neutralne wejście gracza, własny cel, koszt jednego AP z bFreeCost, odnowienie i jeden X2Effect_GrantActionPoints. StandardMove w X2Ability_DefaultAbilitySet wyklucza RunAndGunActionPoint. Analiza może przeliczyć taki pojedynczy punkt na kopii listy, grze pozostawia przyznanie i wydanie punktów.
