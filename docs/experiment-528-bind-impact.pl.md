# Pierwszy skutek związania przez Vipera (#528)

W Gas Station (S9 v141) H382, H1320 i H1497 mają źródło Bind, efekt celu o indeksie 2, bez przedmiotu. W H1320 obrażenia 3 przy 2 HP oznaczają utratę 2 HP. W H1497 żołnierz przeżył z 1 HP. Późniejsze 2 obrażenia w H1557 pochodzą z BindSustained. Po D46 przyciągnięcie chybiło.

## Podstawa w SDK

- X2Ability_Viper.CreateBindAbility wiąże osobno cel i źródło. DeadEye trafia przy wykonaniu. Punkt do zakończenia związania dostaje źródło. Kierunkowe obrażenia świata są osobnym efektem.
- X2StatusEffects.CreateBoundStatusEffect i BoundEffectAdded zerują mobilność i ustawiają unieruchomienie. X2AbilityTemplate.GetShooterEffectExclusions zwykle wyklucza Bound. Można to pominąć w deklaracji. Samo związanie nie dokumentuje wyzerowania wszystkich AP.
- X2Effect_ViperBindSustained zmienia obrażenia późniejszej zdolności dopiero po odpowiedniej liczbie pełnych tur. Ten etap nie prognozuje podtrzymania ani ratunku.
- DefaultGameData_WeaponData w grze i SDK podaje 2 obrażenia bez rozrzutu, z premią 1 w 25% przypadków i przebiciem −1. X2Effect_ApplyWeaponDamage.CalculateDamageAmount odejmuje przebicie tylko przy dodatnim pancerzu. Po redukcji dodatnie obrażenia wynoszą co najmniej 1 przed osłoną.
