# #580 · Stan aktywnych efektów

W Cemetery S5 zaobserwowano zmiany strony, a w S7 zmieniały się mobilność i celność jednostek. W bieżącej misji po Mindspin część akcji miała kod dezorientacji. Same zmiany wartości nie identyfikują efektu.

WOTC SDK XComGameState_Effect.uc (16–43) przechowuje referencje przy zastosowaniu, liczniki i dynamiczne StatChanges. Typ StatChange w X2TacticalGameRulesetDataStructures.uc (490–501) zachowuje wartość, działanie i regułę. X2Effect_PersistentStatChange.uc (32–36) pokazuje przykład modyfikacji po zastosowaniu. Szablon i instancja mogą się różnić.
