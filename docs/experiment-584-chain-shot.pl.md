# #584 · ChainShot

S8 Police Station. D72, zapis 6881, jednostka 63703, umiejętność 65237, broń 64974, cel 63781. D75, zapis 7199, ten sam strzelec i broń, cel 63786. W obu przypadkach AA_Success, input=True, freeaim=False, jeden cel. W zapisie 271 umiejętność 65250 ChainShot2 tej samej broni ma AA_Success i aż 21 celów, ale input=False. To nie jest lista celów dla gracza.

## Kontrakt wersji WOTC

X2Ability_GrenadierAbilitySet.uc, ChainShot, ChainShotDamagePreview, ChainShot2. Pierwsze wejście wymaga dwóch nabojów, bezpośrednio pobiera jeden. Drugą instancję uruchamia silnik zdarzeniem po trafieniu w ten sam cel. XComGameState_Ability.uc, ChainShotListener, GetShotBreakdown, NormalDamagePreview. Podgląd pary sumuje składowe nawet dla strzału, który może się nie odbyć. Obie instancje używają modyfikatora celności z szablonu. W przesłanym DefaultGameData_SoldierSkills.ini CHAINSHOT_HIT_MOD wynosi −15, CHAINSHOT_COOLDOWN wynosi 4.
