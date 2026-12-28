# #588 · Demolition

Zapis 1520 przy D15, żołnierz 63518 miał wejście 64767 na 63535 z broni 64486. AA_Success, input=True, freeaim=False. Dostępność sama nie potwierdza bezpiecznego zniszczenia tej osłony.

W X2Ability_GrenadierAbilitySet.Demolition są dwa naboje, koszt broni kończący akcję i odnowienie. W przesłanej konfiguracji DEMO_HIT_BONUS to 10 i DEMOLITION_COOLDOWN to 4. X2AbilityToHitCalc_RollStat używa aktualnej statystyki. X2Effect_ApplyDirectionalWorldDamage działa na osłonę i teren w stronę strzelca, na polu celu i nad nim. Wartość 30 dotyczy środowiska. Wymuszona wizualizacja eHit_Miss nie jest dowodem wyniku mechaniki.
