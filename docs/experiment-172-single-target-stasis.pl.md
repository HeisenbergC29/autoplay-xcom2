# #172 — ograniczona kontrola pojedynczego celu

Baza: `b94c618527afc9ebc69d8c534ce2687a05058033`. HELPER; rewizja v58 pozostaje do wspólnej integracji LEAD.

## SDK i zakres

Źródła prywatne (tylko względne odwołania): XComGame/Classes/X2Ability_PsiOperativeAbilitySet.uc (Stasis), X2Condition_StasisTarget.uc, X2Effect_Stasis.uc, X2Effect_RemoveEffects.uc, X2Effect.uc (ApplyEffect), X2Effect_Persistent.uc (BuildPersistentEffect/FullTurnComplete), X2AbilityToHitCalc_DeadEye.uc, X2AbilityCost_ActionPoints.uc. Stock: jeden AP, DeadEye, pojedynczy cel, usunięcie podtrzymywanego Bind na celu, następnie Stasis do początku kolejnej tury źródła. Blokada AP i odporność na obrażenia; Chosen wyłączony przez warunek natywny. StasisShield dopuszcza sojusznika w native cache, ale nie w tym konsumentcie.

## Próba Windows (NOT RUN)

W misji z operatorem psi, widocznym aktywnym wrogiem w zasięgu Stasis, drugim wrogiem i mało użytecznym legalnym strzałem obserwować zwykły wybór akcji, AP przed/po i stan celu do kolejnego PlayerTurnBegin źródła. Powtórzyć przy dobrej eliminacji, celu odpornym, już wyłączonym i sojuszniku (StasisShield). Porównać przebieg z bazą. Raport do LEAD; nie wymuszać wyników, nie korzystać z ukrytego AP wroga.

## Weryfikacja

Praca w toku; Windows make/game NOT RUN. Nie ma jeszcze wyniku CI.
